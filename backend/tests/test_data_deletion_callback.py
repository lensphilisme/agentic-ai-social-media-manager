"""Meta data-deletion callback: signed_request verification, deletion of
the Facebook connection data for the app-scoped user id, confirmation
code + status URL. Signed requests are crafted exactly as Meta builds
them: base64url(HMAC-SHA256(base64url(payload), app_secret)) + "." +
base64url(payload JSON), form-encoded, no user session.
"""
import base64
import hashlib
import hmac
import json
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.api.main import create_app
from backend.integrations.facebook import data_deletion, oauth
from backend.models.agent import Agent
from backend.models.agent_page import agent_pages
from backend.models.analytics import Analytics
from backend.models.base import Base
from backend.models.comment import Comment
from backend.models.data_deletion import DataDeletionRequest
from backend.models.operations import SecurityEvent
from backend.models.page import Page
from backend.models.page_metric import PageMetric
from backend.models.post import Post
from backend.models.user import User
from backend.security.auth import hash_password
from config.settings import settings

APP_SECRET = 'fixture-meta-secret'
FB_USER = '102030405060708'
OTHER_FB_USER = '998877665544332'
CALLBACK = '/facebook/data-deletion-callback'


def b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b'=').decode('ascii')


def signed_request(payload: dict, secret: str = APP_SECRET) -> str:
    body = b64url(json.dumps(payload, separators=(',', ':')).encode())
    signature = hmac.new(secret.encode(), body.encode('ascii'), hashlib.sha256).digest()
    return f'{b64url(signature)}.{body}'


def deletion_request(user_id=FB_USER, **overrides) -> str:
    # Fresh issued_at by default: the callback enforces a 7-day window.
    payload = {'algorithm': 'HMAC-SHA256', 'issued_at': int(time.time()),
               'user_id': user_id}
    payload.update(overrides)
    return signed_request(payload)


class DataDeletionCallbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.encoded = hash_password('fixture-password-2026')

    def setUp(self):
        engine = create_engine('sqlite://', connect_args={'check_same_thread': False},
                               poolclass=StaticPool)
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.sessions = sessionmaker(engine, autoflush=False)
        with self.sessions() as db:
            for uid in (1, 2):
                db.add(User(id=uid, email=f'owner{uid}@example.test', password=self.encoded))
            # Same Facebook person connected a Page in two app accounts;
            # a different person's Page must survive untouched.
            db.add(Page(id=10, user_id=1, platform='facebook', page_id='111',
                        access_token='enc-token-10', page_name='Page One',
                        instagram_id='9001', instagram_username='page.one',
                        facebook_user_id=FB_USER))
            db.add(Page(id=11, user_id=2, platform='facebook', page_id='222',
                        access_token='enc-token-11', page_name='Page Two',
                        facebook_user_id=FB_USER))
            db.add(Page(id=12, user_id=1, platform='facebook', page_id='333',
                        access_token='enc-token-12', page_name='Page Three',
                        facebook_user_id=OTHER_FB_USER))
            db.add(Agent(id=20, user_id=1, page_id=10, name='Agent A', status='active'))
            db.add(Agent(id=21, user_id=1, page_id=12, name='Agent B', status='active'))
            db.flush()
            db.execute(agent_pages.insert().values(agent_id=21, page_id=10))
            db.add(Post(id=30, agent_id=20, page_id=10, content='queued post',
                        post_status='queued', approved=True))
            db.add(Post(id=31, agent_id=20, page_id=10, content='published post',
                        post_status='published', platform_post_id='111_999',
                        instagram_media_id='ig-999', instagram_status='published',
                        engagement_score=5.0, engagement_points=7))
            db.add(Comment(id=40, post_id=31, comment_id='c-1', author='Someone',
                           content='fetched from Meta'))
            db.add(Analytics(id=50, post_id=31, likes=3, impressions=10))
            db.add(PageMetric(id=60, page_id=10, fan_count=100))
            db.commit()
        patcher = patch('backend.db.session.SessionLocal', self.sessions)
        patcher.start()
        self.addCleanup(patcher.stop)
        # proxy_shared_secret set (production-like): Meta's callback has no
        # gateway signature, so this also proves the route exemption.
        patcher = patch.multiple(
            settings,
            meta_app_secret=APP_SECRET,
            proxy_shared_secret='fixture-proxy-secret',
            public_base_url='https://backend.example.test',
            render_external_url=None,
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        oauth.pending_connections.clear()
        self.addCleanup(oauth.pending_connections.clear)
        self.client = TestClient(create_app())
        self.addCleanup(self.client.close)

    def post_callback(self, value):
        return self.client.post(CALLBACK, data={'signed_request': value})

    def test_valid_callback_deletes_connection_data_and_reports_status(self):
        # Parked, not-yet-connected discovery for the same person.
        handle = oauth.pending_connections.put(1, [], facebook_user_id=FB_USER)

        result = self.post_callback(deletion_request())
        self.assertEqual(result.status_code, 200, result.text)
        body = result.json()
        code = body['confirmation_code']
        self.assertTrue(code)
        self.assertEqual(
            body['url'], f'https://backend.example.test/facebook/data-deletion-status/{code}')
        self.assertNotIn(FB_USER, result.text)

        with self.sessions() as db:
            for page_id in (10, 11):  # both accounts' connections deleted
                page = db.get(Page, page_id)
                self.assertEqual(page.access_token, '')
                self.assertIsNone(page.instagram_id)
                self.assertIsNone(page.instagram_username)
                self.assertIsNone(page.facebook_user_id)
                self.assertIsNotNone(page.credential_issue_at)
            other = db.get(Page, 12)  # different Facebook person: untouched
            self.assertEqual(other.access_token, 'enc-token-12')
            self.assertEqual(other.facebook_user_id, OTHER_FB_USER)

            self.assertEqual(db.get(Agent, 20).status, 'paused')   # primary page
            self.assertEqual(db.get(Agent, 21).status, 'paused')   # M2M-selected page
            queued = db.get(Post, 30)
            self.assertEqual(queued.post_status, 'canceled')
            self.assertFalse(queued.approved)
            published = db.get(Post, 31)  # own content kept, Meta ids cleared
            self.assertEqual(published.content, 'published post')
            self.assertIsNone(published.platform_post_id)
            self.assertIsNone(published.instagram_media_id)
            self.assertEqual(db.query(Comment).count(), 0)
            self.assertEqual(db.query(Analytics).count(), 0)
            self.assertEqual(db.query(PageMetric).count(), 0)
            events = db.query(SecurityEvent).filter_by(
                event_type='facebook_data_deleted').all()
            self.assertEqual({e.user_id for e in events}, {1, 2})

            record = db.query(DataDeletionRequest).one()
            self.assertEqual(record.confirmation_code, code)
            self.assertEqual(record.status, 'completed')
            self.assertEqual(record.detail['pages_disconnected'], 2)
            self.assertEqual(record.detail['comments_deleted'], 1)
            # Only a hash of the app-scoped id is retained.
            self.assertEqual(record.facebook_user_id_hash,
                             hashlib.sha256(FB_USER.encode()).hexdigest())
            self.assertNotIn(FB_USER, json.dumps(record.detail))

        # Parked discovery was purged: its Page tokens cannot connect now.
        with self.assertRaises(oauth.UnknownConnectionHandle):
            oauth.pending_connections.consume(handle, 1, None)

        status = self.client.get(f'/facebook/data-deletion-status/{code}')
        self.assertEqual(status.status_code, 200, status.text)
        self.assertEqual(status.json()['status'], 'completed')
        self.assertEqual(status.json()['pages_disconnected'], 2)
        self.assertNotIn(FB_USER, status.text)

    def test_exact_replay_is_idempotent_and_never_redeletes(self):
        original = deletion_request()
        first = self.post_callback(original)
        self.assertEqual(first.status_code, 200, first.text)
        code = first.json()['confirmation_code']

        # The person reconnects after the deletion...
        with self.sessions() as db:
            page = db.get(Page, 10)
            page.access_token = 'enc-token-reconnected'
            page.facebook_user_id = FB_USER
            db.get(Agent, 20).status = 'active'
            db.commit()
            events_before = db.query(SecurityEvent).count()

        # ...then the exact same signed_request is replayed (Meta retry
        # or a captured copy): same code/URL, nothing re-deleted,
        # re-counted, or re-recorded.
        replay = self.post_callback(original)
        self.assertEqual(replay.status_code, 200, replay.text)
        self.assertEqual(replay.json()['confirmation_code'], code)
        self.assertEqual(replay.json()['url'], first.json()['url'])
        with self.sessions() as db:
            page = db.get(Page, 10)
            self.assertEqual(page.access_token, 'enc-token-reconnected')
            self.assertEqual(page.facebook_user_id, FB_USER)
            self.assertEqual(db.get(Agent, 20).status, 'active')
            self.assertEqual(db.query(DataDeletionRequest).count(), 1)
            self.assertEqual(db.query(SecurityEvent).count(), events_before)
            record = db.query(DataDeletionRequest).one()
            self.assertEqual(record.detail['pages_disconnected'], 2)
            self.assertTrue(record.request_key_hash)
            self.assertNotIn(FB_USER, record.request_key_hash)
        status = self.client.get(f'/facebook/data-deletion-status/{code}')
        self.assertEqual(status.json()['pages_disconnected'], 2)

        # A distinct request (new issued_at) still works and deletes the
        # reconnected Page, under a new confirmation code.
        distinct = self.post_callback(
            deletion_request(issued_at=int(time.time()) - 60))
        self.assertEqual(distinct.status_code, 200, distinct.text)
        self.assertNotEqual(distinct.json()['confirmation_code'], code)
        with self.sessions() as db:
            self.assertEqual(db.get(Page, 10).access_token, '')
            self.assertIsNone(db.get(Page, 10).facebook_user_id)
            self.assertEqual(db.query(DataDeletionRequest).count(), 2)
        status = self.client.get(
            f"/facebook/data-deletion-status/{distinct.json()['confirmation_code']}")
        self.assertEqual(status.json()['pages_disconnected'], 1)

    def test_unknown_user_is_completed_noop(self):
        unknown = self.post_callback(deletion_request(user_id='555000111222333'))
        self.assertEqual(unknown.status_code, 200, unknown.text)
        status = self.client.get(
            f"/facebook/data-deletion-status/{unknown.json()['confirmation_code']}")
        self.assertEqual(status.json()['status'], 'completed')
        self.assertEqual(status.json()['pages_disconnected'], 0)

    def test_stale_and_future_issued_at_rejected_delete_nothing(self):
        now = int(time.time())
        max_age = data_deletion.MAX_SIGNED_REQUEST_AGE_SECONDS
        skew = data_deletion.MAX_FUTURE_SKEW_SECONDS
        for issued_at in (now - max_age - 3600,   # stale: replay window closed
                          now + skew + 3600):     # future beyond clock skew
            result = self.post_callback(deletion_request(issued_at=issued_at))
            self.assertEqual(result.status_code, 400, (issued_at, result.text))
        with self.sessions() as db:
            self.assertEqual(db.get(Page, 10).access_token, 'enc-token-10')
            self.assertEqual(db.get(Page, 10).facebook_user_id, FB_USER)
            self.assertEqual(db.query(DataDeletionRequest).count(), 0)

    def test_issued_at_window_boundaries_and_types(self):
        now = 1_800_000_000
        max_age = data_deletion.MAX_SIGNED_REQUEST_AGE_SECONDS
        skew = data_deletion.MAX_FUTURE_SKEW_SECONDS
        # Boundaries are inclusive; a Meta retry up to 7 days late and a
        # 5-minute clock skew are accepted.
        for issued_at in (now, now - max_age, now + skew, now - 6 * 24 * 3600):
            parsed = data_deletion.parse_signed_request_detailed(
                deletion_request(issued_at=issued_at), now=now)
            self.assertEqual(parsed.facebook_user_id, FB_USER)
            self.assertEqual(parsed.issued_at, issued_at)
        for issued_at in (now - max_age - 1, now + skew + 1,
                          str(now), float(now), True, None):
            with self.assertRaises(data_deletion.InvalidSignedRequest):
                data_deletion.parse_signed_request_detailed(
                    deletion_request(issued_at=issued_at), now=now)
        # Missing issued_at entirely is rejected too.
        with self.assertRaises(data_deletion.InvalidSignedRequest):
            data_deletion.parse_signed_request_detailed(
                signed_request({'algorithm': 'HMAC-SHA256', 'user_id': FB_USER}),
                now=now)

    def test_invalid_signed_requests_delete_nothing(self):
        good = deletion_request()
        signature, payload = good.split('.')
        tampered_payload = signed_request(
            {'algorithm': 'HMAC-SHA256', 'issued_at': int(time.time()),
             'user_id': OTHER_FB_USER},
            secret='attacker-secret')
        cases = [
            f'{signature}.' + ('A' if payload[0] != 'A' else 'B') + payload[1:],
            ('A' if signature[0] != 'A' else 'B') + signature[1:] + f'.{payload}',
            tampered_payload,                                   # wrong secret
            deletion_request(algorithm='HMAC-SHA1'),             # wrong algorithm
            signed_request({'algorithm': 'HMAC-SHA256'}),       # no user_id
            deletion_request(user_id='not-a-number'),
            deletion_request(user_id=''),
            'not-a-signed-request',
            '',
            f'{signature}.!!!not-base64url!!!',
        ]
        for value in cases:
            result = self.post_callback(value)
            self.assertEqual(result.status_code, 400, (value, result.text))
        self.assertEqual(self.client.post(CALLBACK, data={}).status_code, 400)
        with self.sessions() as db:
            self.assertEqual(db.get(Page, 10).access_token, 'enc-token-10')
            self.assertEqual(db.get(Page, 10).facebook_user_id, FB_USER)
            self.assertEqual(db.query(DataDeletionRequest).count(), 0)

    def test_unconfigured_secret_is_503_and_unknown_code_404(self):
        with patch.object(settings, 'meta_app_secret', None):
            self.assertEqual(self.post_callback(deletion_request()).status_code, 503)
        self.assertEqual(
            self.client.get('/facebook/data-deletion-status/nope').status_code, 404)

    def test_concurrent_duplicate_loses_race_to_original_code(self):
        # Simulate two simultaneous deliveries: the winner's row exists,
        # but this delivery's first lookup raced ahead of its commit and
        # saw nothing, so its insert hits the unique request key.
        first = self.post_callback(deletion_request(issued_at=int(time.time()) - 30))
        code = first.json()['confirmation_code']
        parsed = data_deletion.parse_signed_request_detailed(
            deletion_request(issued_at=int(time.time()) - 30))
        # Same issued_at second as the winner only if no second ticked;
        # rebuild parsed from the winner's stored key instead.
        with self.sessions() as db:
            winner_key = db.query(DataDeletionRequest).one().request_key_hash
        parsed = data_deletion.ParsedSignedRequest(
            facebook_user_id=FB_USER, issued_at=parsed.issued_at,
            request_key_hash=winner_key)
        with self.sessions() as db, patch.object(
                data_deletion, '_existing_confirmation_code',
                side_effect=[None, code]):
            got, replayed = data_deletion.process_deletion_request(db, parsed)
            db.commit()
        self.assertEqual((got, replayed), (code, True))
        with self.sessions() as db:
            self.assertEqual(db.query(DataDeletionRequest).count(), 1)

    def test_parse_accepts_integer_user_id(self):
        self.assertEqual(
            data_deletion.parse_signed_request(deletion_request(user_id=123456789)),
            '123456789')


if __name__ == '__main__':
    unittest.main()
