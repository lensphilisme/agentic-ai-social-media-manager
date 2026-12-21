"""Wave 68 input-validation + abuse fuzz.

Generic matrix: every JSON write endpoint from OpenAPI, each field
mutated to null / wrong type / oversized string / control chars /
deep nesting — never a 500. Targeted: raw-body abuse (5000-deep JSON,
NaN/Infinity literals, 10MB caption, 17MB body, 100k-item arrays),
stored-XSS/formula checks in JSON+HTML+CSV exports, SSRF spellings
(inet_aton forms, metadata host) in RSS/webhook/engagement/import
URLs, media-key traversal, upload type confusion, backup-import
bombs (wrong-typed sections, deep content_json poison rows, NaN
confidence, base64 media bomb, warning echo), and quota: invalid
generation requests create no reservation.

Found + fixed here: deep JSON 500'd in the validation error handler
(recursive _json_safe) and 422s echoed the whole input (10MB in ->
10MB out); import wrong-typed list fields TypeError'd to 500 and a
deep content_json / NaN confidence poisoned rows so later list/export
500'd; RSS accepted 127.1 / 0x7f.1 / NUL hosts / metadata.google
.internal as enabled sources; engagement platform/label stored 200k
chars; NUL/control chars stored in names (Postgres DataError);
import silently dropped keyword_actions/topic_sources sections.
"""
from __future__ import annotations

import base64
import copy
import json
import os
import unittest

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from sqlalchemy import text

from backend.tests.test_wave67_tenant_fuzz import TenantFuzzBase
from config.settings import settings

PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII=")


def _deep(depth):
    root = {}
    cur = root
    for _ in range(depth):
        cur["a"] = {}
        cur = cur["a"]
    return root


class FuzzBase(TenantFuzzBase):
    def setUp(self):
        original = settings.rate_limit_per_minute
        settings.rate_limit_per_minute = 1_000_000
        self.addCleanup(setattr, settings, "rate_limit_per_minute", original)
        super().setUp()

    def count(self, table):
        with self.sessions() as db:
            return db.execute(text(f"select count(*) from {table}")).scalar()


class GenericWriteMatrixTests(FuzzBase):
    SKIP = ("/internal/", "/cron", "data-deletion", "/publish", "/tick",
            "/generate", "/captions", "/manual", "/gateway", "/browser",
            "/vision", "/video", "/stability", "/images", "/content/",
            "/facebook", "oauth", "/auth/", "/send", "/reply", "/approve",
            "/reject", "/run", "/ingest", "/discover", "/test", "/probe",
            "/sync", "/refresh", "/fetch", "/import-opml", "/media-pools",
            "/upload", "/account/password", "/account/totp", "/clone",
            "/duplicate", "/orchestrator")
    PARAMS = {"agent_id": "100", "page_internal_id": "100", "post_id": "100",
              "comment_internal_id": "100", "competitor_id": "100",
              "draft_id": "100", "task_id": "100", "idea_id": "100",
              "series_id": "100", "topic_id": "100", "source_id": "100",
              "webhook_id": "100", "delivery_id": "100",
              "notification_id": "100", "key_id": "100", "invite_id": "100",
              "member_id": "3", "style_id": "100", "preset_id": "100",
              "job_id": "job-1", "request_id": "gw-1", "thread_id": "thread-1",
              "test_id": "100", "item_id": "100",
              "alert_id": "post:100:failed:1", "action_id": "100",
              "part_number": "1", "kind": "product", "niche": "food",
              "niche_id": "food", "key": "manual_uploads/user_1/MARK1.png",
              "template_id": "quote", "confirmation_code": "nope",
              "operation_name": "op1", "session_id": "x"}

    def test_every_write_endpoint_survives_field_mutations(self):
        spec = self.client.get("/openapi.json").json()
        schemas = spec.get("components", {}).get("schemas", {})

        def resolve(s):
            while isinstance(s, dict) and "$ref" in s:
                s = schemas.get(s["$ref"].split("/")[-1], {})
            return s if isinstance(s, dict) else {}

        def value(s, name=""):
            s = resolve(s)
            if "enum" in s:
                return s["enum"][0]
            if "anyOf" in s:
                for opt in s["anyOf"]:
                    if resolve(opt).get("type") != "null":
                        return value(opt, name)
                return None
            if "allOf" in s:
                return value(s["allOf"][0], name)
            kind = s.get("type")
            if kind == "object" or "properties" in s:
                return {k: value(v, k) for k, v in s.get("properties", {}).items()}
            if kind == "array":
                return [value(s.get("items", {}), name)]
            if kind == "integer":
                return 100 if "id" in name else 1
            if kind == "number":
                return 1.0
            if kind == "boolean":
                return True
            if s.get("format") == "date-time":
                return "2027-01-01T00:00:00Z"
            if s.get("format") == "date":
                return "2027-01-01"
            if "email" in name:
                return "a@example.test"
            if "url" in name:
                return "https://example.test/x"
            if "password" in name:
                return "Password123!"
            return "x"

        mutations = [("null", None), ("dict", {"x": 1}),
                     ("hugeint", 10 ** 30), ("bigstr", "A" * 50_000),
                     ("ctrl", "x\x00\x01\x1f\x7f<script>alert(1)</script>"),
                     ("deep", _deep(80)), ("bigarr", ["x"] * 5_000)]
        tested = 0
        for path, ops in sorted(spec["paths"].items()):
            if any(s in path for s in self.SKIP):
                continue
            for method, op in sorted(ops.items()):
                if method not in ("post", "put", "patch", "delete"):
                    continue
                content = op.get("requestBody", {}).get("content", {})
                if "application/json" not in content:
                    continue
                body = value(content["application/json"].get("schema", {}))
                if not isinstance(body, dict):
                    body = {}
                url = path
                for k, v in self.PARAMS.items():
                    url = url.replace("{" + k + "}", v)
                if "{" in url:
                    continue
                cases = []
                for field in body:
                    for label, mutated in mutations:
                        case = copy.deepcopy(body)
                        case[field] = mutated
                        cases.append((f"{field}={label}", case))
                cases += [("body-list", [1, 2]), ("body-str", "x"),
                          ("body-null", None)]
                for label, payload in cases:
                    response = self.client.request(
                        method.upper(), url, headers=self.h, json=payload)
                    tested += 1
                    self.assertLess(
                        response.status_code, 500,
                        f"{method.upper()} {path} {label} -> "
                        f"{response.status_code} {response.text[:200]}")
                    # Error responses must not echo the abusive input.
                    if response.status_code >= 400:
                        self.assertLess(len(response.text), 20_000,
                                        f"{method.upper()} {path} {label} echo")
        self.assertGreater(tested, 1_500)


