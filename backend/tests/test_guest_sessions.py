import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import db
from app.main import app, clean_guest_sessions


class GuestSessionTests(unittest.TestCase):
    @patch("app.main.search")
    def test_recent_guest_resumes_and_expired_guests_are_deleted(self, search):
        search.return_value = ("/google", {}, 5, 10, 200, [
            {"title": "Battery recycling in the UK", "link": "https://example.com/recycling"}
        ])
        with tempfile.TemporaryDirectory() as tmp, patch.object(db, "DB_PATH", str(Path(tmp) / "test.sqlite3")):
            with TestClient(app) as client:
                guest = client.post("/api/v1/profiles", json={
                    "guest": True, "label": "Guest", "profile_type": "individual", "country": "gb",
                }).json()
                self.assertNotIn(guest["id"], {profile["id"] for profile in client.get("/api/v1/profiles").json()})
                watch = client.post("/api/v1/watches", json={
                    "profile_id": guest["id"], "label": "Recycling", "anchor_type": "geo",
                    "anchor": "United Kingdom", "topic": "Battery recycling", "country": "gb",
                })
                self.assertEqual(watch.status_code, 201)
                result = client.post("/api/v1/research", json={
                    "profile_id": guest["id"], "query": "Battery recycling", "mode": "web",
                })
                self.assertEqual(result.status_code, 200)
                self.assertTrue(result.json()["sources"])
                resume_url = f"/api/v1/profiles/{guest['id']}/resume"

                recent = (datetime.now(timezone.utc) - timedelta(days=13)).isoformat()
                with db.transaction() as conn:
                    conn.execute("UPDATE guest_sessions SET last_active_at=?", (recent,))
                restored = client.post(resume_url).json()
                self.assertEqual(restored["profile"]["country"], "gb")
                self.assertEqual(restored["research"], result.json())
                self.assertEqual(search.call_count, 1)
                with db.transaction() as conn:
                    self.assertGreater(conn.execute("SELECT last_active_at FROM guest_sessions").fetchone()[0], recent)
                    conn.execute("UPDATE guest_sessions SET last_active_at=datetime('now', '-15 days')")

                clean_guest_sessions()
                self.assertEqual(client.post(resume_url).status_code, 404)
                self.assertEqual(client.post("/api/v1/profiles/founder/resume").status_code, 200)
                with db.transaction() as conn:
                    self.assertIsNone(conn.execute("SELECT 1 FROM profiles WHERE id=?", (guest["id"],)).fetchone())
                    self.assertIsNone(conn.execute("SELECT 1 FROM watches WHERE profile_id=?", (guest["id"],)).fetchone())
                    self.assertIsNone(conn.execute("SELECT 1 FROM guest_sessions WHERE profile_id=?", (guest["id"],)).fetchone())
