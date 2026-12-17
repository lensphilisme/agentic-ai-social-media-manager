"""Acceptance-test fixes (2026-12-16): template rotation, honest CTA,
feed error copy, keyword readiness honesty."""
import unittest

from backend.orchestrator.adapt import pick_template
from backend.errors import safe_error_message


class TemplateRotationTests(unittest.TestCase):
    def test_multi_select_rotates_by_seed(self):
        prefs = ["quote", "bold_type", "minimal"]
        picks = {pick_template(form="quote_image", preferred_templates=prefs, seed=f"draft {i}") for i in range(30)}
        self.assertGreater(len(picks), 1)
        self.assertTrue(picks <= set(prefs))

    def test_single_select_and_default(self):
        self.assertEqual(pick_template(form="quote_image", preferred_templates=["bold_type"], seed="x"), "bold_type")
        self.assertEqual(pick_template(form="quote_image", preferred_templates=[]), "quote")
        self.assertEqual(pick_template(form="text", preferred_templates=["quote"]), "")


class ErrorCopyTests(unittest.TestCase):
    def test_raw_http_url_error_is_sanitized(self):
        msg = safe_error_message(
            "403 Client Error: Forbidden for url: https://example.com/feed.xml",
            "Could not fetch that feed.",
        )
        self.assertNotIn("example.com", msg)


if __name__ == "__main__":
    unittest.main()
