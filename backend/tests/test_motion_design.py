"""Tests for the vendored motion-design render family.

Pins the inventory (12 templates, 27 skill entries), the resolver, the
prerequisite errors, the example-build path, and the read-only API routes.
The live HyperFrames render is NOT run in the suite (minutes + npm
download) — it is proven separately in motion-design-proof/ (see
docs/MOTION-DESIGN.md). Build-only (index.html) runs here: it is fast and
proves the vendored template code executes.

Template map: the user's TEMPLATE_MAP.md (vendored at
motion-design/template-map/TEMPLATE_MAP.md) is AUTHORITATIVE for the
per-template skills and the 18-stage shared pipeline — the mapping here
pins the map, not the earlier derived mapping.

LINE-ART MERGE (user decision 2026-12-03 03:04 EST, simplified
2026-12-03 03:11 EST: no mode machinery — just merge them together).
mindsetvibrations absorbed sermon-minimal and mono-line into ONE
template: the flagship gold diagrams + sermon-minimal's karaoke engine
+ mono-line's quiet poetic stillness, folded in as strengths. The
sermon-minimal / mono-line dirs stay on disk as archived source, but
they are NOT templates: no TEMPLATE_SKILLS entry, no inventory listing,
no thumbnail, and get_motion_template raises for both. mindsetvibrations'
own skills are the UNION of the three siblings' map Uses.

NOTE ON THE COUNT (12): 8 templates after the route-3d deletion and
the line-art merge, + 4 NEW templates built in the template-map round
(paint-mv, product-video, vox-explainer, raw_footage_topic_video).
Their template dirs were already on disk; the TEMPLATE_SKILLS patch
landed with them, so the mapping-driven inventory picks them up.
"""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.routes.motion import router as motion_router
from backend.video_pipeline import motion_design as md

EXPECTED_KEYS = {
    "big-number",
    "colored-pencil",
    "explode-view",
    "mindsetvibrations",
    "neuronvisuals",
    "she-explained",
    "stick-toon",
    "storyboard-film",
    "paint-mv",
    "product-video",
    "vox-explainer",
    "raw_footage_topic_video",
}

# Templates built after the map was written (template-map round) —
# the map predates them, so it has no thumbnail frames for them.
NEW_TEMPLATE_KEYS = {
    "paint-mv",
    "product-video",
    "vox-explainer",
    "raw_footage_topic_video",
}

# Templates whose shipped example builds end-to-end (template.py + README +
# script_example.py all present).
WITH_EXAMPLE = EXPECTED_KEYS - {"storyboard-film"}

# The map's 18-stage pipeline, in the map's table order.
SHARED_PIPELINE_KEYS = [
    "script-studio",
    "visual-design",
    "typography-design",
    "animation-principles",
    "motion-reel-design",
    "excalidraw-studio",
    "genart-film",
    "character-design",
    "character-3d",
    "object-design",
    "vfx-looks",
    "video-editing",
    "color-grading",
    "caption-design",
    "studio-audio",
    "motion-taste",
    "stop-scroll",
    "final_cut_verification",
]

# The map's per-template "Uses" lists (+ excalidraw-studio for the
# draw-on family: colored-pencil, mindsetvibrations). Map order,
# excalidraw-studio appended. mindsetvibrations is the MERGED line-art
# template: the UNION of the three siblings' map Uses (mindsetvibrations
# + sermon-minimal; mono-line added nothing new).
EXPECTED_OWN_SKILLS = {
    "big-number": ["motion-reel-design", "typography-design"],
    "mindsetvibrations": ["motion-reel-design", "visual-design",
                          "caption-design", "animation-principles",
                          "excalidraw-studio"],
    "neuronvisuals": ["animation-principles", "visual-design",
                      "character-design"],
    "she-explained": ["caption-design", "studio-audio",
                      "animation-principles", "visual-design"],
    "colored-pencil": ["genart-film", "caption-design",
                       "excalidraw-studio"],
    "stick-toon": ["genart-film", "character-design", "caption-design"],
    "explode-view": ["object-design", "motion-reel-design"],
    "storyboard-film": ["genart-film"],
    # New templates (template-map round) — own skills grounded in each
    # template's own README + skill. raw_footage_topic_video is a
    # pipeline template, not a HyperFrames comp.
    "paint-mv": ["paint-mv", "script-studio", "caption-design"],
    "product-video": ["product-video", "typography-design"],
    "vox-explainer": ["vox-explainer", "script-studio", "studio-audio",
                      "caption-design", "genart-film"],
    "raw_footage_topic_video": ["raw_footage_topic_video",
                                "video-editing"],
}