class RawBodyTests(FuzzBase):
    def raw(self, url, content):
        return self.client.post(
            url, headers={**self.h, "Content-Type": "application/json"},
            content=content)

    def test_deep_json_is_clean_422_not_500(self):
        deep = b'{"name":' + b'{"a":' * 5000 + b'1' + b'}' * 5000 + b'}'
        response = self.raw("/agents", deep)
        self.assertEqual(response.status_code, 422)
        self.assertLess(len(response.text), 5_000)
        deep_extra = b'{"agent_id":100,"page_id":100,"content":"x","zzz":' \
            + b'{"a":' * 5000 + b'1' + b'}' * 5000 + b'}'
        self.assertLess(self.raw("/posts", deep_extra).status_code, 500)

    def test_non_finite_and_broken_json(self):
        for content in (
                b'{"agent_id":100,"page_id":100,"content":"x","scheduled_time":NaN}',
                b'{"agent_id":100,"page_id":100,"content":"x","scheduled_time":Infinity}',
                b'{"agent_id":100,"page_id":100,"content":"\xff\xfe"}',
                b'{not json', b'', b'{"agent_id":1e999}'):
            response = self.raw("/posts", content)
            self.assertIn(response.status_code, (400, 422), content[:40])

    def test_oversized_caption_and_body_and_arrays(self):
        before = self.count("posts")
        response = self.client.post(
            "/posts", headers=self.h,
            json={"agent_id": 100, "page_id": 100, "content": "A" * 10_000_000})
        self.assertEqual(response.status_code, 422)
        self.assertLess(len(response.text), 5_000)  # no 10MB echo
        response = self.client.post(
            "/posts", headers=self.h,
            json={"agent_id": 100, "page_id": 100, "content": "A" * 17_000_000})
        self.assertEqual(response.status_code, 413)
        response = self.client.post(
            "/topics/seed", headers=self.h,
            json={"agent_id": 100, "topics": [f"t{i}" for i in range(100_000)]})
        self.assertEqual(response.status_code, 422)
        self.assertLess(len(response.text), 20_000)
        self.assertEqual(self.count("posts"), before)

    def test_query_and_path_fuzz(self):
        for url in ("/agents/" + "9" * 30, "/posts?limit=-1", "/posts?limit=0",
                    "/posts?limit=" + "9" * 20, "/posts?offset=-5",
                    "/posts?limit=abc", "/search?q=" + "A" * 5000,
                    "/agents/-1", "/agents/0", "/posts/1.5"):
            response = self.client.get(url, headers=self.h)
            self.assertLess(response.status_code, 500, url)


