"""Isolated Google flow tests: no external provider calls and no live database."""
import sqlite3
import time
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import HTTPException

from backend.app import google_auth as g
from backend.app.auth import hash_password
from backend.app.config import BackendSettings


class LocalDB:
    def __init__(self):
        self.conn = sqlite3.connect(':memory:', check_same_thread=False)
        self.conn.row_factory = lambda cursor, values: dict(zip((col[0] for col in cursor.description), values))
        self.conn.execute('PRAGMA foreign_keys = ON')
        self.conn.executescript('''
            CREATE TABLE users (id TEXT PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
              password_hash TEXT NOT NULL, college_id TEXT NOT NULL, branch TEXT, is_verified INTEGER, created_at TEXT);
            CREATE TABLE colleges (id TEXT PRIMARY KEY, name TEXT, domain TEXT, status TEXT, short_name TEXT);
            INSERT INTO colleges VALUES ('bms', 'BMSCE', 'bmsce.ac.in', 'verified', 'BMSCE');
            INSERT INTO colleges VALUES ('rv', 'RVCE', 'rvce.edu.in', 'verified', 'RVCE');
            CREATE TABLE otp_codes (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
              code_hash TEXT NOT NULL, expires_at TEXT NOT NULL, failed_attempts INTEGER NOT NULL DEFAULT 0,
              send_count INTEGER NOT NULL DEFAULT 0, last_sent_at TEXT NOT NULL);
            CREATE TABLE listings (id TEXT PRIMARY KEY, seller_id TEXT);
            INSERT INTO listings VALUES ('existing-listing', 'existing-seller');
        ''')
        migration = (Path(__file__).resolve().parents[1] / 'backend/migrations/001_google_auth.sql').read_text()
        # Run the same CREATE TABLE definitions, adapting only PostgreSQL-specific syntax.
        tables = migration.split('ALTER TABLE')[0].replace('public.', '') + '\nCOMMIT;'
        self.conn.executescript(tables)
        self.conn.commit()

    @contextmanager
    def connection(self):
        try:
            yield self
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            raise

    def execute(self, sql, params=()):
        if 'pg_advisory_xact_lock' in sql:
            return self.conn.execute('SELECT 1')
        return self.conn.execute(sql.replace(' FOR UPDATE OF u', '').replace(' FOR UPDATE', ''), params)

    def rows(self, table):
        return [dict(row) for row in self.conn.execute('SELECT * FROM ' + table)]


@pytest.fixture
def flow(monkeypatch):
    db = LocalDB()
    settings = BackendSettings(database_url='postgresql://invalid', jwt_secret='test-' * 12, google_client_id='test-client', dev_mode=False)
    claims = {'sub': 'subject-1', 'email': 'student@bmsce.ac.in', 'name': 'Test student'}
    sent = []
    monkeypatch.setattr(g.Database, 'from_settings', lambda: db)
    monkeypatch.setattr(g, 'verify_google_token', lambda token, settings: dict(claims))
    monkeypatch.setattr(g, 'send_otp', lambda email, code, purpose: sent.append((email, code, purpose)) or True)
    monkeypatch.setattr(g, '_session', lambda row, settings: {'status': 'authenticated', 'id': row['id']})
    def call(**kwargs):
        return g.google_auth(g.GoogleRequest(id_token='test-token', **kwargs), settings)
    return db, claims, sent, call


def test_new_google_user_requires_otp_then_persists_identity(flow):
    db, claims, sent, call = flow
    result = call()
    assert result == {'status': 'otp_required', 'email': claims['email'], 'college_id': 'bms'}
    assert not db.rows('users') and not db.rows('google_identities')
    assert sent[0][2] == 'google_signup'
    assert db.rows('google_signup_challenges')[0]['code_hash'] != sent[0][1]
    assert call() == result and len(sent) == 1
    verified = call(code=sent[0][1], college_id='bms')
    assert verified['status'] == 'authenticated'
    assert db.rows('users')[0]['is_verified'] == 1
    assert db.rows('users')[0]['college_id'] == 'bms'
    assert db.rows('google_identities')[0]['user_id'] == verified['id']
    assert not db.rows('google_signup_challenges')
    assert call() == verified
    assert db.rows('listings') == [{'id': 'existing-listing', 'seller_id': 'existing-seller'}]
    assert db.rows('otp_codes') == []


