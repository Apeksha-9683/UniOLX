"""Tests for chat, trades (the handover PIN), notifications and trade cards.

No real database is used. Like tests/test_auth_otp.py, a fake database is swapped in for `Database`
and DATABASE_URL is a dummy value. Chat and trade queries are too varied to match one by one, so the
fake connection is backed by Python's built-in in-memory SQLite engine, using the project's own table
definitions. Differences from PostgreSQL are handled in FakeConnection (for example FOR UPDATE).
"""
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException

from backend.app import db as db_module, main as backend_main
from backend.app.config import BackendSettings
from backend.app.schemas import MessageCreate, TradeConfirm, TradeCreate

COLLEGE = "college-a"
OTHER_COLLEGE = "college-b"
NOW = "2026-12-05T00:00:00+00:00"


class FakeConnection:
    def __init__(self, raw):
        self.raw = raw

    def execute(self, sql, params=()):
        # PostgreSQL row locks do not exist in SQLite
        return self.raw.execute(sql.replace(" FOR UPDATE", ""), params)


class FakeDatabase:
    instance = None

    def __init__(self):
        self.raw = sqlite3.connect(":memory:", check_same_thread=False)
        self.raw.row_factory = lambda cursor, row: {d[0]: row[i] for i, d in enumerate(cursor.description)}
        for statement in db_module.SCHEMA.split(";"):
            statement = statement.strip().replace("ADD COLUMN IF NOT EXISTS", "ADD COLUMN")
            if not statement:
                continue
            try:
                self.raw.execute(statement)
            except sqlite3.OperationalError as exc:
                # The schema adds some columns to tables that already have them in the CREATE statement
                assert "duplicate column" in str(exc), (statement, exc)

    @classmethod
    def from_settings(cls):
        return cls.instance

    @contextmanager
    def connection(self):
        try:
            yield FakeConnection(self.raw)
            self.raw.commit()
        except BaseException:
            self.raw.rollback()
            raise

    # Small helpers so tests can look at the stored data directly
    def one(self, sql, params=()):
        return self.raw.execute(sql, params).fetchone()

    def run(self, sql, params=()):
        self.raw.execute(sql, params)
        self.raw.commit()


@pytest.fixture
def settings():
    return BackendSettings(DATABASE_URL="postgresql://postgres:password@localhost:5432/uniolx", DEV_MODE=True)


@pytest.fixture
def world(monkeypatch):
    fake = FakeDatabase()
    FakeDatabase.instance = fake
    monkeypatch.setattr(backend_main, "Database", FakeDatabase)
    for college_id in (COLLEGE, OTHER_COLLEGE):
        fake.run(
            "INSERT INTO colleges (id, name, short_name, city, state) VALUES (?, ?, ?, ?, ?)",
            (college_id, college_id, college_id, "City", "State"),
        )
    users = {}
    for key, name, college_id in (
        ("buyer", "Buyer Bee", COLLEGE),
        ("seller", "Seller Sam", COLLEGE),
        ("outsider", "Other College Olly", OTHER_COLLEGE),
        ("third", "Third Student", COLLEGE),
    ):
        fake.run(
            "INSERT INTO users (id, name, email, password_hash, college_id, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (key, name, f"{key}@example.com", "x", college_id, NOW),
        )
        users[key] = {"id": key, "name": name, "college_id": college_id}
    fake.users = users
    return fake


def add_listing(fake, listing_id="L1", quantity=1, price=100, status="available", college_id=COLLEGE):
    fake.run(
        """INSERT INTO listings (id, seller_id, college_id, title, category, description, price, condition,
                                 specs_json, pickup_location, quantity_total, quantity_available, status, created_at)
           VALUES (?, 'seller', ?, ?, 'Books', 'desc', ?, 'Good', '{}', 'Main Gate', ?, ?, ?, ?)""",
        (listing_id, college_id, f"Item {listing_id}", price, quantity, quantity, status, NOW),
    )
    return listing_id


def start_trade(fake, settings, listing_id="L1", quantity=1, buyer="buyer"):
    return backend_main.create_trade(
        TradeCreate(listing_id=listing_id, pickup_location="Library", scheduled_time="5 PM", quantity=quantity),
        fake.users[buyer],
        settings,
    )


