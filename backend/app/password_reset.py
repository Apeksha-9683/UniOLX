"""Password recovery for verified accounts using purpose-bound, single-use OTPs."""
import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.app.auth import hash_password
from backend.app.config import BackendSettings, get_settings
from backend.app.db import Database
from backend.app.email_service import send_otp

router = APIRouter(prefix='/api/auth')
GENERIC = 'If a verified account exists, a recovery code will be sent to its email.'


class RecoveryRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class ResetRequest(RecoveryRequest):
    code: str = Field(pattern=r'^[0-9]{6}$')
    password: str = Field(min_length=6, max_length=200)


def digest(settings, user_id, code):
    return hmac.new(settings.jwt_secret.encode(), f'password-reset:{user_id}:{code}'.encode(), hashlib.sha256).hexdigest()


@router.post('/forgot-password')
def forgot_password(payload: RecoveryRequest, settings: BackendSettings = Depends(get_settings)):
    now = datetime.now(UTC)
    with Database.from_settings().connection() as connection:
        user = connection.execute('SELECT id, email, is_verified FROM users WHERE email = ? FOR UPDATE', (payload.email.strip().casefold(),)).fetchone()
        if not user or not user['is_verified']:
            return {'message': GENERIC}
        uid = user['id']
        old = connection.execute('SELECT * FROM otp_codes WHERE user_id = ? ORDER BY last_sent_at DESC LIMIT 1', (uid,)).fetchone()
        if old:
            elapsed = now - datetime.fromisoformat(old['last_sent_at'])
            if elapsed < timedelta(seconds=60) or (old['send_count'] >= 3 and elapsed < timedelta(minutes=10)):
                return {'message': GENERIC}
        count = old['send_count'] if old and elapsed < timedelta(minutes=10) else 0
        code = f'{secrets.randbelow(1_000_000):06d}'
        connection.execute('DELETE FROM otp_codes WHERE user_id = ?', (uid,))
        connection.execute('INSERT INTO otp_codes (id, user_id, code_hash, expires_at, failed_attempts, send_count, last_sent_at) VALUES (?, ?, ?, ?, ?, ?, ?)', (str(uuid.uuid4()), uid, digest(settings, uid, code), (now + timedelta(minutes=10)).isoformat(), 0, count + 1, now.isoformat()))
        # Roll back on delivery failure; don't expose whether the account exists.
        if not send_otp(user['email'], code, purpose='password_reset'):
            connection.rollback()
    return {'message': GENERIC}


@router.post('/reset-password')
def reset_password(payload: ResetRequest, settings: BackendSettings = Depends(get_settings)):
    failure = None
    with Database.from_settings().connection() as connection:
        user = connection.execute('SELECT id, is_verified FROM users WHERE email = ? FOR UPDATE', (payload.email.strip().casefold(),)).fetchone()
        otp = connection.execute('SELECT * FROM otp_codes WHERE user_id = ? ORDER BY last_sent_at DESC LIMIT 1', (user['id'],)).fetchone() if user and user['is_verified'] else None
        if not otp or datetime.now(UTC) >= datetime.fromisoformat(otp['expires_at']) or otp['failed_attempts'] >= 5:
            failure = HTTPException(400, 'Invalid or expired recovery code. Request a new code.')
        elif not hmac.compare_digest(otp['code_hash'], digest(settings, user['id'], payload.code)):
            connection.execute('UPDATE otp_codes SET failed_attempts = failed_attempts + 1 WHERE id = ?', (otp['id'],))
            failure = HTTPException(400, 'Invalid or expired recovery code. Request a new code if needed.')
        else:
            connection.execute('UPDATE users SET password_hash = ? WHERE id = ?', (hash_password(payload.password), user['id']))
            connection.execute('DELETE FROM otp_codes WHERE user_id = ?', (user['id'],))
    if failure:
        raise failure
    return {'message': 'Password updated. Sign in with your new password.'}
