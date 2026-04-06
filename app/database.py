"""
database.py — MongoDB connection & Beanie ODM initialisation

Architecture
------------
* Motor (async MongoDB driver) provides the low-level async connection.
* Beanie wraps Motor and gives us Pydantic-native document models with a
  clean async query API (similar feel to SQLAlchemy ORM but schemaless).
* All document models are registered here so Beanie can manage their
  collections and indexes on startup.

Environment variables
---------------------
MONGODB_URL  – MongoDB connection string  (default: mongodb://localhost:27017)
DB_NAME      – Database name              (default: xaminator_db)
"""

import os
from typing import List, Type

from beanie import Document, init_beanie
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv()

MONGODB_URL: str = os.getenv("MONGODB_URL", "mongodb://localhost:27017")
DB_NAME: str = os.getenv("DB_NAME", "xaminator_db")

# Module-level Motor client (created once, reused across requests)
_client: AsyncIOMotorClient | None = None


def get_motor_client() -> AsyncIOMotorClient:
    """Return (or create) the singleton Motor async client."""
    global _client
    if _client is None:
        _client = AsyncIOMotorClient(
            MONGODB_URL,
            # Keep a small connection pool; increase for high-concurrency deployments
            maxPoolSize=10,
            minPoolSize=1,
            # Detect stale connections before using them
            serverSelectionTimeoutMS=5_000,
        )
    return _client


async def init_db(document_models: List[Type[Document]]) -> None:
    """
    Initialise Beanie with the Motor client and all document models.

    Call this once at application startup (inside FastAPI's lifespan handler).
    Beanie will create/validate MongoDB indexes declared on each model.

    Parameters
    ----------
    document_models:
        A list of all Beanie Document subclasses to register.
    """
    client = get_motor_client()
    await init_beanie(
        database=client[DB_NAME],
        document_models=document_models,
    )


async def close_db() -> None:
    """Close the Motor client on application shutdown."""
    global _client
    if _client is not None:
        _client.close()
        _client = None
