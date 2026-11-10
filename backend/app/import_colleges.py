import argparse
import csv
from pathlib import Path

from backend.app.db import Database


def import_colleges(csv_path: Path, status: str, dry_run: bool) -> None:
    database = Database.from_settings()
    added = 0
    skipped = 0
    with database.connection() as connection:
        existing = connection.execute("SELECT name, city FROM colleges").fetchall()
        known = {(row["name"].strip().lower(), row["city"].strip().lower()) for row in existing}
        with open(csv_path, newline="", encoding="utf-8") as file:
            reader = csv.DictReader(file)
            for row in reader:
                name = (row.get("name") or "").strip()
                if not name:
                    skipped += 1
                    continue
                short_name = (row.get("short_name") or name).strip()
                city = (row.get("city") or "").strip()
                state = (row.get("state") or "").strip()
                domain = (row.get("domains") or "").strip() or None
                key = (name.lower(), city.lower())
                if key in known:
                    skipped += 1
                    continue
                college_id = f"col_{short_name.lower()}"
                if not dry_run:
                    connection.execute(
                        """INSERT INTO colleges
                           (id, name, short_name, city, state, domain, status,
                            campus_spots_json, popular_branches_json)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                           ON CONFLICT (id) DO NOTHING""",
                        (college_id, name, short_name, city, state, domain, status, "[]", "[]"),
                    )
                known.add(key)
                added += 1
    action = "Would add" if dry_run else "Added"
    print(f"{action} {added} colleges, skipped {skipped} duplicates.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Import colleges from a CSV file.")
    parser.add_argument("--csv", required=True, type=Path, help="Path to the colleges CSV file.")
    parser.add_argument("--status", default="pending", help="Status for imported colleges.")
    parser.add_argument(
        "--dry-run", action="store_true", help="Print what would be added without writing."
    )
    args = parser.parse_args()
    import_colleges(args.csv, args.status, args.dry_run)
