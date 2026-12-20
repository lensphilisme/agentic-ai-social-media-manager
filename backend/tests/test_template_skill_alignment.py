"""Template x skill alignment (audit 2026-12-20).

Every picker template (quote 28, carousel 3, video 6, motion 12,
story 5) must resolve its skill, carry honest autonomous badge data,
and -- where checkable -- have pipeline settings that match its
declared grammar. Motion skill references must exist on disk with no
orphan references; unused skills are declared, not accidental.
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/test_alignment.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class CatalogAlignmentTests(unittest.TestCase):
    def test_family_counts(self):
        from backend.template_catalog import picker_families

        counts = {f["id"]: len(f["templates"]) for f in picker_families()}
        self.assertEqual(
            counts,
            {"quote": 28, "carousel": 3, "video": 6, "motion": 12,
             "story": 5},
        )

    def test_every_template_has_skill_and_badge(self):
        from backend.skill_injection import resolve_skill
        from backend.template_catalog import picker_families

        for fam in picker_families():
            for t in fam["templates"]:
                block = resolve_skill(template_id=t["id"], family=fam["id"])
                self.assertTrue(block.text.strip(), t["id"])
                self.assertEqual(block.family, fam["id"], t["id"])
                self.assertIn("autonomous", t, t["id"])
                self.assertIn("autonomous_mode", t, t["id"])
                if t["autonomous"]:
                    self.assertTrue(t["autonomous_note"], t["id"])
                else:
                    # Needs-upload must say why.
                    self.assertTrue(t["autonomous_note"], t["id"])
                    self.assertTrue(t["pool_kind"], t["id"])

    def test_carousel_slides_are_not_standalone_quotes(self):
        from backend.orchestrator.adapt import TEMPLATE_FORMS, pick_template

        for tid in ("carousel_cover", "carousel_body", "carousel_end"):
            self.assertEqual(TEMPLATE_FORMS[tid], "carousel")
        picked = pick_template(
            form="quote_image",
            preferred_templates=["carousel_cover"], seed="x")
        self.assertNotEqual(picked, "carousel_cover")

    def test_legacy_ids_have_forms(self):
        from backend.orchestrator.adapt import TEMPLATE_FORMS
        from backend.template_catalog import picker_families

        for fam in picker_families():
            if fam["id"] in ("quote", "story"):
                for t in fam["templates"]:
                    self.assertIn(t["id"], TEMPLATE_FORMS, t["id"])


class VideoPipelineAlignmentTests(unittest.TestCase):
    def test_caption_size_matches_grammar(self):
        from backend.captions.ass_templates import TEMPLATES as CAP
        from backend.video_pipeline.video_templates import VIDEO_TEMPLATES

        for key, tpl in VIDEO_TEMPLATES.items():
            cap = CAP[tpl.pipeline.caption_template]
            self.assertAlmostEqual(
                cap.size_ratio * 100, tpl.visual_grammar.text_size_pct,
                delta=0.05, msg=key)
            self.assertEqual(
                tpl.visual_grammar.caption_template,
                tpl.pipeline.caption_template, key)
            if tpl.visual_grammar.title_size_pct is not None:
                secondary = CAP[tpl.pipeline.secondary_caption_template]
                self.assertAlmostEqual(
                    secondary.size_ratio * 100,
                    tpl.visual_grammar.title_size_pct, delta=0.05, msg=key)

    def test_music_matches_grammar(self):
        from backend.video_pipeline.video_templates import VIDEO_TEMPLATES

        for key, tpl in VIDEO_TEMPLATES.items():
            bgm = tpl.pipeline.mpt_overrides.get("bgm_volume", 0.2)
            sound = tpl.visual_grammar.sound.lower()
            if "no music" in sound:
                self.assertEqual(bgm, 0.0, key)
            if "near-silent" in sound:
                self.assertLessEqual(bgm, 0.05, key)
            if "18–20 db" in sound:
                # 18-20 dB under = linear 0.10-0.13.
                self.assertTrue(0.09 <= bgm <= 0.13, key)

    def test_caption_accents_match_grammar(self):
        from backend.captions.ass_templates import TEMPLATES as CAP
        from backend.video_pipeline.video_templates import VIDEO_TEMPLATES

        # Storyteller key word is orange; Faceless highlight is
        # yellow/pink/none (never green); What-If has no coloured
        # keyword; Finance has exactly one highlight word.
        self.assertEqual(
            CAP[VIDEO_TEMPLATES["story-style"].pipeline
                .caption_template].accent, "#FF7A00")
        self.assertNotEqual(
            CAP[VIDEO_TEMPLATES["crayo-style"].pipeline
                .caption_template].accent, "#31E981")
        self.assertIsNone(
            CAP[VIDEO_TEMPLATES["zack-d-style"].pipeline
                .caption_template].accent)
        finance = CAP[VIDEO_TEMPLATES["finance-authority-style"]
                      .pipeline.caption_template]
        self.assertEqual(finance.accent_mode, "keyword")
        self.assertTrue(finance.bold)

    def test_motivation_yellow_is_money_only(self):
        from backend.captions.ass_templates import TEMPLATES as CAP

        tpl = CAP["hormozi_observed"]
        self.assertEqual(tpl.accent_mode, "money_only")
        self.assertGreater(tpl.shadow, 0)  # heavy drop shadow

    def test_pipeline_fields_are_known(self):
        from backend.video_pipeline.moneyprinter_config import (
            BPM_BY_CATEGORY, HOLD_TABLE)
        from backend.video_pipeline.video_templates import (
            PACING_NICHES, VIDEO_TEMPLATES, validate_video_template)

        for key, tpl in VIDEO_TEMPLATES.items():
            self.assertEqual(validate_video_template(tpl), [], key)
            self.assertIn(tpl.pipeline.pacing_niche, PACING_NICHES)
            self.assertIn(tpl.pipeline.bpm_category, BPM_BY_CATEGORY)
            self.assertIn(tpl.pipeline.hold_kind, HOLD_TABLE)
            self.assertEqual(
                tpl.pipeline.mpt_overrides.get("video_transition_mode"),
                None, f"{key}: grammar transitions are hard cuts")


class MotionSkillAlignmentTests(unittest.TestCase):
    def test_no_orphan_references(self):
        from backend.video_pipeline.motion_design import (
            SHARED_WORKFLOW_SKILLS, TEMPLATE_SKILLS, UNUSED_MOTION_SKILLS)

        skills_dir = ROOT / "motion-design" / "skills"
        on_disk = {p.name for p in skills_dir.iterdir() if p.is_dir()}
        referenced = set()
        for entries in TEMPLATE_SKILLS.values():
            referenced |= {e["skill"] for e in entries}
        referenced |= {e["skill"] for e in SHARED_WORKFLOW_SKILLS}
        # Every reference exists on disk with a SKILL.md.
        for skill in referenced:
            self.assertIn(skill, on_disk, skill)
            self.assertTrue((skills_dir / skill / "SKILL.md").is_file())
        # Every skill on disk is referenced, declared unused, or the
        # route-3d-motifs library entry -- no accidental orphans.
        accounted = referenced | set(UNUSED_MOTION_SKILLS) | {
            "route-3d-motifs"}
        self.assertEqual(on_disk - accounted, set())

    def test_every_motion_template_has_own_skills(self):
        from backend.template_catalog import picker_families
        from backend.video_pipeline.motion_design import TEMPLATE_SKILLS

        motion = next(f for f in picker_families() if f["id"] == "motion")
        self.assertEqual(
            {t["id"] for t in motion["templates"]}, set(TEMPLATE_SKILLS))
        for key, entries in TEMPLATE_SKILLS.items():
            self.assertTrue(entries, key)

    def test_music_off_templates(self):
        from backend.skill_injection import resolve_skill
        from backend.video_pipeline.motion_design import (
            MUSIC_OFF_TEMPLATES, plan_autonomous_script)

        self.assertEqual(
            MUSIC_OFF_TEMPLATES, frozenset({"paint-mv", "vox-explainer"}))
        for key in MUSIC_OFF_TEMPLATES:
            block = resolve_skill(template_id=key)
            self.assertIn("Music is OFF", block.text, key)
            spec = plan_autonomous_script(
                key, ["One clear idea lands here today."])
            self.assertIs(spec["music"], False, key)

    def test_pool_templates_badge_needs_upload(self):
        from backend.template_catalog import picker_families

        motion = next(f for f in picker_families() if f["id"] == "motion")
        by_id = {t["id"]: t for t in motion["templates"]}
        for key in ("product-video", "raw_footage_topic_video"):
            self.assertFalse(by_id[key]["autonomous"], key)
            self.assertIn("uploaded", by_id[key]["autonomous_note"])
        ready = picker_families({"product": 3, "footage": 2})
        motion = next(f for f in ready if f["id"] == "motion")
        by_id = {t["id"]: t for t in motion["templates"]}
        for key in ("product-video", "raw_footage_topic_video"):
            self.assertTrue(by_id[key]["autonomous"], key)


class GatewaySkillAlignmentTests(unittest.TestCase):
    def test_gateway_purpose_and_family_govern(self):
        from backend.gateway.service import _inject_skill

        prompt, params = _inject_skill(
            "text", {"system_prompt": "Write."}, {"purpose": "carousel"})
        self.assertIn("Carousel drafting", prompt["system_prompt"])
        self.assertEqual(params["skill_id"], "carousel")
        prompt, params = _inject_skill(
            "image", {"prompt": "Draw."}, {"family": "quote"})
        self.assertIn("[[SKILL:quote@", prompt["prompt"])

    def test_gateway_label_purpose_falls_to_kind_skill(self):
        from backend.gateway.service import _inject_skill

        prompt, params = _inject_skill(
            "image", {"prompt": "Draw."},
            {"purpose": "video_scene_visual",
             "template_key": "zack-d-style"})
        self.assertIn("What-If", prompt["prompt"])
        self.assertEqual(params["skill_id"], "video:zack-d-style")
        prompt, params = _inject_skill(
            "image", {"prompt": "Draw."},
            {"purpose": "video_scene_visual"})
        self.assertEqual(params["skill_id"], "image")


if __name__ == "__main__":
    unittest.main()