class StoredInjectionTests(FuzzBase):
    def test_control_chars_rejected_no_partial_write(self):
        before = self.count("agents")
        for name in ("a\x00b", "a\x01b", "a\x7fb", "a\x0bb"):
            response = self.client.post(
                "/agents", headers=self.h,
                json={"user_id": 1, "page_ids": [100], "name": name})
            self.assertEqual(response.status_code, 422, repr(name))
        self.assertEqual(self.count("agents"), before)
        # Tab/newline in a caption stay legal.
        response = self.client.post(
            "/posts", headers=self.h,
            json={"agent_id": 100, "page_id": 100, "content": "a\tb\nc"})
        self.assertLess(response.status_code, 300)

    def test_script_name_escaped_in_html_and_formula_in_csv(self):
        self.client.patch("/agents/100", headers=self.h,
                          json={"name": "<script>alert(1)</script>"})
        self.client.post("/posts", headers=self.h, json={
            "agent_id": 100, "page_id": 100,
            "content": "=2+5+cmd|' /C calc'!A0"})
        export = self.client.get("/workspace/export", headers=self.h)
        self.assertEqual(export.status_code, 200)
        self.assertIn("application/json", export.headers["content-type"])
        self.assertEqual(export.headers.get("x-content-type-options"), "nosniff")
        weekly = self.client.get("/analytics/weekly-report/export", headers=self.h)
        self.assertEqual(weekly.status_code, 200)
        self.assertNotIn("<script>alert(1)</script>", weekly.text)
        csv_export = self.client.get("/operations/export.csv", headers=self.h)
        self.assertEqual(csv_export.status_code, 200)
        self.assertNotIn(",=2+5", csv_export.text)
        self.assertNotIn("\n=2+5", csv_export.text)


class SsrfTests(FuzzBase):
    BAD_URLS = ("https://127.1/feed", "https://0x7f.1/feed",
                "https://0177.0.0.1/feed", "https://2130706433./feed",
                "https://2852039166/latest/meta-data",
                "https://metadata.google.internal/",
                "https://sub.localhost/feed", "https://host.internal/feed",
                "https://exam\x00ple.com/feed", "https://example.com\\@127.0.0.1/feed",
                "https://[::ffff:169.254.169.254]/feed")

    def test_rss_sources_reject_ssrf_spellings(self):
        before = self.count("topic_sources")
        for url in self.BAD_URLS:
            response = self.client.post(
                "/topics/sources", headers=self.h,
                json={"agent_id": 100, "kind": "rss", "config": {"url": url}})
            self.assertIn(response.status_code, (400, 422), url)
        self.assertEqual(self.count("topic_sources"), before)

    def test_engagement_and_webhook_reject_ssrf_spellings(self):
        before = self.count("engagement_tasks")
        for url in self.BAD_URLS:
            response = self.client.post(
                "/engagement/tasks", headers=self.h, json={
                    "user_id": 1, "agent_id": 100, "action_type": "like",
                    "target_url": url})
            self.assertEqual(response.status_code, 422, url)
        self.assertEqual(self.count("engagement_tasks"), before)
        for url in ("https://2130706433/hook", "https://127.1/hook",
                    "https://[::ffff:127.0.0.1]/hook"):
            response = self.client.post(
                "/notifications/webhooks", headers=self.h,
                json={"url": url, "event_types": ["post.published"]})
            self.assertIn(response.status_code, (400, 422), url)

    def test_opml_entity_bomb_and_private_feed(self):
        laughs = ('<?xml version="1.0"?><!DOCTYPE lolz ['
                  '<!ENTITY lol "lollollollollollollollollollol">'
                  '<!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">'
                  ']><opml><body><outline xmlUrl="https://example.com/&lol2;"/>'
                  '</body></opml>')
        response = self.client.post(
            "/topics/sources/import-opml", headers=self.h,
            json={"agent_id": 100, "opml": laughs})
        self.assertIn(response.status_code, (400, 422))
        before = self.count("topic_sources")
        response = self.client.post(
            "/topics/sources/import-opml", headers=self.h, json={
                "agent_id": 100,
                "opml": '<opml><body><outline xmlUrl="http://127.1/feed"/>'
                        '</body></opml>'})
        self.assertLess(response.status_code, 500)
        self.assertEqual(self.count("topic_sources"), before)


