from analyzer import (
    count_pattern,
    severity_summary,
    group_messages,
    file_stats,
    _parse_exit_codes,
    _parse_dt_arg,
    _schema_for,
    _format_table,
    main,
)
import gzip
import sys
import tempfile
import os
from datetime import datetime

import pytest


def _tempfile_with(content: str) -> str:
    fd, path = tempfile.mkstemp(text=True)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(content)
    return path


def test_count_keyword_default_like_error():
    content = "INFO ok\nERROR one\nERROR two\n"
    path = _tempfile_with(content)
    try:
        assert count_pattern(path, "ERROR") == 2
    finally:
        os.remove(path)


def test_gzipped_log_is_read_transparently():
    import analyzer

    fd, path = tempfile.mkstemp(suffix=".log.gz")
    os.close(fd)
    try:
        with gzip.open(path, "wt", encoding="utf-8") as f:
            f.write("INFO ok\nERROR one\nERROR two\n")
        assert count_pattern(path, "ERROR") == 2
        assert analyzer._read_error(path) is None
    finally:
        os.remove(path)


def test_corrupt_gzip_reports_read_error():
    import analyzer

    fd, path = tempfile.mkstemp(suffix=".log.gz")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write("not really gzip")
        assert analyzer._read_error(path) is not None
    finally:
        os.remove(path)


def test_custom_keyword():
    content = "INFO ok\nFOO first\nFOO second\n"
    path = _tempfile_with(content)
    try:
        assert count_pattern(path, "FOO") == 2
    finally:
        os.remove(path)


def test_severity_summary_counts_levels():
    content = (
        "DEBUG a\nINFO start\nWARNING low disk\nERROR timeout\nCRITICAL boom\nINFO end\n"
    )
    path = _tempfile_with(content)
    try:
        summary = severity_summary(path)
        assert summary["DEBUG"] == 1
        assert summary["INFO"] == 2
        assert summary["WARNING"] == 1
        assert summary["ERROR"] == 1
        assert summary["CRITICAL"] == 1
    finally:
        os.remove(path)

def test_severity_summary_prefers_most_severe_token_on_ambiguous_line():
    content = "2024-01-01 DEBUG also mentions ERROR on same line\n"
    path = _tempfile_with(content)
    try:
        summary = severity_summary(path)
        assert summary["DEBUG"] == 0
        assert summary["ERROR"] == 1
    finally:
        os.remove(path)


def test_regex_ignore_case():
    content = "INFO Start\nerror one\nError two\n"
    path = _tempfile_with(content)
    try:
        assert count_pattern(path, r"error", use_regex=True, ignore_case=True) == 2
    finally:
        os.remove(path)


def test_whole_word_literal():
    content = "ERROR one\nERRORX two\nERROR three\n"
    path = _tempfile_with(content)
    try:
        assert count_pattern(path, "ERROR", whole_word=True) == 2
    finally:
        os.remove(path)
def test_grouping_top_limit():
    content = "ERROR A\nERROR A\nERROR B\n"
    path = _tempfile_with(content)
    try:
        groups = group_messages(path, top_n=1)
        assert len(groups) == 1
        assert groups[0][0] == 2      # count
        assert "ERROR A" in groups[0][1]
    finally:
        os.remove(path)


def test_grouping_min_count():
    content = "ERROR A\nERROR A\nERROR B\n"
    path = _tempfile_with(content)
    try:
        groups = group_messages(path, top_n=10, min_count=2)
        assert len(groups) == 1
        assert groups[0][0] == 2
    finally:
        os.remove(path)


def test_summary_custom_levels():
    content = "WARN low\nINFO ok\nWARN high\n"
    path = _tempfile_with(content)
    try:
        summary = severity_summary(path, levels=("WARN", "INFO"))
        assert summary["WARN"] == 2
        assert summary["INFO"] == 1
    finally:
        os.remove(path)


def test_file_stats():
    content = "a\n\nb\nb\n"
    path = _tempfile_with(content)
    try:
        stats = file_stats(path)
        assert stats["total_lines"] == 4
        assert stats["empty_lines"] == 1
        assert stats["non_empty_lines"] == 3
        assert stats["unique_lines"] == 3
    finally:
        os.remove(path)


