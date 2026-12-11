"""Media ownership gate tests (unittest, no DB needed for user paths).

P2 fix: ``check_media_owner`` only knew ``user_<id>/misc/`` and
``agent_<id>/`` paths, so every user-owned file under ``manual_uploads/``
(template renders, uploads, carousel slides) and ``screenshots/user_<id>/``
(screenshot-repost captures) 404'd when previewed — all 9 carousel slide
previews in Manual Studio were broken images. The gate now also accepts
those two user-owned prefixes, with the id in the path required to equal
the requesting user (same strength as the misc rule).
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest

from fastapi import HTTPException

from backend.security.media import check_media_owner


class MediaOwnerTests(unittest.TestCase):
    def assert_allowed(self, key, user_id):
        # Returns None (no raise) when the owner matches.
        self.assertIsNone(check_media_owner(None, key, user_id))

    def assert_denied(self, key, user_id):
        with self.assertRaises(HTTPException) as ctx:
            check_media_owner(None, key, user_id)
        self.assertEqual(ctx.exception.status_code, 404)

    def test_misc_still_allowed(self):
        self.assert_allowed("user_1/misc/abc.png", 1)
        self.assert_denied("user_1/misc/abc.png", 2)

    def test_manual_uploads_allowed_for_owner(self):
        self.assert_allowed("manual_uploads/user_1/carousel-abc123/slide-01-cover.png", 1)
        self.assert_allowed("manual_uploads/user_1/abc123-quote.png", 1)
        self.assert_denied("manual_uploads/user_1/carousel-abc123/slide-01-cover.png", 2)

    def test_screenshots_user_allowed_for_owner(self):
        self.assert_allowed("screenshots/user_1/abc123.png", 1)
        self.assert_denied("screenshots/user_1/abc123.png", 2)

    def test_none_key_denied(self):
        self.assert_denied(None, 1)

    def test_unknown_paths_denied(self):
        self.assert_denied("someone_else/file.png", 1)
        self.assert_denied("manual_uploads/user_2/file.png", 1)
        self.assert_denied("manual_uploads/file.png", 1)


if __name__ == "__main__":
    unittest.main()