def wrong_pin(pin):
    return "000000" if pin != "000000" else "111111"


def confirm(fake, settings, trade_id, pin, who="seller"):
    return backend_main.confirm_trade(trade_id, TradeConfirm(pin=pin), fake.users[who], settings)


def expect_status(code, func, *args, **kwargs):
    with pytest.raises(HTTPException) as caught:
        func(*args, **kwargs)
    assert caught.value.status_code == code, caught.value.detail
    return caught.value


# ---------------------------------------------------------------------------
# Chat
# ---------------------------------------------------------------------------
def test_chat_create_reuses_existing_conversation(world, settings):
    add_listing(world)
    first = backend_main.create_conversation("L1", world.users["buyer"], settings)
    second = backend_main.create_conversation("L1", world.users["buyer"], settings)
    assert first["id"] == second["id"]
    assert first["otherUser"]["id"] == "seller"
    assert world.one("SELECT COUNT(*) AS n FROM conversations")["n"] == 1


def test_chat_create_rules(world, settings):
    add_listing(world, "L1")
    add_listing(world, "L2", status="archived")
    expect_status(400, backend_main.create_conversation, "L1", world.users["seller"], settings)  # own listing
    expect_status(403, backend_main.create_conversation, "L1", world.users["outsider"], settings)  # other college
    expect_status(404, backend_main.create_conversation, "L2", world.users["buyer"], settings)  # archived
    expect_status(404, backend_main.create_conversation, "missing", world.users["buyer"], settings)


def test_chat_send_rules(world, settings):
    add_listing(world)
    conv = backend_main.create_conversation("L1", world.users["buyer"], settings)
    expect_status(422, backend_main.send_message, conv["id"], MessageCreate(text="   "), world.users["buyer"], settings)
    expect_status(403, backend_main.send_message, conv["id"], MessageCreate(text="hi"), world.users["outsider"], settings)
    expect_status(404, backend_main.send_message, "missing", MessageCreate(text="hi"), world.users["buyer"], settings)
    sent = backend_main.send_message(conv["id"], MessageCreate(text="  Is it free?  "), world.users["buyer"], settings)
    assert sent["text"] == "Is it free?" and sent["isMine"] is True and sent["status"] == "sent"


def test_chat_unread_and_mark_read(world, settings):
    add_listing(world)
    conv = backend_main.create_conversation("L1", world.users["buyer"], settings)
    # An empty chat is hidden from the list but can still be opened by id
    assert backend_main.conversations(world.users["buyer"], settings) == []
    assert backend_main.get_conversation(conv["id"], world.users["buyer"], settings)["lastMessage"] == ""

    backend_main.send_message(conv["id"], MessageCreate(text="one"), world.users["buyer"], settings)
    backend_main.send_message(conv["id"], MessageCreate(text="two"), world.users["buyer"], settings)
    seller_view = backend_main.conversations(world.users["seller"], settings)[0]
    assert seller_view["unreadCount"] == 2 and seller_view["lastMessage"] == "two"
    assert backend_main.conversations(world.users["buyer"], settings)[0]["unreadCount"] == 0  # own messages never count

    # Buyer sees "sent" until the seller opens the chat
    statuses = [m["status"] for m in backend_main.get_messages(conv["id"], world.users["buyer"], settings)]
    assert statuses == ["sent", "sent"]
    result = backend_main.mark_conversation_read(conv["id"], world.users["seller"], settings)
    assert result["marked"] == 2
    assert backend_main.conversations(world.users["seller"], settings)[0]["unreadCount"] == 0
    statuses = [m["status"] for m in backend_main.get_messages(conv["id"], world.users["buyer"], settings)]
    assert statuses == ["read", "read"]


def test_chat_outsider_is_blocked(world, settings):
    add_listing(world)
    conv = backend_main.create_conversation("L1", world.users["buyer"], settings)
    backend_main.send_message(conv["id"], MessageCreate(text="private"), world.users["buyer"], settings)
    for func in (backend_main.get_conversation, backend_main.get_messages, backend_main.mark_conversation_read):
        expect_status(404, func, conv["id"], world.users["third"], settings)
    assert backend_main.conversations(world.users["third"], settings) == []


