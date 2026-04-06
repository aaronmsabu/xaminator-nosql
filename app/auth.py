"""
auth.py — JWT authentication utilities (async, Beanie-based)

This module replaces the original SQLAlchemy-session-dependent auth with
fully async Beanie queries.  The JWT signing logic and password hashing are
identical to the SQL version.

Key differences from the SQL version
-------------------------------------
* ``get_current_user`` is now ``async def`` and queries Beanie directly.
* No ``db: Session`` dependency is injected — Beanie uses a global connection.
* User IDs are MongoDB ObjectId strings (str), not integers.

Environment variables
---------------------
SECRET_KEY                  – JWT signing key (change in production!)
ACCESS_TOKEN_EXPIRE_MINUTES – Token TTL (default: 60)
"""

import os
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from passlib.context import CryptContext

from app.models.user import User
from app.schemas.user import TokenData

# ─── Configuration ─────────────────────────────────────────────────────────

SECRET_KEY: str = os.getenv(
    "SECRET_KEY", "your-super-secret-key-change-in-production"
)
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES: int = int(
    os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60")
)

# ─── Crypto helpers ─────────────────────────────────────────────────────────

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security = HTTPBearer()


def verify_password(plain: str, hashed: str) -> bool:
    """Return True if *plain* matches the stored bcrypt *hashed* password."""
    return pwd_context.verify(plain, hashed)


def get_password_hash(password: str) -> str:
    """Return a bcrypt hash of *password* suitable for storage."""
    return pwd_context.hash(password)


# ─── JWT helpers ────────────────────────────────────────────────────────────

def create_access_token(
    data: dict,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """
    Create a signed JWT access token.

    Parameters
    ----------
    data:
        Claims to embed.  Typically ``{"sub": username, "role": role}``.
    expires_delta:
        Override the default expiry window.
    """
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode["exp"] = expire
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


# ─── FastAPI dependency: extract & validate the current user ────────────────

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> User:
    """
    FastAPI dependency — decode the Bearer JWT and return the active User.

    Raises HTTP 401 if the token is missing, expired, or the user is not found.
    Raises HTTP 401 if the user account has been deactivated.

    No ``db`` dependency is needed because Beanie queries against the global
    Motor connection initialised at application startup.
    """
    exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    token = credentials.credentials
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: Optional[str] = payload.get("sub")
        if username is None:
            raise exc
        token_data = TokenData(username=username, role=payload.get("role"))
    except JWTError:
        raise exc

    user = await User.find_one(User.username == token_data.username)
    if user is None:
        raise exc
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is disabled",
        )
    return user


async def get_current_active_admin(
    current_user: User = Depends(get_current_user),
) -> User:
    """Dependency — ensure the requester is an active admin."""
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required",
        )
    return current_user


async def authenticate_user(username: str, password: str) -> Optional[User]:
    """
    Verify credentials and return the matching User, or None on failure.

    Used by the /auth/login endpoint.
    """
    user = await User.find_one(User.username == username)
    if not user:
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user