class MotionInventoryTests(unittest.TestCase):
    def test_twelve_templates_present(self):
        # Exactly 12: 8 after the route-3d deletion + line-art merge,
        # + 4 new templates from the template-map round. The 12 named
        # keys are pinned.
        templates = md.list_motion_templates()
        self.assertEqual({t["key"] for t in templates}, EXPECTED_KEYS)
        self.assertEqual(len(templates), 12)

    def test_kinds(self):
        kinds = {t["key"]: t["kind"] for t in md.list_motion_templates()}
        self.assertEqual(kinds["storyboard-film"], "film")
        for key in WITH_EXAMPLE:
            self.assertEqual(kinds[key], "template", key)

    def test_every_template_has_readme_and_engine(self):
        for tpl in md.list_motion_templates():
            self.assertTrue(tpl["has_readme"], tpl["key"])
            self.assertTrue(tpl["has_template_py"], tpl["key"])

    def test_script_example_presence_matches_inventory(self):
        for tpl in md.list_motion_templates():
            self.assertEqual(tpl["has_script_example"],
                             tpl["key"] in WITH_EXAMPLE, tpl["key"])

    def test_descriptions_non_empty_for_renderable_templates(self):
        for tpl in md.list_motion_templates():
            if tpl["key"] in WITH_EXAMPLE or tpl["key"] == "storyboard-film":
                self.assertTrue(tpl["description"], tpl["key"])

    def test_names_are_short_display_names(self):
        # User-facing names stay short: README descriptor suffixes
        # ("— reusable video template", "— VECTOR SCENE BUILDER (v3, …)")
        # are stripped, never shown on a card.
        for tpl in md.list_motion_templates():
            self.assertNotIn(" — ", tpl["name"], tpl["key"])
            self.assertNotIn("(", tpl["name"], tpl["key"])
            self.assertLessEqual(len(tpl["name"]), 30, tpl["key"])

    def test_twenty_seven_skills_indexed(self):
        # 26 vendored playbook skills + the route-3d-motifs motifs entry.
        skills = md.list_motion_skills()
        self.assertEqual(len(skills), 27)
        keys = {s["key"] for s in skills}
        self.assertIn("motion-reel-design", keys)
        self.assertIn("genart-film", keys)
        self.assertIn("caption-design", keys)
        self.assertIn("studio-audio", keys)
        self.assertIn("route-3d-motifs", keys)
        self.assertTrue(all(s["has_skill_md"] for s in skills))
        self.assertTrue((md.SKILLS_DIR / "STUDIO.md").is_file())

    def test_route_3d_motifs_entry_points_at_archived_source(self):
        entry = [s for s in md.list_motion_skills()
                 if s["key"] == "route-3d-motifs"]
        self.assertEqual(len(entry), 1)
        self.assertTrue(
            (md.SKILLS_DIR / "route-3d-motifs" / "SKILL.md").is_file())
        # The archived motif source stays on disk (never deleted).
        self.assertTrue(
            (md.TEMPLATES_DIR / "route_3d" / "motifs.py").is_file())
        self.assertTrue(
            (md.TEMPLATES_DIR / "route-3d" / "motifs.py").is_file())
        # ...but neither dir is a template any more.
        keys = {t["key"] for t in md.list_motion_templates()}
        self.assertNotIn("route-3d", keys)
        self.assertNotIn("route_3d", keys)

    def test_design_bank_notes_present(self):
        notes = list((md.MOTION_DESIGN_ROOT / "design-bank" / "notes").glob("*.md"))
        self.assertEqual(len(notes), 61)
        for doc in ("DESIGN_BANK.md", "RECIPES.md", "REHOMING.md"):
            self.assertTrue(
                (md.MOTION_DESIGN_ROOT / "design-bank" / doc).is_file(), doc)

    def test_template_map_vendored(self):
        # The user's map lives in the repo, wording intact. The map
        # predates the 4 new templates, so it has no frames for them.
        map_dir = md.MOTION_DESIGN_ROOT / "template-map"
        self.assertTrue((map_dir / "TEMPLATE_MAP.md").is_file())
        self.assertTrue((map_dir / "contact-sheet.png").is_file())
        for key in sorted(WITH_EXAMPLE - NEW_TEMPLATE_KEYS):
            self.assertTrue(
                (map_dir / "thumbnails" / f"{key}.png").is_file(), key)
        text = (map_dir / "TEMPLATE_MAP.md").read_text(encoding="utf-8")
        self.assertIn("nothing here is guessed from the thumbnail", text.lower())

    def test_engine_scaffold_and_shared_assets(self):
        self.assertTrue((md.ENGINE_DIR / "test-reel" / "index.html").is_file())
        self.assertTrue((md.ENGINE_DIR / "test-reel" / "hyperframes.json").is_file())
        for asset in ("Poppins-Regular.ttf", "Poppins-Bold.ttf", "gsap.min.js"):
            self.assertTrue((md.ENGINE_SHARED_DIR / asset).is_file(), asset)

    def test_no_tool_state_vendored(self):
        self.assertFalse(list(md.MOTION_DESIGN_ROOT.rglob(".hyperframes")))
        self.assertFalse(list(md.MOTION_DESIGN_ROOT.rglob("__pycache__")))
        self.assertFalse(list(md.MOTION_DESIGN_ROOT.rglob("*.mp4")))


