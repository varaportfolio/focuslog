"""API tests for the FastAPI backend, using an isolated temporary store."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

try:
    from fastapi.testclient import TestClient

    from focuslog.api import app as api_app
except ImportError:  # pragma: no cover - exercised only without web extras
    TestClient = None  # type: ignore[assignment]
    api_app = None  # type: ignore[assignment]


@unittest.skipIf(api_app is None, "FastAPI dependencies are not installed")
class ApiTestCase(unittest.TestCase):
    """Exercise the API against a patched, temporary storage path."""

    def setUp(self) -> None:
        self._tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tempdir.cleanup)
        self.path = Path(self._tempdir.name) / "focuslog.json"
        patcher = mock.patch("focuslog.storage.DEFAULT_STORAGE_PATH", self.path)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = TestClient(api_app)

    def test_health_reports_ok(self) -> None:
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_stats_on_empty_store(self) -> None:
        response = self.client.get("/api/stats")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["target"], 120)
        self.assertEqual(data["today"]["minutes"], 0)
        self.assertEqual(data["today"]["target"], 120)
        self.assertEqual(data["total_sessions"], 0)
        self.assertEqual(data["total_minutes_7d"], 0)
        self.assertEqual(len(data["days"]), 7)
        self.assertTrue(data["days"][-1]["is_today"])
        self.assertEqual(sum(day["minutes"] for day in data["days"]), 0)

    def test_seed_populates_sessions_and_stats(self) -> None:
        response = self.client.post("/api/seed")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertGreaterEqual(body["seeded"], 20)
        self.assertEqual(body["stats"]["total_sessions"], body["seeded"])

        stats = self.client.get("/api/stats").json()
        self.assertEqual(stats["total_sessions"], body["seeded"])
        self.assertGreater(stats["today"]["minutes"], 0)
        self.assertEqual(
            stats["total_minutes_7d"],
            sum(day["minutes"] for day in stats["days"]),
        )
        for day in stats["days"]:
            self.assertEqual(sum(day["tags"].values()), day["minutes"])

    def test_create_session_updates_stats_and_recent_list(self) -> None:
        response = self.client.post(
            "/api/sessions",
            json={"task": "Deep work: API", "minutes": 45, "tag": "coding"},
        )
        self.assertEqual(response.status_code, 201)
        session = response.json()["session"]
        self.assertEqual(session["task"], "Deep work: API")
        self.assertEqual(session["minutes"], 45)
        self.assertEqual(session["tag"], "coding")

        stats = self.client.get("/api/stats").json()
        self.assertEqual(stats["today"]["minutes"], 45)
        self.assertEqual(stats["total_sessions"], 1)
        self.assertEqual(stats["days"][-1]["tags"], {"coding": 45})

        sessions = self.client.get("/api/sessions").json()
        self.assertEqual(sessions["total"], 1)
        self.assertEqual(sessions["sessions"][0]["task"], "Deep work: API")

    def test_create_session_defaults_missing_and_blank_tag(self) -> None:
        missing = self.client.post(
            "/api/sessions", json={"task": "No tag", "minutes": 10}
        )
        self.assertEqual(missing.status_code, 201)
        self.assertEqual(missing.json()["session"]["tag"], "general")

        blank = self.client.post(
            "/api/sessions",
            json={"task": "Blank tag", "minutes": 5, "tag": "   "},
        )
        self.assertEqual(blank.status_code, 201)
        self.assertEqual(blank.json()["session"]["tag"], "general")

    def test_create_session_validation_errors(self) -> None:
        payloads = [
            {"task": "", "minutes": 10},
            {"task": "   ", "minutes": 10},
            {"task": "Missing minutes"},
            {"task": "Zero", "minutes": 0},
            {"task": "Negative", "minutes": -5},
            {"task": "Too long", "minutes": 5000},
            {"task": "String minutes", "minutes": "45"},
            {"task": "Boolean minutes", "minutes": True},
        ]
        for payload in payloads:
            with self.subTest(payload=payload):
                response = self.client.post("/api/sessions", json=payload)
                self.assertEqual(response.status_code, 422)

        stats = self.client.get("/api/stats").json()
        self.assertEqual(stats["total_sessions"], 0)

    def test_sessions_are_newest_first_and_respect_limit(self) -> None:
        seeded = self.client.post("/api/seed").json()["seeded"]
        response = self.client.get("/api/sessions?limit=3")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["total"], seeded)
        self.assertEqual(len(body["sessions"]), 3)
        timestamps = [session["timestamp"] for session in body["sessions"]]
        self.assertEqual(timestamps, sorted(timestamps, reverse=True))

        invalid = self.client.get("/api/sessions?limit=0")
        self.assertEqual(invalid.status_code, 422)

    def test_corrupt_store_returns_500(self) -> None:
        self.path.write_text("{not json", encoding="utf-8")
        response = self.client.get("/api/stats")
        self.assertEqual(response.status_code, 500)
        self.assertIn("not valid JSON", response.json()["detail"])

    def test_dashboard_and_assets_are_served(self) -> None:
        index = self.client.get("/")
        self.assertEqual(index.status_code, 200)
        self.assertIn("text/html", index.headers["content-type"])
        self.assertIn("FocusLog", index.text)

        stylesheet = self.client.get("/style.css")
        self.assertEqual(stylesheet.status_code, 200)
        self.assertIn("text/css", stylesheet.headers["content-type"])

        script = self.client.get("/app.js")
        self.assertEqual(script.status_code, 200)
        self.assertIn("javascript", script.headers["content-type"])
        self.assertIn("/api/stats", script.text)


if __name__ == "__main__":
    unittest.main()
