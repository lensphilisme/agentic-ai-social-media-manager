"""Render one real proof clip per deep video template (P4).

Canned script + REAL Kokoro TTS + the template's pipeline settings
(caption template, hold kind, MPT overrides, BPM category). Nothing is
faked: the script is canned (no LLM key exists here), the voice is a real
Kokoro synthesis, the captions are burned by the real ASS path, and the
thumbnail is a real frame extracted from the rendered clip.

Outputs:
- p4-proof/video-templates/<key>.mp4 — the rendered clip
- p4-proof/video-templates/<key>-thumb.jpg — its extracted frame
- backend/video_pipeline/thumbnails/<key>.jpg — the served thumbnail
  (committed; GET /templates/video/<key>/thumbnail serves this file)
- p4-proof/video-templates/REPORT.md — per-template render summary

Run: .venv/bin/python scripts/render_video_template_proofs.py [--only KEY]
Needs the Kokoro TTS service on :8880 (services/kokoro-tts/) — pass
--kokoro-base-url to point elsewhere. Fails loudly when Kokoro is
unreachable; never substitutes tone/silence for the voice.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from backend.video_pipeline.video_templates import (  # noqa: E402
    CANNED_SCRIPTS,
    VIDEO_TEMPLATES,
    render_template_clip,
    thumbnail_path,
)

PROOF_DIR = REPO_ROOT / "p4-proof" / "video-templates"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", default=None,
                        help="render only this template key")
    parser.add_argument("--kokoro-base-url", default="http://127.0.0.1:8880")
    parser.add_argument("--out-dir", default=None,
                        help="render working dir (default: media/video_templates/<key>)")
    args = parser.parse_args()

    keys = [args.only] if args.only else sorted(VIDEO_TEMPLATES)
    for key in keys:
        if key not in VIDEO_TEMPLATES:
            print(f"unknown template {key!r}", file=sys.stderr)
            return 2
    PROOF_DIR.mkdir(parents=True, exist_ok=True)
    report: list[dict] = []
    for key in keys:
        tpl = VIDEO_TEMPLATES[key]
        canned = CANNED_SCRIPTS[key]
        print(f"== {key} ({tpl.name}) ==", flush=True)
        started = time.monotonic()
        result = render_template_clip(
            key=key,
            script=canned["script"],
            topic=canned["topic"],
            out_dir=(Path(args.out_dir) / key) if args.out_dir else None,
            kokoro_base_url=args.kokoro_base_url,
        )
        elapsed = round(time.monotonic() - started, 1)
        video_src = Path(result["video_path"])
        thumb_src = Path(result["thumbnail_path"])
        proof_video = PROOF_DIR / f"{key}.mp4"
        proof_thumb = PROOF_DIR / f"{key}-thumb.jpg"
        shutil.copyfile(video_src, proof_video)
        shutil.copyfile(thumb_src, proof_thumb)
        served = thumbnail_path(key)
        served.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(thumb_src, served)
        entry = {
            "key": key,
            "name": tpl.name,
            "system": tpl.system,
            "caption_template": tpl.pipeline.caption_template,
            "pacing_niche": tpl.pipeline.pacing_niche,
            "bpm_category": tpl.pipeline.bpm_category,
            "hold_kind": tpl.pipeline.hold_kind,
            "mpt_overrides": tpl.pipeline.mpt_overrides,
            "render_style": tpl.pipeline.render_style,
            "script": canned["script"],
            "duration_seconds": result["duration_seconds"],
            "timing_source": result["report"]["timing_source"],
            "disposition": result["disposition"],
            "render_seconds": elapsed,
            "video": str(proof_video.relative_to(REPO_ROOT)),
            "thumbnail": str(proof_thumb.relative_to(REPO_ROOT)),
            "served_thumbnail": str(served.relative_to(REPO_ROOT)),
            "video_bytes": proof_video.stat().st_size,
            "thumbnail_bytes": proof_thumb.stat().st_size,
        }
        report.append(entry)
        print(f"   {entry['duration_seconds']}s clip, "
              f"{entry['video_bytes']} bytes, thumb {entry['thumbnail_bytes']} bytes, "
              f"timing={entry['timing_source']}, rendered in {elapsed}s", flush=True)
    (PROOF_DIR / "report.json").write_text(json.dumps(report, indent=2))
    lines = ["# P4 video-template proof renders", "",
             "One real clip per template: canned script + real Kokoro TTS + "
             "the template's pipeline settings. Thumbnails are real frames "
             "extracted from the rendered clips.", ""]
    for entry in report:
        lines.append(
            f"- **{entry['key']}** ({entry['name']}): "
            f"{entry['duration_seconds']}s, caption `{entry['caption_template']}`, "
            f"pacing `{entry['pacing_niche']}`, hold `{entry['hold_kind']}`, "
            f"overrides {json.dumps(entry['mpt_overrides'])}, "
            f"timing `{entry['timing_source']}`, disposition "
            f"`{entry['disposition']}` — [{entry['key']}.mp4](./{entry['key']}.mp4), "
            f"thumb [{entry['key']}-thumb.jpg](./{entry['key']}-thumb.jpg)"
        )
    (PROOF_DIR / "REPORT.md").write_text("\n".join(lines) + "\n")
    print(f"wrote {PROOF_DIR / 'REPORT.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