class MotionResolveTests(unittest.TestCase):
    def test_known_key_resolves(self):
        tpl = md.get_motion_template("mindsetvibrations")
        self.assertEqual(tpl.key, "mindsetvibrations")
        self.assertEqual(tpl.kind, "template")
        self.assertTrue(tpl.has_script_example)

    def test_unknown_key_raises_with_known_list(self):
        with self.assertRaises(ValueError) as ctx:
            md.get_motion_template("no-such-template")
        self.assertIn("mindsetvibrations", str(ctx.exception))

    def test_route_3d_and_route_3d_are_deleted(self):
        # Deleted as templates (user decision 2026-12-03): both keys 404.
        for key in ("route-3d", "route_3d"):
            with self.assertRaises(ValueError, msg=key):
                md.get_motion_template(key)
            with self.assertRaises(ValueError, msg=key):
                md.skills_for_template(key)
        self.assertFalse(md.motion_thumbnail_path("route-3d").is_file())

    def test_sermon_minimal_and_mono_line_are_merged_not_templates(self):
        # Merged into mindsetvibrations (user decision 2026-12-03,
        # simplified: no mode machinery — one merged template):
        # both keys 404 as templates, and their thumbnails are deleted.
        for key in ("sermon-minimal", "mono-line"):
            with self.assertRaises(ValueError, msg=key):
                md.get_motion_template(key)
            with self.assertRaises(ValueError, msg=key):
                md.skills_for_template(key)
            self.assertFalse(md.motion_thumbnail_path(key).is_file(), key)
        # Their dirs stay on disk as archived source — never deleted
        # (same treatment as the route-3d dirs) — but the inventory
        # never lists them.
        for key in ("sermon-minimal", "mono-line"):
            self.assertTrue((md.TEMPLATES_DIR / key).is_dir(), key)
            self.assertTrue(
                (md.TEMPLATES_DIR / key / "script_example.py").is_file(),
                key)
            self.assertTrue(
                (md.TEMPLATES_DIR / key / "template.py").is_file(), key)
        keys = {t["key"] for t in md.list_motion_templates()}
        self.assertNotIn("sermon-minimal", keys)
        self.assertNotIn("mono-line", keys)
        # Their map frames stay vendored as the merged template's
        # reference images (docs/MOTION-DESIGN.md §8) — not deleted.
        for key in ("sermon-minimal", "mono-line"):
            path = (md.MOTION_DESIGN_ROOT / "template-map" / "thumbnails"
                    / f"{key}.png")
            self.assertTrue(path.is_file(), key)


class MotionPrereqTests(unittest.TestCase):
    def test_check_prerequisites_reports_real_tools(self):
        prereqs = md.check_prerequisites()
        self.assertTrue(prereqs["ffmpeg"]["present"])
        self.assertRegex(prereqs["ffmpeg"]["version"], r"ffmpeg version \d+\.\d+")
        self.assertTrue(prereqs["node"]["present"])
        self.assertTrue(prereqs["npx"]["present"])
        self.assertEqual(prereqs["hyperframes"]["spec"], "hyperframes@0.8.217")

    def test_render_errors_clearly_when_npx_missing(self):
        real_which = md.shutil.which

        def _fake_which(cmd):
            if cmd == "npx":
                return None
            return real_which(cmd)

        with mock.patch.object(md.shutil, "which", _fake_which):
            with tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(md.MotionDesignPrereqError) as ctx:
                    md.render_motion_template("mindsetvibrations", tmp)
        self.assertIn("npx", str(ctx.exception))

    def test_render_errors_clearly_when_ffmpeg_missing(self):
        real_which = md.shutil.which

        def _fake_which(cmd):
            if cmd == "ffmpeg":
                return None
            return real_which(cmd)

        with mock.patch.object(md.shutil, "which", _fake_which):
            with tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(md.MotionDesignPrereqError) as ctx:
                    md.render_motion_template("mindsetvibrations", tmp)
        self.assertIn("ffmpeg", str(ctx.exception))


