"""Apply database schema once before starting the server (safe to rerun)."""
from backend.app.db import Database

if __name__ == "__main__":
    print("Connecting to PostgreSQL and applying schema...", flush=True)
    Database.from_settings().initialize()
    print("Database schema ready.", flush=True)