class MediaTraversalTests(FuzzBase):
    def test_traversal_keys_never_serve_other_tenant(self):
        for key in ("../user_2/MARK2.png",
                    "manual_uploads/user_1/../../user_2/MARK2.png",
                    "%2e%2e%2fuser_2%2fMARK2.png",
                    "manual_uploads/user_1/%2e%2e/%2e%2e/user_2/MARK2.png",
                    "manual_uploads/user_1/..\\..\\user_2\\MARK2.png",
                    "/etc/passwd", "manual_uploads/user_2/MARK2.png"):
            response = self.client.get("/media-files/" + key, headers=self.h)
            self.assertIn(response.status_code, (400, 401, 403, 404), key)
            self.assertNotIn("img2", response.text)

    def test_upload_type_confusion_and_traversal_filename(self):
        for filename, data, ctype in (
                ("../../evil.png", b"not an image", "image/png"),
                ("x.png.zip", b"PK\x03\x04" + b"0" * 100, "application/zip"),
                ("x.svg", b"<svg onload=alert(1)>", "image/svg+xml"),
                ("x.html", b"<script>alert(1)</script>", "text/html"),
                ("x.png", b"<script>alert(1)</script>", "image/png")):
            response = self.client.post(
                "/media-pools/product", headers=self.h,
                files={"file": (filename, data, ctype)})
            self.assertIn(response.status_code, (400, 413, 415, 422), filename)
        response = self.client.post(
            "/media-pools/product", headers=self.h,
            files={"file": ("../../evil.png", PNG_1X1, "image/png")})
        self.assertLess(response.status_code, 500)
        if response.status_code < 300:
            self.assertNotIn("..", response.text)
            self.assertNotIn("user_2", response.text)


