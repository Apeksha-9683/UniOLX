"""Non-destructive checks using the current .env and installed dependencies."""
import getpass
import time
from fastapi import HTTPException
from backend.app.config import get_settings
from backend.app.db import Database, close_database_connections
from backend.app.main import login
from backend.app.schemas import LoginRequest


def main():
    settings = get_settings()
    if settings.dev_mode:
        raise SystemExit('DEV_MODE must be false for the normal-mode test.')
    db = Database.from_settings()
    started = time.monotonic()
    db.check_ready()
    print(f'Core database schema: OK ({time.monotonic() - started:.2f}s)', flush=True)
    with db.connection() as connection:
        missing = []
        for name in ('users', 'colleges', 'listings', 'trades', 'messages', 'conversations', 'wishlist', 'notifications', 'otp_codes', 'google_identities', 'google_signup_challenges'):
            row = connection.execute('SELECT to_regclass(?) AS name', ('public.' + name,)).fetchone()
            if not row or not row['name']:
                missing.append(name)
        print('Required tables: ' + (', '.join(missing) + ' missing' if missing else 'OK'), flush=True)
    print('Google client ID: ' + ('configured' if settings.google_client_id else 'missing'), flush=True)
    print('Brevo configuration: ' + ('configured' if settings.email_api_key and settings.email_sender else 'missing key or sender'), flush=True)
    email = input('College email for optional login test (Enter to skip): ').strip()
    if email:
        password = getpass.getpass('Password (hidden): ')
        started = time.monotonic()
        try:
            response = login(LoginRequest(email=email, password=password), settings)
            assert response.token and response.user.get('isVerified')
            print(f'Password login: OK ({time.monotonic() - started:.2f}s). No token printed.', flush=True)
        except HTTPException as exc:
            print(f'Password login returned HTTP {exc.status_code} after {time.monotonic() - started:.2f}s.', flush=True)
            raise SystemExit(1) from None
    if missing:
        raise SystemExit(1)
    print('Read-only checks finished. External Google, Brevo and AI services were not contacted.', flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        # Never dump a DSN or private credentials into the diagnostic output.
        print('Runtime check failed: ' + type(exc).__name__, flush=True)
        raise SystemExit(1) from None
    finally:
        close_database_connections()
