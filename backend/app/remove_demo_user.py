"""Development helper to inspect and remove the legacy UniOLX demo user."""
import argparse
from typing import Any

from backend.app.db import Database


def get_user(connection: Any, email: str) -> Any:
    return connection.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()


def get_college_name(connection: Any, college_id: Any) -> str | None:
    if not college_id:
        return None
    row = connection.execute("SELECT * FROM colleges WHERE id = ?", (college_id,)).fetchone()
    if row is None:
        return None
    return str(row["name"])


def _fetchall(connection: Any, sql: str, params: tuple[Any, ...] = ()) -> list[Any]:
    return connection.execute(sql, params).fetchall()


def _count(connection: Any, sql: str, params: tuple[Any, ...] = ()) -> int:
    return len(_fetchall(connection, sql, params))


def get_user_stats(connection: Any, user_id: str) -> dict[str, int]:
    return {
        "listings": _count(connection, "SELECT * FROM listings WHERE seller_id = ?", (user_id,)),
        "trades": _count(connection, "SELECT * FROM trades WHERE buyer_id = ? OR seller_id = ?", (user_id, user_id)),
        "conversations": _count(connection, "SELECT * FROM conversations WHERE buyer_id = ? OR seller_id = ?", (user_id, user_id)),
        "messages": _count(connection, "SELECT * FROM messages WHERE sender_id = ?", (user_id,)),
        "wishlist": _count(connection, "SELECT * FROM wishlist WHERE user_id = ?", (user_id,)),
        "notifications": _count(connection, "SELECT * FROM notifications WHERE user_id = ?", (user_id,)),
        "otp_codes": _count(connection, "SELECT * FROM otp_codes WHERE user_id = ?", (user_id,)),
    }


def find_blocking_dependency(connection: Any, user_id: str) -> str | None:
    trades = _fetchall(connection, "SELECT * FROM trades WHERE buyer_id = ? OR seller_id = ?", (user_id, user_id))
    for trade in trades:
        other_user_id = trade["seller_id"] if trade["buyer_id"] == user_id else trade["buyer_id"]
        if other_user_id and other_user_id != user_id:
            other = connection.execute("SELECT email FROM users WHERE id = ?", (other_user_id,)).fetchone()
            other_email = str(other["email"]) if other is not None else str(other_user_id)
            return f"trade {trade['id']} involves other user {other_email}"
    conversations = _fetchall(connection, "SELECT * FROM conversations WHERE buyer_id = ? OR seller_id = ?", (user_id, user_id))
    for conversation in conversations:
        other_user_id = conversation["seller_id"] if conversation["buyer_id"] == user_id else conversation["buyer_id"]
        if other_user_id and other_user_id != user_id:
            other = connection.execute("SELECT email FROM users WHERE id = ?", (other_user_id,)).fetchone()
            other_email = str(other["email"]) if other is not None else str(other_user_id)
            return f"conversation {conversation['id']} involves other user {other_email}"
    return None


def dry_run(email: str) -> dict[str, Any]:
    database = Database.from_settings()
    with database.connection() as connection:
        user = get_user(connection, email)
        if user is None:
            return {"status": "not_found", "email": email, "stats": {}}
        user_id = str(user["id"])
        return {
            "status": "found",
            "id": user_id,
            "email": str(user["email"]),
            "college": get_college_name(connection, user.get("college_id")),
            "is_verified": bool(user.get("is_verified")),
            "stats": get_user_stats(connection, user_id),
            "blocking": find_blocking_dependency(connection, user_id),
        }


def confirm_delete(email: str) -> dict[str, Any]:
    database = Database.from_settings()
    with database.connection() as connection:
        user = get_user(connection, email)
        if user is None:
            return {"status": "not_found", "email": email}
        user_id = str(user["id"])
        blocking = find_blocking_dependency(connection, user_id)
        if blocking:
            return {"status": "blocked", "email": email, "user_id": user_id, "blocking": blocking}
        connection.execute("DELETE FROM otp_codes WHERE user_id = ?", (user_id,))
        connection.execute("DELETE FROM notifications WHERE user_id = ?", (user_id,))
        connection.execute("DELETE FROM wishlist WHERE user_id = ?", (user_id,))
        connection.execute("DELETE FROM messages WHERE sender_id = ?", (user_id,))
        connection.execute("DELETE FROM conversations WHERE buyer_id = ? OR seller_id = ?", (user_id, user_id))
        connection.execute("DELETE FROM trades WHERE buyer_id = ? OR seller_id = ?", (user_id, user_id))
        connection.execute("DELETE FROM listings WHERE seller_id = ?", (user_id,))
        connection.execute("DELETE FROM users WHERE id = ?", (user_id,))
    return {"status": "deleted", "email": email, "user_id": user_id}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Remove the legacy UniOLX demo user and their dependent rows.")
    parser.add_argument("--email", required=True, help="Email address of the user to remove.")
    parser.add_argument("--confirm", action="store_true", help="Actually delete the user. Defaults to a dry run.")
    args = parser.parse_args(argv)

    state = dry_run(args.email)
    if state["status"] == "not_found":
        print(f"No user found with email {args.email}")
        return 1
    print(f"User: id={state['id']} email={state['email']} college={state['college']} is_verified={state['is_verified']}")
    for table in sorted(state["stats"]):
        print(f"  dependent {table}: {state['stats'][table]} row(s)")
    if state["blocking"]:
        print(f"Refusing to delete user {args.email}: {state['blocking']}")
        return 2
    if not args.confirm:
        return 0
    result = confirm_delete(args.email)
    if result["status"] == "blocked":
        print(f"Refusing to delete user {args.email}: {result['blocking']}")
        return 2
    print(f"Deleted user {args.email}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
