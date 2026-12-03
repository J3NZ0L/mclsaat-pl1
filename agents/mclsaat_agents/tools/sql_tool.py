"""Generic SQL tool: read-only queries against the catalog's database (ops persona only).

The real guard is the database login: `ops_reader` has SELECT on schema `catalog` and nothing else
(docker/postgres-init.sql), exactly what the ops console uses. The keyword check below is a second
line that fails fast with a readable message instead of a permission error.
"""
from __future__ import annotations

import re

import psycopg
from langchain_core.tools import BaseTool
from langchain.tools import tool

from ._text import truncate
from ..config import Settings

_WRITE_KEYWORDS = re.compile(
    r"\b(insert|update|delete|merge|upsert|drop|alter|create|truncate|grant|revoke|copy|call|do"
    r"|lock|vacuum|set|reset|begin|commit|rollback|prepare|execute|listen|notify)\b",
    re.IGNORECASE,
)
_MAX_ROWS = 200


def is_select_only(sql: str) -> bool:
    statement = sql.strip().rstrip(";").strip()
    if not statement or ";" in statement:  # one statement only
        return False
    if not re.match(r"(select|with)\b", statement, re.IGNORECASE):
        return False
    return _WRITE_KEYWORDS.search(statement) is None


def _cell(value: bytes | None) -> str:
    if value is None:
        return r"\N"  # as in COPY's text format: NULL must not look like an empty string
    # Escaped, as COPY does, so that a value cannot split its own row or column.
    return value.decode("utf-8").replace("\\", r"\\").replace("\t", r"\t").replace("\n", r"\n").replace("\r", r"\r")


def _as_text(cur: psycopg.Cursor) -> tuple[str, int]:
    """The header and the first rows as tab-separated text, plus the total number of rows.

    Values are read from the wire result, not from fetchall(): str() of the Python objects would
    rewrite what the database said (t -> True, +00 -> +00:00, {a,b} -> ['a', 'b']).
    """
    result = cur.pgresult
    lines = ["\t".join(column.name for column in cur.description)]
    for row in range(min(result.ntuples, _MAX_ROWS)):
        lines.append("\t".join(_cell(result.get_value(row, i)) for i in range(result.nfields)))
    return "\n".join(lines), result.ntuples


def make_sql_tool(settings: Settings) -> BaseTool:

    @tool
    def sql_query(sql: str) -> str:
        """Run one read-only SQL SELECT against the catalog's PostgreSQL database; returns rows as text.

        Args:
            sql: a single SELECT (or WITH ... SELECT) statement. Tables live in schema "catalog".
        """
        if not is_select_only(sql):
            return "ERROR: only a single read-only SELECT statement is allowed."

        try:
            with psycopg.connect(settings.catalog_db_dsn, connect_timeout=10) as conn:
                conn.read_only = True  # on top of the read-only login
                with conn.cursor() as cur:
                    cur.execute("SET statement_timeout = '10s'")
                    cur.execute(sql)
                    table, total = _as_text(cur)
        except psycopg.Error as e:
            return f"ERROR: {e}"

        table = truncate(table, settings.max_result_chars)
        # Appended after truncation, so that cutting a wide result cannot also cut this notice.
        if total > _MAX_ROWS:
            table += f"\n...[only the first {_MAX_ROWS} of {total} rows shown]"
        return table

    return sql_query
