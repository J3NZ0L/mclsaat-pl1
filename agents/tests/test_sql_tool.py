"""The SQL pipe. The first test is offline; the rest need the legacy system's database and are
skipped when it is not running."""
from dataclasses import replace

import psycopg
import pytest

from mclsaat_agents.config import load_settings
from mclsaat_agents.tools.sql_tool import make_sql_tool

SETTINGS = load_settings()


def _database_is_up() -> bool:
    try:
        psycopg.connect(SETTINGS.catalog_db_dsn, connect_timeout=2).close()
    except psycopg.Error:
        return False
    return True


needs_database = pytest.mark.skipif(not _database_is_up(), reason="catalog database is not running")


def run(sql: str, **overrides) -> str:
    return make_sql_tool(replace(SETTINGS, **overrides)).invoke({"sql": sql})


def test_an_unreachable_database_is_an_error_not_an_exception():
    result = run("select 1", catalog_db_dsn="postgresql://x:x@localhost:1/x")

    assert result.startswith("ERROR: ")


@needs_database
def test_rows_come_back_tab_separated_in_the_databases_own_text_form():
    result = run("select '00000042' as cust_no, -1 as mb, true as flag, array['a','b'] as tags")

    assert result == "cust_no\tmb\tflag\ttags\n00000042\t-1\tt\t{a,b}"


@needs_database
def test_null_is_distinguishable_from_an_empty_string():
    assert run("select null as a, '' as b") == "a\tb\n\\N\t"


@needs_database
def test_a_value_with_tabs_or_newlines_cannot_split_a_row():
    result = run("select E'one\\ttwo\\nthree\\\\four' as v")

    assert result == "v\none\\ttwo\\nthree\\\\four"


@needs_database
def test_a_percent_sign_is_not_treated_as_a_placeholder():
    assert run("select 'abc' like 'a%' as m") == "m\nt"


@needs_database
def test_a_long_result_is_capped_and_says_so():
    result = run("select n from generate_series(1, 250) n")

    lines = result.splitlines()
    assert lines[1:201] == [str(n) for n in range(1, 201)]
    assert lines[201] == "...[only the first 200 of 250 rows shown]"


@needs_database
def test_the_row_cap_notice_survives_character_truncation():
    result = run("select repeat('x', 100) from generate_series(1, 250)", max_result_chars=500)

    assert "truncated" in result
    assert result.endswith("...[only the first 200 of 250 rows shown]")


@needs_database
def test_a_database_error_reaches_the_model_as_text():
    result = run("select no_such_column from catalog.plan")

    assert result.startswith("ERROR: ")
    assert "no_such_column" in result


@needs_database
def test_a_write_that_passes_the_keyword_check_is_still_refused():
    result = run("select nextval('catalog.subscriber_seq')")

    assert result.startswith("ERROR: ")


@needs_database
def test_a_nul_character_in_the_query_is_an_error_or_text_but_never_an_exception():
    assert isinstance(run("select '\0' as v"), str)


@needs_database
def test_the_query_runs_in_a_read_only_transaction():
    assert run("select current_setting('transaction_read_only') as ro") == "ro\non"