class MotionBuildTests(unittest.TestCase):
    def test_mindsetvibrations_example_builds_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = md.build_motion_template_html("mindsetvibrations", tmp)
            html = Path(result["index_html"])
            self.assertTrue(html.is_file())
            text = html.read_text(encoding="utf-8")
            self.assertIn("gsap.min.js", text)
            self.assertIn("Poppins", text)
            self.assertIn('data-composition-id="main"', text)
            self.assertIn("window.__timelines", text)
            # Vendored tree is never written to by a build.
            self.assertFalse(
                (md.TEMPLATES_DIR / "mindsetvibrations" / "example_build").exists())

    def test_no_example_template_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(md.MotionDesignError):
                md.build_motion_template_html("storyboard-film", tmp)
            # route_3d is deleted as a template — unknown key now.
            with self.assertRaises(md.MotionDesignError):
                md.build_motion_template_html("route_3d", tmp)

    def test_build_only_render_returns_no_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = md.render_motion_template("mindsetvibrations", tmp,
                                               with_hyperframes=False)
            self.assertIsNone(result["video_path"])
            self.assertTrue(Path(result["index_html"]).is_file())


class MotionWordsJsonTests(unittest.TestCase):
    def test_valid_words_load(self):
        # The sermon-minimal words file (sermon-minimal is archived
        # source now, not a template — the file still lives in its dir).
        path = (md.TEMPLATES_DIR / "sermon-minimal" / "example_words.json")
        words = md.load_motion_words_json(path)
        self.assertGreater(len(words), 90)
        self.assertEqual(words[0]["w"], "Look")
        self.assertLess(words[0]["s"], words[0]["e"])

    def test_invalid_words_raise(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "words.json"
            bad.write_text('[{"w": "hi"}]', encoding="utf-8")
            with self.assertRaises(md.MotionDesignError):
                md.load_motion_words_json(bad)
            bad.write_text('[]', encoding="utf-8")
            with self.assertRaises(md.MotionDesignError):
                md.load_motion_words_json(bad)


class MotionRoutesTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(motion_router, prefix="/templates")
        self.client = TestClient(app, raise_server_exceptions=False)
        # Auth is covered by the auth tests; here we stub require_user so
        # the route logic itself is what is exercised.
        self._patch = mock.patch(
            "backend.api.routes.motion.require_user",
            return_value={"id": 1, "email": "one@test.local"},
        )
        self._patch.start()

    def tearDown(self):
        self._patch.stop()
        self.client.close()

    def test_list_motion_templates(self):
        res = self.client.get("/templates/motion")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(len(data["templates"]), 12)
        keys = {t["key"] for t in data["templates"]}
        self.assertIn("mindsetvibrations", keys)
        self.assertNotIn("sermon-minimal", keys)
        self.assertNotIn("mono-line", keys)
        self.assertNotIn("route-3d", keys)
        self.assertNotIn("route_3d", keys)
        self.assertEqual(len(data["skills"]), 27)
        self.assertEqual(len(data["shared_workflow_skills"]), 18)
        self.assertTrue(data["prerequisites"]["ffmpeg"]["present"])

    def test_get_one_motion_template(self):
        res = self.client.get("/templates/motion/mindsetvibrations")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["template"]["key"], "mindsetvibrations")
        self.assertEqual(res.json()["template"]["kind"], "template")

    def test_get_unknown_motion_template_is_404(self):
        res = self.client.get("/templates/motion/no-such-template")
        self.assertEqual(res.status_code, 404)

    def test_get_merged_templates_is_404(self):
        # sermon-minimal / mono-line are merged into mindsetvibrations,
        # not templates.
        for key in ("sermon-minimal", "mono-line"):
            res = self.client.get(f"/templates/motion/{key}")
            self.assertEqual(res.status_code, 404, key)
            res = self.client.get(f"/templates/motion/{key}/thumbnail")
            self.assertEqual(res.status_code, 404, key)

    def test_get_route_3d_is_404(self):
        for key in ("route-3d", "route_3d"):
            res = self.client.get(f"/templates/motion/{key}")
            self.assertEqual(res.status_code, 404, key)
            res = self.client.get(f"/templates/motion/{key}/thumbnail")
            self.assertEqual(res.status_code, 404, key)