def test_existing_verified_account_requires_password_once(flow):
    db, claims, sent, call = flow
    password_hash = hash_password('old-password')
    db.execute('INSERT INTO users VALUES (?, ?, ?, ?, ?, ?, ?, ?)', ('existing', 'Old Name', claims['email'], password_hash, 'bms', 'CSE', 1, '2026-01-01'))
    db.conn.commit()
    assert call()['status'] == 'password_required'
    with pytest.raises(HTTPException) as err:
        call(password='wrong-password')
    assert err.value.status_code == 401
    assert not db.rows('google_identities')
    assert call(password='old-password')['id'] == 'existing'
    assert call()['id'] == 'existing'
    assert db.rows('users')[0]['password_hash'] == password_hash
    assert len(db.rows('users')) == 1 and sent == []


def test_unverified_existing_account_not_linked(flow):
    db, claims, sent, call = flow
    db.execute('INSERT INTO users VALUES (?, ?, ?, ?, ?, ?, ?, ?)', ('existing', 'Old Name', claims['email'], hash_password('old-password'), 'bms', 'CSE', 0, '2026-01-01'))
    db.conn.commit()
    with pytest.raises(HTTPException) as err:
        call(password='old-password')
    assert err.value.status_code == 403 and not db.rows('google_identities')


def test_wrong_otp_attempts_persist_and_lock(flow):
    db, _, sent, call = flow
    call()
    wrong = '123456' if sent[0][1] != '123456' else '654321'
    for attempt in range(1, 6):
        with pytest.raises(HTTPException):
            call(code=wrong, college_id='bms')
        assert db.rows('google_signup_challenges')[0]['attempts'] == attempt
    with pytest.raises(HTTPException):
        call(code=sent[0][1], college_id='bms')
    assert not db.rows('users')


def test_resend_cooldown_and_expired_otp(flow):
    db, _, sent, call = flow
    call()
    with pytest.raises(HTTPException) as err:
        call(resend=True, college_id='bms')
    assert err.value.status_code == 429
    past = (datetime.now(UTC) - timedelta(minutes=11)).isoformat()
    db.execute('UPDATE google_signup_challenges SET expires_at = ?, last_sent_at = ?, window_started_at = ?', (past, past, past)); db.conn.commit()
    with pytest.raises(HTTPException):
        call(code=sent[0][1], college_id='bms')
    call(resend=True, college_id='bms')
    assert len(sent) == 2
    assert db.rows('google_signup_challenges')[0]['send_count'] == 1


def test_brevo_failure_rolls_back_without_creating_user(flow, monkeypatch):
    db, _, _, call = flow
    monkeypatch.setattr(g, 'send_otp', lambda *a, **kw: False)
    with pytest.raises(HTTPException) as err:
        call()
    assert err.value.status_code == 503
    assert not db.rows('google_signup_challenges') and not db.rows('users')


def test_personal_email_and_wrong_college_rejected(flow):
    db, claims, sent, call = flow
    with pytest.raises(HTTPException) as err:
        call(college_id='rv')
    assert err.value.status_code == 400
    claims['email'] = 'student@gmail.com'
    with pytest.raises(HTTPException) as err:
        call()
    assert err.value.status_code == 400 and not sent
    assert not db.rows('users')


def test_linked_google_subject_cannot_switch_email(flow):
    db, claims, sent, call = flow
    call(); call(code=sent[0][1], college_id='bms')
    claims['email'] = 'other@bmsce.ac.in'
    with pytest.raises(HTTPException) as err:
        call()
    assert err.value.status_code == 403 and len(db.rows('users')) == 1


def test_multiple_matching_colleges_requires_explicit_selection(flow):
    db, _, sent, call = flow
    db.execute('INSERT INTO colleges VALUES (?, ?, ?, ?, ?)', ('bms-other', 'Other BMS', 'bmsce.ac.in', 'verified', 'BMS-OTHER')); db.conn.commit()
    result = call()
    assert result['status'] == 'college_required' and len(result['colleges']) == 2 and not sent
    assert call(college_id='bms')['status'] == 'otp_required'


def test_configuration_missing_rejects_without_importing_google():
    settings = BackendSettings(database_url='postgresql://invalid', google_client_id='', dev_mode=False)
    with pytest.raises(HTTPException) as err:
        g.verify_google_token('fake-token', settings)
    assert err.value.status_code == 503


def test_second_google_identity_cannot_take_over_existing_link(flow):
    db, claims, sent, call = flow
    db.execute('INSERT INTO users VALUES (?, ?, ?, ?, ?, ?, ?, ?)', ('existing', 'Old Name', claims['email'], hash_password('old-password'), 'bms', 'CSE', 1, '2026-01-01')); db.conn.commit()
    call(password='old-password')
    claims['sub'] = 'subject-2'
    with pytest.raises(HTTPException) as err:
        call(password='old-password')
    assert err.value.status_code == 409 and len(db.rows('google_identities')) == 1


