"""FastAPI backend and static dashboard host for focuslog.

The API deliberately reuses :mod:`focuslog.storage`, so the CLI and the web
dashboard read and write the same ``~/.focuslog.json`` store.

Run it with::

    uvicorn focuslog.api:app --reload
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator

from focuslog import __version__
from focuslog.storage import (
    DEFAULT_TAG,
    Entry,
    StorageError,
    add_entry,
    daily_totals,
    load_entries,
    seed_demo_data,
)

DAILY_TARGET_MINUTES: int = 120
CHART_DAYS: int = 7
FRONTEND_DIR: Path = Path(__file__).resolve().parents[1] / "frontend"

app = FastAPI(
    title="FocusLog API",
    version=__version__,
    description=(
        "REST backend for the FocusLog dashboard. Shares ~/.focuslog.json "
        "with the focuslog CLI."
    ),
)


class SessionCreate(BaseModel):
    """Payload for logging a completed focus session."""

    model_config = ConfigDict(strict=True)

    task: str = Field(..., min_length=1, max_length=200)
    minutes: int = Field(..., gt=0, le=1440)
    tag: str = Field(default=DEFAULT_TAG, max_length=40)

    @field_validator("task", mode="before")
    @classmethod
    def _clean_task(cls, value: object) -> object:
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("task must not be blank")
        return value

    @field_validator("tag", mode="before")
    @classmethod
    def _clean_tag(cls, value: object) -> object:
        if value is None:
            return DEFAULT_TAG
        if isinstance(value, str):
            return value.strip() or DEFAULT_TAG
        return value

    @field_validator("minutes", mode="before")
    @classmethod
    def _reject_bool_minutes(cls, value: object) -> object:
        if isinstance(value, bool):
            raise ValueError("minutes must be a positive integer")
        return value


def _entry_payload(entry: Entry) -> dict[str, Any]:
    """Serialise an entry for the JSON API."""
    when = entry.when
    return {
        "task": entry.task,
        "minutes": entry.minutes,
        "tag": entry.tag,
        "timestamp": entry.timestamp,
        "date": when.date().isoformat(),
        "time": when.strftime("%H:%M"),
    }


def _stats_payload() -> dict[str, Any]:
    """Build the dashboard statistics payload from the shared store."""
    entries = load_entries()
    today = date.today()
    totals = daily_totals(entries, days=CHART_DAYS, today=today)
    today_total = totals[-1]
    return {
        "today": {
            "date": today.isoformat(),
            "minutes": today_total.minutes,
            "target": DAILY_TARGET_MINUTES,
            "percent": round(today_total.minutes / DAILY_TARGET_MINUTES * 100),
            "sessions": sum(1 for entry in entries if entry.day == today),
        },
        "days": [
            {
                "date": item.day.isoformat(),
                "label": item.day.strftime("%a"),
                "is_today": item.day == today,
                "minutes": item.minutes,
                "tags": item.tags,
            }
            for item in totals
        ],
        "target": DAILY_TARGET_MINUTES,
        "today_minutes": today_total.minutes,
        "total_minutes_7d": sum(item.minutes for item in totals),
        "total_sessions": len(entries),
    }


@app.exception_handler(StorageError)
async def _storage_error_handler(request: Request, exc: StorageError) -> JSONResponse:
    """Translate store failures into a clean 500 response."""
    return JSONResponse(status_code=500, content={"detail": str(exc)})


@app.get("/api/health")
def health() -> dict[str, Any]:
    """Lightweight liveness probe for the dashboard header."""
    return {"status": "ok", "version": __version__}


@app.get("/api/stats")
def get_stats() -> dict[str, Any]:
    """Return today's progress, the 7-day chart data, and session totals."""
    return _stats_payload()


@app.get("/api/sessions")
def get_sessions(limit: int = Query(default=10, ge=1, le=200)) -> dict[str, Any]:
    """Return recent sessions, newest first."""
    entries = load_entries()
    recent = sorted(entries, key=lambda entry: entry.timestamp, reverse=True)[:limit]
    return {"sessions": [_entry_payload(entry) for entry in recent], "total": len(entries)}


@app.post("/api/sessions", status_code=201)
def create_session(payload: SessionCreate) -> dict[str, Any]:
    """Validate and persist a new focus session."""
    try:
        entry = add_entry(payload.task, payload.minutes, payload.tag)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"session": _entry_payload(entry), "stats": _stats_payload()}


@app.post("/api/seed")
def seed_data() -> dict[str, Any]:
    """Replace the store with seven days of realistic demo data."""
    entries = seed_demo_data()
    return {
        "seeded": len(entries),
        "message": f"Seeded {len(entries)} demo sessions across the last 7 days",
        "stats": _stats_payload(),
    }


if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
else:  # pragma: no cover - only when the frontend is missing

    @app.get("/")
    def missing_frontend() -> dict[str, str]:
        return {"detail": "frontend directory not found"}