class MotionThumbnailTests(unittest.TestCase):
    """Real thumbnails: a rendered frame per renderable template.

    Thumbnails live at backend/video_pipeline/thumbnails/<key>.jpg
    (540x960 JPEG, same convention as the AI-video templates) and are
    served by GET /templates/motion/<key>/thumbnail — 404, never a
    placeholder, when a template has no render yet.
    """

    def setUp(self):
        app = FastAPI()
        app.include_router(motion_router, prefix="/templates")
        self.client = TestClient(app, raise_server_exceptions=False)
        self._patch = mock.patch(
            "backend.api.routes.motion.require_user",
            return_value={"id": 1, "email": "one@test.local"},
        )
        self._patch.start()

    def tearDown(self):
        self._patch.stop()
        self.client.close()

    def test_thumbnail_route_200_for_every_renderable_template(self):
        for key in sorted(WITH_EXAMPLE):
            res = self.client.get(f"/templates/motion/{key}/thumbnail")
            self.assertEqual(res.status_code, 200, key)
            self.assertEqual(res.headers["content-type"], "image/jpeg")
            self.assertGreater(len(res.content), 1000, key)

    def test_thumbnail_files_are_real_540x960_jpegs(self):
        from PIL import Image

        for key in sorted(WITH_EXAMPLE):
            path = md.motion_thumbnail_path(key)
            self.assertTrue(path.is_file(), key)
            with Image.open(path) as img:
                self.assertEqual(img.format, "JPEG", key)
                self.assertEqual(img.size, (540, 960), key)

    def test_thumbnail_route_404_for_unknown_key(self):
        res = self.client.get("/templates/motion/no-such-template/thumbnail")
        self.assertEqual(res.status_code, 404)

    def test_thumbnail_route_404_when_no_render_yet(self):
        # storyboard-film is a camera-grammar film template with no
        # example build — it can produce no real frame, so no thumbnail
        # file exists and the route must 404 rather than serve a
        # placeholder. (route-3d is deleted, not "no render yet" —
        # covered by MotionRoutesTests.test_get_route_3d_is_404.)
        key = "storyboard-film"
        self.assertFalse(md.motion_thumbnail_path(key).is_file(), key)
        res = self.client.get(f"/templates/motion/{key}/thumbnail")
        self.assertEqual(res.status_code, 404, key)

    def test_list_includes_thumbnail_url_and_existence(self):
        res = self.client.get("/templates/motion")
        self.assertEqual(res.status_code, 200)
        templates = res.json()["templates"]
        self.assertEqual(len(templates), 12)
        for tpl in templates:
            key = tpl["key"]
            self.assertEqual(
                tpl["thumbnail_url"], f"/templates/motion/{key}/thumbnail")
            self.assertEqual(tpl["thumbnail_exists"], key in WITH_EXAMPLE,
                             key)

    def test_detail_includes_thumbnail_fields(self):
        res = self.client.get("/templates/motion/mindsetvibrations")
        self.assertEqual(res.status_code, 200)
        tpl = res.json()["template"]
        self.assertEqual(
            tpl["thumbnail_url"], "/templates/motion/mindsetvibrations/thumbnail")
        self.assertTrue(tpl["thumbnail_exists"])


class MotionCutoutTests(unittest.TestCase):
    """The AI-visual supply chain: generate -> rembg/u2net -> cutout.

    The real-cutout tests run only when the u2net model is already on disk
    (downloaded once by the proof in motion-design-proof/); they skip
    cleanly elsewhere instead of downloading ~176 MB inside the suite.
    """

    @staticmethod
    def _u2net_model_cached() -> bool:
        home = Path.home()
        return (
            (home / ".rembg" / "models" / "u2net" / "u2net.onnx").is_file()
            or (home / ".u2net" / "u2net.onnx").is_file()
        )

    @staticmethod
    def _red_disc_image(path: Path) -> None:
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (200, 200), "white")
        ImageDraw.Draw(img).ellipse((50, 50, 150, 150), fill="red")
        img.save(path)

    def test_prepare_cutout_produces_rgba_with_transparency(self):
        if not self._u2net_model_cached():
            self.skipTest("u2net model not cached — no download in the suite")
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "disc.png"
            self._red_disc_image(src)
            result = md.prepare_cutout(src, Path(tmp) / "disc-cut.png")
            self.assertEqual(result["size"], [200, 200])
            self.assertGreater(result["transparent_pixels"], 10000)
            from PIL import Image
            with Image.open(result["cutout_path"]) as img:
                self.assertEqual(img.mode, "RGBA")

    def test_prepare_cutout_missing_rembg_raises_clearly(self):
        with mock.patch.object(
                md, "_require_rembg",
                side_effect=md.MotionDesignPrereqError("rembg is not installed")):
            with tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / "disc.png"
                self._red_disc_image(src)
                with self.assertRaises(md.MotionDesignPrereqError) as ctx:
                    md.prepare_cutout(src, Path(tmp) / "out.png")
        self.assertIn("rembg", str(ctx.exception))

    def test_prepare_cutout_missing_file_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(md.MotionDesignError):
                md.prepare_cutout(Path(tmp) / "nope.png",
                                  Path(tmp) / "out.png")