# ---------------------------------------------------------------------------
# Trades and the PIN
# ---------------------------------------------------------------------------
def test_trade_create_rules(world, settings):
    add_listing(world, "L1")
    add_listing(world, "L2", quantity=2)
    add_listing(world, "L3", college_id=OTHER_COLLEGE)
    expect_status(400, backend_main.create_trade, TradeCreate(listing_id="L1", pickup_location="Gate"), world.users["seller"], settings)
    expect_status(404, backend_main.create_trade, TradeCreate(listing_id="L3", pickup_location="Gate"), world.users["buyer"], settings)
    expect_status(409, backend_main.create_trade, TradeCreate(listing_id="L2", pickup_location="Gate", quantity=3), world.users["buyer"], settings)
    start_trade(world, settings, "L1")
    # The item is now reserved, so nobody else can reserve it
    expect_status(409, start_trade, world, settings, "L1", 1, "third")
    assert world.one("SELECT status FROM listings WHERE id='L1'")["status"] == "reserved"


def test_seller_never_sees_the_pin(world, settings):
    add_listing(world)
    trade = start_trade(world, settings)
    pin = trade["pin"]
    assert len(pin) == 6 and pin.isdigit()

    buyer_view = backend_main.get_trade(trade["id"], world.users["buyer"], settings)
    seller_view = backend_main.get_trade(trade["id"], world.users["seller"], settings)
    assert buyer_view["confirmationPin"] == pin  # the buyer can view it again
    assert seller_view["confirmationPin"] == ""
    listed = backend_main.list_trades(world.users["seller"], settings)
    assert listed[0]["confirmationPin"] == ""
    assert "pin" not in seller_view
    # Nothing in the stored trade row is the PIN itself
    stored = world.one("SELECT * FROM trades WHERE id=?", (trade["id"],))
    assert pin not in [str(value) for value in stored.values()]
    # Strangers cannot see the trade at all
    expect_status(404, backend_main.get_trade, trade["id"], world.users["third"], settings)


def test_wrong_pin_count_is_saved_and_locks_after_five(world, settings):
    add_listing(world)
    trade = start_trade(world, settings)
    bad = wrong_pin(trade["pin"])
    for expected_left in (4, 3, 2, 1):
        error = expect_status(400, confirm, world, settings, trade["id"], bad)
        assert f"{expected_left} attempt" in error.detail
        # The count must survive the error (an old bug rolled it back)
        assert world.one("SELECT attempts_left FROM trades WHERE id=?", (trade["id"],))["attempts_left"] == expected_left
    expect_status(423, confirm, world, settings, trade["id"], bad)  # fifth wrong try locks it
    assert world.one("SELECT attempts_left FROM trades WHERE id=?", (trade["id"],))["attempts_left"] == 0
    # Even the right PIN is refused while locked
    expect_status(423, confirm, world, settings, trade["id"], trade["pin"])
    assert world.one("SELECT status FROM listings WHERE id='L1'")["status"] == "reserved"
    # The buyer is no longer shown a PIN that cannot be used
    buyer_view = backend_main.get_trade(trade["id"], world.users["buyer"], settings)
    assert buyer_view["isLocked"] is True and buyer_view["confirmationPin"] == ""


def test_regenerate_unlocks_and_gives_a_new_working_pin(world, settings):
    add_listing(world)
    trade = start_trade(world, settings)
    bad = wrong_pin(trade["pin"])
    for _ in range(5):
        with pytest.raises(HTTPException):
            confirm(world, settings, trade["id"], bad)
    expect_status(404, backend_main.regenerate_trade, trade["id"], world.users["seller"], settings)  # buyer only
    fresh = backend_main.regenerate_trade(trade["id"], world.users["buyer"], settings)
    assert fresh["attemptsLeft"] == 5 and len(fresh["newPin"]) == 6
    assert backend_main.get_trade(trade["id"], world.users["buyer"], settings)["confirmationPin"] == fresh["newPin"]
    assert confirm(world, settings, trade["id"], fresh["newPin"])["status"] == "completed"


