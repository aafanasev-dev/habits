from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import User


class NotAuthenticated(Exception):
    """Raised by page routes; turned into a redirect to /login."""


def _user_from_session(request: Request, db: Session) -> User | None:
    user_id = request.session.get("user_id")
    if user_id is None:
        return None
    return db.get(User, user_id)


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """For JSON API routes: 401 when not signed in."""
    user = _user_from_session(request, db)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    return user


def page_user(request: Request, db: Session = Depends(get_db)) -> User:
    """For HTML page routes: redirect to /login when not signed in."""
    user = _user_from_session(request, db)
    if user is None:
        raise NotAuthenticated()
    return user


def writable_user(user: User = Depends(current_user)) -> User:
    """For API routes that change data: banned users are read-only."""
    if user.banned:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your account is banned: read-only")
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    """Admins only (ADMIN_EMAILS). Others get 404 so the admin area isn't advertised."""
    if not get_settings().is_admin(user.email):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Found")
    return user


def page_admin(user: User = Depends(page_user)) -> User:
    if not get_settings().is_admin(user.email):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Found")
    return user


def user_today(request: Request) -> date:
    """'Today' in the browser's timezone (sent in the `tz` cookie), falling back to UTC."""
    tz_name = request.cookies.get("tz", "UTC")
    try:
        tz = ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError):
        tz = ZoneInfo("UTC")
    return datetime.now(tz).date()
