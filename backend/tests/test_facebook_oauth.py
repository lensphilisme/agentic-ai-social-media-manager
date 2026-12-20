"""Facebook Login OAuth: state signing, dialog URL, code exchange,
discovery (pagination + linked Instagram), and the single-use handle.

Graph HTTP is mocked at the safe_get boundary both modules use
(backend.integrations.facebook.oauth.safe_get for token exchange,
backend.integrations.facebook.graph.safe_get for /me/accounts), so no
network or real Meta credentials are involved.
"""
from datetime import datetime, timedelta, timezone
import time
import unittest
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.api.main import create_app
from backend.integrations.facebook import oauth
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.operations import SecurityEvent
from backend.models.page import Page
from backend.models.user import User
from backend.security.auth import hash_password, token_digest
from backend.security.crypto import decrypt_token
from config.settings import settings

APP_ID = '123456789012345'
APP_SECRET = 'fixture-meta-secret'
REDIRECT_URI = 'https://agentic-ai-social-media-manager.vercel.app/pages/connect/callback'
SHORT_TOKEN = 'short-lived-user-token'
LONG_TOKEN = 'long-lived-user-token'
PAGE_TOKENS = {'111': 'page-token-111', '222': 'page-token-222', '333': 'page-token-333'}
FB_USER_ID = '102030405060708'  # app-scoped id returned by GET /me


class FakeResponse:
    def __init__(self, data, status_code=200):
        self._data = data
        self.status_code = status_code

    def json(self):
        return self._data


class FakeGraph:
    """Stands in for safe_get for both token exchange and /me/accounts."""

    def __init__(self):
        self.calls = []  # (path, params, headers)
        self.fail_exchange = False
        self.instagram_username_111 = 'page.one'

    def __call__(self, url, *, headers=None, allowed_hosts=None, max_bytes=None, timeout=None):
        assert allowed_hosts == {'graph.facebook.com'}
        split = urlsplit(url)
        params = {key: values[0] for key, values in parse_qs(split.query).items()}
        self.calls.append((split.path, params, headers or {}))

        if split.path.endswith('/oauth/access_token'):
            if self.fail_exchange:
                # Deliberately echo secrets in the Graph error payload: the
                # API response must not pass any of it through.
                return FakeResponse(
                    {'error': {'message': f"bad code {params.get('code')} secret {APP_SECRET}"}},
                    status_code=400,
                )
            assert params['client_id'] == APP_ID
            assert params['client_secret'] == APP_SECRET
            if params.get('grant_type') == 'fb_exchange_token':
                assert params['fb_exchange_token'] == SHORT_TOKEN
                return FakeResponse({'access_token': LONG_TOKEN, 'token_type': 'bearer'})
            assert params['code'] == 'fixture-code'
            assert params['redirect_uri'] == REDIRECT_URI
            return FakeResponse({'access_token': SHORT_TOKEN, 'token_type': 'bearer'})

        if split.path.endswith('/me'):
            assert (headers or {}).get('Authorization') == f'Bearer {LONG_TOKEN}'
            assert params.get('fields') == 'id'
            return FakeResponse({'id': FB_USER_ID})

        if split.path.endswith('/me/accounts'):
            assert (headers or {}).get('Authorization') == f'Bearer {LONG_TOKEN}'
            assert 'instagram_business_account{id,username}' in params['fields']
            if params.get('after') == 'cursor-page-2':
                return FakeResponse({'data': [
                    {'id': '333', 'name': 'Page Three', 'access_token': PAGE_TOKENS['333'],
                     'instagram_business_account': {'id': '9003', 'username': 'page.three'}},
                ]})
            return FakeResponse({
                'data': [
                    {'id': '111', 'name': 'Page One', 'access_token': PAGE_TOKENS['111'],
                     'instagram_business_account': {'id': '9001', 'username': self.instagram_username_111}},
                    {'id': '222', 'name': 'Page Two', 'access_token': PAGE_TOKENS['222']},
                ],
                'paging': {
                    'cursors': {'after': 'cursor-page-2'},
                    'next': 'https://graph.facebook.com/v23.0/me/accounts?after=cursor-page-2',
                },
            })

        raise AssertionError(f'unexpected Graph URL path: {split.path}')


