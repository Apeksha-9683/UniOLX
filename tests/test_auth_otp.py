import hashlib
import logging
import re
from contextlib import contextmanager
from unittest.mock import MagicMock

import httpx
import pytest
from fastapi import HTTPException

from backend.app import email_service, main as backend_main, remove_demo_user
from backend.app.config import BackendSettings
from backend.app.schemas import AuthRequest, LoginRequest, ResendOtpRequest, VerifyOtpRequest

OTP_CODE_COLUMNS = frozenset({
    "ID",
    "USER_ID",
    "CODE_HASH",
    "EXPIRES_AT",
    "FAILED_ATTEMPTS",
    "SEND_COUNT",
    "LAST_SENT_AT",
})
_OTP_SQL_STOPWORDS = frozenset({
    "SELECT", "FROM", "WHERE", "ORDER", "BY", "DESC", "LIMIT", "INSERT", "INTO",
    "VALUES", "UPDATE", "SET", "DELETE",
})


def _otp_query_columns(sql: str) -> set[str]:
    cleaned = re.sub(r"--.*", "", sql)
    tokens = re.findall(r"[A-Z_][A-Z0-9_]*", cleaned.upper())
    return {
        token
        for token in tokens
        if token not in _OTP_SQL_STOPWORDS and token != "OTP_CODES"
    }


def _assert_known_otp_columns(sql: str) -> None:
    unknown_columns = _otp_query_columns(sql) - OTP_CODE_COLUMNS
    assert not unknown_columns, f"Unknown otp_codes column(s) in query: {sorted(unknown_columns)}"

class FakeResult:
    def __init__(self, rows=None):
        self.rows = rows or []

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class FakeConnection:
    def __init__(self):
        self.users = []
        self.otp_codes = {}
        self.in_failed_transaction = False
        self.last_error = None
        self.colleges = [
            {
                "id": "11111111-1111-4111-8111-111111111111",
                "name": "R.V. College of Engineering",
                "short_name": "RVCE",
                "city": "Bengaluru",
                "state": "Karnataka",
                "domain": "rvce.edu.in",
                "status": "verified",
                "campus_spots_json": "[]",
                "popular_branches_json": "[]",
            },
        ]

    def rollback(self) -> None:
        self.in_failed_transaction = False
        self.last_error = None

    def execute(self, sql, params=()):
        sql_upper = sql.upper()
        if self.in_failed_transaction:
            raise Exception("InFailedSqlTransaction")
        if "OTP_CODES" in sql_upper:
            _assert_known_otp_columns(sql)
        if "INSERT INTO USERS" in sql_upper:
            user = {
                "id": params[0],
                "name": params[1],
                "email": params[2],
                "password_hash": params[3],
                "college_id": params[4],
                "branch": params[5],
                "is_verified": params[6],
                "created_at": params[7],
            }
            for existing in self.users:
                if existing["email"] == user["email"]:
                    self.in_failed_transaction = True
                    raise Exception("duplicate key value violates unique constraint users_email_key")
            self.users.append(user)
            return FakeResult()
        if "SELECT * FROM USERS" in sql_upper:
            if "WHERE EMAIL" in sql_upper:
                for user in self.users:
                    if user["email"] == params[0]:
                        return FakeResult([user])
                return FakeResult()
            for user in self.users:
                if user["id"] == params[0]:
                    return FakeResult([user])
            return FakeResult()
        if "INSERT INTO OTP_CODES" in sql_upper:
            self.otp_codes[params[1]] = {
                "id": params[0],
                "user_id": params[1],
                "code_hash": params[2],
                "expires_at": params[3],
                "failed_attempts": params[4],
                "send_count": params[5],
                "last_sent_at": params[6],
            }
            return FakeResult()
        if "SELECT * FROM OTP_CODES" in sql_upper:
            record = self.otp_codes.get(params[0])
            return FakeResult([record] if record else [])
        if "UPDATE OTP_CODES" in sql_upper:
            record = next((r for r in self.otp_codes.values() if r["id"] == params[1]), None)
            if record is not None:
                record["failed_attempts"] = params[0]
            return FakeResult()
        if "DELETE FROM OTP_CODES" in sql_upper:
            self.otp_codes.pop(params[0], None)
            return FakeResult()
        if "UPDATE USERS" in sql_upper:
            user = next((u for u in self.users if u["id"] == params[-1]), None)
            if user is not None:
                user["name"] = params[0]
                user["college_id"] = params[1]
                user["branch"] = params[2]
            return FakeResult()
        if "DELETE FROM USERS" in sql_upper:
            self.users = [user for user in self.users if user["id"] != params[0]]
            return FakeResult()
        if "SELECT * FROM COLLEGES" in sql_upper:
            for college in self.colleges:
                if college["id"] == params[0]:
                    return FakeResult([college])
            return FakeResult()
        return FakeResult()


