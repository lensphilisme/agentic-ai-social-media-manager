"""P4 niche bank tests (unittest, in-memory SQLite).

Covers: the bank loads (25+ niches) with every required field valid
(caption key + hook style are real code keys); the 9 P3 pacing seeds
match the bank exactly; no music / Creole / Spanish niche exists;
GET /niches (+ ?q= search) and GET /niches/{id} (404 unknown, 401
unauthenticated); creating an influencer with a bank niche stores it
and get_pacing returns that niche's values (and CaptionStyle.for_niche
follows); creating with no niche leaves it empty with global
defaults; a custom (unresearched) niche stores as-is with defaults;
bank/seed/pacing-table consistency (drift reported, never silently
overwritten).
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401  (register all models)
from backend.api.routes.influencers import router as influencers_router
from backend.api.routes.niches import router as niches_router
from backend.captions.models import CaptionStyle
from backend.models.agent import Agent
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.niche_pacing import NichePacing
from backend.models.page import Page
from backend.models.user import User
from backend.niches.bank import (
    check_bank_vs_seeds,
    check_pacing_table_drift,
    ensure_bank_pacing,
    get_niche,
    load_bank,
    reconcile_pacing_table,
)
from backend.orchestrator.pacing import (
    GLOBAL_DEFAULTS,
    SEEDS,
    get_pacing,
    seed_pacing_table,
)
from backend.security.auth import require_user, token_digest

PACING_FIELDS = (
    "payoff_interval_s", "chapter_rhythm_s",
    "caption_template_key", "hook_style",
)


class NicheBankTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        with self.sessions() as db:
            db.add(User(id=1, email="one@test.local", password="x", plan="admin"))
            db.flush()
            db.add(Page(id=1, user_id=1, platform="facebook", page_id="one",
                        access_token="tok", page_name="Anna FB"))
            db.add(AuthSession(
                token_hash=token_digest("one-token"), user_id=1,
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ))
            db.commit()
        self.patches = [patch("backend.db.session.SessionLocal", self.sessions)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.engine.dispose()
        self.tmp.cleanup()

    def api_client(self):
        app = FastAPI()
        app.include_router(
            influencers_router, prefix="/influencers",
            dependencies=[Depends(require_user)],
        )
        app.include_router(
            niches_router, prefix="/niches",
            dependencies=[Depends(require_user)],
        )
        client = TestClient(app)
        client.headers["Authorization"] = "Bearer one-token"
        return client

    # -- bank contents -------------------------------------------------
    def test_bank_loads_with_25_plus_niches(self):
        bank = load_bank()
        self.assertGreaterEqual(len(bank), 25)
        ids = [r["id"] for r in bank]
        self.assertEqual(len(ids), len(set(ids)))

    def test_every_niche_has_all_required_fields_and_valid_keys(self):
        from backend.captions.ass_templates import TEMPLATES
        from backend.niches.bank import REQUIRED_FIELDS, VALID_FORMATS
        from backend.orchestrator.carousel_hooks import HOOK_FORMULAS

        for row in load_bank():
            for field in REQUIRED_FIELDS:
                self.assertIn(field, row, row.get("id"))
                self.assertNotEqual(row[field], "", row.get("id"))
            self.assertIn(row["caption_template_key"], TEMPLATES, row["id"])
            self.assertIn(row["hook_style"], HOOK_FORMULAS, row["id"])
            self.assertTrue(set(row["formats"]) <= VALID_FORMATS, row["id"])
            self.assertIn(row["difficulty"], {"easy", "medium", "hard"}, row["id"])
            self.assertGreater(float(row["payoff_interval_s"]), 0, row["id"])
            self.assertGreater(float(row["chapter_rhythm_s"]), 0, row["id"])

    def test_nine_p3_seeds_match_bank_exactly(self):
        bank = {r["id"]: r for r in load_bank()}
        self.assertEqual(len(SEEDS), 9)
        for seed in SEEDS:
            row = bank[seed["niche"]]
            for field in PACING_FIELDS:
                self.assertEqual(row[field], seed[field], (seed["niche"], field))
        self.assertEqual(check_bank_vs_seeds(), [])

    def test_no_music_creole_or_spanish_niche(self):
        for row in load_bank():
            hay = (row["id"] + " " + row["name"]).lower()
            for banned in ("music", "creole", "spanish", "kreyol"):
                self.assertNotIn(banned, hay, row["id"])
            self.assertNotIn(row["id"], {"music", "creole", "spanish"})

    def test_bank_csv_matches_bank_json(self):
        import csv
        import json
        from pathlib import Path

        root = Path(__file__).resolve().parents[2]
        with open(root / "data" / "niches" / "bank.csv") as fh:
            rows = list(csv.DictReader(fh))
        bank = load_bank()
        self.assertEqual(len(rows), len(bank))
        self.assertEqual([r["id"] for r in rows], [r["id"] for r in bank])

    # -- API -----------------------------------------------------------
    def test_get_niches_returns_bank_and_search_filters(self):
        client = self.api_client()
        resp = client.get("/niches")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertGreaterEqual(data["count"], 25)
        self.assertEqual(data["defaults"]["payoff_interval_s"], 5.0)
        ids = [n["id"] for n in data["niches"]]
        self.assertIn("science", ids)
        self.assertIn("documentary", ids)
        resp = client.get("/niches", params={"q": "rabbit"})
        self.assertEqual(resp.status_code, 200)
        got = [n["id"] for n in resp.json()["niches"]]
        self.assertEqual(got, ["mystery"])
        # Search also matches description text: "true crime" hits the
        # true-crime niche and sports ("sports as true crime ...").
        resp = client.get("/niches", params={"q": "true crime"})
        self.assertEqual(
            [n["id"] for n in resp.json()["niches"]], ["true-crime", "sports"]
        )
        resp = client.get("/niches", params={"q": "zzz-no-such-niche"})
        self.assertEqual(resp.json()["niches"], [])

    def test_get_niche_single_and_404(self):
        client = self.api_client()
        resp = client.get("/niches/science")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["id"], "science")
        self.assertEqual(resp.json()["pacing"]["payoff_interval_s"], 180.0)
        self.assertEqual(resp.json()["pacing"]["caption_template_key"], "karaoke_fill")
        self.assertEqual(client.get("/niches/nope-not-a-niche").status_code, 404)

    def test_niches_routes_require_auth(self):
        client = self.api_client()
        client.headers.pop("Authorization", None)
        self.assertEqual(client.get("/niches").status_code, 401)
        self.assertEqual(client.get("/niches/science").status_code, 401)

    # -- creation wiring ------------------------------------------------
    def _create(self, client, **overrides):
        payload = {
            "user_id": 1, "name": "Anna", "page_ids": [1],
            "posting_frequency": 1,
        }
        payload.update(overrides)
        return client.post("/influencers", json=payload)

    def test_create_with_bank_niche_stores_it_and_pacing_follows(self):
        client = self.api_client()
        resp = self._create(client, niche="science")
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json()["niche"], "science")
        with self.sessions() as db:
            agent = db.get(Agent, resp.json()["id"])
            self.assertEqual(agent.niche, "science")
            pacing = get_pacing(db, agent.niche)
            self.assertEqual(pacing["payoff_interval_s"], 180.0)
            self.assertEqual(pacing["chapter_rhythm_s"], 300.0)
            self.assertEqual(pacing["caption_template_key"], "karaoke_fill")
            self.assertEqual(pacing["hook_style"], "question")
            # Caption template default follows the stored niche too.
            self.assertEqual(
                CaptionStyle.for_niche(db, agent.niche).template_key, "karaoke_fill"
            )

    def test_create_with_no_niche_leaves_it_empty_with_defaults(self):
        client = self.api_client()
        resp = self._create(client)
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json()["niche"], "")
        with self.sessions() as db:
            agent = db.get(Agent, resp.json()["id"])
            self.assertEqual(agent.niche, "")
            pacing = get_pacing(db, agent.niche)
            for field in PACING_FIELDS:
                self.assertEqual(pacing[field], GLOBAL_DEFAULTS[field], field)
            self.assertEqual(pacing["source"], "default")

    def test_create_with_custom_niche_stores_it_with_defaults(self):
        client = self.api_client()
        resp = self._create(client, niche="space news")
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json()["niche"], "space news")
        with self.sessions() as db:
            agent = db.get(Agent, resp.json()["id"])
            self.assertEqual(agent.niche, "space news")
            pacing = get_pacing(db, agent.niche)
            self.assertEqual(pacing["source"], "default")
            self.assertEqual(pacing["payoff_interval_s"], 5.0)
            self.assertIsNone(get_niche("space news"))

    # -- consistency ----------------------------------------------------
    def test_ensure_bank_pacing_seeds_non_default_rows_only(self):
        with self.sessions() as db:
            seed_pacing_table(db)
            seeded = ensure_bank_pacing(db)
            # Every niche except "general" differs from the global
            # defaults on at least one pacing field (payoff/chapter/
            # template/hook), so every niche except "general" gets a
            # row; "general" IS the defaults and needs no row.
            self.assertIn("science", seeded)
            self.assertIn("compilations", seeded)
            self.assertIn("food", seeded)  # clean_lower + save_promise != defaults
            self.assertNotIn("general", seeded)
            # 34 bank niches - 9 already seeded by seed_pacing_table
            # (incl. "general", which IS the defaults) = 25 new rows.
            self.assertEqual(len(seeded), 25)
            self.assertEqual(ensure_bank_pacing(db), [])  # idempotent
            self.assertEqual(
                get_pacing(db, "science")["payoff_interval_s"], 180.0
            )

    def test_search_bank_rows_carry_plain_caption_labels(self):
        # The API exposes caption_label in plain words alongside the key,
        # so no frontend ever renders a P0 caption key.
        from backend.niches.bank import caption_label, search_bank

        for row in search_bank(None):
            with self.subTest(niche=row["id"]):
                label = row["caption_label"]
                self.assertNotIn("hormozi", label.lower())
                self.assertEqual(label, caption_label(row["caption_template_key"]))
        motivation = [r for r in search_bank("motivation") if r["id"] == "motivation"]
        self.assertEqual(len(motivation), 1)
        self.assertEqual(motivation[0]["caption_label"], "bold captions")

    def test_influencer_form_has_no_caption_key_strings(self):
        # The niche picker renders caption_label, never a P0 key.
        path = (
            Path(__file__).resolve().parents[2]
            / "frontend" / "web" / "src" / "components" / "InfluencerForm.tsx"
        )
        self.assertTrue(path.is_file(), f"missing {path}")
        self.assertNotIn("hormozi", path.read_text(encoding="utf-8").lower())

    def test_reconcile_pacing_table_fixes_drift_explicitly(self):
        # The bank is the researched value: a stored row that drifts from
        # it (science payoff 42.0 vs the bank's 180.0) is fixed by an
        # explicit reconcile call — never by re-seeding, never at startup.
        with self.sessions() as db:
            ensure_bank_pacing(db)
            row = db.query(NichePacing).filter_by(niche="science").one()
            row.payoff_interval_s = 42.0
            db.commit()
            self.assertTrue(check_pacing_table_drift(db))
            fixed = reconcile_pacing_table(db)
            self.assertEqual([f["niche"] for f in fixed], ["science"])
            self.assertIn("payoff_interval_s", fixed[0]["changed"])
            self.assertEqual(
                db.query(NichePacing).filter_by(niche="science").one().payoff_interval_s,
                180.0,
            )
            self.assertEqual(check_pacing_table_drift(db), [])
            # Reconcile is a no-op when the table already matches.
            self.assertEqual(reconcile_pacing_table(db), [])

    def test_pacing_table_drift_is_reported_never_overwritten(self):
        with self.sessions() as db:
            ensure_bank_pacing(db)
            row = db.query(NichePacing).filter_by(niche="science").one()
            row.payoff_interval_s = 42.0  # a manual/measured tune
            db.commit()
            drift = check_pacing_table_drift(db)
            self.assertTrue(any("science" in line for line in drift))
            # Re-seeding must NOT clobber the tuned row.
            ensure_bank_pacing(db)
            self.assertEqual(
                db.query(NichePacing).filter_by(niche="science").one().payoff_interval_s,
                42.0,
            )


if __name__ == "__main__":
    unittest.main()