def test_time_filtering_and_untimestamped():
    content = (
        "2026-02-16 10:00:00 INFO a\n"
        "2026-02-17 10:00:00 ERROR b\n"
        "no ts ERROR\n"
    )
    path = _tempfile_with(content)
    try:
        since = datetime.fromisoformat("2026-02-17T00:00:00")
        assert count_pattern(path, "ERROR", since=since) == 1
        assert count_pattern(path, "ERROR", since=since, include_untimestamped=True) == 2
    finally:
        os.remove(path)


def test_timezone_aware_bounds_do_not_crash():
    content = (
        "2026-02-16 10:00:00 INFO a\n"
        "2026-02-17 10:00:00 ERROR b\n"
    )
    path = _tempfile_with(content)
    try:
        since = _parse_dt_arg("2026-02-17T00:00:00+02:00")
        until = _parse_dt_arg("2026-02-17T23:59:59+02:00")
        assert since.tzinfo is None
        assert until.tzinfo is None
        assert count_pattern(path, "ERROR", since=since, until=until) == 1
    finally:
        os.remove(path)


def test_slash_date_with_space_time_is_accepted():
    parsed = _parse_dt_arg("2026/01/02 13:00:05")
    assert parsed == datetime(2026, 1, 2, 13, 0, 5)


def test_group_line_numbers_are_physical_lines_when_filtered():
    content = (
        "2026-02-16 10:00:00 INFO a\n"
        "2026-02-16 11:00:00 INFO b\n"
        "2026-02-17 10:00:00 ERROR broken\n"
        "2026-02-17 11:00:00 ERROR broken\n"
    )
    path = _tempfile_with(content)
    try:
        since = datetime.fromisoformat("2026-02-17T00:00:00")
        groups = group_messages(path, since=since)
        assert len(groups) == 1
        count, _sample, first_line, last_line = groups[0]
        assert count == 2
        assert (first_line, last_line) == (3, 4)
    finally:
        os.remove(path)


def test_parse_exit_codes():
    mapping = _parse_exit_codes("ERROR=1,CRITICAL=3")
    assert mapping["ERROR"] == 1
    assert mapping["CRITICAL"] == 3


def test_reserved_exit_code_two_is_rejected():
    with pytest.raises(ValueError, match="reserved"):
        _parse_exit_codes("ERROR=2")


def test_schema_group_shape():
    schema = _schema_for("group")
    assert schema["type"] == "array"
    assert "items" in schema


def test_format_table_basic():
    table = _format_table(["a", "b"], [[1, "two"]])
    lines = table.splitlines()
    assert lines[0].startswith("a")
    assert "b" in lines[0]
    assert "1" in lines[2]
    assert "two" in lines[2]


def test_missing_file_is_a_clean_error(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["log-analyzer", "does-not-exist.log"])
    assert main() == 2
    assert "Cannot read log file" in capsys.readouterr().err


def test_invalid_exit_codes_are_rejected(monkeypatch, capsys):
    path = _tempfile_with("ERROR x\n")
    try:
        monkeypatch.setattr(sys, "argv", ["log-analyzer", path, "--summary", "--exit-codes", "ERROR=300"])
        assert main() == 2
        assert "between 0 and 255" in capsys.readouterr().err

        monkeypatch.setattr(sys, "argv", ["log-analyzer", path, "--summary", "--exit-codes", "NOPE=5"])
        assert main() == 2
        assert "NOPE" in capsys.readouterr().err

        monkeypatch.setattr(sys, "argv", ["log-analyzer", path, "--summary", "--exit-codes", "ERROR=2"])
        assert main() == 2
        assert "reserved" in capsys.readouterr().err
    finally:
        os.remove(path)


def test_schema_still_validates_exit_codes(monkeypatch, capsys):
    path = _tempfile_with("ERROR x\n")
    try:
        monkeypatch.setattr(sys, "argv", ["log-analyzer", path, "--summary", "--schema", "--exit-codes", "bad"])
        assert main() == 2
        assert "--exit-codes" in capsys.readouterr().err
    finally:
        os.remove(path)


def test_group_flags_must_be_positive(monkeypatch, capsys):
    path = _tempfile_with("ERROR x\n")
    try:
        for flag in ("--top", "--min-count"):
            monkeypatch.setattr(sys, "argv", ["log-analyzer", path, "--group", flag, "0"])
            assert main() == 2
        assert "at least 1" in capsys.readouterr().err
    finally:
        os.remove(path)