class FacebookOAuthTests(unittest.TestCase):
    password = 'fixture-password-2026'

    @classmethod
    def setUpClass(cls):
        cls.encoded = hash_password(cls.password)

    def setUp(self):
        engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.sessions = sessionmaker(engine, autoflush=False)
        with self.sessions() as db:
            now = datetime.now(timezone.utc)
            for uid in (1, 2):
                db.add(User(id=uid, email=f'owner{uid}@example.test', password=self.encoded))
                db.add(AuthSession(
                    token_hash=token_digest(f'fixture-token-{uid}'), user_id=uid,
                    expires_at=now + timedelta(hours=1),
                ))
            # Page 111 is already connected for user 1 (reconnect case).
            db.add(Page(id=1, user_id=1, page_id='111', platform='facebook',
                        access_token='unused', page_name='Page One'))
            db.commit()
        for name in ('backend.db.session.SessionLocal', 'backend.api.routes.auth.SessionLocal'):
            patcher = patch(name, self.sessions)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch.multiple(
            settings,
            token_encryption_key=Fernet.generate_key().decode(),
            proxy_shared_secret=None,
            meta_app_id=APP_ID,
            meta_app_secret=APP_SECRET,
            meta_oauth_redirect_uri=REDIRECT_URI,
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.graph = FakeGraph()
        for name in ('backend.integrations.facebook.oauth.safe_get',
                     'backend.integrations.facebook.graph.safe_get'):
            patcher = patch(name, self.graph)
            patcher.start()
            self.addCleanup(patcher.stop)
        oauth.pending_connections.clear()
        self.addCleanup(oauth.pending_connections.clear)
        self.client = TestClient(create_app())
        self.addCleanup(self.client.close)
        self.headers = {'Authorization': 'Bearer fixture-token-1'}
        self.headers2 = {'Authorization': 'Bearer fixture-token-2'}

    # -- helpers -----------------------------------------------------------

    def start_state(self, headers=None, user_id=1):
        result = self.client.post(
            '/pages/facebook/oauth/start', json={'user_id': user_id},
            headers=headers or self.headers,
        )
        self.assertEqual(result.status_code, 200, result.text)
        query = parse_qs(urlsplit(result.json()['authorization_url']).query)
        return query['state'][0]

    def complete(self, state=None, code='fixture-code', headers=None, user_id=1):
        return self.client.post(
            '/pages/facebook/oauth/complete',
            json={'user_id': user_id, 'code': code, 'state': state or self.start_state()},
            headers=headers or self.headers,
        )

    def complete_ok(self):
        result = self.complete()
        self.assertEqual(result.status_code, 200, result.text)
        return result

    def connect(self, handle, page_ids='omit', headers=None, user_id=1):
        payload = {'user_id': user_id, 'handle': handle}
        if page_ids != 'omit':
            payload['page_ids'] = page_ids
        return self.client.post(
            '/pages/facebook/oauth/connect', json=payload,
            headers=headers or self.headers,
        )

    # -- state signing -----------------------------------------------------

    def test_state_round_trip_tamper_expiry_and_user_mismatch(self):
        state = oauth.create_state(1, now=1_000_000)
        oauth.verify_state(state, 1, now=1_000_000 + oauth.STATE_TTL_SECONDS - 1)

        body, signature = state.split('.')
        tampered_body = ('A' if body[0] != 'A' else 'B') + body[1:]
        with self.assertRaises(oauth.InvalidOAuthState):
            oauth.verify_state(f'{tampered_body}.{signature}', 1, now=1_000_000)
        tampered_signature = ('A' if signature[0] != 'A' else 'B') + signature[1:]
        with self.assertRaises(oauth.InvalidOAuthState):
            oauth.verify_state(f'{body}.{tampered_signature}', 1, now=1_000_000)
        with self.assertRaises(oauth.InvalidOAuthState):
            oauth.verify_state('not-a-state', 1, now=1_000_000)
        with self.assertRaises(oauth.InvalidOAuthState):  # expired
            oauth.verify_state(state, 1, now=1_000_000 + oauth.STATE_TTL_SECONDS + 1)
        with self.assertRaises(oauth.InvalidOAuthState):  # another account's state
            oauth.verify_state(state, 2, now=1_000_000)

    # -- status / start ----------------------------------------------------

    def test_status_and_start_url(self):
        result = self.client.get('/pages/facebook/oauth/status', headers=self.headers)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json(), {'configured': True})
        self.assertEqual(self.client.get('/pages/facebook/oauth/status').status_code, 401)

        result = self.client.post(
            '/pages/facebook/oauth/start', json={'user_id': 1}, headers=self.headers)
        self.assertEqual(result.status_code, 200, result.text)
        url = urlsplit(result.json()['authorization_url'])
        self.assertEqual((url.scheme, url.netloc, url.path),
                         ('https', 'www.facebook.com', '/v23.0/dialog/oauth'))
        params = {key: values[0] for key, values in parse_qs(url.query).items()}
        self.assertEqual(params['client_id'], APP_ID)
        self.assertEqual(params['redirect_uri'], REDIRECT_URI)
        self.assertEqual(params['response_type'], 'code')
        self.assertEqual(
            params['scope'],
            'pages_show_list,pages_read_engagement,pages_manage_posts,'
            'pages_manage_engagement,instagram_basic,instagram_content_publish',
        )
        oauth.verify_state(params['state'], 1)  # state is bound to user 1
        self.assertNotIn(APP_SECRET, result.text)

        # Starting a login for another account is refused.
        result = self.client.post(
            '/pages/facebook/oauth/start', json={'user_id': 2}, headers=self.headers)
        self.assertEqual(result.status_code, 403, result.text)

    def test_unconfigured_returns_503_everywhere(self):
        with patch.multiple(settings, meta_app_id=None, meta_app_secret=None):
            result = self.client.get('/pages/facebook/oauth/status', headers=self.headers)
            self.assertEqual(result.json(), {'configured': False})
            for path, payload in (
                ('/pages/facebook/oauth/start', {'user_id': 1}),
                ('/pages/facebook/oauth/complete',
                 {'user_id': 1, 'code': 'fixture-code', 'state': 'whatever'}),
                ('/pages/facebook/oauth/connect',
                 {'user_id': 1, 'handle': 'whatever', 'page_ids': None}),
            ):
                result = self.client.post(path, json=payload, headers=self.headers)
                self.assertEqual(result.status_code, 503, (path, result.text))
                self.assertEqual(result.json()['detail'], 'Facebook Login is not configured')
        # App id without the secret (or a blanked redirect URI) is still
        # unconfigured.
        for overrides in ({'meta_app_secret': ''}, {'meta_oauth_redirect_uri': ''}):
            with patch.multiple(settings, **overrides):
                result = self.client.get('/pages/facebook/oauth/status', headers=self.headers)
                self.assertEqual(result.json(), {'configured': False})

    # -- complete ----------------------------------------------------------

    def test_complete_discovers_all_pages_with_instagram_and_no_tokens(self):
        result = self.complete_ok()
        body = result.json()
        self.assertTrue(body['handle'])
        self.assertEqual(body['pages'], [
            {'page_id': '111', 'page_name': 'Page One', 'instagram_id': '9001',
             'instagram_username': 'page.one', 'already_connected': True},
            {'page_id': '222', 'page_name': 'Page Two', 'instagram_id': None,
             'instagram_username': None, 'already_connected': False},
            {'page_id': '333', 'page_name': 'Page Three', 'instagram_id': '9003',
             'instagram_username': 'page.three', 'already_connected': False},
        ])
        # Two token calls (code -> short-lived -> long-lived), the /me
        # app-scoped-id lookup, and two paginated /me/accounts calls.
        paths = [call[0] for call in self.graph.calls]
        self.assertEqual(paths, ['/v23.0/oauth/access_token', '/v23.0/oauth/access_token',
                                 '/v23.0/me', '/v23.0/me/accounts', '/v23.0/me/accounts'])
        # No token or secret material reaches the browser.
        for secret in (SHORT_TOKEN, LONG_TOKEN, APP_SECRET, *PAGE_TOKENS.values()):
            self.assertNotIn(secret, result.text)

    def test_complete_rejects_bad_expired_and_foreign_state(self):
        state = self.start_state()
        body, signature = state.split('.')
        tampered = f'{body}.' + ('A' if signature[0] != 'A' else 'B') + signature[1:]
        self.assertEqual(self.complete(state=tampered).status_code, 400)

        expired = oauth.create_state(1, now=time.time() - oauth.STATE_TTL_SECONDS - 60)
        self.assertEqual(self.complete(state=expired).status_code, 400)

        foreign = oauth.create_state(2)  # minted for user 2, presented by user 1
        self.assertEqual(self.complete(state=foreign).status_code, 400)

        # Payload user_id must match the signed-in account.
        self.assertEqual(
            self.complete(state=oauth.create_state(2), user_id=2).status_code, 403)
        # None of these reached Graph.
        self.assertEqual(self.graph.calls, [])

    def test_complete_exchange_failure_is_generic_and_leaks_nothing(self):
        self.graph.fail_exchange = True
        result = self.complete()
        self.assertEqual(result.status_code, 400, result.text)
        self.assertNotIn(APP_SECRET, result.text)
        self.assertNotIn('fixture-code', result.text)

    # -- connect -----------------------------------------------------------

    def test_connect_subset_persists_instagram_and_encrypts_tokens(self):
        handle = self.complete_ok().json()['handle']
        result = self.connect(handle, page_ids=['333', '111'])
        self.assertEqual(result.status_code, 200, result.text)
        pages = result.json()['pages']
        self.assertEqual([p['page_id'] for p in pages], ['111', '333'])  # discovery order
        self.assertEqual(pages[0]['id'], 1)  # reconnect kept the existing row
        self.assertEqual(pages[0]['instagram_id'], '9001')
        self.assertEqual(pages[0]['instagram_username'], 'page.one')
        self.assertEqual(pages[1]['instagram_username'], 'page.three')
        for secret in PAGE_TOKENS.values():
            self.assertNotIn(secret, result.text)
        self.assertNotIn(FB_USER_ID, result.text)

        with self.sessions() as db:
            stored = {p.page_id: p for p in db.query(Page).filter_by(user_id=1).all()}
            self.assertEqual(set(stored), {'111', '333'})  # 222 was not selected
            self.assertEqual(decrypt_token(stored['111'].access_token), PAGE_TOKENS['111'])
            self.assertEqual(decrypt_token(stored['333'].access_token), PAGE_TOKENS['333'])
            self.assertEqual(stored['333'].instagram_id, '9003')
            # App-scoped Facebook user id persisted for the data-deletion
            # callback mapping; never exposed in the API response above.
            self.assertEqual(stored['111'].facebook_user_id, FB_USER_ID)
            self.assertEqual(stored['333'].facebook_user_id, FB_USER_ID)
            events = db.query(SecurityEvent).filter_by(
                user_id=1, event_type='page_credentials_updated').count()
            self.assertEqual(events, 2)

        # List/get expose the Instagram fields too.
        listed = self.client.get('/pages', params={'user_id': 1}, headers=self.headers)
        self.assertEqual(listed.status_code, 200, listed.text)
        by_id = {p['page_id']: p for p in listed.json()}
        self.assertEqual(by_id['111']['instagram_username'], 'page.one')
        fetched = self.client.get('/pages/1', headers=self.headers)
        self.assertEqual(fetched.json()['instagram_id'], '9001')

    def test_connect_all_when_page_ids_null_or_omitted(self):
        handle = self.complete_ok().json()['handle']
        result = self.connect(handle, page_ids=None)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual([p['page_id'] for p in result.json()['pages']],
                         ['111', '222', '333'])
        with self.sessions() as db:
            page222 = db.query(Page).filter_by(user_id=1, page_id='222').one()
            self.assertIsNone(page222.instagram_id)
            self.assertIsNone(page222.instagram_username)

    def test_handle_is_single_use(self):
        handle = self.complete_ok().json()['handle']
        self.assertEqual(self.connect(handle, page_ids=['222']).status_code, 200)
        self.assertEqual(self.connect(handle, page_ids=['222']).status_code, 404)

    def test_unknown_expired_and_foreign_handles(self):
        self.assertEqual(self.connect('no-such-handle', page_ids=None).status_code, 404)

        handle = self.complete_ok().json()['handle']
        # Another account cannot spend the handle, and trying does not burn it.
        result = self.connect(handle, page_ids=None, headers=self.headers2, user_id=2)
        self.assertEqual(result.status_code, 404, result.text)
        self.assertEqual(self.connect(handle, page_ids=['222']).status_code, 200)

        handle = self.complete_ok().json()['handle']
        entry = oauth.pending_connections._entries[handle]
        entry.expires_at = time.monotonic() - 1
        self.assertEqual(self.connect(handle, page_ids=None).status_code, 404)

    def test_reconnect_updates_token_and_instagram_manual_keeps_instagram(self):
        handle = self.complete_ok().json()['handle']
        self.assertEqual(self.connect(handle, page_ids=['111']).status_code, 200)

        # Instagram account renamed: reconnecting via OAuth updates the row.
        self.graph.instagram_username_111 = 'page.one.renamed'
        handle = self.complete_ok().json()['handle']
        result = self.connect(handle, page_ids=['111'])
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()['pages'][0]['id'], 1)
        self.assertEqual(result.json()['pages'][0]['instagram_username'], 'page.one.renamed')

        # The manual token flow still works and does not clear the link.
        result = self.client.post('/pages/connect', json={
            'user_id': 1, 'page_id': '111', 'page_name': 'Page One',
            'access_token': 'manual-replacement-token',
        }, headers=self.headers)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()['instagram_username'], 'page.one.renamed')
        with self.sessions() as db:
            self.assertEqual(decrypt_token(db.get(Page, 1).access_token),
                             'manual-replacement-token')


if __name__ == '__main__':
    unittest.main()
