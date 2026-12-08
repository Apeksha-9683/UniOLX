"""Google ID-token sign-in. No seed data or legacy OTP records are modified."""
import hashlib
import hmac
import secrets
import time
import uuid
from datetime import UTC, datetime, timedelta
import logging
import re
import threading
from contextlib import contextmanager

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.app.auth import create_token, hash_password, verify_password
from backend.app.config import BackendSettings, get_settings
from backend.app.db import Database
from backend.app.email_service import send_otp
from backend.app.serializers import college_names

router = APIRouter(prefix='/api/auth/google')


logger = logging.getLogger(__name__)
_CERT_URL = 'https://www.googleapis.com/oauth2/v1/certs'
_cert_lock = threading.Lock()
_cert_cache = None


def _certificate_request(request):
    """Cache only Google's public certificates, never tokens or claims."""
    def fetch(url, method='GET', body=None, headers=None, timeout=None, **kwargs):
        global _cert_cache
        cacheable = url == _CERT_URL and method.upper() == 'GET' and body is None
        if cacheable:
            with _cert_lock:
                if _cert_cache is not None and time.monotonic() < _cert_cache[0]:
                    return _cert_cache[1]
        started = time.monotonic()
        try:
            response = request(url, method=method, body=body, headers=headers,
                               timeout=(3.0, 6.0), **kwargs)
        finally:
            logger.info('Google certificate network request took %.2fs', time.monotonic() - started)
        if cacheable and response.status == 200:
            h = {k.lower(): str(v) for k, v in response.headers.items()}
            control = h.get('cache-control', '').lower()
            match = re.search(r'(?:^|,)\s*max-age=(\d+)(?:\s*,|\s*$)', control)
            if match and 'no-store' not in control and 'no-cache' not in control:
                try:
                    ttl = min(300, int(match.group(1)) - int(h.get('age', '0')))
                except ValueError:
                    ttl = 0
                if ttl > 0:
                    with _cert_lock:
                        _cert_cache = (started + ttl, response)
        return response
    return fetch


@contextmanager
def _timed(stage):
    start = time.monotonic()
    try:
        yield
    finally:
        logger.info('Google auth: %s took %.2fs', stage, time.monotonic() - start)


class GoogleRequest(BaseModel):
    id_token: str = Field(min_length=1, max_length=12000)
    college_id: str | None = Field(default=None, max_length=120)
    password: str | None = Field(default=None, min_length=1, max_length=200)
    code: str | None = Field(default=None, pattern=r'^[0-9]{6}$')
    resend: bool = False


@router.get('/config')
def config(settings: BackendSettings = Depends(get_settings)):
    return {'client_id': settings.google_client_id if not settings.dev_mode else ''}


def verify_google_token(token: str, settings: BackendSettings) -> dict:
    if not settings.google_client_id or settings.dev_mode:
        raise HTTPException(503, 'Google sign-in is not configured in normal mode.')
    try:
        from google.auth.exceptions import GoogleAuthError, TransportError
        from google.auth.transport import requests as google_requests
        from google.oauth2 import id_token
    except ImportError as exc:
        raise HTTPException(503, 'Google authentication dependency is not installed.') from exc
    try:
        import requests
        with requests.Session() as session:
            claims = id_token.verify_oauth2_token(
                token, _certificate_request(google_requests.Request(session=session)),
                settings.google_client_id)
    except TransportError as exc:
        raise HTTPException(503, 'Cannot reach Google. Please try again.') from exc
    except (GoogleAuthError, ValueError) as exc:
        raise HTTPException(401, 'Invalid or expired Google credential.') from exc
    return validate_google_claims(claims, settings.google_client_id)


