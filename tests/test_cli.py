"""Smoke tests for the focuslog command-line interface."""

from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from focuslog import cli
from focuslog.storage import add_entry, load_entries, seed_demo_data


class CliTestCase(unittest.TestCase):
    """Run the CLI against an isolated temporary store."""

    def setUp(self) -> None:
        self._tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tempdir.cleanup)
        self.path = Path(self._tempdir.name) / "focuslog.json"

    def run_cli(self, argv: list[str]) -> tuple[int, str, str]:
        """Invoke ``cli.main`` while capturing stdout/stderr."""
        stdout, stderr = io.StringIO(), io.StringIO()
        with mock.patch("focuslog.storage.DEFAULT_STORAGE_PATH", self.path):
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = cli.main(argv)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_stats_renders_banner_target_and_chart(self) -> None:
        seed_demo_data(self.path)
        code, out, _ = self.run_cli(["stats", "--no-color"])
        self.assertEqual(code, 0)
        banner_lines = [line for line in out.splitlines() if "█████" in line]
        self.assertGreaterEqual(len(banner_lines), 3)
        self.assertIn("TODAY", out)
        self.assertIn("120m", out)
        self.assertIn("LAST 7 DAYS", out)
        self.assertIn("█", out)

    def test_stats_with_empty_store_shows_seed_hint(self) -> None:
        code, out, _ = self.run_cli(["stats", "--no-color"])
        self.assertEqual(code, 0)
        self.assertIn("python -m focuslog seed", out)

    def test_add_logs_session_and_updates_today(self) -> None:
        code, out, _ = self.run_cli(
            ["add", "Deep work: parser", "45", "--tag", "coding", "--no-color"]
        )
        self.assertEqual(code, 0)
        self.assertIn("Logged", out)
        self.assertIn("45m", out)
        entry = load_entries(self.path)[0]
        self.assertEqual(entry.task, "Deep work: parser")
        self.assertEqual(entry.minutes, 45)
        self.assertEqual(entry.tag, "coding")

    def test_add_rejects_invalid_minutes(self) -> None:
        code, _, err = self.run_cli(["add", "Task", "0", "--no-color"])
        self.assertEqual(code, 2)
        self.assertIn("error", err)
        self.assertEqual(load_entries(self.path), [])

    def test_seed_command_populates_store(self) -> None:
        code, out, _ = self.run_cli(["seed", "--no-color"])
        self.assertEqual(code, 0)
        self.assertIn("Seeded", out)
        self.assertGreater(len(load_entries(self.path)), 0)

    def test_stats_after_add_shows_tag_breakdown(self) -> None:
        add_entry("Write tests", 45, "coding", path=self.path)
        code, out, _ = self.run_cli(["stats", "--no-color"])
        self.assertEqual(code, 0)
        self.assertIn("coding 45m", out)

    def test_stats_file_flag_reads_bundled_sample_dataset(self) -> None:
        sample = Path(__file__).resolve().parents[1] / "examples" / "sample_focuslog.json"
        code, out, _ = self.run_cli(["stats", "--no-color", "--file", str(sample)])
        self.assertEqual(code, 0)
        self.assertIn("7-day focus tracker", out)
        self.assertIn("LAST 7 DAYS", out)
        self.assertIn("7-day total", out)

    def test_stats_file_flag_leaves_default_store_untouched(self) -> None:
        sample = Path(__file__).resolve().parents[1] / "examples" / "sample_focuslog.json"
        code, _, _ = self.run_cli(["stats", "--no-color", "--file", str(sample)])
        self.assertEqual(code, 0)
        self.assertFalse(self.path.exists())

    def test_add_file_flag_writes_custom_store(self) -> None:
        custom = Path(self._tempdir.name) / "custom.json"
        code, out, _ = self.run_cli(
            ["add", "Custom store task", "25", "--tag", "demo", "--file", str(custom)]
        )
        self.assertEqual(code, 0)
        self.assertIn("Logged", out)
        self.assertEqual(len(load_entries(custom)), 1)
        self.assertFalse(self.path.exists())

    def test_seed_file_flag_writes_custom_store(self) -> None:
        custom = Path(self._tempdir.name) / "seed.json"
        code, out, _ = self.run_cli(["seed", "--no-color", "--file", str(custom)])
        self.assertEqual(code, 0)
        self.assertIn("Seeded", out)
        self.assertGreaterEqual(len(load_entries(custom)), 20)
        self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main()
