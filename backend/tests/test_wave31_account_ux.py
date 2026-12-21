"""Wave 31: sign-out-other-devices + API-key rotation."""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__wave31_test__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend import external_access as ea
from backend.api.routes import account as account_routes
from backend.api.routes import external_access as ext_routes
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.external_access import ApiKey
from backend.models.user import User
from backend.security.auth import token_digest


def req(user, *, cookies=None):
    return SimpleNamespace(
        state=SimpleNamespace(user=user), headers={}, method="POST",
        url=SimpleNamespace(path="/account"), cookies=cookies or {})


class Wave31Base(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(self.engine, autoflush=False,
                               expire_on_commit=False)()
        self.user = User(id=2, email="u@test", password="x" * 12,
                         plan="free", timezone="America/New_York",
                         daily_text_limit=5, daily_image_limit=5)
        self.db.add(self.user)
        self.db.commit()
        self.db.info["tenant_id"] = 2

    def tearDown(self):
        self.db.close()
        self.engine.dispose()


class RevokeOthersTests(Wave31Base):
    def _session(self, token, days=7):
        row = AuthSession(
            token_hash=token_digest(token), user_id=2,
            expires_at=datetime.now(timezone.utc) + timedelta(days=days),
            label="ua")
        self.db.add(row)
        self.db.commit()
        return row

    def test_revokes_everything_except_current(self):
        self._session("current-token")
        self._session("phone-token")
        self._session("laptop-token")
        from backend.security.auth import COOKIE_NAME
        result = account_routes.revoke_other_sessions(
            req(self.user, cookies={COOKIE_NAME: "current-token"}), db=self.db)
        self.assertEqual(result, {"ok": True, "revoked": 2})
        remaining = self.db.query(AuthSession).all()
        self.assertEqual([r.token_hash for r in remaining],
                         [token_digest("current-token")])

    def test_no_others_is_zero_not_error(self):
        self._session("only-token")
        from backend.security.auth import COOKIE_NAME
        result = account_routes.revoke_other_sessions(
            req(self.user, cookies={COOKIE_NAME: "only-token"}), db=self.db)
        self.assertEqual(result["revoked"], 0)


class RotateKeyTests(Wave31Base):
    def test_rotate_revokes_old_and_mints_same_shape(self):
        row, plaintext = ea.create_api_key(
            self.db, user_id=2, name="zapier", scopes=["read", "write"],
            role="editor",
            expires_at=datetime.now(timezone.utc) + timedelta(days=30))
        result = ext_routes.rotate_api_key(row.id, req(self.user), db=self.db)
        self.assertNotEqual(result["api_key"], plaintext)
        self.assertEqual(result["rotated_from"], row.id)
        self.assertEqual(result["name"], "zapier")
        self.assertEqual(sorted(result["scopes"]), ["read", "write"])
        self.assertEqual(result["role"], "editor")
        self.db.expire_all()
        old = self.db.get(ApiKey, row.id)
        self.assertIsNotNone(old.revoked_at)
        self.assertIsNone(ea.verify_api_key(self.db, plaintext))
        self.assertIsNotNone(ea.verify_api_key(self.db, result["api_key"]))
        # Remaining lifetime preserved, not extended to a fresh window.
        new = self.db.get(ApiKey, result["id"])
        exp = new.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        self.assertLessEqual(
            exp, datetime.now(timezone.utc) + timedelta(days=30, minutes=1))

    def test_rotate_revoked_or_expired_or_foreign_is_refused(self):
        row, _ = ea.create_api_key(self.db, user_id=2, name="a",
                                   scopes=["read"])
        row.revoked_at = datetime.now(timezone.utc)
        self.db.commit()
        with self.assertRaises(HTTPException) as ctx:
            ext_routes.rotate_api_key(row.id, req(self.user), db=self.db)
        self.assertEqual(ctx.exception.status_code, 409)

        row2, _ = ea.create_api_key(
            self.db, user_id=2, name="b", scopes=["read"],
            expires_at=datetime.now(timezone.utc) + timedelta(days=1))
        row2.expires_at = datetime.now(timezone.utc) - timedelta(days=1)
        self.db.commit()
        with self.assertRaises(HTTPException) as ctx:
            ext_routes.rotate_api_key(row2.id, req(self.user), db=self.db)
        self.assertEqual(ctx.exception.status_code, 409)

        with self.assertRaises(HTTPException) as ctx:
            ext_routes.rotate_api_key(999999, req(self.user), db=self.db)
        self.assertEqual(ctx.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