class ImportBombTests(FuzzBase):
    BASE = {"schema_version": 1, "agents": []}

    def import_(self, payload):
        return self.client.post("/workspace/import", headers=self.h, json=payload)

    def test_wrong_typed_sections_skip_not_500(self):
        for field in ("page_refs", "page_ids", "preferred_templates"):
            response = self.import_({**self.BASE, "agents": [
                {"name": "N", "page_ids": [100], field: 5}]})
            self.assertEqual(response.status_code, 200, field)
            self.assertEqual(response.json()["agents_created"], 0)
        response = self.import_({**self.BASE, "agents": [{"name": "x"}] * 100_000})
        self.assertEqual(response.status_code, 400)

    def test_deep_content_json_cannot_poison_posts(self):
        response = self.import_({
            **self.BASE, "agents": [{"id": 8, "name": "AgentMARK1",
                                     "page_ids": [100]}],
            "restore_posts": True,
            "posts": [{"id": 3, "agent_id": 8, "content": "deep",
                       "content_json": _deep(300)}]})
        self.assertIn(response.status_code, (400, 422))
        self.assertEqual(self.client.get("/posts", headers=self.h).status_code, 200)
        # Moderately deep (under the request guard, over the store cap):
        # imported with content_json dropped, list/export stay healthy.
        response = self.import_({
            **self.BASE, "agents": [{"id": 8, "name": "AgentMARK1",
                                     "page_ids": [100]}],
            "restore_posts": True,
            "posts": [{"id": 4, "agent_id": 8, "content": "deepish",
                       "content_json": _deep(40)}]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/posts", headers=self.h).status_code, 200)
        self.assertEqual(
            self.client.get("/workspace/export", headers=self.h).status_code, 200)

    def test_nan_confidence_and_huge_like_count(self):
        payload = json.dumps({
            **self.BASE, "agents": [{"id": 8, "name": "AgentMARK1",
                                     "page_ids": [100]}],
            "restore_posts": True,
            "posts": [{"id": 5, "agent_id": 8, "content": "hi"}],
            "comments": [{"post_id": 5, "comment_id": "c1", "content": "x",
                          "like_count": 10 ** 30}]})
        response = self.client.post(
            "/workspace/import",
            headers={**self.h, "Content-Type": "application/json"},
            content=payload)
        self.assertEqual(response.status_code, 200)
        with self.sessions() as db:
            row = db.execute(text(
                "select like_count from comments where comment_id='c1'")).scalar()
        self.assertEqual(row, 0)
        nan_payload = payload.replace('"like_count": 1000000000000000000000000000000',
                                      '"classification_confidence": NaN')
        response = self.client.post(
            "/workspace/import",
            headers={**self.h, "Content-Type": "application/json"},
            content=nan_payload)
        self.assertIn(response.status_code, (400, 422))

    def test_ssrf_topic_source_skipped_legit_source_restored(self):
        response = self.import_({
            **self.BASE, "agents": [{"id": 7, "name": "AgentMARK1",
                                     "page_ids": [100]}],
            "topic_sources": [
                {"agent_id": 7, "kind": "rss", "enabled": True,
                 "config": {"url": "http://169.254.169.254/latest/meta-data/"}},
                {"agent_id": 7, "kind": "rss", "enabled": True,
                 "config": {"url": "https://example.com/feed.xml"}}]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["topic_sources_created"], 1)
        with self.sessions() as db:
            urls = [r[0] for r in db.execute(text(
                "select config from topic_sources where agent_id=100")).all()]
        self.assertNotIn("169.254", json.dumps(urls, default=str))

    def test_media_bomb_traversal_and_warning_echo(self):
        response = self.import_({**self.BASE, "media": [{
            "key": "user_1/big.png",
            "data_b64": base64.b64encode(b"A" * 8_000_000).decode()}]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["media_restored"], 0)
        response = self.import_({**self.BASE, "media": [{
            "key": "manual_uploads/user_9/../../user_2/evil.png",
            "data_b64": base64.b64encode(PNG_1X1).decode()}]})
        self.assertEqual(response.status_code, 200)
        with self.sessions() as db:
            keys = [r[0] for r in db.execute(text(
                "select key from media_blobs")).all()]
        for key in keys:
            # Remapped into the importer's namespace; a leftover
            # "user_2" path segment deeper in the key is inert.
            self.assertTrue(key.startswith("manual_uploads/user_1/"), key)
            self.assertNotIn("..", key)
        response = self.import_({**self.BASE, "settings": {
            "timezone": "Z" * 200_000, "ai_provider": "P" * 200_000}})
        self.assertEqual(response.status_code, 200)
        self.assertLess(len(response.text), 5_000)


class QuotaAndCapsTests(FuzzBase):
    def test_invalid_generation_requests_charge_no_quota(self):
        # Net charge = unrefunded reservations (a reserve-then-refund
        # on the captions path is not a charge).
        def unrefunded():
            with self.sessions() as db:
                return db.execute(text(
                    "select count(*) from generation_reservations "
                    "where refunded_at is null")).scalar()

        before = unrefunded()
        for url, payload in (
                ("/manual/ai-video", {"agent_id": "x", "prompt": "A" * 500_000}),
                ("/captions/transcribe", {"agent_id": None, "source_url": 5}),
                ("/gateway/media", {"kind": "image", "prompt": "A" * 500_000}),
                ("/content/generate", {"agent_id": 100, "topic": "A" * 500_000})):
            response = self.client.post(url, headers=self.h, json=payload)
            self.assertGreaterEqual(response.status_code, 400, url)
            self.assertLess(response.status_code, 500, url)
        self.assertEqual(unrefunded(), before)

    def test_engagement_oversized_fields_rejected(self):
        before = self.count("engagement_tasks")
        response = self.client.post("/engagement/tasks", headers=self.h, json={
            "user_id": 1, "agent_id": 100, "platform": "P" * 200_000,
            "action_type": "like", "target_url": "https://example.test/x",
            "target_label": "L" * 200_000})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.count("engagement_tasks"), before)

    def test_deep_schedule_rejected(self):
        response = self.client.post(
            "/influencers/100/schedule", headers=self.h,
            json={"posting_schedule": _deep(80)})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            self.client.get("/agents/100", headers=self.h).status_code, 200)


class UnitGuardTests(unittest.TestCase):
    def test_url_validators(self):
        from backend.topics.urls import FeedUrlError, normalize_feed_url
        from backend.validation import validate_http_url

        for url in SsrfTests.BAD_URLS:
            with self.assertRaises(ValueError, msg=url):
                validate_http_url(url)
            with self.assertRaises(FeedUrlError, msg=url):
                normalize_feed_url(url)
        self.assertEqual(validate_http_url("https://example.com/x"),
                         "https://example.com/x")
        self.assertEqual(validate_http_url("https://8.8.8.8/x"),
                         "https://8.8.8.8/x")
        self.assertEqual(normalize_feed_url("example.com/feed.xml"),
                         "https://example.com/feed.xml")

    def test_abuse_scan_is_iterative(self):
        from backend.validation import check_input_abuse

        with self.assertRaises(ValueError):
            check_input_abuse(_deep(5000))  # no RecursionError
        with self.assertRaises(ValueError):
            check_input_abuse({"x": float("nan")})
        check_input_abuse({"x": "tab\tnewline\nok", "n": [1, 2.5, None]})


if __name__ == "__main__":
    unittest.main()