class FakeDatabase:
    instance = None

    def __init__(self):
        self.conn = FakeConnection()

    @classmethod
    def from_settings(cls):
        return cls.instance

    def connection(self):
        return _ctx(self.conn)


@contextmanager
def _ctx(conn):
    yield conn


@pytest.fixture
def settings():
    return BackendSettings(DATABASE_URL="postgresql://postgres:password@localhost:5432/uniolx", DEV_MODE=True)


@pytest.fixture
def db(monkeypatch):
    fake = FakeDatabase()
    FakeDatabase.instance = fake
    monkeypatch.setattr(backend_main, "Database", FakeDatabase)
    monkeypatch.setattr(backend_main, "send_otp", lambda email, code: True)
    return fake


def _register(settings, email, college_id="11111111-1111-4111-8111-111111111111"):
    return backend_main.register(
        AuthRequest(
            name="Test Student",
            email=email,
            password="password123",
            college_id=college_id,
            branch="Computer Science",
        ),
        settings=settings,
    )


def test_verify_wrong_code(db, settings):
    email = "student.rvce@rvce.edu.in"
    _register(settings, email)
    with pytest.raises(HTTPException) as exc_info:
        backend_main.verify_otp(VerifyOtpRequest(email=email, code="000000"), settings=settings)
    assert exc_info.value.status_code == 400
    assert "Invalid" in str(exc_info.value.detail)


def test_verify_expired_code(db, settings):
    email = "student.rvce@rvce.edu.in"
    _register(settings, email)
    user = db.conn.users[-1]
    db.conn.otp_codes[user["id"]] = {
        "id": "otp-1",
        "user_id": user["id"],
        "code_hash": hashlib.sha256(b"000000").hexdigest(),
        "expires_at": "2020-01-01T00:00:00+00:00",
        "failed_attempts": 0,
        "send_count": 1,
        "last_sent_at": "2026-01-01T00:00:00+00:00",
    }
    with pytest.raises(HTTPException) as exc_info:
        backend_main.verify_otp(VerifyOtpRequest(email=email, code="000000"), settings=settings)
    assert exc_info.value.status_code == 400
    assert "expired" in str(exc_info.value.detail).lower()


def test_verify_attempt_limit(db, settings):
    email = "student.rvce@rvce.edu.in"
    _register(settings, email)
    for _ in range(4):
        with pytest.raises(HTTPException) as exc_info:
            backend_main.verify_otp(VerifyOtpRequest(email=email, code="000000"), settings=settings)
        assert exc_info.value.status_code == 400
    with pytest.raises(HTTPException) as exc_info:
        backend_main.verify_otp(VerifyOtpRequest(email=email, code="000000"), settings=settings)
    assert exc_info.value.status_code == 429


def test_resend_limit(db, settings):
    email = "student.rvce@rvce.edu.in"
    _register(settings, email)
    for _ in range(2):
        result = backend_main.resend_otp(ResendOtpRequest(email=email), settings=settings)
        assert result == {"message": "Verification code sent"}
    with pytest.raises(HTTPException) as exc_info:
        backend_main.resend_otp(ResendOtpRequest(email=email), settings=settings)
    assert exc_info.value.status_code == 429


def test_public_email_rejected(db, settings):
    with pytest.raises(HTTPException) as exc_info:
        _register(settings, "student.gmail.com")
    assert exc_info.value.status_code == 400
    assert "not allowed" in str(exc_info.value.detail)


def test_unverified_login_refused(db, settings):
    email = "student.rvce@rvce.edu.in"
    _register(settings, email)
    with pytest.raises(HTTPException) as exc_info:
        backend_main.login(LoginRequest(email=email, password="password123"), settings=settings)
    assert exc_info.value.status_code == 403


