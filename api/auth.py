"""Password hashing, compact HS256 tokens, and authentication routes."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.database import User, UserProfile, get_db


PBKDF2_ITERATIONS = 310_000
TOKEN_LIFETIME_SECONDS = 60 * 60
_PROCESS_SECRET = secrets.token_bytes(48)
_bearer = HTTPBearer(auto_error=False)
auth_router = APIRouter(prefix="/api/auth", tags=["authentication"])


def _secret() -> bytes:
    configured = os.environ.get("WATTWISE_JWT_SECRET")
    if configured:
        if len(configured) < 32:
            raise RuntimeError("WATTWISE_JWT_SECRET must contain at least 32 characters.")
        return configured.encode("utf-8")
    return _PROCESS_SECRET


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS
    )
    return "pbkdf2_sha256${}${}${}".format(
        PBKDF2_ITERATIONS,
        base64.urlsafe_b64encode(salt).decode("ascii"),
        base64.urlsafe_b64encode(derived).decode("ascii"),
    )


def verify_password(password: str, password_hash: str) -> bool:
    try:
        algorithm, iterations, salt_text, expected_text = password_hash.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        derived = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            base64.urlsafe_b64decode(salt_text.encode("ascii")),
            int(iterations),
        )
        expected = base64.urlsafe_b64decode(expected_text.encode("ascii"))
        return hmac.compare_digest(derived, expected)
    except (ValueError, TypeError):
        return False


def _b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def create_access_token(user_id: int) -> str:
    now = int(time.time())
    header = _b64url(json.dumps({"alg": "HS256", "typ": "JWT"}).encode("utf-8"))
    payload = _b64url(
        json.dumps(
            {
                "sub": str(user_id),
                "iat": now,
                "exp": now + TOKEN_LIFETIME_SECONDS,
            },
            separators=(",", ":"),
        ).encode("utf-8")
    )
    signing_input = f"{header}.{payload}".encode("ascii")
    signature = hmac.new(_secret(), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url(signature)}"


def decode_access_token(token: str) -> int:
    try:
        header_text, payload_text, signature_text = token.split(".")
        signing_input = f"{header_text}.{payload_text}".encode("ascii")
        expected = hmac.new(_secret(), signing_input, hashlib.sha256).digest()
        signature = base64.urlsafe_b64decode(
            signature_text + "=" * (-len(signature_text) % 4)
        )
        if not hmac.compare_digest(signature, expected):
            raise ValueError("Invalid token signature.")
        header = json.loads(
            base64.urlsafe_b64decode(
                header_text + "=" * (-len(header_text) % 4)
            )
        )
        payload: dict[str, Any] = json.loads(
            base64.urlsafe_b64decode(
                payload_text + "=" * (-len(payload_text) % 4)
            )
        )
        if header.get("alg") != "HS256" or int(payload["exp"]) <= int(time.time()):
            raise ValueError("Expired or unsupported token.")
        user_id = int(payload["sub"])
        if user_id <= 0:
            raise ValueError("Invalid token subject.")
        return user_id
    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=256)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().casefold()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
            raise ValueError("A valid email address is required.")
        return normalized


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User | None:
    if credentials is None:
        return None
    user_id = decode_access_token(credentials.credentials)
    return db.scalar(select(User).where(User.id == user_id))


def get_current_user(
    user: User | None = Depends(get_optional_user),
) -> User:
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


@auth_router.post("/register", status_code=status.HTTP_201_CREATED)
def register(credentials: Credentials, db: Session = Depends(get_db)) -> dict[str, Any]:
    user = User(email=credentials.email, password_hash=hash_password(credentials.password))
    db.add(user)
    try:
        db.flush()
        db.add(UserProfile(user_id=user.id))
        db.commit()
        db.refresh(user)
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from error
    return {
        "user": {"id": user.id, "email": user.email},
        "access_token": create_access_token(user.id),
        "token_type": "bearer",
    }


@auth_router.post("/login")
def login(credentials: Credentials, db: Session = Depends(get_db)) -> dict[str, Any]:
    user = db.scalar(select(User).where(User.email == credentials.email))
    if user is None or not verify_password(credentials.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return {
        "user": {"id": user.id, "email": user.email},
        "access_token": create_access_token(user.id),
        "token_type": "bearer",
    }


@auth_router.get("/me")
def me(user: User = Depends(get_current_user)) -> dict[str, Any]:
    return {"id": user.id, "email": user.email}
