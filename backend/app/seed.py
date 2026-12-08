import json
import secrets
from datetime import UTC, datetime
from pathlib import Path

from backend.app.auth import hash_password
from backend.app.config import get_settings
from backend.app.db import Database


def seed() -> None:
    settings = get_settings()
    database = Database.from_settings()
    print("Checking database schema...", flush=True)
    database.check_ready()
    raw = json.loads(settings.rag_data_path.read_text(encoding="utf-8"))
    listings = raw.get("listings", raw) if isinstance(raw, dict) else raw
    now = datetime.now(UTC).isoformat()
    print(f"Seeding {len(listings)} sample listings (existing records preserved)...", flush=True)
    with database.connection() as connection:
        seller_ids: set[str] = set()
        for index, listing in enumerate(listings, 1):
            if index == 1 or index % 20 == 0:
                print(f"Processing {index}/{len(listings)}", flush=True)
            seller_id = listing["seller_id"]
            if seller_id not in seller_ids:
                seller_ids.add(seller_id)
                connection.execute(
                    """INSERT INTO users
                       (id, name, email, password_hash, college_id, branch, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT DO NOTHING""",
                    (
                        seller_id,
                        f"Student {seller_id[-4:]}",
                        f"{seller_id[-4:]}@uniolx.local",
                        hash_password(secrets.token_urlsafe(32)),
                        listing["college_id"],
                        "Engineering",
                        now,
                    ),
                )
            connection.execute(
                """INSERT INTO listings
                   (id, seller_id, college_id, title, category, description, price, condition,
                    specs_json, pickup_location, quantity_total, quantity_available, status, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (id) DO NOTHING""",
                (
                    listing["id"],
                    seller_id,
                    listing["college_id"],
                    listing["title"],
                    listing["category"],
                    listing["description"],
                    listing["price"],
                    listing["condition"],
                    json.dumps(listing.get("specs", {})),
                    listing.get("pickup_location"),
                    listing.get("quantity_total", 1),
                    listing.get("quantity_available", 1),
                    listing.get("status", "available"),
                    listing.get("created_at", now),
                ),
            )
    print("Seed completed. Sample sellers have random, undisclosed passwords; register a real account to use the site.", flush=True)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Populate a test database with sample listings.")
    parser.add_argument("--sample-data", action="store_true", required=True, help="Explicitly authorize synthetic listings in the configured database")
    parser.parse_args()
    seed()
