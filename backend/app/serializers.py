from typing import Any
import json
from functools import lru_cache
from pathlib import Path

from backend.app.db import Database



@lru_cache(maxsize=1)
def _sample_titles():
    path = Path(__file__).resolve().parents[2] / "data" / "listings.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return {str(item["id"]): item["title"] for item in (raw.get("listings", []) if isinstance(raw, dict) else raw)}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def listing_images(listing):
    stored = listing.get("images_json") or "[]"
    try:
        images = json.loads(stored) if isinstance(stored, str) else stored
    except (ValueError, TypeError):
        images = []
    if isinstance(images, list):
        images = [image for image in images if isinstance(image, str) and image.strip() and not image.startswith("data:image/svg+xml,")]
        if images:
            return images
    # Only use illustrative assets for known synthetic seed records, even after a campus transfer.
    if _sample_titles().get(str(listing["id"])) != listing["title"]:
        return []
    title = listing["title"].lower()
    category = listing["category"]
    photo = next((filename for term, filename in (
        ("macbook", "macbook.jpg"), ("thinkpad", "thinkpad.jpg"),
        ("calculator", "casio.jpg"), ("cycle", "bicycle.jpg"),
        ("mattress", "mattress.jpg"), ("lab coat", "labcoat.jpg"),
        ("arduino", "arduino.jpg"), ("headphone", "headphones.jpg"),
        ("textbook", "textbook.jpg"), ("higher engineering mathematics", "textbook.jpg"),
    ) if term in title), None)
    if not photo and category == "Books":
        photo = "textbook.jpg"
    if photo:
        return ["/design/" + photo]
    return []  # The UI displays a clearly labelled illustration.


def college_names(connection: Any, college_id: str | None) -> tuple[str, str]:
    if not college_id:
        return ("", "")
    row = connection.execute(
        "SELECT name, short_name FROM colleges WHERE id = ?",
        (college_id,),
    ).fetchone()
    if row:
        return (row["name"], row["short_name"])
    return (college_id, college_id)


# An archived row with this internal marker is hidden, not deleted.
VISIBILITY_MARKER = '__uniolx_inactive'


def is_inactive(row):
    if row['status'] != 'archived':
        return False
    specs = row.get('specs_json') or '{}'
    if isinstance(specs, str):
        specs = json.loads(specs)
    return isinstance(specs, dict) and (specs.get(VISIBILITY_MARKER) is True or specs.get(VISIBILITY_MARKER) == "sold")


def frontend_listing(row: Any, database: Database, connection=None, cache=None) -> dict[str, Any]:
    if connection is None:
        with database.connection() as connection:
            return frontend_listing(row, database, connection, cache)
    listing = database.decode_listing(row)
    cache = {} if cache is None else cache
    seller_key = ("seller", listing["seller_id"])
    if seller_key not in cache:
        cache[seller_key] = connection.execute(
            "SELECT id, name, college_id, branch, is_verified FROM users WHERE id = ?",
            (listing["seller_id"],),
        ).fetchone()
    seller = cache[seller_key]
    def names(college_id):
        key = ("college", college_id)
        if key not in cache:
            cache[key] = college_names(connection, college_id)
        return cache[key]
    college_name, _ = names(listing["college_id"])
    seller_college, _ = names(seller["college_id"] if seller else listing["college_id"])
    seller_data = dict(seller) if seller else {
        "id": listing["seller_id"],
        "name": "Campus seller",
        "college_id": listing["college_id"],
        "branch": "Student",
        "is_verified": True,
    }
    return {
        "id": listing["id"],
        "title": listing["title"],
        "description": listing["description"],
        "price": listing["price"],
        "originalPrice": listing["price"],
        "category": {"Books": "Textbooks", "Laptops": "Electronics", "Calculators": "Lab & Drafting", "Lab supplies": "Lab & Drafting", "Furniture": "Hostel Essentials", "Appliances": "Hostel Essentials", "Cycles": "Cycles & Commute", "Audio": "Audio & Gadgets", "Accessories": "Audio & Gadgets", "Monitors": "Electronics", "Instruments": "Audio & Gadgets", "Sports": "Fashion & Sports"}.get(listing["category"], listing["category"]),
        "condition": {"new": "Like New", "like_new": "Like New", "good": "Good", "fair": "Fair", "heavily_used": "Heavily Used"}.get(listing["condition"], listing["condition"]),
        "status": "Inactive" if is_inactive(dict(row)) else listing["status"].capitalize(),
        "collegeId": listing["college_id"],
        "collegeName": college_name,
        "campusPickupSpot": listing["pickup_location"] or "Campus pickup point",
        "seller": {
            "id": seller_data["id"],
            "name": seller_data["name"],
            "collegeId": seller_data["college_id"],
            "collegeName": seller_college,
            "branch": seller_data["branch"],
            "avatar": f"https://api.dicebear.com/7.x/bottts/svg?seed={seller_data['id']}",
            "isVerified": bool(seller_data["is_verified"]),
            "rating": 5,
            "totalReviews": 0,
            "hostelOrArea": listing["pickup_location"] or "Campus",
        },
        "images": listing_images(listing),
        "specs": {str(key): str(value) for key, value in listing["specs"].items() if key != VISIBILITY_MARKER},
        "tags": [],
        "postedAt": listing["created_at"],
        "quantity": listing["quantity_available"],
    }
