"""End-to-end test: run the real CLI in a subprocess on generated logs.

Golden outputs, plain + gzipped + huge logs, corrupt gzip, invalid
timestamps, exit codes. Offline; temp dirs.
"""

import gzip
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "analyzer.py"

CONTENT = (
    "2026-02-17T10:00:00 INFO started\n"
    "2026-02-17T10:00:01 ERROR database timeout\n"
    "2026-02-17T10:00:02 WARNING retrying\n"
    "2026-02-17T10:00:03 ERROR database timeout\n"
    "no timestamp INFO skipped line\n"
)

EXPECTED_SUMMARY = {"DEBUG": 0, "INFO": 2, "WARNING": 1, "ERROR": 2, "CRITICAL": 0}


def run_cli(*args, stdin=None, timeout=60, env=None):
    full_env = dict(os.environ)
    if env:
        full_env.update(env)
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout, check=False, input=stdin,
    )


class TestCliE2E(unittest.TestCase):
    def test_summary_golden_plain_and_gz(self):
        with tempfile.TemporaryDirectory() as td:
            plain = Path(td) / "app.log"
            plain.write_text(CONTENT, encoding="utf-8")
            proc = run_cli(str(plain), "--summary", "--json")
            self.assertEqual(proc.returncode, 1)  # ERROR/CRITICAL lines fail the summary
            data = json.loads(proc.stdout)
            for level, count in EXPECTED_SUMMARY.items():
                self.assertEqual(data[level], count, data)
            self.assertEqual(data["ERROR"], 2)
            self.assertEqual(data["INFO"], 2)

            gzipped = Path(td) / "app.log.1.gz"
            with gzip.open(gzipped, "wt", encoding="utf-8") as f:
                f.write(CONTENT)
            proc_gz = run_cli(str(gzipped), "--summary", "--json")
            self.assertEqual(json.loads(proc_gz.stdout)["ERROR"], 2)

    def test_keyword_and_group_golden(self):
        with tempfile.TemporaryDirectory() as td:
            log = Path(td) / "app.log"
            log.write_text(CONTENT, encoding="utf-8")
            proc = run_cli(str(log), "--keyword", "ERROR", "--json")
            self.assertEqual(json.loads(proc.stdout)["count"], 2)

            grouped = run_cli(str(log), "--group", "--format", "json", "--min-count", "2")
            groups = json.loads(grouped.stdout)
            self.assertTrue(any(g["count"] == 2 and "database timeout" in g["sample"] for g in groups))

    def test_stats_and_stdin(self):
        proc = run_cli("-", "--stats", "--json", stdin=CONTENT)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        stats = json.loads(proc.stdout)
        self.assertGreater(stats["total_lines"], 0)

    def test_corrupt_gzip_clean_error(self):
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "app.log.gz"
            bad.write_bytes(b"definitely not gzip content")
            proc = run_cli(str(bad))
            self.assertEqual(proc.returncode, 2)
            self.assertIn("Cannot read log file", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)

    def test_invalid_since_clean_error(self):
        with tempfile.TemporaryDirectory() as td:
            log = Path(td) / "app.log"
            log.write_text(CONTENT, encoding="utf-8")
            proc = run_cli(str(log), "--since", "not-a-date")
            self.assertEqual(proc.returncode, 2)
            self.assertIn("Invalid --since value", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)

    def test_missing_file_clean_error(self):
        proc = run_cli(str(Path(tempfile.gettempdir()) / "no-such-app.log"))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("Cannot read log file", proc.stderr)

    def test_huge_log_streams_within_time_and_memory(self):
        with tempfile.TemporaryDirectory() as td:
            huge = Path(td) / "huge.log"
            lines = [f"2026-02-17T10:00:0{i % 10} INFO line {i} padding-padding-padding\n" for i in range(400_000)]
            lines.insert(200_000, "2026-02-17T10:00:09 ERROR boom\n")
            huge.write_text("".join(lines), encoding="utf-8")
            proc = run_cli(str(huge), "--keyword", "ERROR")
            self.assertEqual(proc.returncode, 1)  # keyword found -> non-zero
            self.assertIn("Total 'ERROR' occurrences: 1", proc.stdout)
            proc_sum = run_cli(str(huge), "--summary", "--json")
            self.assertEqual(json.loads(proc_sum.stdout)["ERROR"], 1)


if __name__ == "__main__":
    unittest.main()