class MotionStageVisualsTests(unittest.TestCase):
    @staticmethod
    def _make_video(path: Path) -> None:
        proc = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
             "-f", "lavfi", "-i", "testsrc=duration=1:size=320x240:rate=30",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)],
            capture_output=True, text=True, timeout=120)
        assert proc.returncode == 0, proc.stderr

    def test_stage_image_and_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            img = tmp / "pic.png"
            MotionCutoutTests._red_disc_image(img)
            vid = tmp / "clip.mp4"
            self._make_video(vid)
            staged = md.stage_visuals({
                "pic": {"path": str(img), "kind": "image"},
                "clip": {"path": str(vid), "kind": "video"},
            }, tmp / "assets")
            self.assertTrue(Path(staged["pic"]["path"]).is_file())
            self.assertEqual(staged["clip"]["kind"], "video")
            self.assertAlmostEqual(staged["clip"]["duration"], 1.0, places=1)

    def test_stage_cutout_runs_when_available(self):
        if not MotionCutoutTests._u2net_model_cached():
            self.skipTest("u2net model not cached — no download in the suite")
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            img = tmp / "disc.png"
            MotionCutoutTests._red_disc_image(img)
            staged = md.stage_visuals(
                {"disc": {"path": str(img), "kind": "cutout"}},
                tmp / "assets")
            self.assertEqual(staged["disc"]["kind"], "cutout")
            self.assertGreater(staged["disc"]["transparent_pixels"], 10000)

    def test_stage_rejects_bad_kind_name_and_missing_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            img = tmp / "pic.png"
            MotionCutoutTests._red_disc_image(img)
            with self.assertRaises(md.MotionDesignError):
                md.stage_visuals({"x": {"path": str(img), "kind": "gif"}},
                                 tmp / "assets")
            with self.assertRaises(md.MotionDesignError):
                md.stage_visuals({"bad/name": {"path": str(img)}},
                                 tmp / "assets")
            with self.assertRaises(md.MotionDesignError):
                md.stage_visuals({"x": {"path": str(tmp / "nope.png")}},
                                 tmp / "assets")