def validate_google_claims(claims: dict, client_id: str) -> dict:
    if (claims.get('iss') not in ('accounts.google.com', 'https://accounts.google.com')
        or claims.get('aud') != client_id
        or not isinstance(claims.get('exp'), (int, float)) or claims['exp'] <= time.time()
        or claims.get('email_verified') is not True
        or not isinstance(claims.get('sub'), str) or not 1 <= len(claims['sub']) <= 255
        or not isinstance(claims.get('email'), str) or len(claims['email']) > 254
        or claims['email'].count('@') != 1):
        raise HTTPException(401, 'Google credential or verified email is invalid.')
    return claims


def _digest(settings, subject, email, college, code):
    value = '\0'.join(('google-signup-v1', subject, email, college, code))
    return hmac.new(settings.jwt_secret.encode(), value.encode(), hashlib.sha256).hexdigest()


def _eligible_colleges(connection, email):
    domain = email.rsplit('@', 1)[1]
    if domain in ('gmail.com', 'googlemail.com', 'outlook.com', 'yahoo.com', 'hotmail.com', 'icloud.com', 'proton.me', 'proton.com'):
        return []
    rows = connection.execute("SELECT id, name, domain FROM colleges WHERE status = 'verified'").fetchall()
    matches = []
    for row in rows:
        expected = (row.get('domain') or '').strip().casefold()
        if expected and (domain == expected or domain.endswith('.' + expected)):
            matches.append({'id': row['id'], 'name': row['name']})
    return matches


def _link(connection, subject, uid):
    linked = connection.execute('INSERT INTO google_identities (google_subject, user_id) VALUES (?, ?) ON CONFLICT DO NOTHING RETURNING user_id', (subject, uid)).fetchone()
    if not linked:
        existing = connection.execute('SELECT user_id FROM google_identities WHERE google_subject = ?', (subject,)).fetchone()
        if not existing or existing['user_id'] != uid:
            raise HTTPException(409, 'This account is already linked to another Google identity.')


def _session(row, settings):
    # Reuse the existing public-user serializer and JWT implementation.
    from backend.app.main import _public_user
    return {'status': 'authenticated', 'token': create_token(row['id'], settings), 'user': _public_user(dict(row))}


@router.post('')
def google_auth(payload: GoogleRequest, settings: BackendSettings = Depends(get_settings)):
    with _timed('token verification'):
        claims = verify_google_token(payload.id_token, settings)
    with _timed('account lookup/linking and verification'):
        return _authenticate_google(payload, settings, claims)


