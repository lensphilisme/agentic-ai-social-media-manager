"""Wave 57: neuronvisuals beat-level cascade + raw_footage multi-pair.

Wave 54 residuals: (a) neuronvisuals 6 long beats -> only first ~3
shown, ending dropped by phrases[:6] + 10-line cap; (b) raw_footage
3.9s static pair, first phrase only, multi-pair sequencing unproven.
Frame evidence: ~/workspace/agentic-template-qa/wave57/.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from backend.video_pipeline import motion_design as md

BEATS = [
    "Your brain rewires itself every single time you repeat one small action.",
    "Bonjou tout moun, lè w leve bonè ou gen plis tan pou w travay sou rèv ou yo!",
    "After twenty-one days of practice, the new pathway starts to feel automatic.",
    "¿Sabías que el 87% de las personas abandona en la primera semana? Hazlo más pequeño.",
    "Supercalifragilisticexpialidociousness is not the point — 1,250,000 tiny repetitions are.",
    "So start embarrassingly small today, and never miss twice in a row.",
]


class NeuronBeatCascadeTests(unittest.TestCase):
    def test_every_beat_ending_appears(self):
        spec = md.plan_autonomous_script(
            "neuronvisuals", BEATS, title="Rewire")
        plan = spec["plan"]
        joined = " ".join(plan["lines"])
        for beat in BEATS:
            # Every beat's full text is in the cascade, in order —
            # including beat 6's payoff, dropped before Wave 57.
            for word in beat.split():
                self.assertIn(word, joined)
        self.assertIn("never miss twice in a row.", joined)
        self.assertEqual(plan["beats_shown"], len(BEATS))
        self.assertEqual(plan["beats_dropped"], 0)
        self.assertEqual(spec["phrases_dropped"], 0)
        self.assertEqual(len(plan["keywords"]), len(BEATS))
        self.assertTrue(plan["twist"])
        self.assertLessEqual(spec["duration"], 18.0)
        # Entries are beat-indexed, paged, rows inside the bubble.
        self.assertEqual({e["beat"] for e in plan["entries"]},
                         set(range(len(BEATS))))
        for page in plan["pages"]:
            self.assertLessEqual(len(page["lines"]), 10)

    def test_long_script_pages_instead_of_dropping(self):
        beats = [
            f"Beat {i} explains one clear idea about steady daily "
            "progress and patience today."
            for i in range(10)
        ]
        spec = md.plan_autonomous_script(
            "neuronvisuals", beats, title="Steady")
        plan = spec["plan"]
        self.assertEqual(plan["beats_shown"], 10)
        self.assertGreaterEqual(len(plan["pages"]), 2)
        self.assertLessEqual(spec["duration"], 18.0)
        # Per-beat slot shortened, beats not dropped.
        self.assertLess(plan["slot"], 2.0)
        self.assertIn("Beat 9", " ".join(plan["lines"]))

    def test_script_length_gate_is_honest(self):
        beats = [f"Short beat {i}." for i in range(16)]
        with self.assertRaises(md.MotionDesignError) as ctx:
            md.plan_autonomous_script("neuronvisuals", beats, title="T")
        message = str(ctx.exception)
        self.assertIn("regenerate", message.lower())
        self.assertIn("15", message)

    def test_build_html_carries_ending_and_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = md.build_motion_script_html(
                "neuronvisuals", BEATS, tmp, title="Rewire")
            html = Path(result["index_html"]).read_text(
                encoding="utf-8").lower()
            self.assertIn("never miss twice", html)
            self.assertIn("embarrassingly small", html)
            self.assertIn("pequeño", html)


def _make_clip(path: Path, color: str, seconds: int = 4):
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
         "-i", f"color=c={color}:s=360x640:r=24:d={seconds}",
         "-c:v", "libx264", "-preset", "ultrafast",
         "-pix_fmt", "yuv420p", str(path)],
        check=True, capture_output=True, timeout=120)
    return path


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required")
class RawMultiPairTests(unittest.TestCase):
    def test_three_pairs_sequence_across_beats(self):
        with tempfile.TemporaryDirectory() as tmp:
            colors = ["red", "blue", "green", "orange", "purple", "teal"]
            clips = [_make_clip(Path(tmp) / f"c{i}.mp4", c)
                     for i, c in enumerate(colors)]
            labels = [f"Clip {chr(65 + i)}" for i in range(6)]
            result = md.build_motion_script_html(
                "raw_footage_topic_video", BEATS, Path(tmp) / "out",
                title="Rewire", pool_media=clips, pool_labels=labels)
            edl = result["edl"]
            # One segment per beat, hard-cut sequence, pairs rotate
            # (A,B) -> (C,D) -> (E,F) -> (A,B) ... ending beat shown.
            self.assertEqual(len(edl), len(BEATS))
            self.assertEqual([s["pair"] for s in edl],
                             [1, 2, 3, 1, 2, 3])
            self.assertEqual(edl[0]["sides"], ["CLIP A", "CLIP B"])
            self.assertEqual(edl[1]["sides"], ["CLIP C", "CLIP D"])
            self.assertEqual(edl[2]["sides"], ["CLIP E", "CLIP F"])
            self.assertIn("never miss twice", edl[-1]["moment"])
            # Stats survive captioning (87%, not stripped to 87).
            self.assertIn("87%", " ".join(edl[3]["caption_lines"]))
            self.assertEqual(len(result["pool_media"]), 6)
            info = md._probe_video(Path(result["video_path"]))
            self.assertAlmostEqual(
                info["duration"], result["duration_seconds"], delta=0.6)
            self.assertGreater(info["duration"], 10)

    def test_two_clips_still_sequence_every_beat(self):
        with tempfile.TemporaryDirectory() as tmp:
            clips = [_make_clip(Path(tmp) / "a.mp4", "red"),
                     _make_clip(Path(tmp) / "b.mp4", "blue")]
            result = md.build_motion_script_html(
                "raw_footage_topic_video", BEATS[:3], Path(tmp) / "out",
                title="Then And Now", pool_media=clips,
                pool_labels=["THEN", "NOW"])
            edl = result["edl"]
            self.assertEqual(len(edl), 3)
            self.assertTrue(all(s["sides"] == ["THEN", "NOW"]
                                for s in edl))
            # Reused pair advances its matched-moment offset.
            starts = [s["start"] for s in edl]
            self.assertEqual(starts, sorted(starts))
            self.assertGreater(starts[-1], starts[0])
            self.assertIn("automatic", edl[-1]["moment"])


if __name__ == "__main__":
    unittest.main()
