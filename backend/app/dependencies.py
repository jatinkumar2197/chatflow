"""Shared HTTP and socket authentication. Keep this module independent of routers."""
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from .auth import decode_access_token
from .database import get_db
from .models import User

bearer = HTTPBearer(auto_error=False)


def authenticated_user(db: Session, token: str):
    claims = decode_access_token(token)
    if not claims:
        return None
    try:
        user_id = int(claims["sub"])
    except (KeyError, TypeError, ValueError):
        return None
    return db.get(User, user_id)


def get_current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
                     db: Session = Depends(get_db)) -> User:
    user = authenticated_user(db, credentials.credentials) if credentials else None
    if not user:
        raise HTTPException(401, "Sign in again to continue", headers={"WWW-Authenticate": "Bearer"})
    return user