def _authenticate_google(payload, settings, claims):
    subject = claims['sub']
    email = claims['email'].strip().casefold()
    now = datetime.now(UTC)
    failure = None
    authenticated = None
    with Database.from_settings().connection() as connection:
        # Serialize requests for this Google subject, including concurrent first sign-ups.
        connection.execute('SELECT pg_advisory_xact_lock(hashtextextended(?, 0))', (subject,))
        row = connection.execute('SELECT u.* FROM users u JOIN google_identities g ON g.user_id = u.id WHERE g.google_subject = ? FOR UPDATE OF u', (subject,)).fetchone()
        if row:
            if row['email'].casefold() != email or not row['is_verified']:
                raise HTTPException(403, 'The linked account is unavailable or its email has changed.')
            authenticated = row
        else:
            row = connection.execute('SELECT * FROM users WHERE email = ? FOR UPDATE', (email,)).fetchone()
            if row:
                if not row['is_verified']:
                    raise HTTPException(403, 'Verify your existing college account using the regular sign-up flow first.')
                if not payload.password:
                    return {'status': 'password_required', 'email': email}
                if not verify_password(payload.password, row['password_hash']):
                    raise HTTPException(401, 'Incorrect existing UniOLX password.')
                _link(connection, subject, row['id'])
                authenticated = row
            else:
                colleges = _eligible_colleges(connection, email)
                if not colleges:
                    raise HTTPException(400, 'Use your institutional Google account. Its domain must match a verified college. Alternatively, use regular registration.')
                if len(colleges) > 1 and not payload.college_id:
                    return {'status': 'college_required', 'email': email, 'colleges': colleges}
                college = payload.college_id or colleges[0]['id']
                if college not in {c['id'] for c in colleges}:
                    raise HTTPException(400, 'The Google email does not match the selected college.')
                challenge = connection.execute('SELECT * FROM google_signup_challenges WHERE google_subject = ? FOR UPDATE', (subject,)).fetchone()
                if payload.code is not None:
                    if (not challenge or challenge['email'] != email or challenge['college_id'] != college
                        or now >= datetime.fromisoformat(challenge['expires_at']) or challenge['attempts'] >= 5):
                        raise HTTPException(400, 'Invalid or expired verification code. Request a new code.')
                    expected = _digest(settings, subject, email, college, payload.code)
                    if not hmac.compare_digest(expected, challenge['code_hash']):
                        connection.execute('UPDATE google_signup_challenges SET attempts = attempts + 1 WHERE google_subject = ?', (subject,))
                        failure = HTTPException(400, 'Invalid verification code. After five attempts, request a new code.')
                    else:
                        uid = str(uuid.uuid4())
                        name = str(claims.get('name') or email.split('@', 1)[0])[:120]
                        authenticated = connection.execute('''INSERT INTO users (id, name, email, password_hash, college_id, branch, is_verified, created_at)
                            VALUES (?, ?, ?, ?, ?, ?, 1, ?) ON CONFLICT (email) DO NOTHING RETURNING *''',
                            (uid, name, email, hash_password(secrets.token_urlsafe(48)), college, 'Undergraduate', now.isoformat())).fetchone()
                        if not authenticated:
                            raise HTTPException(409, 'An account already uses this email. Sign in and link it with your existing password.')
                        _link(connection, subject, uid)
                        connection.execute('DELETE FROM google_signup_challenges WHERE google_subject = ?', (subject,))
                else:
                    # A repeat popup reuses an active code. Explicit resend is rate limited.
                    if challenge:
                        same = challenge['email'] == email and challenge['college_id'] == college
                        valid = now < datetime.fromisoformat(challenge['expires_at']) and challenge['attempts'] < 5
                        elapsed = (now - datetime.fromisoformat(challenge['last_sent_at'])).total_seconds()
                        if same and valid and not payload.resend:
                            return {'status': 'otp_required', 'email': email, 'college_id': college}
                        if elapsed < 60:
                            raise HTTPException(429, 'Please wait 60 seconds between verification emails.')
                        window = datetime.fromisoformat(challenge['window_started_at'])
                        count = challenge['send_count'] if now - window < timedelta(minutes=10) else 0
                        if count >= 3:
                            raise HTTPException(429, 'Too many verification emails. Try again later.')
                    else:
                        count, window = 0, now
                    if not count:
                        window = now
                    code = f'{secrets.randbelow(1_000_000):06d}'
                    connection.execute('''INSERT INTO google_signup_challenges
                        (google_subject, email, college_id, code_hash, expires_at, attempts, send_count, last_sent_at, window_started_at)
                        VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?) ON CONFLICT (google_subject) DO UPDATE SET
                        email=EXCLUDED.email, college_id=EXCLUDED.college_id, code_hash=EXCLUDED.code_hash,
                        expires_at=EXCLUDED.expires_at, attempts=0, send_count=EXCLUDED.send_count,
                        last_sent_at=EXCLUDED.last_sent_at, window_started_at=EXCLUDED.window_started_at''',
                        (subject, email, college, _digest(settings, subject, email, college, code), (now + timedelta(minutes=10)).isoformat(), count + 1, now.isoformat(), window.isoformat()))
                    with _timed('Brevo email delivery'):
                        sent = send_otp(email, code, purpose='google_signup')
                    if not sent:
                        raise HTTPException(503, 'Could not send your college verification email. Check Brevo configuration or try again.')
                    return {'status': 'otp_required', 'email': email, 'college_id': college}
        if authenticated is not None:
            authenticated = dict(authenticated)
            authenticated["_college_names"] = college_names(connection, authenticated["college_id"])
    if failure:
        raise failure
    return _session(authenticated, settings)