def test_trade_pin_ignores_legacy_expiry(world, settings):
    add_listing(world)
    trade = start_trade(world, settings)
    assert trade["expiresAt"] is None
    past = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    world.run("UPDATE trades SET expires_at=? WHERE id=?", (past, trade["id"]))
    buyer_view = backend_main.get_trade(trade["id"], world.users["buyer"], settings)
    assert buyer_view["confirmationPin"] == trade["pin"]
    assert buyer_view["expiresAt"] is None
    assert confirm(world, settings, trade["id"], trade["pin"])["success"] is True


def test_regenerated_pin_has_no_expiry(world, settings):
    add_listing(world)
    trade = start_trade(world, settings)
    fresh = backend_main.regenerate_trade(trade["id"], world.users["buyer"], settings)
    assert fresh["expiresAt"] is None
    assert world.one("SELECT expires_at FROM trades WHERE id=?", (trade["id"],))["expires_at"] is None
    assert confirm(world, settings, trade["id"], fresh["newPin"])["success"] is True


def test_only_the_seller_can_confirm(world, settings):
    add_listing(world)
    trade = start_trade(world, settings)
    expect_status(404, confirm, world, settings, trade["id"], trade["pin"], "buyer")
    expect_status(404, confirm, world, settings, trade["id"], trade["pin"], "third")


def test_completed_trade_marks_listing_sold(world, settings):
    add_listing(world)
    trade = start_trade(world, settings)
    result = confirm(world, settings, trade["id"], trade["pin"])
    assert result["status"] == "completed"
    listing = world.one("SELECT status, quantity_available FROM listings WHERE id='L1'")
    assert listing["status"] == "sold" and listing["quantity_available"] == 0
    assert backend_main.get_trade(trade["id"], world.users["buyer"], settings)["status"] == "Completed"
    # A finished trade cannot be confirmed, cancelled or given a new PIN
    expect_status(409, confirm, world, settings, trade["id"], trade["pin"])
    expect_status(409, backend_main.cancel_trade, trade["id"], world.users["buyer"], settings)
    expect_status(409, backend_main.regenerate_trade, trade["id"], world.users["buyer"], settings)


def test_quantity_is_respected(world, settings):
    add_listing(world, quantity=3, price=100)
    trade = start_trade(world, settings, quantity=2)
    assert trade["price"] == 200 and trade["quantity"] == 2
    confirm(world, settings, trade["id"], trade["pin"])
    listing = world.one("SELECT status, quantity_available FROM listings WHERE id='L1'")
    assert listing["quantity_available"] == 1 and listing["status"] == "available"  # one unit is still for sale
    last = start_trade(world, settings, quantity=1, buyer="third")
    confirm(world, settings, last["id"], last["pin"])
    listing = world.one("SELECT status, quantity_available FROM listings WHERE id='L1'")
    assert listing["quantity_available"] == 0 and listing["status"] == "sold"


def test_cancel_frees_the_item(world, settings):
    add_listing(world)
    trade = start_trade(world, settings)
    expect_status(404, backend_main.cancel_trade, trade["id"], world.users["third"], settings)
    backend_main.cancel_trade(trade["id"], world.users["buyer"], settings)
    assert world.one("SELECT status FROM listings WHERE id='L1'")["status"] == "available"
    assert backend_main.get_trade(trade["id"], world.users["seller"], settings)["status"] == "Cancelled"
    expect_status(409, confirm, world, settings, trade["id"], trade["pin"])
    # Someone can reserve it again
    assert start_trade(world, settings, buyer="third")["status"] == "Reserved"


# ---------------------------------------------------------------------------
# Notifications and trade cards (chat, trade and notifications working together)
# ---------------------------------------------------------------------------
def test_new_message_makes_one_unread_notification_per_chat(world, settings):
    add_listing(world)
    conv = backend_main.create_conversation("L1", world.users["buyer"], settings)
    backend_main.send_message(conv["id"], MessageCreate(text="first"), world.users["buyer"], settings)
    backend_main.send_message(conv["id"], MessageCreate(text="second"), world.users["buyer"], settings)
    items = backend_main.notifications(world.users["seller"], settings)
    assert len(items) == 1
    assert items[0]["type"] == "message" and items[0]["read"] is False and items[0]["message"] == "second"
    assert items[0]["link"] == f"/messages?conv={conv['id']}"
    assert backend_main.notifications(world.users["buyer"], settings) == []
    # Once read, the next message starts a new notification
    backend_main.read_notification(items[0]["id"], world.users["seller"], settings)
    backend_main.send_message(conv["id"], MessageCreate(text="third"), world.users["buyer"], settings)
    assert len(backend_main.notifications(world.users["seller"], settings)) == 2


