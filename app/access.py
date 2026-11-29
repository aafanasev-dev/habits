"""Who may sign in: admins (ADMIN_EMAILS), the allow-list, and one-time invites."""

import secrets
from datetime import datetime, timezone

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AllowedEmail, Invite, User


def normalize(email: str) -> str:
    return email.strip().lower()


def is_allowed(db: Session, email: str) -> bool:
    email = normalize(email)
    if get_settings().is_admin(email):
        return True
    return db.scalar(select(AllowedEmail.id).where(AllowedEmail.email == email)) is not None


def allow(db: Session, email: str, source: str = "admin") -> AllowedEmail:
    """Add an email to the allow-list (no commit). Returns the existing row if already listed."""
    email = normalize(email)
    row = db.scalar(select(AllowedEmail).where(AllowedEmail.email == email))
    if row is None:
        row = AllowedEmail(email=email, source=source)
        db.add(row)
    return row


def new_invite(db: Session, created_by: User, note: str | None = None) -> Invite:
    invite = Invite(code=secrets.token_urlsafe(16), note=note or None, created_by=created_by.id)
    db.add(invite)
    db.commit()
    return invite


def invite_is_usable(db: Session, code: str) -> bool:
    return db.scalar(
        select(Invite.id).where(Invite.code == code, Invite.used_at.is_(None))
    ) is not None


def consume_invite(db: Session, code: str, email: str) -> bool:
    """Atomically mark an unused invite as used by `email` and allow that email.

    The conditional UPDATE guarantees a code is used at most once, even with concurrent requests.
    """
    email = normalize(email)
    result = db.execute(
        update(Invite)
        .where(Invite.code == code, Invite.used_at.is_(None))
        .values(used_at=datetime.now(timezone.utc), used_by_email=email)
    )
    if result.rowcount != 1:
        db.rollback()
        return False
    allow(db, email, source="invite")
    db.commit()
    return True


def remove_user(db: Session, user: User) -> None:
    """Delete a user with all their data (cascade) and take them off the allow-list."""
    email = normalize(user.email)
    db.execute(delete(AllowedEmail).where(AllowedEmail.email == email))
    db.delete(user)
    db.commit()


def user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.email) == normalize(email)))
