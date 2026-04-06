"""
reset_db.py — Drop all Xaminator MongoDB collections

Usage
-----
    python reset_db.py

This script permanently deletes all data in the configured MongoDB database.
It is intended for development resets only — never run against production.

What it does
------------
1. Connects to MongoDB using MONGODB_URL from .env
2. Drops every collection used by Xaminator
3. Prints a confirmation for each dropped collection

After running, simply restart the API server — Beanie will recreate the
collections and indexes automatically on startup, and a fresh admin account
will be seeded.
"""

import asyncio
import os

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv()

MONGODB_URL: str = os.getenv("MONGODB_URL", "mongodb://localhost:27017")
DB_NAME: str = os.getenv("DB_NAME", "xaminator_db")

# All collections managed by this application
COLLECTIONS = [
    "departments",
    "students",
    "exam_halls",
    "exam_sessions",
    "exams",
    "exam_hall_availability",
    "seat_allocations",
    "users",
]


async def reset() -> None:
    print(f"Connecting to MongoDB at {MONGODB_URL} …")
    client = AsyncIOMotorClient(MONGODB_URL)
    db = client[DB_NAME]

    existing = await db.list_collection_names()
    print(f"Database: {DB_NAME}")
    print(f"Collections found: {existing or '(none)'}\n")

    for name in COLLECTIONS:
        if name in existing:
            await db.drop_collection(name)
            print(f"  ✓ Dropped collection: {name}")
        else:
            print(f"  — Skipped (not found): {name}")

    client.close()
    print("\nReset complete.")
    print("Restart the API server — Beanie will recreate collections/indexes on startup.")


if __name__ == "__main__":
    asyncio.run(reset())
