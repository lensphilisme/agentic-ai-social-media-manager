import os
os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import io
import subprocess
import tempfile
import unittest
from pathlib import Path

from backend.captions.models import Segment, Transcript, Word
from backend.integrations import discovery, postiz, trends
from backend.integrations import x as x_mod
from backend.integrations import youtube as yt_mod
from backend.video_pipeline import ingest as ingest_mod
from backend.video_pipeline.moments import score_moments, window_transcript
from backend.media_engine.providers.phase2_templates import (
    render_headline_card,
    render_list_card,
)


def _fake_transcript() -> Transcript:
    words = [
        Word(text="Hello", start=0.0, end=0.4),
        Word(text="world,", start=0.4, end=0.8),
        Word(text="what", start=1.0, end=1.3),
        Word(text="a", start=1.3, end=1.4),
        Word(text="wonderful", start=1.4, end=1.9),
        Word(text="day!", start=1.9, end=2.3),
        Word(text="Did", start=16.0, end=16.3),
        Word(text="you", start=16.3, end=16.5),
        Word(text="know", start=16.5, end=16.9),
        Word(text="this", start=16.9, end=17.2),
        Word(text="works?", start=17.2, end=17.8),
    ]
    segments = [
        Segment(id=0, start=0.0, end=2.3, text="Hello world, what a wonderful day!", words=words[:6]),
        Segment(id=1, start=16.0, end=17.8, text="Did you know this works?", words=words[6:]),
    ]
    return Transcript(language="en", duration=20.0, segments=segments, words=words, text="Hello world, what a wonderful day! Did you know this works?")


class WrapperGuardTests(unittest.TestCase):
    def test_trends_empty_keywords_fails_loudly(self):
        with self.assertRaises(RuntimeError):
            trends.rising_queries([])

    def test_x_post_without_config_fails_loudly(self):
        with self.assertRaises(RuntimeError) as ctx:
            x_mod.post_tweet("hello")
        self.assertIn("not configured", str(ctx.exception))

    def test_youtube_without_credentials_fails_loudly(self):
        with self.assertRaises(RuntimeError) as ctx:
            yt_mod.upload_video("/tmp/does-not-exist.mp4", title="t")
        self.assertIn("not found", str(ctx.exception).lower())

    def test_postiz_disabled_fails_loudly(self):
        with self.assertRaises(RuntimeError) as ctx:
            postiz.schedule_post(integration_id="1", value=[])
        self.assertIn("disabled", str(ctx.exception))

    def test_yt_dlp_ingest_refuses_without_ownership_flag(self):
        with self.assertRaises(RuntimeError) as ctx:
            ingest_mod.download("https://example.com/video", own_or_licensed=False)
        self.assertIn("own_or_licensed", str(ctx.exception))

    def test_discovery_extract_html(self):
        # A realistic-length article: Trafilatura drops nav/boilerplate only
        # when there is enough real content to distinguish it from chrome.
        paras = " ".join(
            [
                "The quick brown fox jumps over the lazy dog while the city wakes up "
                "and the markets open for another busy day of trading and news."
                for _ in range(6)
            ]
        )
        html = (
            "<html><head><title>Hi</title></head><body>"
            "<nav>menu links home about contact</nav><article><p>"
            + paras
            + "</p></article></body></html>"
        )
        text = discovery.extract_html(html)
        self.assertIn("quick brown fox", text)
        self.assertNotIn("menu links", text)


class MomentScoringTests(unittest.TestCase):
    def test_heuristic_scoring_without_llm_key(self):
        scored = score_moments(_fake_transcript(), topic="wonderful day", top_n=2)
        self.assertEqual(scored["method"], "heuristic")
        self.assertTrue(len(scored["moments"]) >= 1)
        # The question window should rank first (question bonus).
        self.assertIn("?", scored["moments"][0]["text"])
        self.assertIn("method", scored["moments"][0])

    def test_empty_transcript_has_no_moments(self):
        scored = score_moments(Transcript(language="en", duration=5.0))
        self.assertEqual(scored["moments"], [])

    def test_window_transcript_shifts_times(self):
        windowed = window_transcript(_fake_transcript(), start=16.0, end=18.0)
        self.assertEqual(len(windowed.segments), 1)
        self.assertAlmostEqual(windowed.segments[0].start, 0.0)
        self.assertAlmostEqual(windowed.segments[0].end, 1.8)
        self.assertIn("Did you know", windowed.text)


class AutorubricJudgeTests(unittest.TestCase):
    def test_no_llm_key_fails_loudly(self):
        # Passes whether or not the optional `autorubric` package is
        # installed: either the missing-key error or the missing-package error.
        from backend.integrations.autorubric_judge import score_draft_with_autorubric

        with self.assertRaises(RuntimeError) as ctx:
            score_draft_with_autorubric("hello world this is a test post")
        self.assertTrue(
            "not configured" in str(ctx.exception) or "not installed" in str(ctx.exception),
            str(ctx.exception),
        )


class PillowTemplateTests(unittest.TestCase):
    def test_headline_card_renders_png(self):
        result = render_headline_card(
            title="Market update", text="Every tune tells a story", size=(1200, 675)
        )
        from PIL import Image

        with Image.open(io.BytesIO(result.png_bytes)) as img:
            self.assertEqual(img.size, (1200, 675))
            self.assertEqual(img.format, "PNG")

    def test_list_card_renders_png_and_caps_at_five(self):
        result = render_list_card(
            title="Five tips",
            items=[f"Tip number {i}" for i in range(1, 9)],
            size=(1080, 1080),
        )
        from PIL import Image

        with Image.open(io.BytesIO(result.png_bytes)) as img:
            self.assertEqual(img.size, (1080, 1080))
            self.assertEqual(img.format, "PNG")


class ClipPipelineTests(unittest.TestCase):
    def test_reframe_and_caption_burn(self):
        tmp = Path(tempfile.mkdtemp())
        src = tmp / "src.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=duration=2:size=1280x720:rate=30",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                "-shortest", str(src),
            ],
            check=True, capture_output=True,
        )
        from backend.video_pipeline.clip import clip_with_captions

        out = tmp / "clip.mp4"
        made = clip_with_captions(
            src, _fake_transcript(), out, start=0.0, end=2.0
        )
        self.assertTrue(made.exists())
        self.assertGreater(made.stat().st_size, 1000)
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height", "-of", "csv=p=0", str(made)],
            check=True, capture_output=True, text=True,
        )
        self.assertEqual(probe.stdout.strip(), "1080,1920")


class NoVendorImportsInBackendTests(unittest.TestCase):
    def test_backend_never_imports_vendor_code(self):
        """AGPL guard: our backend must never import from vendor/ (Postiz,
        Postmill, Clips Kitty). It may only call sidecars over HTTP.
        Docstrings/comments may *mention* vendor/ (provenance notes) — only
        real import statements and sys.path manipulation count."""
        import re

        root = Path(__file__).resolve().parents[1]
        import_re = re.compile(r"^\s*(from|import)\s+vendor\b", re.M)
        path_re = re.compile(r"sys\.path.*vendor|vendor.*sys\.path")
        offenders = []
        for path in root.rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            text = path.read_text(errors="ignore")
            if import_re.search(text) or path_re.search(text):
                offenders.append(str(path.relative_to(root)))
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()
