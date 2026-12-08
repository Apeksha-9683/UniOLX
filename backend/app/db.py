import json
import re
import logging
import threading
import time
from queue import Empty, LifoQueue
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
from psycopg.rows import dict_row

from backend.app.config import get_settings


logger = logging.getLogger(__name__)
# The app uses the Supabase session pooler. Keep a small number of real sessions
# instead of doing a new TLS/auth handshake for every polling/API request.
class DatabaseBusy(RuntimeError):
    pass

class _SessionPool:
    def __init__(self):
        self.slots = threading.BoundedSemaphore(4)
        self.idle = LifoQueue(maxsize=4)

    def take(self, url):
        try:
            conn, saved_at = self.idle.get_nowait()
        except Empty:
            conn = self.open(url)
        else:
            if conn.closed or conn.broken or time.monotonic() - saved_at > 120:
                conn.close()
                conn = self.open(url)
            else:
                try:
                    self.configure(conn)
                    return conn
                except psycopg.OperationalError:
                    # No application SQL has run yet, so reconnecting is safe.
                    conn.close()
                    conn = self.open(url)
                except BaseException:
                    conn.close()
                    raise
        try:
            self.configure(conn)
            return conn
        except BaseException:
            conn.close()
            raise

    @staticmethod
    def configure(conn):
        conn.execute("SET LOCAL statement_timeout = '12s'; SET LOCAL lock_timeout = '5s'")

    @staticmethod
    def open(url):
        return psycopg.connect(url, row_factory=dict_row, connect_timeout=8, prepare_threshold=None)

    def put(self, conn):
        if conn.closed or conn.broken:
            conn.close()
        else:
            self.idle.put_nowait((conn, time.monotonic()))

    def close(self):
        while True:
            try:
                conn, _ = self.idle.get_nowait()
            except Empty:
                break
            conn.close()

_pools = {}
_pool_guard = threading.Lock()

def _pool_for(url):
    with _pool_guard:
        if url not in _pools:
            _pools[url] = _SessionPool()
        return _pools[url]

