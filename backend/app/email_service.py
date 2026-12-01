import logging

import httpx

from backend.app.config import get_settings

logger = logging.getLogger(__name__)


def send_otp(to_email: str, code: str) -> bool:
    settings = get_settings()
    if settings.dev_mode:
        print(f"DEV_MODE: verification code for {to_email} is {code}")
        return True
    if not settings.email_api_key:
        return False
    try:
        response = httpx.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={"api-key": settings.email_api_key},
            json={
                "subject": "UniOLX verification code",
                "textContent": f"Hi, your UniOLX verification code is {code}. It expires in 10 minutes.",
                "htmlContent": f"Hi, your UniOLX verification code is <b>{code}</b>. It expires in 10 minutes.",
                "sender": {"name": settings.email_sender_name, "email": settings.email_sender},
                "to": [{"email": to_email}],
            },
            timeout=10,
        )
    except Exception as exc:
        logger.error("Brevo verification email failed: %s: %s", type(exc).__name__, exc)
        return False
    if response.is_success:
        return True
    error_code = None
    error_message = None
    try:
        error_body = response.json()
        error_code = error_body.get("code")
        error_message = error_body.get("message")
    except Exception:
        error_code = None
        error_message = None
    logger.error(
        "Brevo verification email failed: status_code=%s code=%s message=%s",
        response.status_code,
        error_code,
        error_message,
    )
    return False
