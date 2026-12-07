"""Persistence and aggregation for focuslog sessions.

All data lives in a single JSON document (``~/.focuslog.json`` by default)
with this shape::

    {
      "version": 1,
      "entries": [
        {"task": "...", "minutes": 45, "tag": "coding",
         "timestamp": "2026-12-07T09:30:00"}
      ]
    }
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any, Iterable, Sequence

DEFAULT_TAG: str = "general"
FORMAT_VERSION: int = 1
DEFAULT_STORAGE_PATH: Path = Path.home() / ".focuslog.json"


class StorageError(RuntimeError):
    """Raised when the focus log cannot be read, parsed, or written."""


@dataclass(frozen=True)
class Entry:
    """A single completed focus session."""

    task: str
    minutes: int
    tag: str
    timestamp: str  # ISO-8601 local time, e.g. "2026-12-07T09:30:00"

    @property
    def when(self) -> datetime:
        """Return the session timestamp as a ``datetime``."""
        try:
            return datetime.fromisoformat(self.timestamp)
        except ValueError as exc:
            raise StorageError(f"invalid timestamp {self.timestamp!r}") from exc

    @property
    def day(self) -> date:
        """Return the calendar day the session belongs to."""
        return self.when.date()

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable representation of the entry."""
        return {
            "task": self.task,
            "minutes": self.minutes,
            "tag": self.tag,
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_dict(cls, raw: object) -> "Entry":
        """Validate decoded JSON and build an entry from it."""
        if not isinstance(raw, dict):
            raise StorageError("each entry must be a JSON object")
        task = raw.get("task")
        minutes = raw.get("minutes")
        tag = raw.get("tag", DEFAULT_TAG)
        timestamp = raw.get("timestamp")
        if not isinstance(task, str) or not task.strip():
            raise StorageError("entry 'task' must be a non-empty string")
        if not isinstance(minutes, int) or isinstance(minutes, bool) or minutes <= 0:
            raise StorageError("entry 'minutes' must be a positive integer")
        if not isinstance(tag, str) or not tag.strip():
            raise StorageError("entry 'tag' must be a non-empty string")
        if not isinstance(timestamp, str):
            raise StorageError("entry 'timestamp' must be an ISO-8601 string")
        try:
            datetime.fromisoformat(timestamp)
        except ValueError as exc:
            raise StorageError(f"entry 'timestamp' is invalid: {timestamp!r}") from exc
        return cls(
            task=task.strip(),
            minutes=minutes,
            tag=tag.strip(),
            timestamp=timestamp,
        )


@dataclass
class DayTotal:
    """Aggregated focus minutes for one calendar day."""

    day: date
    minutes: int
    tags: dict[str, int]


def _resolve(path: Path | None) -> Path:
    """Return the store location, falling back to the default path."""
    return Path(path) if path is not None else DEFAULT_STORAGE_PATH


def load_entries(path: Path | None = None) -> list[Entry]:
    """Read all entries from the store, returning an empty list if absent."""
    target = _resolve(path)
    if not target.exists():
        return []
    try:
        text = target.read_text(encoding="utf-8")
    except OSError as exc:
        raise StorageError(f"could not read {target}: {exc}") from exc
    if not text.strip():
        return []
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise StorageError(f"{target} is not valid JSON: {exc}") from exc
    if isinstance(payload, dict):
        raw_entries = payload.get("entries", [])
    elif isinstance(payload, list):
        raw_entries = payload
    else:
        raise StorageError(f"{target}: root value must be a JSON object")
    if not isinstance(raw_entries, list):
        raise StorageError(f"{target}: 'entries' must be a JSON array")
    return [Entry.from_dict(raw) for raw in raw_entries]


def save_entries(entries: Sequence[Entry], path: Path | None = None) -> None:
    """Write entries to the store atomically (temp file + rename)."""
    target = _resolve(path)
    payload = {
        "version": FORMAT_VERSION,
        "entries": [entry.to_dict() for entry in entries],
    }
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        handle, temp_name = tempfile.mkstemp(
            dir=target.parent, prefix=".focuslog-", suffix=".tmp"
        )
        try:
            with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
                json.dump(payload, stream, indent=2, ensure_ascii=False)
                stream.write("\n")
            os.replace(temp_name, target)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)
    except OSError as exc:
        raise StorageError(f"could not write {target}: {exc}") from exc