def test_register_existing_unverified_returns_verification_message(db, settings):
    email = "student.rvce@rvce.edu.in"
    assert _register(settings, email) == {"message": "Verification code Sent"}

    user = db.conn.users[-1]
    user["name"] = "Old Name"
    user["college_id"] = "22222222-2222-4222-8222-222222222222"
    user["branch"] = "Mechanical"

    result = _register(settings, email)
    assert result == {"message": "Verification code Sent"}
    assert db.conn.users[-1]["name"] == "Test Student"
    assert db.conn.users[-1]["college_id"] == "11111111-1111-4111-8111-111111111111"


def test_register_existing_verified_returns_conflict(db, settings):
    email = "student.rvce@rvce.edu.in"
    _register(settings, email)
    db.conn.users[-1]["is_verified"] = 1

    with pytest.raises(HTTPException) as exc_info:
        _register(settings, email)
    assert exc_info.value.status_code == 409
    assert exc_info.value.detail == "Email is already registered"


def test_register_duplicate_key_rolls_back_and_rechecks_unverified(db, settings, monkeypatch):
    email = "student.rvce@rvce.edu.in"
    _register(settings, email)
    user = db.conn.users[-1]
    user["name"] = "Old Name"
    user["college_id"] = "22222222-2222-4222-8222-222222222222"
    user["branch"] = "Mechanical"

    original_execute = FakeConnection.execute
    select_calls = {"count": 0}

    def fake_execute(self, sql, params=()):
        sql_upper = sql.upper()
        if "SELECT * FROM USERS" in sql_upper and select_calls["count"] == 0:
            select_calls["count"] += 1
            return FakeResult()
        return original_execute(self, sql, params)

    monkeypatch.setattr(FakeConnection, "execute", fake_execute)

    result = _register(settings, email)
    assert result == {"message": "Verification code Sent"}
    assert db.conn.in_failed_transaction is False
    assert db.conn.users[-1]["name"] == "Test Student"


def test_send_otp_failure_logs_status_without_leaking_key_or_code(settings, monkeypatch, caplog):
    settings.dev_mode = False
    settings.email_api_key = "brevo-api-key-abcdef1234567890abcdef"
    monkeypatch.setattr(email_service, "get_settings", lambda: settings)

    response = httpx.Response(
        401,
        json={"code": "unauthorized", "message": "Invalid API key"},
        request=httpx.Request("POST", "https://api.brevo.com/v3/smtp/email"),
    )
    monkeypatch.setattr(email_service.httpx, "post", lambda *args, **kwargs: response)

    with caplog.at_level(logging.ERROR, logger="backend.app.email_service"):
        sent = email_service.send_otp("student.rvce@rvce.edu.in", "654321")

    assert sent is False
    error_records = [record for record in caplog.records if record.levelno == logging.ERROR]
    assert len(error_records) == 1
    log_line = error_records[0].getMessage()
    assert "status_code=401" in log_line
    assert "unauthorized" in log_line
    assert "Invalid API key" in log_line
    assert settings.email_api_key not in log_line
    assert "654321" not in log_line


def test_send_otp_payload_uses_brevo_fields(settings, monkeypatch):
    settings.dev_mode = False
    settings.email_api_key = "brevo-api-key-abcdef1234567890abcdef"
    settings.email_sender = "no-reply@uniolx.com"
    settings.email_sender_name = "UniOLX"
    monkeypatch.setattr(email_service, "get_settings", lambda: settings)

    response = httpx.Response(
        201,
        json={"messageId": "<2026.11.12.123456@example.com>"},
        request=httpx.Request("POST", "https://api.brevo.com/v3/smtp/email"),
    )
    post_mock = MagicMock(return_value=response)
    monkeypatch.setattr(email_service.httpx, "post", post_mock)

    assert email_service.send_otp("student.rvce@rvce.edu.in", "654321") is True

    post_mock.assert_called_once()
    assert post_mock.call_args.kwargs["headers"] == {"api-key": settings.email_api_key}
    payload = post_mock.call_args.kwargs["json"]
    assert payload["sender"] == {"name": "UniOLX", "email": "no-reply@uniolx.com"}
    assert payload["to"] == [{"email": "student.rvce@rvce.edu.in"}]
    assert payload["subject"] == "UniOLX verification code"
    html_body = f"Hi, your UniOLX verification code is <b>654321</b>. It expires in 10 minutes."
    text_body = f"Hi, your UniOLX verification code is 654321. It expires in 10 minutes."
    assert payload["htmlContent"] == html_body
    assert payload["textContent"] == text_body
    assert "from" not in payload
    assert "html" not in payload
    assert "text" not in payload