def test_notifications_belong_to_their_owner(world, settings):
    add_listing(world)
    conv = backend_main.create_conversation("L1", world.users["buyer"], settings)
    backend_main.send_message(conv["id"], MessageCreate(text="hi"), world.users["buyer"], settings)
    note = backend_main.notifications(world.users["seller"], settings)[0]
    backend_main.read_notification(note["id"], world.users["buyer"], settings)  # someone else's: ignored
    assert backend_main.notifications(world.users["seller"], settings)[0]["read"] is False
    backend_main.read_notification(note["id"], world.users["seller"], settings)
    assert backend_main.notifications(world.users["seller"], settings)[0]["read"] is True


def test_trade_start_complete_cancel_notify_and_post_cards(world, settings):
    add_listing(world, "L1")
    add_listing(world, "L2")
    # L1: start then complete. No chat existed before, so the server creates it.
    trade = start_trade(world, settings, "L1")
    assert trade["conversationId"]
    seller_notes = [n for n in backend_main.notifications(world.users["seller"], settings) if n["type"] == "trade"]
    assert len(seller_notes) == 1 and seller_notes[0]["link"] == f"/trades/{trade['id']}"
    assert trade["pin"] not in seller_notes[0]["message"]
    assert backend_main.notifications(world.users["buyer"], settings) == []  # only the seller hears about the start

    confirm(world, settings, trade["id"], trade["pin"])
    for who in ("buyer", "seller"):
        titles = [n["title"] for n in backend_main.notifications(world.users[who], settings)]
        assert any(t.startswith("Trade completed") for t in titles)

    messages = backend_main.get_messages(trade["conversationId"], world.users["seller"], settings)
    cards = [m for m in messages if m.get("isSystemCard")]
    assert [c["systemCardType"] for c in cards] == ["trade_started", "trade_completed"]
    assert all(c["tradeId"] == trade["id"] for c in cards)
    assert cards[0]["tradeAmount"] == 100 and cards[0]["tradePickupSpot"] == "Library"
    assert all(trade["pin"] not in c["text"] for c in cards)

    # L2: start then cancel
    second = start_trade(world, settings, "L2", buyer="third")
    backend_main.cancel_trade(second["id"], world.users["third"], settings)
    for who in ("third", "seller"):
        titles = [n["title"] for n in backend_main.notifications(world.users[who], settings)]
        assert any(t.startswith("Trade cancelled") for t in titles)
    kinds = [m["systemCardType"] for m in backend_main.get_messages(second["conversationId"], world.users["third"], settings) if m.get("isSystemCard")]
    assert kinds == ["trade_started", "trade_cancelled"]


def test_trade_cards_are_not_unread_text_and_keep_previews_working(world, settings):
    add_listing(world)
    conv = backend_main.create_conversation("L1", world.users["buyer"], settings)
    backend_main.send_message(conv["id"], MessageCreate(text="hello"), world.users["buyer"], settings)
    trade = start_trade(world, settings)
    assert trade["conversationId"] == conv["id"]  # reuses the existing chat
    seller_view = backend_main.conversations(world.users["seller"], settings)[0]
    assert seller_view["unreadCount"] == 1  # the card does not count
    assert seller_view["lastMessage"].startswith("Trade started")
    assert seller_view["buyerId"] == "buyer" and seller_view["sellerId"] == "seller"
    # The seller sees the chat in the list even if the buyer never typed anything
    add_listing(world, "L2")
    quiet = start_trade(world, settings, "L2", buyer="third")
    ids = [c["id"] for c in backend_main.conversations(world.users["seller"], settings)]
    assert quiet["conversationId"] in ids


def test_pin_check_refuses_trade_without_pin_hash(settings):
    # A trade row with no PIN stored must never match any entered PIN
    assert backend_main._pin_matches(settings, {"id": "t1", "pin_hash": None, "pin_nonce": None}, "123456") is False
    assert backend_main._pin_matches(settings, {"id": "t1", "pin_hash": "", "pin_nonce": "abc"}, "123456") is False