def add_entry(
    task: str,
    minutes: int,
    tag: str = DEFAULT_TAG,
    *,
    path: Path | None = None,
    timestamp: datetime | None = None,
) -> Entry:
    """Append one focus session to the store and return it."""
    if not isinstance(task, str) or not task.strip():
        raise ValueError("task must be a non-empty string")
    if not isinstance(minutes, int) or isinstance(minutes, bool) or minutes <= 0:
        raise ValueError("minutes must be a positive integer")
    if not isinstance(tag, str):
        raise ValueError("tag must be a string")
    when = (timestamp or datetime.now()).replace(microsecond=0)
    entry = Entry(
        task=task.strip(),
        minutes=minutes,
        tag=tag.strip() or DEFAULT_TAG,
        timestamp=when.isoformat(timespec="seconds"),
    )
    entries = load_entries(path)
    entries.append(entry)
    save_entries(entries, path)
    return entry


def daily_totals(
    entries: Iterable[Entry],
    *,
    days: int = 7,
    today: date | None = None,
) -> list[DayTotal]:
    """Aggregate entries into per-day totals, oldest day first.

    The window always contains exactly ``days`` consecutive days ending on
    ``today`` (inclusive); days without sessions are returned with zero
    minutes.
    """
    if days <= 0:
        raise ValueError("days must be positive")
    anchor = today or date.today()
    start = anchor - timedelta(days=days - 1)
    buckets: dict[date, dict[str, int]] = {
        start + timedelta(days=offset): {} for offset in range(days)
    }
    for entry in entries:
        bucket = buckets.get(entry.day)
        if bucket is not None:
            bucket[entry.tag] = bucket.get(entry.tag, 0) + entry.minutes
    return [
        DayTotal(day=day, minutes=sum(tags.values()), tags=tags)
        for day, tags in sorted(buckets.items())
    ]


# (days_ago, hour, minute, task, tag, minutes)
_DEMO_SESSIONS: tuple[tuple[int, int, int, str, str, int], ...] = (
    (6, 9, 0, "Deep work: storage layer draft", "coding", 50),
    (6, 10, 30, "Review PR #12", "review", 25),
    (6, 13, 30, "Inbox zero", "admin", 15),
    (6, 15, 0, "Read: Refactoring, ch. 3", "learning", 30),
    (5, 8, 45, "Deep work: CLI scaffolding", "coding", 55),
    (5, 11, 0, "Standup + sprint planning", "meetings", 20),
    (5, 16, 15, "Draft release notes", "writing", 30),
    (4, 9, 30, "Deep work: stats aggregation", "coding", 70),
    (4, 12, 45, "Walk + reset", "break", 20),
    (4, 14, 30, "Bug triage", "admin", 25),
    (4, 17, 0, "Pair on tests", "coding", 40),
    (3, 10, 0, "Deep work: ANSI chart rendering", "coding", 60),
    (3, 13, 0, "Design sync", "meetings", 30),
    (3, 15, 30, "Docs pass", "writing", 25),
    (2, 8, 30, "Deep work: storage refactor", "coding", 80),
    (2, 11, 15, "Email + calendar", "admin", 20),
    (2, 14, 0, "Read: typing deep dive", "learning", 35),
    (2, 16, 30, "Retro notes", "writing", 20),
    (1, 9, 0, "Deep work: seed data + demo path", "coding", 65),
    (1, 11, 30, "Code review: PR #42", "review", 30),
    (1, 13, 45, "Focus block: bugfix window", "coding", 45),
    (1, 16, 0, "Plan tomorrow", "admin", 15),
    (0, 8, 10, "Deep work: ship v0.1", "coding", 45),
    (0, 9, 50, "Review AGENTS.md follow-ups", "review", 20),
    (0, 11, 5, "Write README quickstart", "writing", 25),
)


def seed_demo_data(path: Path | None = None, *, today: date | None = None) -> list[Entry]:
    """Replace the store with a realistic seven-day demo history.

    The generated sessions span the six days before ``today`` plus ``today``
    itself, and the previous contents of the store are overwritten so the
    demo always starts from a clean, predictable state.
    """
    anchor = today or date.today()
    entries = [
        Entry(
            task=task,
            minutes=minutes,
            tag=tag,
            timestamp=datetime.combine(
                anchor - timedelta(days=days_ago), time(hour, minute)
            ).isoformat(timespec="seconds"),
        )
        for days_ago, hour, minute, task, tag, minutes in _DEMO_SESSIONS
    ]
    entries.sort(key=lambda entry: entry.timestamp)
    save_entries(entries, path)
    return entries