def close_database_connections():
    with _pool_guard:
        for pool in _pools.values():
            pool.close()
        _pools.clear()


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    college_id TEXT NOT NULL,
    branch TEXT NOT NULL DEFAULT 'Undergraduate',
    is_verified INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS otp_codes (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    code_hash TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    send_count INTEGER NOT NULL DEFAULT 0,
    last_sent_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS colleges (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, short_name TEXT NOT NULL,
    city TEXT NOT NULL, state TEXT NOT NULL, domain TEXT, status TEXT DEFAULT 'verified',
    campus_spots_json TEXT NOT NULL DEFAULT '[]', popular_branches_json TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS listings (
    id TEXT PRIMARY KEY,
    seller_id TEXT NOT NULL,
    college_id TEXT NOT NULL,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    description TEXT NOT NULL,
    price INTEGER NOT NULL,
    condition TEXT NOT NULL,
    specs_json TEXT NOT NULL,
    images_json TEXT NOT NULL DEFAULT '[]',
    pickup_location TEXT,
    quantity_total INTEGER NOT NULL DEFAULT 1,
    quantity_available INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'available',
    created_at TEXT NOT NULL,
    FOREIGN KEY (seller_id) REFERENCES users(id),
    FOREIGN KEY (college_id) REFERENCES colleges(id),
    CHECK (price >= 0),
    CHECK (quantity_total > 0),
    CHECK (quantity_available >= 0 AND quantity_available <= quantity_total),
    CHECK (status IN ('available', 'reserved', 'sold', 'archived'))
);
CREATE TABLE IF NOT EXISTS trades (
    id TEXT PRIMARY KEY,
    listing_id TEXT NOT NULL,
    buyer_id TEXT NOT NULL,
    seller_id TEXT NOT NULL,
    price INTEGER NOT NULL,
    pickup_location TEXT NOT NULL,
    pin_hash TEXT NOT NULL,
    attempts_left INTEGER NOT NULL DEFAULT 5,
    status TEXT NOT NULL DEFAULT 'reserved',
    created_at TEXT NOT NULL,
    completed_at TEXT,
    FOREIGN KEY (listing_id) REFERENCES listings(id),
    FOREIGN KEY (buyer_id) REFERENCES users(id),
    FOREIGN KEY (seller_id) REFERENCES users(id),
    CHECK (price >= 0),
    CHECK (attempts_left BETWEEN 0 AND 5),
    CHECK (status IN ('reserved', 'completed', 'cancelled'))
);
CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    listing_id TEXT NOT NULL,
    sender_id TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (listing_id) REFERENCES listings(id),
    FOREIGN KEY (sender_id) REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS wishlist (
    user_id TEXT NOT NULL, listing_id TEXT NOT NULL, created_at TEXT NOT NULL,
    PRIMARY KEY (user_id, listing_id), FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (listing_id) REFERENCES listings(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY, listing_id TEXT NOT NULL, buyer_id TEXT NOT NULL,
    seller_id TEXT NOT NULL, created_at TEXT NOT NULL,
    UNIQUE(listing_id, buyer_id), FOREIGN KEY (listing_id) REFERENCES listings(id),
    FOREIGN KEY (buyer_id) REFERENCES users(id),
    FOREIGN KEY (seller_id) REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS notifications (
    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, title TEXT NOT NULL, message TEXT NOT NULL,
    type TEXT NOT NULL, read INTEGER NOT NULL DEFAULT 0, link TEXT, created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id),
    CHECK (read IN (0, 1))
);
ALTER TABLE messages ADD COLUMN IF NOT EXISTS read_at TEXT;
ALTER TABLE messages ADD COLUMN IF NOT EXISTS kind TEXT NOT NULL DEFAULT 'text';
ALTER TABLE messages ADD COLUMN IF NOT EXISTS trade_id TEXT;
ALTER TABLE trades ADD COLUMN IF NOT EXISTS quantity INTEGER NOT NULL DEFAULT 1;
ALTER TABLE trades ADD COLUMN IF NOT EXISTS scheduled_time TEXT;
ALTER TABLE trades ADD COLUMN IF NOT EXISTS expires_at TEXT;
ALTER TABLE trades ADD COLUMN IF NOT EXISTS pin_nonce TEXT;
ALTER TABLE trades ADD COLUMN IF NOT EXISTS cancelled_at TEXT;
CREATE INDEX IF NOT EXISTS idx_listings_college_status ON listings(college_id, status);
CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages(conversation_id, created_at);
CREATE INDEX IF NOT EXISTS idx_users_college ON users(college_id);
CREATE INDEX IF NOT EXISTS idx_listings_seller ON listings(seller_id);
CREATE INDEX IF NOT EXISTS idx_listings_created ON listings(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_trades_buyer ON trades(buyer_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_trades_seller ON trades(seller_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_conversations_participants ON conversations(buyer_id, seller_id);
CREATE INDEX IF NOT EXISTS idx_notifications_user_read ON notifications(user_id, read, created_at DESC);
"""

POSTGRES_HARDENING = """
DO $$ BEGIN
    ALTER TABLE users ADD CONSTRAINT users_college_fk
        FOREIGN KEY (college_id) REFERENCES colleges(id);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
    ALTER TABLE listings ADD CONSTRAINT listings_college_fk
        FOREIGN KEY (college_id) REFERENCES colleges(id);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
    ALTER TABLE trades ADD CONSTRAINT trades_buyer_fk
        FOREIGN KEY (buyer_id) REFERENCES users(id);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
    ALTER TABLE trades ADD CONSTRAINT trades_seller_fk
        FOREIGN KEY (seller_id) REFERENCES users(id);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
    ALTER TABLE conversations ADD CONSTRAINT conversations_buyer_fk
        FOREIGN KEY (buyer_id) REFERENCES users(id);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
    ALTER TABLE conversations ADD CONSTRAINT conversations_seller_fk
        FOREIGN KEY (seller_id) REFERENCES users(id);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
    ALTER TABLE messages ADD CONSTRAINT messages_conversation_fk
        FOREIGN KEY (conversation_id) REFERENCES conversations(id);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
    ALTER TABLE messages ADD CONSTRAINT messages_listing_fk
        FOREIGN KEY (listing_id) REFERENCES listings(id);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
    ALTER TABLE messages ADD CONSTRAINT messages_sender_fk
        FOREIGN KEY (sender_id) REFERENCES users(id);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
    ALTER TABLE notifications ADD CONSTRAINT notifications_user_fk
        FOREIGN KEY (user_id) REFERENCES users(id);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
    ALTER TABLE listings ADD CONSTRAINT listings_price_check CHECK (price >= 0);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
    ALTER TABLE listings ADD CONSTRAINT listings_quantity_check
        CHECK (quantity_total > 0 AND quantity_available BETWEEN 0 AND quantity_total);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
    ALTER TABLE listings ADD CONSTRAINT listings_status_check
        CHECK (status IN ('available', 'reserved', 'sold', 'archived'));
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
    ALTER TABLE trades ADD CONSTRAINT trades_price_check CHECK (price >= 0);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
    ALTER TABLE trades ADD CONSTRAINT trades_attempts_check CHECK (attempts_left BETWEEN 0 AND 5);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
    ALTER TABLE trades ADD CONSTRAINT trades_status_check
        CHECK (status IN ('reserved', 'completed', 'cancelled'));
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
CREATE INDEX IF NOT EXISTS idx_users_college ON users(college_id);
CREATE INDEX IF NOT EXISTS idx_listings_seller ON listings(seller_id);
CREATE INDEX IF NOT EXISTS idx_listings_created ON listings(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_trades_buyer ON trades(buyer_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_trades_seller ON trades(seller_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_conversations_participants ON conversations(buyer_id, seller_id);
CREATE INDEX IF NOT EXISTS idx_notifications_user_read ON notifications(user_id, read, created_at DESC);
"""


SCHEMA_VERSION = 2


class Database:
    def __init__(self, url: str) -> None:
        self.url = url

    @classmethod
    def from_settings(cls) -> "Database":
        return cls(url=get_settings().database_url)

    def check_ready(self) -> None:
        with self.connection() as connection:
            row = connection.execute("SELECT to_regclass('public.uniolx_schema_version') AS name").fetchone()
            if not row or not row["name"]:
                raise RuntimeError("Database schema not initialized. Run python -m backend.app.init_db")
            version = connection.execute("SELECT version FROM uniolx_schema_version WHERE id = 1").fetchone()
            if not version or version["version"] != SCHEMA_VERSION:
                raise RuntimeError("Database schema upgrade required. Run python -m backend.app.init_db")

    def initialize(self) -> None:
        with self.connection() as connection:
            # Serialize migrations; release lock automatically on commit/rollback.
            connection.execute("SELECT pg_advisory_xact_lock(71420581)")
            connection.execute("CREATE TABLE IF NOT EXISTS uniolx_schema_version (id INTEGER PRIMARY KEY, version INTEGER NOT NULL)")
            version = connection.execute("SELECT version FROM uniolx_schema_version WHERE id = 1").fetchone()
            if version and version["version"] == SCHEMA_VERSION:
                return
            if version and version["version"] > SCHEMA_VERSION:
                raise RuntimeError("Database is newer than this application; refusing downgrade")
            for statement in SCHEMA.split(";"):
                if statement.strip():
                    connection.execute(statement)
            connection.execute(
                """INSERT INTO colleges
                   (id, name, short_name, city, state, domain, status,
                    campus_spots_json, popular_branches_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (id) DO NOTHING""",
                (
                    "11111111-1111-4111-8111-111111111111",
                    "R.V. College of Engineering",
                    "RVCE",
                    "Bengaluru",
                    "Karnataka",
                    "rvce.edu.in",
                    "verified",
                    '["Hostel Gate", "Central Library", "Food Court"]',
                    '["Engineering", "Technology", "Science"]',
                ),
            )
            connection.execute(
                """INSERT INTO colleges
                   (id, name, short_name, city, state, domain, status,
                    campus_spots_json, popular_branches_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (id) DO NOTHING""",
                (
                    "33333333-3333-4333-8333-333333333333",
                    "Indian Institute of Science",
                    "IISc Bangalore",
                    "Bengaluru",
                    "Karnataka",
                    None,
                    "verified",
                    "[]",
                    "[]",
                ),
            )
            connection.execute(
                """INSERT INTO colleges
                   (id, name, short_name, city, state, domain, status,
                    campus_spots_json, popular_branches_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (id) DO NOTHING""",
                (
                    "44444444-4444-4444-8444-444444444444",
                    "National Institute of Technology Karnataka",
                    "NITK Surathkal",
                    "Surathkal",
                    "Karnataka",
                    None,
                    "verified",
                    "[]",
                    "[]",
                ),
            )
            connection.execute(
                """INSERT INTO colleges
                   (id, name, short_name, city, state, domain, status,
                    campus_spots_json, popular_branches_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (id) DO NOTHING""",
                (
                    "55555555-5555-4555-8555-555555555555",
                    "Indian Institute of Technology Dharwad",
                    "IIT Dharwad",
                    "Dharwad",
                    "Karnataka",
                    None,
                    "verified",
                    "[]",
                    "[]",
                ),
            )
            connection.execute(
                """INSERT INTO colleges
                   (id, name, short_name, city, state, domain, status,
                    campus_spots_json, popular_branches_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (id) DO NOTHING""",
                (
                    "66666666-6666-4666-8666-666666666666",
                    "Indian Institute of Technology Bombay",
                    "IIT Bombay",
                    "Mumbai",
                    "Maharashtra",
                    None,
                    "verified",
                    "[]",
                    "[]",
                ),
            )
            connection.execute(
                """INSERT INTO colleges
                   (id, name, short_name, city, state, domain, status,
                    campus_spots_json, popular_branches_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (id) DO NOTHING""",
                (
                    "77777777-7777-4777-8777-777777777777",
                    "Indian Institute of Technology Delhi",
                    "IIT Delhi",
                    "New Delhi",
                    "Delhi",
                    None,
                    "verified",
                    "[]",
                    "[]",
                ),
            )
            connection.execute(
                """INSERT INTO colleges
                   (id, name, short_name, city, state, domain, status,
                    campus_spots_json, popular_branches_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (id) DO NOTHING""",
                (
                    "88888888-8888-4888-8888-888888888888",
                    "Ramaiah Institute of Technology",
                    "MSRIT",
                    "Bengaluru",
                    "Karnataka",
                    None,
                    "verified",
                    "[]",
                    "[]",
                ),
            )
            connection.execute(
                """INSERT INTO colleges
                   (id, name, short_name, city, state, domain, status,
                    campus_spots_json, popular_branches_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (id) DO NOTHING""",
                (
                    "99999999-9999-4999-8999-999999999999",
                    "University Visvesvaraya College of Engineering",
                    "UVCE",
                    "Bengaluru",
                    "Karnataka",
                    None,
                    "verified",
                    "[]",
                    "[]",
                ),
            )
            connection.execute(
                """INSERT INTO colleges
                   (id, name, short_name, city, state, domain, status,
                    campus_spots_json, popular_branches_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (id) DO NOTHING""",
                (
                    "00000000-0000-4000-8000-000000000000",
                    "PES University",
                    "PES University",
                    "Bengaluru",
                    "Karnataka",
                    None,
                    "verified",
                    "[]",
                    "[]",
                ),
            )
            connection.execute(
                """INSERT INTO colleges
                   (id, name, short_name, city, state, domain, status,
                    campus_spots_json, popular_branches_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (id) DO NOTHING""",
                (
                    "12121212-1212-4121-8121-121212121212",
                    "Dayananda Sagar College of Engineering",
                    "DSCE",
                    "Bengaluru",
                    "Karnataka",
                    None,
                    "verified",
                    "[]",
                    "[]",
                ),
            )
            connection.execute(
                """INSERT INTO colleges
                   (id, name, short_name, city, state, domain, status,
                    campus_spots_json, popular_branches_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (id) DO NOTHING""",
                (
                    "13131313-1313-4131-8131-131313131313",
                    "Christ University",
                    "Christ University",
                    "Bengaluru",
                    "Karnataka",
                    None,
                    "verified",
                    "[]",
                    "[]",
                ),
            )
            connection.execute(
                """INSERT INTO colleges
                   (id, name, short_name, city, state, domain, status,
                    campus_spots_json, popular_branches_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (id) DO NOTHING""",
                (
                    "14141414-1414-4141-8141-141414141414",
                    "KLE Technological University (BVB College)",
                    "BVB",
                    "Hubballi",
                    "Karnataka",
                    None,
                    "verified",
                    "[]",
                    "[]",
                ),
            )
            connection.execute(
                """INSERT INTO colleges
                   (id, name, short_name, city, state, domain, status,
                    campus_spots_json, popular_branches_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (id) DO NOTHING""",
                (
                    "22222222-2222-4222-8222-222222222222",
                    "BMS College of Engineering",
                    "BMSCE",
                    "Bengaluru",
                    "Karnataka",
                    "bmsce.ac.in",
                    "verified",
                    '["Main Gate", "Central Library", "Student Activity Centre"]',
                    '["Engineering", "Technology", "Science"]',
                ),
            )

            connection.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar TEXT")
            connection.execute("ALTER TABLE listings ADD COLUMN IF NOT EXISTS images_json TEXT NOT NULL DEFAULT '[]'")
            connection.execute(POSTGRES_HARDENING)
            connection.execute("INSERT INTO uniolx_schema_version (id, version) VALUES (1, ?) ON CONFLICT (id) DO UPDATE SET version = EXCLUDED.version", (SCHEMA_VERSION,))

    @contextmanager
    def connection(self) -> Iterator[Any]:
        pool = _pool_for(self.url)
        started = time.monotonic()
        if not pool.slots.acquire(timeout=5):
            raise DatabaseBusy("Database sessions are busy; retry shortly")
        connection = None
        reusable = False
        try:
            connection = pool.take(self.url)
            logger.debug("Database session acquired in %.2fs", time.monotonic() - started)
            yield _Connection(connection)
            connection.commit()
            reusable = True
        except BaseException:
            if connection is not None:
                try:
                    connection.rollback()
                    reusable = not connection.closed and not connection.broken
                except Exception:
                    reusable = False
            raise
        finally:
            try:
                if connection is not None:
                    if reusable:
                        pool.put(connection)
                    else:
                        connection.close()
            finally:
                pool.slots.release()
                if time.monotonic() - started > 3:
                    logger.warning("Database operation took %.2fs", time.monotonic() - started)

    @staticmethod
    def decode_listing(row: Any) -> dict[str, Any]:
        result = dict(row)
        specs = result.pop("specs_json")
        result["specs"] = specs if isinstance(specs, dict) else json.loads(specs)
        return result


class _Connection:
    def __init__(self, connection: Any) -> None:
        self._connection = connection

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> Any:
        sql = sql.replace("INSERT OR IGNORE", "INSERT")
        sql = re.sub(r"\?", "%s", sql)
        started = time.monotonic()
        try:
            return self._connection.execute(sql, params if params else None)
        finally:
            elapsed = time.monotonic() - started
            if elapsed > 2:
                logger.warning("Slow database statement (%s): %.2fs", sql.split()[0], elapsed)

    def rollback(self):
        self._connection.rollback()
        # The transaction-local settings disappear after rollback. This is also
        # used by registration's unique-key conflict recovery.
        _SessionPool.configure(self._connection)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._connection, name)