DEMO_EMAIL = "aarav.sharma.cs22@rvce.edu.in"


def _demo_user_record(user_id: str = "demo-user-aarav", email: str = DEMO_EMAIL, is_verified: int = 0) -> dict:
    return {
        "id": user_id,
        "name": "Aarav Sharma",
        "email": email,
        "password_hash": "salt$hash",
        "college_id": "11111111-1111-4111-8111-111111111111",
        "branch": "Computer Science",
        "is_verified": is_verified,
        "created_at": "2026-01-01T00:00:00+00:00",
    }


def test_remove_demo_user_dry_run_deletes_nothing(db, settings, monkeypatch):
    monkeypatch.setattr(remove_demo_user, "Database", FakeDatabase)
    demo_user = _demo_user_record()
    db.conn.users.append(demo_user)
    db.conn.otp_codes[demo_user["id"]] = {
        "id": "otp-demo-1",
        "user_id": demo_user["id"],
        "code_hash": "hash",
        "expires_at": "2026-01-01T00:00:00+00:00",
        "failed_attempts": 0,
        "send_count": 1,
        "last_sent_at": "2026-01-01T00:00:00+00:00",
    }

    state = remove_demo_user.dry_run(DEMO_EMAIL)

    assert state["status"] == "found"
    assert state["id"] == "demo-user-aarav"
    assert state["email"] == DEMO_EMAIL
    assert state["is_verified"] is False
    assert state["stats"]["otp_codes"] == 1
    assert demo_user["id"] in db.conn.otp_codes
    assert any(user["id"] == "demo-user-aarav" for user in db.conn.users)


def test_remove_demo_user_confirm_deletes_only_target_user(db, settings, monkeypatch):
    monkeypatch.setattr(remove_demo_user, "Database", FakeDatabase)
    demo_user = _demo_user_record()
    db.conn.users.append(demo_user)
    db.conn.users.append(_demo_user_record(user_id="usr_real_002", email="real.student@rvce.edu.in"))
    db.conn.otp_codes[demo_user["id"]] = {
        "id": "otp-demo-1",
        "user_id": demo_user["id"],
        "code_hash": "hash",
        "expires_at": "2026-01-01T00:00:00+00:00",
        "failed_attempts": 0,
        "send_count": 1,
        "last_sent_at": "2026-01-01T00:00:00+00:00",
    }

    state = remove_demo_user.confirm_delete(DEMO_EMAIL)

    assert state["status"] == "deleted"
    assert not any(user["id"] == "demo-user-aarav" for user in db.conn.users)
    assert any(user["id"] == "usr_real_002" for user in db.conn.users)
    assert demo_user["id"] not in db.conn.otp_codes


def test_remove_demo_user_blocks_dependent_on_other_user(db, settings, monkeypatch):
    monkeypatch.setattr(remove_demo_user, "Database", FakeDatabase)
    demo_user = _demo_user_record()
    db.conn.users.append(demo_user)
    db.conn.users.append(_demo_user_record(user_id="usr_real_002", email="real.student@rvce.edu.in"))

    original_execute = FakeConnection.execute

    def fake_execute(self, sql, params=()):
        sql_upper = sql.upper()
        if "SELECT * FROM TRADES" in sql_upper:
            return FakeResult([
                {"id": "trd_999", "buyer_id": demo_user["id"], "seller_id": "usr_real_002", "price": 100},
            ])
        return original_execute(self, sql, params)

    monkeypatch.setattr(FakeConnection, "execute", fake_execute)

    state = remove_demo_user.confirm_delete(DEMO_EMAIL)

    assert state["status"] == "blocked"
    assert state["blocking"]
    assert any(user["id"] == "demo-user-aarav" for user in db.conn.users)
