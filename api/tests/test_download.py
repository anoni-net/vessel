"""What the backend downloads is read up to a limit, and what it is told is matched whole."""

import gzip
import io

import pytest

from app import admin, blocklists, download, jobs, network, nodes


def test_a_download_over_the_limit_is_an_error():
    assert download.read(io.BytesIO(b"x" * 10), 10) == b"x" * 10
    with pytest.raises(ValueError):
        download.read(io.BytesIO(b"x" * 11), 10)


def test_a_file_that_unpacks_past_the_limit_is_an_error_and_so_is_half_of_one():
    packed = gzip.compress(b"x" * 1000)
    assert download.gunzip(packed, 1000) == b"x" * 1000
    with pytest.raises(ValueError):
        download.gunzip(packed, 999)
    with pytest.raises(EOFError):
        download.gunzip(packed[:-4], 1000)


class Response(io.BytesIO):
    def __enter__(self):
        return self


def test_a_list_or_a_table_that_grew_too_long_keeps_the_copy_from_before(monkeypatch):
    monkeypatch.setattr(download, "MAX_BYTES", 100)
    monkeypatch.setattr(blocklists.urllib.request, "urlopen", lambda *_, **__: Response(b"x" * 101))
    blocklists.set_lists({"malware": frozenset({"bad.example"})})
    before = network._table
    try:
        blocklists._download()
        network._download_table()
        assert blocklists.blocked_by("bad.example")["malware"] is True
        assert network._table is before
    finally:
        blocklists.set_lists({}, at=None)
        blocklists._loaded_at = None


@pytest.mark.parametrize("pattern, value", [
    (nodes.ADDRESS, "100.64.0.1"), (nodes.JUMP, "root@100.64.0.1"), (jobs.SITE_ID, "momo"), (jobs.PROBE_COUNT, "12"),
    (admin.GROUP_CODE, "abc"), (admin.RESEARCH_ID, "0123456789abcdef"),
])
def test_a_line_break_at_the_end_does_not_pass(pattern, value):
    assert pattern.fullmatch(value) and not pattern.fullmatch(value + "\n")
