"""
Authentication & authorization helpers.

Central place for JWT configuration and the FastAPI dependencies that
enforce authentication and role-based access on the API endpoints.
"""

import os
from datetime import datetime, timedelta
from typing import Iterable

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.models import User

JWT_ALGORITHM = "HS256"
JWT_EXPIRE_MINUTES = 60 * 12  # 12 hours


def _load_jwt_secret() -> str:
    """Read the JWT secret, failing closed if it is missing or insecure."""
    secret = os.getenv("JWT_SECRET")
    if not secret or secret == "change-this-in-production":
        raise RuntimeError(
            "JWT_SECRET environment variable is not set to a secure value. "
            "Set a strong random JWT_SECRET (see .env.example) before starting the app."
        )
    return secret


JWT_SECRET = _load_jwt_secret()

_bearer_scheme = HTTPBearer(auto_error=True)

CBS_ROLES = ("CBS_ADMIN", "CBS_USER")
VENDOR_ROLES = ("VENDOR_ADMIN", "VENDOR_DEVELOPER")


def create_access_token(user: User) -> str:
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "exp": datetime.utcnow() + timedelta(minutes=JWT_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Validate the bearer token and return the authenticated, active user."""
    auth_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        claims = jwt.decode(
            credentials.credentials, JWT_SECRET, algorithms=[JWT_ALGORITHM]
        )
        user_id = int(claims["sub"])
    except (JWTError, KeyError, ValueError):
        raise auth_error

    user = db.query(User).filter(User.id == user_id, User.is_active == True).first()  # noqa: E712
    if user is None:
        raise auth_error
    return user


def require_roles(*roles: str):
    """Dependency factory enforcing that the current user has one of `roles`."""
    allowed: Iterable[str] = roles

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action",
            )
        return current_user

    return _checker
