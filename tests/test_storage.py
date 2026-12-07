"""Unit tests for focuslog.storage."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

from focuslog.storage import (
    DEFAULT_TAG,
    Entry,
    StorageError,
    add_entry,
    daily_totals,
    load_entries,
    save_entries,
    seed_demo_data,
)


def make_entry(task: str, minutes: int, tag: str, when: datetime) -> Entry:
    """Build an Entry with an ISO timestamp for aggregation tests."""
    return Entry(
        task=task,
        minutes=minutes,
        tag=tag,
        timestamp=when.isoformat(timespec="seconds"),
    )


class StorageTestCase(unittest.TestCase):
    """Base test case with an isolated store path."""

    def setUp(self) -> None:
        self._tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tempdir.cleanup)
        self.path = Path(self._tempdir.name) / "focuslog.json"


class LoadSaveTests(StorageTestCase):
    def test_load_missing_file_returns_empty_list(self) -> None:
        self.assertEqual(load_entries(self.path), [])

    def test_save_creates_parent_directories(self) -> None:
        nested = Path(self._tempdir.name) / "deep" / "nested" / "store.json"
        save_entries([], nested)
        self.assertTrue(nested.exists())
        self.assertEqual(load_entries(nested), [])

    def test_roundtrip_preserves_entries_and_unicode(self) -> None:
        entry = make_entry("Rédaction – café ☕", 25, "écriture", datetime(2026, 12, 7, 9, 0))
        save_entries([entry], self.path)
        self.assertEqual(load_entries(self.path), [entry])
        self.assertIn("café", self.path.read_text(encoding="utf-8"))

    def test_empty_file_is_treated_as_empty_store(self) -> None:
        self.path.write_text("   \n", encoding="utf-8")
        self.assertEqual(load_entries(self.path), [])

    def test_corrupt_json_raises_storage_error(self) -> None:
        self.path.write_text("{not json", encoding="utf-8")
        with self.assertRaises(StorageError):
            load_entries(self.path)

    def test_invalid_entry_payload_raises_storage_error(self) -> None:
        payload = {
            "version": 1,
            "entries": [
                {
                    "task": "  ",
                    "minutes": 10,
                    "tag": "coding",
                    "timestamp": "2026-12-07T09:00:00",
                }
            ],
        }
        self.path.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaises(StorageError):
            load_entries(self.path)


class AddEntryTests(StorageTestCase):
    def test_add_entry_persists_all_fields(self) -> None:
        when = datetime(2026, 12, 7, 9, 30)
        entry = add_entry(
            "Deep work: parser", 45, "coding", path=self.path, timestamp=when
        )
        self.assertEqual(entry.task, "Deep work: parser")
        self.assertEqual(entry.minutes, 45)
        self.assertEqual(entry.tag, "coding")
        self.assertEqual(entry.when, when)
        self.assertEqual(entry.day, date(2026, 12, 7))
        self.assertEqual(load_entries(self.path), [entry])

    def test_add_entry_defaults_to_general_tag(self) -> None:
        entry = add_entry("Quick task", 10, path=self.path)
        self.assertEqual(entry.tag, DEFAULT_TAG)

    def test_add_entry_blank_tag_falls_back_to_default(self) -> None:
        entry = add_entry("Quick task", 10, "   ", path=self.path)
        self.assertEqual(entry.tag, DEFAULT_TAG)

    def test_add_entry_appends_to_existing_entries(self) -> None:
        first = add_entry("One", 15, "coding", path=self.path)
        second = add_entry("Two", 20, "admin", path=self.path)
        self.assertEqual(load_entries(self.path), [first, second])

    def test_add_entry_rejects_blank_task(self) -> None:
        with self.assertRaises(ValueError):
            add_entry("   ", 10, path=self.path)

    def test_add_entry_rejects_non_positive_minutes(self) -> None:
        for minutes in (0, -5):
            with self.subTest(minutes=minutes), self.assertRaises(ValueError):
                add_entry("Task", minutes, path=self.path)

    def test_add_entry_rejects_non_integer_minutes(self) -> None:
        with self.assertRaises(ValueError):
            add_entry("Task", "45", path=self.path)  # type: ignore[arg-type]

    def test_failed_add_does_not_touch_store(self) -> None:
        add_entry("Valid", 10, path=self.path)
        with self.assertRaises(ValueError):
            add_entry("", 10, path=self.path)
        self.assertEqual(len(load_entries(self.path)), 1)


class DailyTotalsTests(StorageTestCase):
    def test_groups_minutes_by_day_and_tag(self) -> None:
        anchor = date(2026, 12, 7)
        entries = [
            make_entry("ship", 45, "coding", datetime(2026, 12, 7, 9, 0)),
            make_entry("review", 20, "review", datetime(2026, 12, 7, 11, 0)),
            make_entry("ship", 15, "coding", datetime(2026, 12, 7, 15, 0)),
            make_entry("plan", 30, "admin", datetime(2026, 12, 6, 9, 0)),
        ]
        totals = daily_totals(entries, days=7, today=anchor)
        self.assertEqual(len(totals), 7)
        self.assertEqual(totals[0].day, date(2026, 12, 1))
        self.assertEqual(totals[-1].day, anchor)
        self.assertEqual(totals[-1].minutes, 80)
        self.assertEqual(totals[-1].tags, {"coding": 60, "review": 20})
        self.assertEqual(totals[-2].minutes, 30)
        self.assertEqual(sum(item.minutes for item in totals), 110)

    def test_zero_fills_days_without_entries(self) -> None:
        anchor = date(2026, 12, 7)
        entries = [make_entry("solo", 25, "coding", datetime(2026, 12, 7, 9, 0))]
        totals = daily_totals(entries, days=7, today=anchor)
        self.assertEqual([item.minutes for item in totals], [0, 0, 0, 0, 0, 0, 25])
        self.assertTrue(all(item.tags == {} for item in totals[:-1]))

    def test_excludes_entries_outside_the_window(self) -> None:
        anchor = date(2026, 12, 7)
        entries = [
            make_entry("old", 90, "coding", datetime(2026, 11, 30, 9, 0)),
            make_entry("edge", 10, "admin", datetime(2026, 12, 1, 9, 0)),
        ]
        totals = daily_totals(entries, days=7, today=anchor)
        self.assertEqual(totals[0].minutes, 10)
        self.assertEqual(sum(item.minutes for item in totals), 10)

    def test_empty_entries_produce_seven_zero_days(self) -> None:
        totals = daily_totals([], today=date(2026, 12, 7))
        self.assertEqual(len(totals), 7)
        self.assertEqual(sum(item.minutes for item in totals), 0)

    def test_rejects_non_positive_window(self) -> None:
        with self.assertRaises(ValueError):
            daily_totals([], days=0)


class SeedDemoDataTests(StorageTestCase):
    def test_seed_populates_each_of_the_last_seven_days(self) -> None:
        anchor = date(2026, 12, 7)
        seeded = seed_demo_data(self.path, today=anchor)
        self.assertGreaterEqual(len(seeded), 20)
        self.assertEqual(load_entries(self.path), seeded)

        totals = daily_totals(seeded, days=7, today=anchor)
        self.assertEqual(len(totals), 7)
        self.assertEqual(totals[-1].day, anchor)
        self.assertTrue(all(item.minutes > 0 for item in totals))
        for item in totals:
            self.assertEqual(sum(item.tags.values()), item.minutes)

    def test_seed_includes_today_by_default(self) -> None:
        seeded = seed_demo_data(self.path)
        totals = daily_totals(seeded, days=7)
        self.assertEqual(totals[-1].day, date.today())
        self.assertGreater(totals[-1].minutes, 0)

    def test_seed_data_has_tag_variety(self) -> None:
        seeded = seed_demo_data(self.path, today=date(2026, 12, 7))
        tags = {entry.tag for entry in seeded}
        self.assertIn("coding", tags)
        self.assertGreaterEqual(len(tags), 4)

    def test_seed_overwrites_existing_data(self) -> None:
        add_entry("Existing session", 30, "old", path=self.path)
        seeded = seed_demo_data(self.path, today=date(2026, 12, 7))
        stored = load_entries(self.path)
        self.assertEqual(stored, seeded)
        self.assertNotIn("Existing session", [entry.task for entry in stored])

    def test_seed_is_deterministic_for_a_fixed_anchor(self) -> None:
        anchor = date(2026, 12, 7)
        first = seed_demo_data(self.path, today=anchor)
        second = seed_demo_data(self.path, today=anchor)
        self.assertEqual(first, second)


class SampleDatasetTests(unittest.TestCase):
    def test_bundled_sample_dataset_is_valid(self) -> None:
        sample = Path(__file__).resolve().parents[1] / "examples" / "sample_focuslog.json"
        self.assertTrue(sample.exists(), "examples/sample_focuslog.json is missing")
        entries = load_entries(sample)
        self.assertGreaterEqual(len(entries), 25)
        self.assertTrue(all(entry.minutes > 0 for entry in entries))
        self.assertIn("coding", {entry.tag for entry in entries})
        self.assertEqual(
            datetime.fromisoformat(entries[0].timestamp).date(),
            entries[0].day,
        )


if __name__ == "__main__":
    unittest.main()
