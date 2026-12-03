"""Generic file tools: read-only access to billing's settlement-file exchange (ops persona only).

Rooted at Settings.batch_exchange_dir (outbox/, inbox/, archive/). The ops console mounts the same
directory read-only; this is the agent's equivalent.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from langchain_core.tools import BaseTool
from langchain.tools import tool

from ._text import truncate
from ..config import Settings


def resolve_under_root(root: Path, relative: str) -> Path | None:
    """`root / relative`, or None if that escapes the root (`..`, an absolute path, a symlink out)."""
    root = root.resolve()
    candidate = (root / relative).resolve()
    if candidate == root or root in candidate.parents:
        return candidate
    return None


def make_file_tools(settings: Settings) -> list[BaseTool]:
    root = settings.batch_exchange_dir

    @tool
    def list_files(directory: str = "") -> str:
        """List the files in a directory of the settlement-file exchange (outbox, inbox, archive).

        Args:
            directory: path relative to the exchange root, e.g. "outbox". Empty for the root.
        """
        # ValueError as well as OSError: resolve() raises it for a NUL character in the path.
        try:
            target = resolve_under_root(root, directory)
            if target is None:
                return "ERROR: path is outside the settlement-file exchange."
            if not target.is_dir():
                return f"ERROR: no such directory: {directory!r}"
            lines = []
            for entry in sorted(target.iterdir(), key=lambda p: p.name):
                info = entry.stat()
                name = entry.name + ("/" if entry.is_dir() else "")
                # With an explicit offset: "how old is this batch" is a question the agent asks.
                modified = datetime.fromtimestamp(info.st_mtime, timezone.utc).isoformat(timespec="seconds")
                lines.append(f"{name}\t{info.st_size}\t{modified}")
        except (OSError, ValueError) as e:
            return f"ERROR: {type(e).__name__}: {e}"

        # An empty tool result would read like a failure.
        return truncate("\n".join(lines) or "(empty directory)", settings.max_result_chars)

    @tool
    def read_file(path: str) -> str:
        """Read one text file from the settlement-file exchange and return its exact contents.

        Args:
            path: file path relative to the exchange root, e.g. "outbox/PMT-BATCH-20260929-001.txt".
        """
        try:
            target = resolve_under_root(root, path)
            if target is None:
                return "ERROR: path is outside the settlement-file exchange."
            if not target.is_file():
                return f"ERROR: no such file: {path!r}"
            # Not read_text(): it would rewrite line endings, and the contents must be verbatim.
            text = target.read_bytes().decode("utf-8")
        except (OSError, ValueError) as e:  # UnicodeDecodeError is a ValueError
            return f"ERROR: {type(e).__name__}: {e}"

        return truncate(text, settings.max_result_chars)

    return [list_files, read_file]
