"""
main.py — FastAPI application entry point (MongoDB / Beanie version)

Startup sequence
----------------
1. Motor async client connects to MongoDB (MONGODB_URL).
2. Beanie initialises all Document models, creating collections & indexes.
3. A default admin user is created if the users collection is empty.
4. All API routers are registered.

Differences from the SQL version
----------------------------------
* No SQLAlchemy engine, no ``Base.metadata.create_all``.
* No Alembic migrations — Beanie manages index creation automatically.
* The ``AUTO_CREATE_TABLES`` env flag is replaced by Beanie's ``init_beanie``.
* All startup operations are async (inside the AsyncContextManager lifespan).
"""

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import close_db, init_db
from app.models import ALL_MODELS
from app.models.user import User
from app.auth import get_password_hash
from app.routers import auth, departments, exam_halls, exam_sessions, exams, seating, students


async def _bootstrap_admin() -> None:
    """
    Insert the default admin account on first run.

    Checks whether *any* user document exists; if not, creates one with
    username ``admin`` and the password from ``DEFAULT_ADMIN_PASSWORD``
    (environment variable, default ``admin123``).

    Subsequent restarts are a no-op because the collection is already populated.
    """
    if await User.find_one({}):
        return  # At least one user already exists — skip

    default_password = os.getenv("DEFAULT_ADMIN_PASSWORD", "admin123")
    admin = User(
        username="admin",
        email="admin@xaminator.local",
        hashed_password=get_password_hash(default_password),
        full_name="System Administrator",
        role="admin",
        is_active=True,
    )
    await admin.insert()
    print(
        f"[Xaminator] Created default admin user "
        f"(username: admin, password: {default_password})"
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Async context manager for FastAPI's lifespan events.

    Startup : initialise Beanie (connects Motor, creates indexes) then seed admin.
    Shutdown: close the Motor connection pool.
    """
    # ── Startup ──────────────────────────────────────────────────────────────
    await init_db(ALL_MODELS)
    await _bootstrap_admin()
    yield
    # ── Shutdown ──────────────────────────────────────────────────────────────
    await close_db()


# ─── Application factory ─────────────────────────────────────────────────────

app = FastAPI(
    title="Xaminator API (NoSQL)",
    description=(
        "Automated Exam Seat Arrangement System — MongoDB / Beanie edition.\n\n"
        "All primary keys are MongoDB **ObjectId** strings (24-char hex).\n"
        "The REST surface is identical to the SQL version."
    ),
    version="2.0.0",
    lifespan=lifespan,
)

# ─── CORS ────────────────────────────────────────────────────────────────────

cors_origins_str = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5500,http://127.0.0.1:5500",
)
cors_origins = [o.strip() for o in cors_origins_str.split(",") if o.strip()]

if os.getenv("CORS_ALLOW_ALL", "false").lower() == "true":
    cors_origins = ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    # credentials (cookies/auth headers) can only be sent with explicit origins
    allow_credentials=cors_origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Routers ─────────────────────────────────────────────────────────────────

app.include_router(auth.router,          prefix="/auth",     tags=["Authentication"])
app.include_router(departments.router,   prefix="/departments", tags=["Departments"])
app.include_router(students.router,      prefix="/students", tags=["Students"])
app.include_router(exam_halls.router,    prefix="/halls",    tags=["Exam Halls"])
app.include_router(exams.router,         prefix="/exams",    tags=["Exams"])
app.include_router(exam_sessions.router, prefix="/sessions", tags=["Exam Sessions"])
app.include_router(seating.router,                           tags=["Seat Allocation"])


# ─── Health check ─────────────────────────────────────────────────────────────

@app.get("/", tags=["Health"])
async def root():
    """Health-check endpoint — confirms the API is running."""
    return {
        "status": "ok",
        "message": "Xaminator API (NoSQL/MongoDB) is running",
        "version": "2.0.0",
        "database": "MongoDB via Beanie ODM",
    }
