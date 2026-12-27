"""Automated tests for the GORKHE Python backend API."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend import config, database, main


class GorkheApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        tmp = Path(self._tmpdir.name)
        self._orig_db = config.DB_PATH
        self._orig_db_mod = database.DB_PATH
        self._orig_ev = config.EVIDENCE_DIR
        self._orig_av = config.AVATARS_DIR
        self._orig_main_ev = main.EVIDENCE_DIR
        self._orig_main_av = main.AVATARS_DIR

        config.DB_PATH = tmp / "test.db"
        database.DB_PATH = config.DB_PATH
        config.EVIDENCE_DIR = tmp / "evidence"
        config.AVATARS_DIR = tmp / "avatars"
        main.EVIDENCE_DIR = config.EVIDENCE_DIR
        main.AVATARS_DIR = config.AVATARS_DIR

        self.client = TestClient(main.app)
        self.client.__enter__()

    def tearDown(self) -> None:
        self.client.__exit__(None, None, None)
        config.DB_PATH = self._orig_db
        database.DB_PATH = self._orig_db_mod
        config.EVIDENCE_DIR = self._orig_ev
        config.AVATARS_DIR = self._orig_av
        main.EVIDENCE_DIR = self._orig_main_ev
        main.AVATARS_DIR = self._orig_main_av
        self._tmpdir.cleanup()

    def test_health_and_dashboard_seed(self) -> None:
        self.assertEqual(self.client.get("/api/health").json(), {"status": "ok"})
        dash = self.client.get("/api/dashboard")
        self.assertEqual(dash.status_code, 200)
        body = dash.json()
        self.assertEqual(body["totalScamsReported"], 12490)
        self.assertEqual(body["totalReportedToday"], 1428)
        self.assertEqual(body["unreadNotificationsCount"], 3)

    def test_list_filter_search_and_block_report(self) -> None:
        all_reports = self.client.get("/api/reports?page=1&limit=10").json()
        self.assertEqual(all_reports["total"], 15)
        self.assertEqual(len(all_reports["items"]), 10)
        self.assertEqual(all_reports["items"][0]["id"], "rpt-1")

        filtered = self.client.get("/api/reports?category=Phishing%20Links").json()
        self.assertEqual(filtered["total"], 4)

        searched = self.client.get("/api/reports?q=esewa").json()
        self.assertGreaterEqual(searched["total"], 2)

        toggled = self.client.patch("/api/reports/rpt-1/block")
        self.assertEqual(toggled.status_code, 200)
        self.assertTrue(toggled.json()["blocked"])

        unblocked = self.client.patch("/api/reports/rpt-1/block", json={"blocked": False})
        self.assertEqual(unblocked.status_code, 200)
        self.assertFalse(unblocked.json()["blocked"])

    def test_create_report_with_evidence_upload(self) -> None:
        res = self.client.post(
            "/api/reports",
            data={
                "category": "Phishing Link",
                "title": "Fake Tax Refund Portal",
                "source": "http://tax-refund-fake.xyz",
                "content": "Click to claim tax refund immediately.",
                "platforms": ["SMS", "Website"],
                "severity": "Critical",
                "anonymous": "true",
            },
            files={"evidence": ("proof.txt", b"Sample chat transcript evidence", "text/plain")},
        )
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertEqual(data["totalScamsReported"], 12491)
        self.assertEqual(data["totalReportedToday"], 1429)
        self.assertEqual(data["report"]["category"], "Phishing Links")
        self.assertIsNotNone(data["report"]["evidenceUrl"])

        ev = self.client.get(data["report"]["evidenceUrl"])
        self.assertEqual(ev.status_code, 200)
        self.assertEqual(ev.content, b"Sample chat transcript evidence")

    def test_message_and_link_scanners_with_auto_report(self) -> None:
        msg_res = self.client.post(
            "/api/scan/message",
            json={
                "source": "SMS",
                "content": "URGENT: Your eSewa account is suspended. Verify OTP at http://esewa-claim.xyz",
                "autoReport": True,
            },
        )
        self.assertEqual(msg_res.status_code, 200)
        msg_body = msg_res.json()
        self.assertEqual(msg_body["verdict"], "malicious")
        self.assertTrue(msg_body["autoReported"])

        link_res = self.client.post(
            "/api/scan/link",
            json={"url": "http://free-gift-festival.net/claim", "autoReport": True},
        )
        self.assertEqual(link_res.status_code, 200)
        link_body = link_res.json()
        self.assertEqual(link_body["verdict"], "malicious")
        self.assertTrue(link_body["autoReported"])

        safe_link = self.client.post(
            "/api/scan/link",
            json={"url": "https://example.org", "autoReport": True},
        ).json()
        self.assertEqual(safe_link["verdict"], "safe")
        self.assertFalse(safe_link["autoReported"])

    def test_settings_profile_avatar_and_password(self) -> None:
        profile = self.client.get("/api/settings").json()
        self.assertEqual(profile["fullName"], "Pratik Shrestha")

        updated = self.client.put(
            "/api/settings",
            json={
                "fullName": "Pratik S.",
                "email": "pratik.shrestha@gorkhe.com",
                "phone": "+977 984-1234567",
                "organization": "Nepal Tech Community",
                "language": "Nepali (नेपाली)",
                "anonymity": "Always report anonymously",
            },
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["fullName"], "Pratik S.")

        # Minimal valid 1x1 PNG
        png_bytes = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00"
            b"\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        av_res = self.client.post(
            "/api/settings/avatar",
            files={"avatar": ("avatar.png", png_bytes, "image/png")},
        )
        self.assertEqual(av_res.status_code, 200)
        self.assertEqual(self.client.get(av_res.json()["avatar"]).status_code, 200)

        wrong_pw = self.client.post(
            "/api/settings/password",
            json={"currentPassword": "wrong-password", "newPassword": "NewSecurePassword1"},
        )
        self.assertEqual(wrong_pw.status_code, 401)

        ok_pw = self.client.post(
            "/api/settings/password",
            json={"currentPassword": config.DEFAULT_USER_PASSWORD, "newPassword": "NewSecurePassword1"},
        )
        self.assertEqual(ok_pw.status_code, 200)

    def test_notifications_clear(self) -> None:
        self.assertEqual(len(self.client.get("/api/notifications").json()), 3)
        self.assertEqual(self.client.delete("/api/notifications").status_code, 200)
        self.assertEqual(self.client.get("/api/notifications").json(), [])


if __name__ == "__main__":
    os.environ.setdefault("GORKHE_DEFAULT_PASSWORD", "Gorkhe@12345")
    unittest.main()