class MotionTemplateSkillsTests(unittest.TestCase):
    """Per-template skills, pinned to the user's TEMPLATE_MAP.md.

    The map's per-template "Uses" lists (plus excalidraw-studio for the
    draw-on family) are each template's OWN skills; the 18-stage pipeline
    is the shared workflow, loaded for every render. The two lists MAY
    overlap — a signature skill is often also a pipeline stage — and
    load_template_skill_playbooks dedupes by skill key so nothing loads
    twice. Only genart-film is wired code; the rest are reference
    playbooks, loaded into the build context by the render path so a
    render is governed by them.
    """

    def test_every_template_has_non_empty_specific_skills(self):
        for tpl in md.list_motion_templates():
            self.assertTrue(tpl["skills"], tpl["key"])
            for skill in tpl["skills"]:
                self.assertTrue(skill["key"], tpl["key"])
                self.assertTrue(skill["name"], tpl["key"])
                self.assertTrue(skill["role"], tpl["key"])
                self.assertIsInstance(skill["wired"], bool, tpl["key"])

    def test_every_listed_skill_exists_with_skill_md(self):
        indexed = {s["key"] for s in md.list_motion_skills()}
        self.assertEqual(len(indexed), 27)
        for tpl in md.list_motion_templates():
            for skill in tpl["skills"]:
                self.assertIn(skill["key"], indexed, tpl["key"])
                self.assertTrue(
                    (md.SKILLS_DIR / skill["key"] / "SKILL.md").is_file(),
                    (tpl["key"], skill["key"]))

    def test_mapping_covers_all_twelve_templates(self):
        self.assertEqual(set(md.TEMPLATE_SKILLS), EXPECTED_KEYS)

    def test_own_skills_match_the_template_map(self):
        for key, expected in EXPECTED_OWN_SKILLS.items():
            keys = [s["key"] for s in md.skills_for_template(key)]
            self.assertEqual(keys, expected, key)

    def test_shared_workflow_is_the_eighteen_stage_pipeline(self):
        shared = md.shared_workflow_skills()
        self.assertEqual([s["key"] for s in shared], SHARED_PIPELINE_KEYS)
        for skill in shared:
            self.assertFalse(skill["wired"])
            self.assertTrue(skill["role"])

    def test_own_skills_may_overlap_the_shared_pipeline(self):
        # Overlap is expected, not a bug: e.g. mindsetvibrations' whole
        # own list is pipeline stages. What must never happen is a
        # playbook loading twice — covered by test_load_playbooks_dedupes.
        shared_keys = {s["key"] for s in md.shared_workflow_skills()}
        overlap = {tpl["key"]: {s["key"] for s in tpl["skills"]} & shared_keys
                   for tpl in md.list_motion_templates()}
        self.assertTrue(overlap["mindsetvibrations"], "mindsetvibrations")
        self.assertEqual(overlap["mindsetvibrations"],
                         set(EXPECTED_OWN_SKILLS["mindsetvibrations"]))

    def test_draw_on_family_lists_excalidraw_studio(self):
        # The hand-drawn draw-on engine, directed at the draw-on family.
        # (sermon-minimal / mono-line are merged into mindsetvibrations —
        # their skills live in the merged mindsetvibrations list.)
        for key in ("colored-pencil", "mindsetvibrations"):
            keys = [s["key"] for s in md.skills_for_template(key)]
            self.assertIn("excalidraw-studio", keys, key)
        for key in ("big-number", "explode-view", "neuronvisuals",
                    "she-explained", "stick-toon", "storyboard-film"):
            keys = [s["key"] for s in md.skills_for_template(key)]
            self.assertNotIn("excalidraw-studio", keys, key)

    def test_mindsetvibrations_own_skills_are_the_three_way_union(self):
        # Merged line-art template: the union of the three siblings'
        # map Uses (mono-line added nothing new) + excalidraw-studio.
        keys = [s["key"] for s in md.skills_for_template("mindsetvibrations")]
        self.assertEqual(keys, ["motion-reel-design", "visual-design",
                                "caption-design", "animation-principles",
                                "excalidraw-studio"])

    def test_only_genart_film_is_wired(self):
        wired = {(tpl["key"], s["key"])
                 for tpl in md.list_motion_templates() for s in tpl["skills"]
                 if s["wired"]}
        self.assertEqual(wired, {
            ("colored-pencil", "genart-film"),
            ("stick-toon", "genart-film"),
            ("storyboard-film", "genart-film"),
            ("vox-explainer", "genart-film"),
        })

    def test_used_plus_unused_plus_motifs_cover_all_27(self):
        used = {s["key"] for tpl in md.list_motion_templates()
                for s in tpl["skills"]}
        used |= {s["key"] for s in md.shared_workflow_skills()}
        # 22 = the 18-stage pipeline + the 4 new templates' own skills
        # (paint-mv, product-video, vox-explainer,
        # raw_footage_topic_video — each is its own skill now).
        self.assertEqual(len(used), 22)
        self.assertEqual(used, set(SHARED_PIPELINE_KEYS) | NEW_TEMPLATE_KEYS)
        self.assertEqual(used | set(md.UNUSED_MOTION_SKILLS)
                         | {"route-3d-motifs"},
                         {s["key"] for s in md.list_motion_skills()})
        self.assertFalse(used & set(md.UNUSED_MOTION_SKILLS))
        self.assertNotIn("route-3d-motifs", used)
        self.assertNotIn("route-3d-motifs", set(md.UNUSED_MOTION_SKILLS))
        self.assertEqual(len(md.UNUSED_MOTION_SKILLS), 4)

    def test_orphan_list_is_exactly_the_four_remaining_orphans(self):
        # Asserted as a known list: the map's 8 orphans minus the 4
        # that became templates in the template-map round (paint-mv,
        # product-video, vox-explainer, raw_footage_topic_video).
        # If a template gains one, update this list deliberately —
        # never silently.
        self.assertEqual(set(md.UNUSED_MOTION_SKILLS), {
            "ai-presenter", "cartoon-channel", "nonstop_multipart_build",
            "synfig-animation",
        })

    def test_big_number_uses_are_the_map_uses(self):
        # Data-punch template: motion-reel-design + typography-design.
        keys = [s["key"] for s in md.skills_for_template("big-number")]
        self.assertEqual(keys, ["motion-reel-design", "typography-design"])
        self.assertNotIn("script-studio", keys)
        self.assertNotIn("caption-design", keys)

    def test_unknown_skill_key_fails_fast(self):
        with mock.patch.dict(md.TEMPLATE_SKILLS,
                             {"mindsetvibrations": [{"skill": "no-such-skill",
                                                     "role": "x"}]},
                             clear=False):
            with self.assertRaises(md.MotionDesignError) as ctx:
                md.skills_for_template("mindsetvibrations")
        self.assertIn("no-such-skill", str(ctx.exception))

    def test_load_playbooks_reads_shared_plus_studio(self):
        loaded = md.load_template_skill_playbooks("mindsetvibrations")
        self.assertEqual([s["key"] for s in loaded["shared"]],
                         SHARED_PIPELINE_KEYS)
        # mindsetvibrations' own skills are all pipeline stages, so the
        # deduped "template" group is empty — nothing loads twice.
        self.assertEqual(loaded["template"], [])
        self.assertEqual(loaded["studio"]["key"], "STUDIO.md")
        for entry in loaded["shared"]:
            self.assertGreater(entry["chars"], 100, entry["key"])
            self.assertTrue(entry["path"].endswith("SKILL.md"))
        self.assertGreater(loaded["studio"]["chars"], 100)

    def test_load_playbooks_dedupes_across_groups(self):
        # No skill key may appear in both groups, for ANY template.
        for tpl in md.list_motion_templates():
            loaded = md.load_template_skill_playbooks(tpl["key"])
            shared_keys = {e["key"] for e in loaded["shared"]}
            template_keys = {e["key"] for e in loaded["template"]}
            self.assertFalse(shared_keys & template_keys, tpl["key"])
            # Every own skill is accounted for: either loaded in the
            # shared group or in the template group.
            own = {s["key"] for s in tpl["skills"]}
            self.assertEqual(own, shared_keys & own | template_keys,
                             tpl["key"])

    def test_load_playbooks_fails_loudly_when_a_file_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(md, "SKILLS_DIR", Path(tmp)):
                with self.assertRaises(md.MotionDesignError) as ctx:
                    md.load_template_skill_playbooks("mindsetvibrations")
        # Fails loud, naming the missing skill — never a silent render.
        self.assertIn("missing", str(ctx.exception))

    def test_build_loads_skill_playbooks_into_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = md.build_motion_template_html("mindsetvibrations", tmp)
            loaded = result["skills_loaded"]
            self.assertEqual([s["key"] for s in loaded["shared"]],
                             SHARED_PIPELINE_KEYS)
            self.assertIn("caption-design",
                          [s["key"] for s in loaded["shared"]])
            self.assertEqual(loaded["template"], [])
            self.assertEqual(loaded["studio"]["key"], "STUDIO.md")

    def test_api_list_and_detail_return_skills(self):
        app = FastAPI()
        app.include_router(motion_router, prefix="/templates")
        with mock.patch(
                "backend.api.routes.motion.require_user",
                return_value={"id": 1, "email": "one@test.local"}):
            client = TestClient(app, raise_server_exceptions=False)
            try:
                res = client.get("/templates/motion")
                self.assertEqual(res.status_code, 200)
                data = res.json()
                self.assertEqual(
                    [s["key"] for s in data["shared_workflow_skills"]],
                    SHARED_PIPELINE_KEYS)
                by_key = {t["key"]: t for t in data["templates"]}
                mindset = by_key["mindsetvibrations"]
                self.assertEqual(
                    [s["key"] for s in mindset["skills"]],
                    ["motion-reel-design", "visual-design",
                     "caption-design", "animation-principles",
                     "excalidraw-studio"])
                self.assertTrue(all(not s["wired"] for s in mindset["skills"]))
                detail = client.get("/templates/motion/colored-pencil")
                self.assertEqual(detail.status_code, 200)
                detail_data = detail.json()
                self.assertEqual(
                    [s["key"] for s in
                     detail_data["shared_workflow_skills"]],
                    SHARED_PIPELINE_KEYS)
                genart = [s for s in detail_data["template"]["skills"]
                          if s["key"] == "genart-film"]
                self.assertEqual(len(genart), 1)
                self.assertTrue(genart[0]["wired"])
            finally:
                client.close()


class MotionRenderVisualsTests(unittest.TestCase):
    def test_render_build_only_with_visuals_stages_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            img = tmp / "pic.png"
            MotionCutoutTests._red_disc_image(img)
            result = md.render_motion_template(
                "mindsetvibrations", tmp, with_hyperframes=False,
                visuals={"pic": {"path": str(img), "kind": "image"}})
            self.assertIsNone(result["video_path"])
            self.assertIn("pic", result["staged_visuals"])
            staged = Path(result["staged_visuals"]["pic"]["path"])
            self.assertTrue(staged.is_file())
            self.assertEqual(staged.parent.name, "assets")


if __name__ == "__main__":
    unittest.main()
