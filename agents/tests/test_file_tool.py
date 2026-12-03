"""The file pipes: fast, no running system, a temporary directory as the exchange."""
from dataclasses import replace

import pytest

from mclsaat_agents.config import load_settings
from mclsaat_agents.tools.file_tool import make_file_tools


@pytest.fixture
def exchange(tmp_path):
    (tmp_path / "outbox").mkdir()
    (tmp_path / "inbox").mkdir()
    # Padded fields and a CRLF: both must come back untouched.
    (tmp_path / "outbox" / "b.txt").write_bytes(b"HDR   001  \r\nTRL000\n")
    (tmp_path / "outbox" / "a.txt").write_bytes(b"12345")
    return tmp_path


@pytest.fixture
def tools(exchange):
    list_files, read_file = make_file_tools(replace(load_settings(), batch_exchange_dir=exchange))
    return list_files, read_file


def test_a_listing_has_name_size_and_utc_time_per_entry_sorted_by_name(tools):
    list_files, _ = tools

    lines = list_files.invoke({"directory": "outbox"}).splitlines()

    assert [line.split("\t")[:2] for line in lines] == [["a.txt", "5"], ["b.txt", "20"]]
    assert all(line.split("\t")[2].endswith("+00:00") for line in lines)


def test_directories_are_marked_with_a_slash(tools):
    list_files, _ = tools

    names = [line.split("\t")[0] for line in list_files.invoke({}).splitlines()]

    assert names == ["inbox/", "outbox/"]


def test_an_empty_directory_says_so_instead_of_returning_nothing(tools):
    list_files, _ = tools

    assert list_files.invoke({"directory": "inbox"}) == "(empty directory)"


def test_a_file_comes_back_byte_for_byte(tools):
    _, read_file = tools

    assert read_file.invoke({"path": "outbox/b.txt"}) == "HDR   001  \r\nTRL000\n"


@pytest.mark.parametrize("path", ["nope", "outbox/a.txt", "..", "a\0b"])
def test_listing_something_that_is_not_a_listable_directory_is_an_error(tools, path):
    list_files, _ = tools

    assert list_files.invoke({"directory": path}).startswith("ERROR: ")


@pytest.mark.parametrize("path", ["nope.txt", "outbox", "../secrets", "a\0b"])
def test_reading_something_that_is_not_a_readable_file_is_an_error(tools, path):
    _, read_file = tools

    assert read_file.invoke({"path": path}).startswith("ERROR: ")


def test_a_binary_file_is_an_error(exchange, tools):
    _, read_file = tools
    (exchange / "outbox" / "blob").write_bytes(b"\xff\xfe\x00")

    assert read_file.invoke({"path": "outbox/blob"}).startswith("ERROR: ")
