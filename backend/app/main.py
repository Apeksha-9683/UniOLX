import hashlib
import logging
import time
import psycopg
import hmac
import json
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.requests import Request
from backend.app.live_chat import chat_socket, publish_chat

from backend.app.auth import (
    create_token,
    current_user,
    hash_password,
    verify_password,
)
from backend.app.config import BackendSettings, get_settings
from backend.app.db import Database, DatabaseBusy, close_database_connections
from backend.app.email_service import send_otp
def get_rag_service():
    # AI dependencies are optional for core marketplace operations.
    from backend.app.rag_service import get_rag_service as load
    return load()
from backend.app.schemas import (
    AuthRequest,
    AuthResponse,
    HealthResponse,
    ListingCreate,
    ListingUpdate,
    LoginRequest,
    MessageCreate,
    ResendOtpRequest,
    SearchRequest,
    TradeConfirm,
    TradeCreate,
    VerifyOtpRequest,
    ProfileUpdate,
)
from backend.app.serializers import college_names, frontend_listing, listing_images, is_inactive, VISIBILITY_MARKER

logger = logging.getLogger("uvicorn.error")
app = FastAPI(title="UniOLX API", version="1.0.0")

@app.exception_handler(DatabaseBusy)
@app.exception_handler(psycopg.OperationalError)
@app.exception_handler(psycopg.errors.QueryCanceled)
@app.exception_handler(psycopg.errors.LockNotAvailable)
async def database_unavailable(request: Request, exc: Exception):
    logger.warning("Database unavailable: %s %s (%s)", request.method, request.url.path.split("/")[1:3], type(exc).__name__)
    return JSONResponse(status_code=503, content={"detail": "Database temporarily unavailable. Please try again."})

@app.on_event("shutdown")
def close_sessions():
    close_database_connections()

from backend.app.password_reset import router as password_reset_router
app.include_router(password_reset_router)
from backend.app.google_auth import router as google_auth_router
app.include_router(google_auth_router)
app.add_api_websocket_route("/api/ws/chat", chat_socket)


@app.on_event("startup")
def initialize_database() -> None:
    settings = get_settings()
    database = Database.from_settings()
    print("Checking PostgreSQL schema...", flush=True)
    database.check_ready()
    print("PostgreSQL ready.", flush=True)


app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root() -> dict[str, str]:
    return {
        "message": "UniOLX API is running",
        "docs": "/docs",
        "health": "/api/health",
    }


def _public_user(row: dict, connection=None) -> dict:
    result = dict(row)
    result.pop("password_hash", None)
    result["is_verified"] = bool(result.get("is_verified"))
    result.update({
        "collegeId": result.pop("college_id", ""),
        "isVerified": result.pop("is_verified"),
        "joinedDate": result.pop("created_at", ""),
        "year": result.get("year", 1), "semester": result.get("semester", 1),
        "rating": result.get("rating", 5), "totalReviews": result.get("total_reviews", 0),
        "completedTrades": result.get("completed_trades", 0),
    })
    names = result.pop("_college_names", None)
    if names is None:
        if connection is not None:
            names = college_names(connection, result["collegeId"])
        else:
            with Database.from_settings().connection() as conn:
                names = college_names(conn, result["collegeId"])
    result["collegeName"], result["collegeShortName"] = names
    return result


@app.get("/api/health", response_model=HealthResponse)
def health(settings: BackendSettings = Depends(get_settings)) -> HealthResponse:
    database = Database.from_settings()
    try:
        database.check_ready()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database unavailable or schema not initialized") from exc
    # A health request must not perform migrations or initialize external AI models.
    return HealthResponse(status="ok", rag_indexed_listings=None)


@app.get("/health", response_model=HealthResponse, include_in_schema=False)
def health_compatibility(settings: BackendSettings = Depends(get_settings)) -> HealthResponse:
    return health(settings)