@pytest.mark.parametrize('override', [
    {'aud': 'other-client'}, {'iss': 'https://attacker.invalid'}, {'exp': 1},
    {'email_verified': False}, {'sub': ''}, {'email': 'invalid'},
])
def test_claims_reject_wrong_issuer_audience_expiry_and_unverified_email(override):
    claims = {'iss': 'https://accounts.google.com', 'aud': 'test-client', 'exp': time.time() + 600,
              'email_verified': True, 'sub': 'test-sub', 'email': 'student@bmsce.ac.in'}
    with pytest.raises(HTTPException) as err:
        g.validate_google_claims({**claims, **override}, 'test-client')
    assert err.value.status_code == 401

def test_valid_claims_accepted_after_cryptographic_verification():
    claims = {'iss': 'https://accounts.google.com', 'aud': 'test-client', 'exp': time.time() + 600,
              'email_verified': True, 'sub': 'test-sub', 'email': 'student@bmsce.ac.in'}
    assert g.validate_google_claims(claims, 'test-client') == claims

def test_google_signup_email_uses_brevo_and_preserves_other_purposes(monkeypatch):
    from backend.app import email_service
    import httpx
    settings = BackendSettings(database_url='postgresql://invalid', email_api_key='test-key', email_sender='sender@example.test', dev_mode=False)
    requests = []
    monkeypatch.setattr(email_service, 'get_settings', lambda: settings)
    monkeypatch.setattr(email_service.httpx, 'post', lambda url, **kw: requests.append((url, kw)) or httpx.Response(201))
    for purpose in ('verification', 'password_reset', 'google_signup'):
        assert email_service.send_otp('student@bmsce.ac.in', '123456', purpose=purpose)
    assert [r[1]['json']['subject'] for r in requests] == ['UniOLX verification code', 'UniOLX password reset code', 'UniOLX college verification code']
    assert all(r[0] == 'https://api.brevo.com/v3/smtp/email' for r in requests)
    settings.email_sender = ''
    assert not email_service.send_otp('student@bmsce.ac.in', '123456', purpose='google_signup')
    assert len(requests) == 3


def test_integrated_route_returns_existing_session_format_and_preserves_password_recovery(flow, monkeypatch):
    from backend.app import main, password_reset
    from backend.app.auth import decode_token, verify_password
    from backend.app.config import get_settings
    from backend.app.schemas import LoginRequest
    from fastapi.testclient import TestClient
    db, claims, _, _ = flow
    settings = BackendSettings(database_url='postgresql://invalid', jwt_secret='test-' * 12, google_client_id='test-client', dev_mode=False)
    db.execute('INSERT INTO users VALUES (?, ?, ?, ?, ?, ?, ?, ?)', ('existing', 'Old Name', claims['email'], hash_password('old-password'), 'bms', 'CSE', 1, '2026-01-01'))
    db.conn.commit()
    # Preserve the normal serializer/JWT contract rather than a Google-only token.
    def real_session(row, cfg):
        return {'status': 'authenticated', 'token': g.create_token(row['id'], cfg), 'user': main._public_user(dict(row))}
    monkeypatch.setattr(g, '_session', real_session)
    monkeypatch.setitem(main.app.dependency_overrides, get_settings, lambda: settings)
    client = TestClient(main.app)
    config = client.get('/api/auth/google/config')
    assert config.status_code == 200 and config.json() == {'client_id': 'test-client'}
    assert client.post('/api/auth/google', json={'id_token': 'mock'}).json()['status'] == 'password_required'
    response = client.post('/api/auth/google', json={'id_token': 'mock', 'password': 'old-password'})
    assert response.status_code == 200
    body = response.json()
    assert body['user']['id'] == 'existing' and body['user']['collegeId'] == 'bms'
    assert body['user']['isVerified'] and 'password_hash' not in body['user']
    assert decode_token(body['token'], settings)['sub'] == 'existing'
    # Verify both the existing password login and password reset remain functional.
    assert main.login(LoginRequest(email=claims['email'], password='old-password'), settings).user['id'] == 'existing'
    codes = []
    monkeypatch.setattr(password_reset, 'send_otp', lambda email, code, purpose: codes.append(code) or True)
    password_reset.forgot_password(password_reset.RecoveryRequest(email=claims['email']), settings)
    assert len(codes) == 1
    password_reset.reset_password(password_reset.ResetRequest(email=claims['email'], code=codes[0], password='new-password'), settings)
    assert verify_password('new-password', db.rows('users')[0]['password_hash'])
    assert main.login(LoginRequest(email=claims['email'], password='new-password'), settings).user['id'] == 'existing'
    assert client.post('/api/auth/google', json={'id_token': 'mock'}).json()['user']['id'] == 'existing'
    assert len(db.rows('google_identities')) == 1
