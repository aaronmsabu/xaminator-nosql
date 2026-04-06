"""
routers/auth.py — Authentication endpoints

POST /auth/register  — Create a new user (admin only)
POST /auth/login     — Exchange credentials for a JWT
GET  /auth/me        — Return the currently authenticated user's profile
"""

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status

from app.auth import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    authenticate_user,
    create_access_token,
    get_current_active_admin,
    get_current_user,
    get_password_hash,
)
from app.models.user import User
from app.schemas.user import LoginRequest, Token, UserCreate, UserResponse

router = APIRouter()


def _doc_to_user_resp(user: User) -> UserResponse:
    """Convert a Beanie User document to a UserResponse schema."""
    return UserResponse(
        id=str(user.id),
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
    )


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user (admin only)",
)
async def register_user(
    payload: UserCreate,
    _: User = Depends(get_current_active_admin),
):
    """
    Create a new system user.  Only existing admins may call this endpoint.

    - **username** must be unique (3-50 chars)
    - **password** must be at least 6 characters (stored as bcrypt hash)
    - **role**: ``admin`` | ``invigilator`` | ``student``
    """
    if await User.find_one(User.username == payload.username):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already registered",
        )
    if payload.email and await User.find_one(User.email == payload.email):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    user = User(
        username=payload.username,
        email=payload.email,
        hashed_password=get_password_hash(payload.password),
        full_name=payload.full_name,
        role=payload.role,
    )
    await user.insert()
    return _doc_to_user_resp(user)


@router.post(
    "/login",
    response_model=Token,
    summary="Login and receive a JWT access token",
)
async def login(payload: LoginRequest):
    """
    Authenticate with ``username`` + ``password``.
    Returns a Bearer JWT valid for ``ACCESS_TOKEN_EXPIRE_MINUTES`` minutes.
    """
    user = await authenticate_user(payload.username, payload.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is disabled",
        )

    token = create_access_token(
        data={"sub": user.username, "role": user.role.value},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    return Token(access_token=token, token_type="bearer")


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get the currently authenticated user",
)
async def get_me(current_user: User = Depends(get_current_user)):
    """Return the profile of the user identified by the Bearer token."""
    return _doc_to_user_resp(current_user)