def _college_email_allowed(connection: Any, college_id: str, email: str) -> bool:
    row = connection.execute("SELECT * FROM colleges WHERE id = ?", (college_id,)).fetchone()
    email_domain = email.split("@", 1)[1].strip().lower() if "@" in email else ""
    if row is None:
        return False
    if (row.get("domain") or "").strip():
        college_domain = (row.get("domain") or "").strip().lower()
        return bool(email_domain) and (email_domain == college_domain or email_domain.endswith("." + college_domain))
    if not any(email_domain.endswith(tld) for tld in (".ac.in", ".edu.in", ".edu")):
        return False
    public_domains = ("gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "proton.me", "proton.com")
    return email_domain not in public_domains


def _send_verification_code(connection: Any, email: str, user_id: str) -> bool:
    now = datetime.now(UTC)
    otp = connection.execute("SELECT * FROM otp_codes WHERE user_id = ? ORDER BY last_sent_at DESC LIMIT 1", (user_id,)).fetchone()
    send_count = otp["send_count"] if otp is not None else 0
    last_sent_at = datetime.fromisoformat(otp["last_sent_at"]) if otp is not None else None
    if send_count >= 3 and last_sent_at is not None and now - last_sent_at < timedelta(minutes=10):
        return False
    if last_sent_at is not None and now - last_sent_at >= timedelta(minutes=10):
        send_count = 0
    code = f"{secrets.randbelow(1_000_000):06d}"
    connection.execute(
        """INSERT INTO otp_codes (id, user_id, code_hash, expires_at, failed_attempts, send_count, last_sent_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (str(uuid.uuid4()), user_id, hashlib.sha256(code.encode()).hexdigest(), (now + timedelta(minutes=10)).isoformat(), 0, send_count + 1, now.isoformat()),
    )
    return send_otp(email, code)


@app.post("/api/auth/register", status_code=201)
def register(payload: AuthRequest, settings: BackendSettings = Depends(get_settings)) -> dict:
    database = Database.from_settings()
    user_id = str(uuid.uuid4())
    name = payload.name or payload.email.split("@", 1)[0]
    now = datetime.now(UTC).isoformat()
    with database.connection() as connection:
        email = payload.email.casefold().strip()
        if not _college_email_allowed(connection, payload.college_id, email):
            raise HTTPException(status_code=400, detail="Email domain is not allowed for this college")
        existing_row = connection.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if existing_row is not None:
            if existing_row["is_verified"]:
                raise HTTPException(status_code=409, detail="Email is already registered")
            user_id = existing_row["id"]
            connection.execute(
                "UPDATE users SET name = ?, college_id = ?, branch = ? WHERE id = ?",
                (name, payload.college_id, payload.branch, user_id),
            )
        else:
            try:
                connection.execute(
                    """INSERT INTO users (id, name, email, password_hash, college_id, branch, is_verified, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        user_id,
                        name,
                        email,
                        hash_password(payload.password),
                        payload.college_id,
                        payload.branch,
                        0,
                        now,
                    ),
                )
            except Exception as exc:
                if "UNIQUE" not in str(exc).upper():
                    raise
                connection.rollback()
                existing_row = connection.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
                if existing_row is None or existing_row["is_verified"]:
                    raise HTTPException(status_code=409, detail="Email is already registered") from exc
                user_id = existing_row["id"]
                connection.execute(
                    "UPDATE users SET name = ?, college_id = ?, branch = ? WHERE id = ?",
                    (name, payload.college_id, payload.branch, user_id),
                )
        sent = _send_verification_code(connection, payload.email, user_id)
        if not sent:
            raise HTTPException(status_code=503, detail="Could not send the verification code. Please try again later.")
    return {"message": "Verification code Sent"}


@app.post("/api/auth/verify-otp")
def verify_otp(payload: VerifyOtpRequest, settings: BackendSettings = Depends(get_settings)) -> AuthResponse:
    database = Database.from_settings()
    failure = None
    with database.connection() as connection:
        row = connection.execute("SELECT * FROM users WHERE email = ?", (payload.email.casefold(),)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="User not found")
        if row["is_verified"]:
            raise HTTPException(status_code=400, detail="Email already verified")
        otp = connection.execute("SELECT * FROM otp_codes WHERE user_id = ? ORDER BY last_sent_at DESC LIMIT 1", (row["id"],)).fetchone()
        if otp is None:
            raise HTTPException(status_code=400, detail="No verification code requested")
        if datetime.now(UTC) > datetime.fromisoformat(otp["expires_at"]):
            raise HTTPException(status_code=400, detail="Verification code expired")
        if (otp["failed_attempts"] or 0) >= 5:
            raise HTTPException(status_code=429, detail="Too many failed attempts. Please request a new code.")
        code_hash = hashlib.sha256(payload.code.encode()).hexdigest()
        if not hmac_compare(code_hash, otp["code_hash"]):
            failed_attempts = (otp["failed_attempts"] or 0) + 1
            connection.execute("UPDATE otp_codes SET failed_attempts = ? WHERE id = ?", (failed_attempts, otp["id"]))
            failure = HTTPException(status_code=429 if failed_attempts >= 5 else 400,
                                    detail="Too many failed attempts. Please request a new code." if failed_attempts >= 5 else "Invalid verification code")
        else:
            connection.execute("DELETE FROM otp_codes WHERE id = ?", (otp["id"],))
            connection.execute("UPDATE users SET is_verified = 1 WHERE id = ?", (row["id"],))
            user_id = row["id"]
            token = create_token(user_id, settings)
            user_row = connection.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            public = _public_user(dict(user_row), connection)
    if failure:
        raise failure
    return AuthResponse(token=token, user=public)


@app.post("/api/auth/resend-otp")
def resend_otp(payload: ResendOtpRequest, settings: BackendSettings = Depends(get_settings)) -> dict:
    database = Database.from_settings()
    with database.connection() as connection:
        row = connection.execute("SELECT * FROM users WHERE email = ?", (payload.email.casefold(),)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="User not found")
        if row["is_verified"]:
            raise HTTPException(status_code=400, detail="Email already verified")
        sent = _send_verification_code(connection, payload.email, row["id"])
        if not sent:
            raise HTTPException(status_code=429, detail="Too many verification code requests. Please try again later.")
    return {"message": "Verification code sent"}


@app.post("/api/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, settings: BackendSettings = Depends(get_settings)) -> AuthResponse:
    started = time.monotonic()
    database = Database.from_settings()
    with database.connection() as connection:
        row = connection.execute(
            "SELECT * FROM users WHERE email = ?", (payload.email.strip().casefold(),)
        ).fetchone()
        if row is None or not verify_password(payload.password, row["password_hash"]):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
        if not row["is_verified"]:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail={"message": "Email not verified. Please request a verification code.", "code": "EMAIL_NOT_VERIFIED"})
        public = _public_user(dict(row), connection)
    logger.info("Password sign-in completed in %.2fs", time.monotonic() - started)
    return AuthResponse(token=create_token(row["id"], settings), user=public)

@app.get("/api/me")
def me(user: dict = Depends(current_user)) -> dict:
    return _public_user(user)

@app.patch("/api/me")
def update_me(payload: ProfileUpdate, user: dict = Depends(current_user), settings: BackendSettings = Depends(get_settings)) -> dict:
    database = Database.from_settings()
    values = payload.model_dump(exclude_none=True)
    allowed = {k: v for k, v in values.items() if k in {"name", "branch", "avatar"}}
    if allowed:
        with database.connection() as connection:
            connection.execute(
                f"UPDATE users SET {', '.join(f'{k} = ?' for k in allowed)} WHERE id = ?",
                (*allowed.values(), user["id"]),
            )
            row = connection.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
            return _public_user(dict(row), connection)
    else:
        row = user
    return _public_user(dict(row))

@app.get("/api/colleges")
def list_colleges(query: str | None = None, settings: BackendSettings = Depends(get_settings)) -> list[dict]:
    database = Database.from_settings()
    with database.connection() as connection:
        rows = connection.execute("SELECT * FROM colleges ORDER BY name").fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item.update({"shortName": item.pop("short_name"), "campusSpots": json.loads(item.pop("campus_spots_json")), "popularBranches": json.loads(item.pop("popular_branches_json")), "isVerified": item.pop("status") == "verified"})
        if not query or query.casefold() in f"{item['name']} {item['shortName']} {item['city']} {item['state']}".casefold():
            result.append(item)
    return result if not query else result[:10]

@app.get("/api/colleges/{college_id}")
def get_college(college_id: str, settings: BackendSettings = Depends(get_settings)) -> dict:
    rows = list_colleges(settings=settings)
    return next((x for x in rows if x["id"].casefold() == college_id.casefold()), None) or (_ for _ in ()).throw(HTTPException(404, "College not found"))

@app.post("/api/colleges", status_code=201)
def request_college(payload: dict, settings: BackendSettings = Depends(get_settings)) -> dict:
    college_id = f"col_req_{uuid.uuid4().hex[:12]}"
    name = str(payload.get("name") or payload.get("collegeName") or "").strip()
    if not name: raise HTTPException(422, "College name is required")
    with Database.from_settings().connection() as connection:
        connection.execute("INSERT INTO colleges (id,name,short_name,city,state,domain,status) VALUES (?,?,?,?,?,?,?)",
                           (college_id, name, name.split()[0], str(payload.get("city", "")), str(payload.get("state", "India")), payload.get("domain"), "pending"))
    return next(x for x in list_colleges(settings=settings) if x["id"] == college_id)


@app.get("/api/listings")
def list_listings(
    college_id: str | None = Query(default=None),
    user: dict = Depends(current_user),
    settings: BackendSettings = Depends(get_settings),
) -> list[dict]:
    database = Database.from_settings()
    college = college_id or user["college_id"]
    with database.connection() as connection:
        rows = connection.execute(
            "SELECT * FROM listings WHERE college_id = ? AND status NOT IN ('archived', 'inactive') ORDER BY created_at DESC",
            (college,),
        ).fetchall()
        cache = {}
        return [frontend_listing(row, database, connection, cache) for row in rows]

@app.get("/api/listings/mine")
def my_listings(user: dict = Depends(current_user), settings: BackendSettings = Depends(get_settings)) -> list[dict]:
    database = Database.from_settings()
    with database.connection() as connection:
        rows = connection.execute("SELECT * FROM listings WHERE seller_id = ? ORDER BY created_at DESC", (user["id"],)).fetchall()
        cache = {}
        return [frontend_listing(row, database, connection, cache) for row in rows
                if row["status"] != "archived" or is_inactive(row)]


@app.patch("/api/listings/{listing_id}/visibility")
def set_listing_visibility(listing_id: str, payload: dict, user: dict = Depends(current_user), settings: BackendSettings = Depends(get_settings)) -> dict:
    active = payload.get("active")
    if type(active) is not bool:
        raise HTTPException(422, "active must be a boolean")
    database = Database.from_settings()
    with database.connection() as connection:
        row = connection.execute("SELECT * FROM listings WHERE id = ? AND seller_id = ? FOR UPDATE", (listing_id, user["id"])).fetchone()
        if not row:
            raise HTTPException(404, "Listing not found")
        hidden = is_inactive(row)
        if (active and row["status"] in ("available", "sold")) or (not active and hidden):
            return frontend_listing(row, database, connection)
        if (active and not hidden) or (not active and row["status"] not in ("available", "sold")):
            raise HTTPException(409, "Finish or cancel the active trade before changing visibility")
        specs = row["specs_json"]
        specs = dict(specs if isinstance(specs, dict) else json.loads(specs or "{}"))
        if active:
            previous = specs.pop(VISIBILITY_MARKER, None)
            status = "sold" if previous == "sold" or row["quantity_available"] <= 0 else "available"
        else:
            specs[VISIBILITY_MARKER] = "sold" if row["status"] == "sold" or row["quantity_available"] <= 0 else True
            status = "archived"
        connection.execute("UPDATE listings SET status = ?, specs_json = ? WHERE id = ?", (status, json.dumps(specs), listing_id))
        row = connection.execute("SELECT * FROM listings WHERE id = ?", (listing_id,)).fetchone()
        return frontend_listing(row, database, connection)


@app.get("/api/listings/{listing_id}")
def get_listing(listing_id: str, user: dict = Depends(current_user), settings: BackendSettings = Depends(get_settings)) -> dict:
    database = Database.from_settings()
    with database.connection() as connection:
        row = connection.execute("SELECT * FROM listings WHERE id = ?", (listing_id,)).fetchone()
        return frontend_listing(row, database, connection) if row and (row["status"] not in ("archived", "inactive") or (is_inactive(row) and row["seller_id"] == user["id"])) else (_ for _ in ()).throw(HTTPException(404, "Listing not found"))

@app.patch("/api/listings/{listing_id}")
def update_listing(listing_id: str, payload: ListingUpdate, user: dict = Depends(current_user), settings: BackendSettings = Depends(get_settings)) -> dict:
    database = Database.from_settings()
    values = payload.model_dump(exclude_none=True)
    if "specs" in values:
        specs = values.pop("specs")
        specs.pop(VISIBILITY_MARKER, None)
        values["specs_json"] = json.dumps(specs)
    if "images" in values:
        images = values.pop("images")
        if any(len(image) > 2_800_000 or not image.startswith(("https://", "data:image/jpeg;base64,", "data:image/png;base64,", "data:image/webp;base64,")) for image in images):
            raise HTTPException(422, "Use JPEG, PNG or WebP images up to 2 MB each")
        values["images_json"] = json.dumps(images)
    with database.connection() as connection:
        row = connection.execute("SELECT * FROM listings WHERE id = ? AND seller_id = ? FOR UPDATE", (listing_id, user["id"])).fetchone()
        if not row: raise HTTPException(404, "Listing not found")
        if "quantity_available" in values:
            if row["status"] not in ("available", "sold") or "status" in values:
                raise HTTPException(409, "Only available or sold listings can be restocked. Reactivate hidden listings first.")
            if connection.execute("SELECT 1 FROM trades WHERE listing_id=? AND status='reserved'", (listing_id,)).fetchone():
                raise HTTPException(409, "Finish or cancel the active trade before changing stock")
            # Keep the already-consumed stock count; quantity is the new available stock.
            values["quantity_total"] = row["quantity_total"] - row["quantity_available"] + values["quantity_available"]
            values["status"] = "available"
        if is_inactive(row):
            if values.get("status") not in (None, "archived"):
                raise HTTPException(409, "Use Reactivate to restore this listing")
            if "specs_json" in values or values.get("status") == "archived":
                raw = values.get("specs_json", row["specs_json"])
                specs = dict(raw if isinstance(raw, dict) else json.loads(raw or "{}"))
                if values.get("status") == "archived":
                    specs.pop(VISIBILITY_MARKER, None)
                else:
                    old_specs = row["specs_json"]
                    old_specs = old_specs if isinstance(old_specs, dict) else json.loads(old_specs or "{}")
                    specs[VISIBILITY_MARKER] = old_specs[VISIBILITY_MARKER]
                values["specs_json"] = json.dumps(specs)
        if values:
            connection.execute(f"UPDATE listings SET {', '.join(f'{k} = ?' for k in values)} WHERE id = ?", (*values.values(), listing_id))
        row = connection.execute("SELECT * FROM listings WHERE id = ?", (listing_id,)).fetchone()
        return frontend_listing(row, database, connection)

@app.delete("/api/listings/{listing_id}", status_code=204)
def archive_listing(listing_id: str, user: dict = Depends(current_user), settings: BackendSettings = Depends(get_settings)) -> None:
    database = Database.from_settings()
    with database.connection() as connection:
        row = connection.execute("SELECT * FROM listings WHERE id = ? AND seller_id = ? FOR UPDATE", (listing_id, user["id"])).fetchone()
        if not row:
            raise HTTPException(404, "Listing not found")
        if row["status"] == "reserved" or connection.execute("SELECT 1 FROM trades WHERE listing_id=? AND status='reserved'", (listing_id,)).fetchone():
            raise HTTPException(409, "Finish or cancel the active trade before deleting this listing")
        raw = row["specs_json"]
        specs = dict(raw if isinstance(raw, dict) else json.loads(raw or "{}"))
        specs.pop(VISIBILITY_MARKER, None)
        connection.execute("UPDATE listings SET status='archived', specs_json=? WHERE id=?", (json.dumps(specs), listing_id))
        connection.execute("DELETE FROM wishlist WHERE listing_id=?", (listing_id,))


@app.post("/api/listings", status_code=201)
def create_listing(
    payload: ListingCreate,
    user: dict = Depends(current_user),
    settings: BackendSettings = Depends(get_settings),
) -> dict:
    if any(len(image) > 2_800_000 or not image.startswith(("https://", "data:image/jpeg;base64,", "data:image/png;base64,", "data:image/webp;base64,")) for image in payload.images):
        raise HTTPException(422, "Use JPEG, PNG or WebP images up to 2 MB each")
    listing_id = str(uuid.uuid4())
    now = datetime.now(UTC).isoformat()
    database = Database.from_settings()
    with database.connection() as connection:
        connection.execute(
            """INSERT INTO listings
               (id, seller_id, college_id, title, category, description, price, condition,
                specs_json, pickup_location, quantity_total, quantity_available, created_at, images_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                listing_id,
                user["id"],
                user["college_id"],
                payload.title,
                payload.category,
                payload.description,
                payload.price,
                payload.condition,
                json.dumps({k: v for k, v in payload.specs.items() if k != VISIBILITY_MARKER}),
                payload.pickup_location,
                payload.quantity_total,
                payload.quantity_total,
                now,
                json.dumps(payload.images),
            ),
        )
        row = connection.execute("SELECT * FROM listings WHERE id = ?", (listing_id,)).fetchone()
        return frontend_listing(row, database, connection)


@app.post("/api/rag/search")
def rag_search(payload: SearchRequest, user: dict = Depends(current_user)) -> dict:
    try:
        return get_rag_service().query(payload.query, payload.college_id or user["college_id"])
    except Exception as exc:
        raise HTTPException(status_code=503, detail="AI search unavailable. Check the OpenRouter key and listing index.") from exc


@app.post("/api/rag/ingest")
def rag_ingest(user: dict = Depends(current_user)) -> dict[str, int]:
    if user["email"] != "admin@uniolx.local":
        raise HTTPException(status_code=403, detail="Admin access required")
    try:
        return {"indexed": get_rag_service().ingest()}
    except Exception as exc:
        raise HTTPException(status_code=503, detail="AI indexing failed. Check the server configuration.") from exc


# ---------------------------------------------------------------------------
# Notifications and trade cards inside the chat
# ---------------------------------------------------------------------------
# A notification is one row in the `notifications` table, shown in the bell and on the Notifications page.
# A trade card is a special row in `messages` (kind = trade_started / trade_completed / trade_cancelled)
# that the chat page draws as a card instead of a speech bubble. Ordinary messages have kind = 'text'.
def _notify(
    connection: Any, user_id: str, title: str, message: str, kind: str, link: str, merge_unread: bool = False
) -> None:
    """Add a notification. With merge_unread, an unread one for the same link is updated instead of adding another."""
    now = datetime.now(UTC).isoformat()
    if merge_unread:
        existing = connection.execute(
            "SELECT id FROM notifications WHERE user_id=? AND type=? AND link=? AND read=0 LIMIT 1",
            (user_id, kind, link),
        ).fetchone()
        if existing:
            connection.execute(
                "UPDATE notifications SET title=?, message=?, created_at=? WHERE id=?",
                (title, message, now, existing["id"]),
            )
            return
    connection.execute(
        """INSERT INTO notifications (id, user_id, title, message, type, read, link, created_at)
           VALUES (?, ?, ?, ?, ?, 0, ?, ?)""",
        (str(uuid.uuid4()), user_id, title, message, kind, link, now),
    )


def _user_name(connection: Any, user_id: str) -> str:
    row = connection.execute("SELECT name FROM users WHERE id=?", (user_id,)).fetchone()
    return row["name"] if row else "A student"


def _ensure_conversation(connection: Any, listing_id: str, buyer_id: str, seller_id: str) -> str:
    """The chat between this buyer and this listing's seller. Created if it does not exist yet."""
    connection.execute(
        """INSERT INTO conversations (id, listing_id, buyer_id, seller_id, created_at)
           VALUES (?, ?, ?, ?, ?) ON CONFLICT (listing_id, buyer_id) DO NOTHING""",
        (str(uuid.uuid4()), listing_id, buyer_id, seller_id, datetime.now(UTC).isoformat()),
    )
    row = connection.execute(
        "SELECT id FROM conversations WHERE listing_id=? AND buyer_id=?", (listing_id, buyer_id)
    ).fetchone()
    return row["id"]


_CARD_TEXT = {
    "trade_started": "Trade started for {title}. Meet at {pickup}. The buyer shows their PIN and the seller types it in.",
    "trade_completed": "Handover complete for {title}. Thanks for trading on campus!",
    "trade_cancelled": "The trade for {title} was cancelled. The item is available again.",
}


def _post_trade_card(connection: Any, trade: dict, card_type: str, actor_id: str, title: str, pickup: str = "") -> str:
    """Put a trade card into the buyer-seller chat for this listing. Returns the chat id."""
    conversation_id = _ensure_conversation(connection, trade["listing_id"], trade["buyer_id"], trade["seller_id"])
    connection.execute(
        """INSERT INTO messages (id, conversation_id, listing_id, sender_id, text, created_at, kind, trade_id)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            str(uuid.uuid4()), conversation_id, trade["listing_id"], actor_id,
            _CARD_TEXT[card_type].format(title=title, pickup=pickup),
            datetime.now(UTC).isoformat(), card_type, trade["id"],
        ),
    )
    return conversation_id


def _message_json(r: dict, viewer_id: str) -> dict:
    """One chat message as the website expects it (trade cards get the extra card fields)."""
    kind = r.get("kind") or "text"
    item = {
        "id": r["id"], "conversationId": r["conversation_id"], "senderId": r["sender_id"], "text": r["text"],
        "timestamp": r["created_at"], "isMine": r["sender_id"] == viewer_id,
        "status": "read" if r.get("read_at") else "sent",
    }
    if kind != "text":
        item |= {
            "isSystemCard": True, "systemCardType": kind, "tradeId": r.get("trade_id"),
            "tradeAmount": r.get("trade_price"), "tradePickupSpot": r.get("trade_pickup"),
        }
    return item


# ---------------------------------------------------------------------------
# Trades and the handover PIN
# ---------------------------------------------------------------------------
# How it works: when a buyer confirms a trade, the server makes a 6-digit PIN. The buyer shows it to the
# seller in person, and the seller types it in to finish the trade. The PIN is never saved as plain text:
# it is worked out from a secret (PIN_SECRET) plus a random value kept with the trade, so the buyer can
# see it again later, but nobody reading the database can.
MAX_PIN_ATTEMPTS = 5


def _pin_secret(settings: BackendSettings) -> bytes:
    return (settings.pin_secret or settings.jwt_secret).encode()


def _pin_from_nonce(settings: BackendSettings, trade_id: str, nonce: str) -> str:
    digest = hmac.new(_pin_secret(settings), f"pin:{trade_id}:{nonce}".encode(), hashlib.sha256).digest()
    return f"{int.from_bytes(digest[:8], 'big') % 1_000_000:06d}"


def _pin_check_value(settings: BackendSettings, trade_id: str, pin: str) -> str:
    return hmac.new(_pin_secret(settings), f"check:{trade_id}:{pin}".encode(), hashlib.sha256).hexdigest()


def _new_pin(settings: BackendSettings, trade_id: str) -> tuple[str, str, str]:
    """Returns (pin, nonce, check_value). The nonce and check value are saved; the PIN itself is not."""
    nonce = secrets.token_hex(16)
    pin = _pin_from_nonce(settings, trade_id, nonce)
    return pin, nonce, _pin_check_value(settings, trade_id, pin)


def _pin_matches(settings: BackendSettings, trade: dict, entered: str) -> bool:
    if not trade.get("pin_hash"):
        return False
    if trade.get("pin_nonce"):
        return hmac_compare(_pin_check_value(settings, trade["id"], entered), trade["pin_hash"])
    # Trades made before this change stored a plain SHA-256 of the PIN
    return hmac_compare(hashlib.sha256(entered.encode()).hexdigest(), trade["pin_hash"])


def _listing_thumbnail(row: dict) -> str:
    images = listing_images({"id": row["listing_id"], "title": row["title"],
                             "category": row.get("listing_category", ""),
                             "images_json": row.get("listing_images_json", "[]")})
    return images[0] if images else ""


def _trade_json(row: dict, connection: Any, settings: BackendSettings, viewer_id: str) -> dict:
    """Trade as the website expects it. Only the BUYER ever gets the PIN, and only while it can still be used."""
    buyer = connection.execute("SELECT * FROM users WHERE id = ?", (row["buyer_id"],)).fetchone()
    seller = connection.execute("SELECT * FROM users WHERE id = ?", (row["seller_id"],)).fetchone()
    buyer_college, _ = college_names(connection, buyer["college_id"] if buyer else "")
    seller_college, _ = college_names(connection, seller["college_id"] if seller else "")
    locked = row["attempts_left"] <= 0
    conversation = connection.execute(
        "SELECT id FROM conversations WHERE listing_id=? AND buyer_id=?", (row["listing_id"], row["buyer_id"])
    ).fetchone()
    show_pin = (
        viewer_id == row["buyer_id"]
        and row["status"] == "reserved"
        and bool(row.get("pin_nonce"))
        and not locked
    )
    return {
        "id": row["id"], "listingId": row["listing_id"], "listingTitle": row["title"],
        "listingImage": _listing_thumbnail(row), "price": row["price"], "quantity": row.get("quantity") or 1,
        "buyerId": row["buyer_id"], "buyerName": buyer["name"] if buyer else "", "buyerCollege": buyer_college,
        "sellerId": row["seller_id"], "sellerName": seller["name"] if seller else "", "sellerCollege": seller_college,
        "pickupSpot": row["pickup_location"], "scheduledTime": row.get("scheduled_time") or row["created_at"],
        "status": row["status"].capitalize(),
        "confirmationPin": _pin_from_nonce(settings, row["id"], row["pin_nonce"]) if show_pin else "",
        "attemptsLeft": row["attempts_left"], "isLocked": locked, "expiresAt": None,
        "createdAt": row["created_at"], "completedAt": row["completed_at"], "cancelledAt": row.get("cancelled_at"),
        "conversationId": conversation["id"] if conversation else None,
    }


_TRADE_SELECT = "SELECT t.*, l.title, l.category AS listing_category, l.images_json AS listing_images_json FROM trades t JOIN listings l ON l.id=t.listing_id "


@app.post("/api/trades", status_code=201)
def create_trade(
    payload: TradeCreate,
    user: dict = Depends(current_user),
    settings: BackendSettings = Depends(get_settings),
) -> dict:
    database = Database.from_settings()
    with database.connection() as connection:
        # FOR UPDATE makes other buyers wait here, so two people cannot reserve the same item at once
        listing = connection.execute(
            "SELECT * FROM listings WHERE id = ? AND college_id = ? FOR UPDATE",
            (payload.listing_id, user["college_id"]),
        ).fetchone()
        if listing is None:
            raise HTTPException(status_code=404, detail="Listing unavailable")
        if listing["seller_id"] == user["id"]:
            raise HTTPException(status_code=400, detail="You cannot trade on your own listing")
        if listing["status"] != "available":
            raise HTTPException(status_code=409, detail="This item is already reserved or sold")
        if payload.quantity > listing["quantity_available"]:
            raise HTTPException(status_code=409, detail=f"Only {listing['quantity_available']} left for this item")
        trade_id = str(uuid.uuid4())
        pin, nonce, check_value = _new_pin(settings, trade_id)
        now = datetime.now(UTC)
        connection.execute(
            """INSERT INTO trades
               (id, listing_id, buyer_id, seller_id, price, pickup_location, pin_hash, attempts_left,
                created_at, quantity, scheduled_time, expires_at, pin_nonce)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                trade_id, listing["id"], user["id"], listing["seller_id"],
                listing["price"] * payload.quantity, payload.pickup_location, check_value, MAX_PIN_ATTEMPTS,
                now.isoformat(), payload.quantity, payload.scheduled_time,
                None, nonce,
            ),
        )
        connection.execute("UPDATE listings SET status = 'reserved' WHERE id = ?", (listing["id"],))
        # Tell the seller, and drop a trade card into the buyer-seller chat (the chat is created if needed)
        _post_trade_card(
            connection,
            {"id": trade_id, "listing_id": listing["id"], "buyer_id": user["id"], "seller_id": listing["seller_id"]},
            "trade_started", user["id"], listing["title"], payload.pickup_location,
        )
        _notify(
            connection, listing["seller_id"], f"Trade started: {listing['title'][:40]}",
            f"{user['name']} wants to meet at {payload.pickup_location}. Open the trade to enter their PIN when you meet.",
            "trade", f"/trades/{trade_id}",
        )
        row = connection.execute(_TRADE_SELECT + "WHERE t.id = ?", (trade_id,)).fetchone()
        result = _trade_json(dict(row), connection, settings, user["id"])
    return result | {"pin": pin}


@app.get("/api/trades")
def list_trades(user: dict = Depends(current_user), settings: BackendSettings = Depends(get_settings)) -> list[dict]:
    database = Database.from_settings()
    with database.connection() as connection:
        rows = connection.execute(
            _TRADE_SELECT + "WHERE t.buyer_id=? OR t.seller_id=? ORDER BY t.created_at DESC",
            (user["id"], user["id"]),
        ).fetchall()
        return [_trade_json(dict(row), connection, settings, user["id"]) for row in rows]


@app.get("/api/trades/{trade_id}")
def get_trade(trade_id: str, user: dict = Depends(current_user), settings: BackendSettings = Depends(get_settings)) -> dict:
    database = Database.from_settings()
    with database.connection() as connection:
        row = connection.execute(
            _TRADE_SELECT + "WHERE t.id=? AND (t.buyer_id=? OR t.seller_id=?)", (trade_id, user["id"], user["id"])
        ).fetchone()
        if not row:
            raise HTTPException(404, "Trade not found")
        return _trade_json(dict(row), connection, settings, user["id"])


@app.post("/api/trades/{trade_id}/confirm")
def confirm_trade(
    trade_id: str,
    payload: TradeConfirm,
    user: dict = Depends(current_user),
    settings: BackendSettings = Depends(get_settings),
) -> dict:
    """The SELLER types the PIN the buyer shows them. A right PIN completes the trade."""
    database = Database.from_settings()
    result: dict | None = None
    attempts_left = 0
    with database.connection() as connection:
        trade = connection.execute("SELECT * FROM trades WHERE id = ? FOR UPDATE", (trade_id,)).fetchone()
        if trade is None or trade["seller_id"] != user["id"]:
            raise HTTPException(status_code=404, detail="Trade not found")
        if trade["status"] != "reserved":
            raise HTTPException(status_code=409, detail="Trade is no longer active")
        if trade["attempts_left"] <= 0:
            raise HTTPException(status_code=423, detail="Too many wrong PINs. The buyer must generate a new PIN to unlock this trade.")
        if _pin_matches(settings, trade, payload.pin):
            listing = connection.execute("SELECT * FROM listings WHERE id = ? FOR UPDATE", (trade["listing_id"],)).fetchone()
            if listing is None:
                raise HTTPException(status_code=404, detail="This item no longer exists, so the trade cannot be completed")
            now = datetime.now(UTC).isoformat()
            connection.execute("UPDATE trades SET status = 'completed', completed_at = ? WHERE id = ?", (now, trade_id))
            left = max(listing["quantity_available"] - trade["quantity"], 0)
            connection.execute(
                "UPDATE listings SET quantity_available = ?, status = ? WHERE id = ?",
                (left, "sold" if left == 0 else "available", trade["listing_id"]),
            )
            title = listing["title"][:40]
            buyer_name = _user_name(connection, trade["buyer_id"])
            _post_trade_card(connection, trade, "trade_completed", user["id"], listing["title"])
            _notify(connection, trade["seller_id"], f"Trade completed: {title}",
                    f"You handed over this item to {buyer_name}. The trade is done.", "trade", f"/trades/{trade_id}")
            _notify(connection, trade["buyer_id"], f"Trade completed: {title}",
                    f"{user['name']} confirmed your PIN. The trade is done.", "trade", f"/trades/{trade_id}")
            result = {"success": True, "id": trade_id, "status": "completed", "message": "Trade completed!"}
        else:
            attempts_left = trade["attempts_left"] - 1
            connection.execute("UPDATE trades SET attempts_left = ? WHERE id = ?", (attempts_left, trade_id))
    # The error is raised only AFTER the block above has finished. Raising inside it would undo the
    # attempt count, which is what used to allow unlimited guessing.
    if result is not None:
        return result
    if attempts_left <= 0:
        raise HTTPException(status_code=423, detail="Wrong PIN. Too many attempts, so this trade is locked until the buyer generates a new PIN.")
    raise HTTPException(status_code=400, detail=f"Wrong PIN. {attempts_left} attempt{'s' if attempts_left != 1 else ''} left.")


@app.post("/api/trades/{trade_id}/cancel")
def cancel_trade(trade_id: str, user: dict = Depends(current_user), settings: BackendSettings = Depends(get_settings)) -> dict:
    database = Database.from_settings()
    with database.connection() as connection:
        row = connection.execute(
            "SELECT * FROM trades WHERE id=? AND (buyer_id=? OR seller_id=?) FOR UPDATE", (trade_id, user["id"], user["id"])
        ).fetchone()
        if not row:
            raise HTTPException(404, "Trade not found")
        if row["status"] != "reserved":
            raise HTTPException(409, "Only an active trade can be cancelled")
        connection.execute("UPDATE trades SET status='cancelled', cancelled_at=? WHERE id=?", (datetime.now(UTC).isoformat(), trade_id))
        connection.execute("UPDATE listings SET status='available' WHERE id=? AND status='reserved'", (row["listing_id"],))
        listing = connection.execute("SELECT title FROM listings WHERE id=?", (row["listing_id"],)).fetchone()
        full_title = listing["title"] if listing else "this item"
        title = full_title[:40]
        _post_trade_card(connection, row, "trade_cancelled", user["id"], full_title)
        other_id = row["seller_id"] if user["id"] == row["buyer_id"] else row["buyer_id"]
        _notify(connection, user["id"], f"Trade cancelled: {title}",
                "You cancelled this trade. The item is available again.", "trade", f"/trades/{trade_id}")
        _notify(connection, other_id, f"Trade cancelled: {title}",
                f"{user['name']} cancelled this trade. The item is available again.", "trade", f"/trades/{trade_id}")
    return {"success": True, "message": "Campus trade has been cancelled."}


@app.post("/api/trades/{trade_id}/regenerate")
def regenerate_trade(trade_id: str, user: dict = Depends(current_user), settings: BackendSettings = Depends(get_settings)) -> dict:
    """The BUYER asks for a fresh PIN and resets the attempts."""
    database = Database.from_settings()
    with database.connection() as connection:
        row = connection.execute("SELECT * FROM trades WHERE id=? AND buyer_id=? FOR UPDATE", (trade_id, user["id"])).fetchone()
        if not row:
            raise HTTPException(404, "Trade not found")
        if row["status"] != "reserved":
            raise HTTPException(409, "Only an active trade can get a new PIN")
        pin, nonce, check_value = _new_pin(settings, trade_id)
        connection.execute(
            "UPDATE trades SET pin_hash=?, pin_nonce=?, attempts_left=?, expires_at=? WHERE id=?",
            (check_value, nonce, MAX_PIN_ATTEMPTS, None, trade_id),
        )
    return {
        "success": True, "newPin": pin, "attemptsLeft": MAX_PIN_ATTEMPTS,
        "expiresAt": None,
        "message": "New 6-digit PIN generated!",
    }


def hmac_compare(left: str, right: str) -> bool:
    import hmac

    return hmac.compare_digest(left, right)

@app.post("/api/listings/{listing_id}/wishlist")
def wishlist_toggle(listing_id: str, user: dict = Depends(current_user), settings: BackendSettings = Depends(get_settings)) -> dict:
    database = Database.from_settings()
    with database.connection() as connection:
        exists = connection.execute("SELECT 1 FROM wishlist WHERE user_id=? AND listing_id=?", (user["id"], listing_id)).fetchone()
        if exists:
            connection.execute("DELETE FROM wishlist WHERE user_id=? AND listing_id=?", (user["id"], listing_id)); wished = False
        else:
            connection.execute("INSERT INTO wishlist VALUES (?, ?, ?)", (user["id"], listing_id, datetime.now(UTC).isoformat())); wished = True
    return {"wishlisted": wished}

@app.get("/api/wishlist")
def get_wishlist(user: dict = Depends(current_user), settings: BackendSettings = Depends(get_settings)) -> list[dict]:
    database = Database.from_settings()
    with database.connection() as connection:
        rows = connection.execute("SELECT l.* FROM listings l JOIN wishlist w ON w.listing_id=l.id WHERE w.user_id=? AND l.status NOT IN ('archived', 'inactive') ORDER BY w.created_at DESC", (user["id"],)).fetchall()
        cache = {}
        return [frontend_listing(row, database, connection, cache) for row in rows]


def _conversation_json(connection: Any, row: dict, user: dict) -> dict:
    """Build the chat-list item the website expects, from one conversations row joined with its listing."""
    peer_id = row["seller_id"] if row["buyer_id"] == user["id"] else row["buyer_id"]
    peer = connection.execute("SELECT * FROM users WHERE id=?", (peer_id,)).fetchone()
    peer_college, _ = college_names(connection, peer["college_id"] if peer else "")
    last = connection.execute(
        "SELECT text, created_at FROM messages WHERE conversation_id=? ORDER BY created_at DESC LIMIT 1",
        (row["id"],),
    ).fetchone()
    unread = connection.execute(
        "SELECT COUNT(*) AS n FROM messages WHERE conversation_id=? AND sender_id<>? AND read_at IS NULL AND kind='text'",
        (row["id"], user["id"]),
    ).fetchone()
    return {
        "id": row["id"],
        "listingId": row["listing_id"],
        "listingTitle": row["title"],
        "listingPrice": row["price"],
        "listingImage": _listing_thumbnail(row),
        "listingStatus": row["status"].capitalize(),
        "buyerId": row["buyer_id"],
        "sellerId": row["seller_id"],
        "otherUser": {
            "id": peer_id,
            "name": peer["name"] if peer else "",
            "avatar": f"https://api.dicebear.com/7.x/bottts/svg?seed={peer_id}",
            "college": peer_college,
            "isVerified": True,
        },
        "lastMessage": last["text"] if last else "",
        "lastMessageTime": last["created_at"] if last else "",
        "unreadCount": unread["n"] if unread else 0,
    }


_CONVERSATION_SELECT = (
    "SELECT c.*, l.title, l.price, l.status, l.seller_id AS listing_seller_id, l.category AS listing_category, l.images_json AS listing_images_json "
    "FROM conversations c JOIN listings l ON l.id=c.listing_id "
)


@app.post("/api/conversations/{conversation_id}/messages", status_code=201)
def send_message(
    conversation_id: str,
    payload: MessageCreate,
    user: dict = Depends(current_user),
    settings: BackendSettings = Depends(get_settings),
) -> dict:
    text = payload.text.strip()
    if not text:
        raise HTTPException(422, "Message cannot be empty")
    database = Database.from_settings()
    message_id = str(uuid.uuid4())
    now = datetime.now(UTC).isoformat()
    with database.connection() as connection:
        conversation = connection.execute("SELECT * FROM conversations WHERE id=?", (conversation_id,)).fetchone()
        if conversation is None:
            raise HTTPException(404, "Conversation not found")
        if user["id"] not in (conversation["buyer_id"], conversation["seller_id"]):
            raise HTTPException(403, "Not a conversation participant")
        connection.execute(
            """INSERT INTO messages (id, conversation_id, listing_id, sender_id, text, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (message_id, conversation_id, conversation["listing_id"], user["id"], text, now),
        )
        # One unread "new message" notification per chat is enough, so an existing one is updated, not repeated
        other_id = conversation["seller_id"] if user["id"] == conversation["buyer_id"] else conversation["buyer_id"]
        _notify(
            connection, other_id, f"New message from {user['name']}", text[:120], "message",
            f"/messages?conv={conversation_id}", merge_unread=True,
        )
    publish_chat(user["id"], other_id)
    return {"id": message_id, "conversationId": conversation_id, "senderId": user["id"], "text": text, "timestamp": now, "isMine": True, "status": "sent"}


@app.get("/api/conversations")
def conversations(user: dict = Depends(current_user), settings: BackendSettings = Depends(get_settings)) -> list[dict]:
    """Chats that have at least one message (so empty chats do not clutter the sidebar)."""
    database = Database.from_settings()
    with database.connection() as connection:
        rows = connection.execute(
            _CONVERSATION_SELECT + "WHERE c.buyer_id=? OR c.seller_id=? ORDER BY c.created_at DESC",
            (user["id"], user["id"]),
        ).fetchall()
        result = []
        for row in rows:
            item = _conversation_json(connection, row, user)
            if item["lastMessage"]:
                result.append(item)
        # Newest activity first
        result.sort(key=lambda item: item["lastMessageTime"], reverse=True)
        return result


@app.post("/api/conversations")
def create_conversation(listing_id: str, user: dict = Depends(current_user), settings: BackendSettings = Depends(get_settings)) -> dict:
    database = Database.from_settings()
    with database.connection() as connection:
        listing = connection.execute("SELECT * FROM listings WHERE id=?", (listing_id,)).fetchone()
        if not listing or listing["status"] == "archived":
            raise HTTPException(404, "Listing not found")
        if listing["college_id"] != user["college_id"]:
            raise HTTPException(403, "You can only chat about listings from your own college")
        if listing["seller_id"] == user["id"]:
            raise HTTPException(400, "You cannot chat with yourself about your own listing")
        # The unique (listing_id, buyer_id) rule means one chat per buyer per listing; reuse it if it exists.
        connection.execute(
            """INSERT INTO conversations (id, listing_id, buyer_id, seller_id, created_at)
               VALUES (?, ?, ?, ?, ?) ON CONFLICT (listing_id, buyer_id) DO NOTHING""",
            (str(uuid.uuid4()), listing_id, user["id"], listing["seller_id"], datetime.now(UTC).isoformat()),
        )
        row = connection.execute(
            _CONVERSATION_SELECT + "WHERE c.listing_id=? AND c.buyer_id=?", (listing_id, user["id"])
        ).fetchone()
        return _conversation_json(connection, row, user)


@app.get("/api/conversations/{conversation_id}")
def get_conversation(conversation_id: str, user: dict = Depends(current_user), settings: BackendSettings = Depends(get_settings)) -> dict:
    """Works for a brand-new chat with no messages yet (the list endpoint hides those)."""
    database = Database.from_settings()
    with database.connection() as connection:
        row = connection.execute(
            _CONVERSATION_SELECT + "WHERE c.id=? AND (c.buyer_id=? OR c.seller_id=?)",
            (conversation_id, user["id"], user["id"]),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Conversation not found")
        return _conversation_json(connection, row, user)


@app.get("/api/conversations/{conversation_id}/messages")
def get_messages(conversation_id: str, user: dict = Depends(current_user), settings: BackendSettings = Depends(get_settings)) -> list[dict]:
    database = Database.from_settings()
    with database.connection() as connection:
        conv = connection.execute("SELECT * FROM conversations WHERE id=? AND (buyer_id=? OR seller_id=?)", (conversation_id, user["id"], user["id"])).fetchone()
        if not conv: raise HTTPException(404, "Conversation not found")
        rows = connection.execute(
            "SELECT m.*, t.price AS trade_price, t.pickup_location AS trade_pickup "
            "FROM messages m LEFT JOIN trades t ON t.id = m.trade_id "
            "WHERE m.conversation_id=? ORDER BY m.created_at",
            (conversation_id,),
        ).fetchall()
    return [_message_json(dict(r), user["id"]) for r in rows]


@app.post("/api/conversations/{conversation_id}/read")
def mark_conversation_read(conversation_id: str, user: dict = Depends(current_user), settings: BackendSettings = Depends(get_settings)) -> dict:
    """Mark the other person's messages in this chat as read (called when the chat is opened)."""
    database = Database.from_settings()
    with database.connection() as connection:
        conv = connection.execute("SELECT * FROM conversations WHERE id=? AND (buyer_id=? OR seller_id=?)", (conversation_id, user["id"], user["id"])).fetchone()
        if not conv: raise HTTPException(404, "Conversation not found")
        cursor = connection.execute(
            "UPDATE messages SET read_at=? WHERE conversation_id=? AND sender_id<>? AND read_at IS NULL",
            (datetime.now(UTC).isoformat(), conversation_id, user["id"]),
        )
        marked = cursor.rowcount
    return {"success": True, "marked": marked}


@app.get("/api/notifications")
def notifications(user: dict = Depends(current_user), settings: BackendSettings = Depends(get_settings)) -> list[dict]:
    database = Database.from_settings()
    with database.connection() as connection:
        rows = connection.execute("SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC LIMIT 100", (user["id"],)).fetchall()
    return [{**dict(r), "read": bool(r["read"]), "timestamp": r["created_at"]} for r in rows]

@app.post("/api/notifications/{notification_id}/read")
def read_notification(notification_id: str, user: dict = Depends(current_user), settings: BackendSettings = Depends(get_settings)) -> dict:
    with Database.from_settings().connection() as connection:
        connection.execute("UPDATE notifications SET read=1 WHERE id=? AND user_id=?", (notification_id, user["id"]))
    return {"success": True}
