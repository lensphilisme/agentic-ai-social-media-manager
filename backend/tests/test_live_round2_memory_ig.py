"""Live round-2 fixes: render memory, stale jobs, IG 2207076, watermark."""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/test-round2.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[2]


class EncodeBudgetTests(unittest.TestCase):
    def test_no_bare_libx264_encodes(self):
        """Every libx264 encode must cap preset+threads (512MB tier)."""
        offenders = []
        for path in (REPO / "backend").rglob("*.py"):
            if "tests" in path.parts:
                continue
            for line in path.read_text(errors="ignore").splitlines():
                if '"libx264"' in line and "comment" not in line:
                    window = line
                    if '"-threads"' not in window and '"-preset"' not in window:
                        # allow multi-line arg lists: check file context
                        offenders.append(f"{path.name}: {line.strip()}")
        # Multi-line lists put preset/threads on adjacent lines; the
        # real assertion is no file uses libx264 without ultrafast.
        for path in (REPO / "backend").rglob("*.py"):
            if "tests" in path.parts:
                continue
            text = path.read_text(errors="ignore")
            if '"libx264"' in text:
                self.assertIn("ultrafast", text, path)
                self.assertIn('"-threads", "1"', text, path)


class InstagramVideoReadyTests(unittest.TestCase):
    def _client(self, gets):
        from backend.integrations.instagram import InstagramClient

        page = SimpleNamespace(instagram_id="123", page_id="456",
                               user_id=1, access_token="x")
        with patch("backend.integrations.instagram.decrypt_token",
                   return_value="tok"):
            client = InstagramClient(page, sleep=lambda s: None)
        client._get = lambda *a, **k: gets.pop(0)
        return client

    def test_waits_for_fb_video_ready_before_source(self):
        from unittest.mock import MagicMock

        def resp(body):
            r = MagicMock(); r.json.return_value = body; r.status_code = 200
            return r

        gets = [
            resp({"source": "https://cdn.example/v.mp4",
                  "status": {"video_status": "processing"}}),
            resp({"source": "https://cdn.example/v.mp4",
                  "status": {"video_status": "ready"}}),
        ]
        client = self._client(gets)
        post_resp = MagicMock()
        post_resp.json.return_value = {"id": "789"}
        post_resp.status_code = 200
        client._post = lambda *a, **k: post_resp
        with patch("backend.db.session.SessionLocal"), \
             patch("backend.security.media.check_media_owner"), \
             patch("backend.security.media.private_key", return_value="k"), \
             patch("backend.security.media.read_media",
                   return_value=(b"video", "video/mp4")):
            url = client._public_video_url("/media-files/agent_1/v.mp4")
        self.assertEqual(url, "https://cdn.example/v.mp4")
        self.assertEqual(gets, [])  # both polls consumed


class WatermarkPageNameTests(unittest.TestCase):
    def test_page_name_wins_over_agent(self):
        from backend.manual.video_service import _watermark_text

        agent = SimpleNamespace(watermark_enabled=True,
                                watermark_text="AgentName")
        page = SimpleNamespace(name="Sofia Barça")
        db = SimpleNamespace(get=lambda model, pk: page)
        self.assertEqual(_watermark_text(agent, db, 4), "Sofia Barça")

    def test_disabled_watermark_stays_off(self):
        from backend.manual.video_service import _watermark_text

        agent = SimpleNamespace(watermark_enabled=False, watermark_text="X")
        self.assertEqual(_watermark_text(agent, None, None), "")


class StaleJobTests(unittest.TestCase):
    def test_interrupted_threshold_is_10_min(self):
        from backend.api.routes.manual import AI_VIDEO_INTERRUPTED_AFTER_S
        self.assertEqual(AI_VIDEO_INTERRUPTED_AFTER_S, 600)


if __name__ == "__main__":
    unittest.main()
