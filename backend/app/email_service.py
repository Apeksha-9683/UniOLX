import logging

import httpx

from backend.app.config import get_settings

logger = logging.getLogger(__name__)


def send_otp(to_email: str, code: str, purpose: str = "verification") -> bool:
    settings = get_settings()
    if settings.dev_mode and purpose not in ("password_reset", "google_signup"):
        print(f"DEV_MODE: verification code for {to_email} is {code}")
        return True
    if not settings.email_api_key or (purpose == "google_signup" and not settings.email_sender):
        logger.error("Brevo API key or sender email is not configured")
        return False
    label = {"password_reset": "password reset", "google_signup": "college verification"}.get(purpose, "verification")
    try:
        response = httpx.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={"api-key": settings.email_api_key},
            json={
                "subject": f"UniOLX {label} code",
                "textContent": f"Hi, your UniOLX {label} code is {code}. It expires in 10 minutes.",
                "htmlContent": f"Hi, your UniOLX {label} code is <b>{code}</b>. It expires in 10 minutes.",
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
