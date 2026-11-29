import re

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import access
from app.config import get_settings
from app.db import get_db
from app.deps import admin_user, page_admin
from app.models import AllowedEmail, Invite, User
from app.routers.pages import templates

router = APIRouter()
api = APIRouter(prefix="/api/admin")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class EmailIn(BaseModel):
    email: str = Field(max_length=320)

    @field_validator("email")
    @classmethod
    def _valid(cls, v: str) -> str:
        v = access.normalize(v)
        if not EMAIL_RE.match(v):
            raise ValueError("not a valid email address")
        return v


class InviteIn(BaseModel):
    note: str | None = Field(default=None, max_length=200)


def invite_url(code: str) -> str:
    return f"{get_settings().base_url.rstrip('/')}/invite/{code}"


def _invite_out(inv: Invite) -> dict:
    return {
        "id": inv.id,
        "code": inv.code,
        "url": invite_url(inv.code),
        "note": inv.note,
        "created_at": inv.created_at,
        "used_at": inv.used_at,
        "used_by_email": inv.used_by_email,
    }


def user_rows(db: Session) -> list[dict]:
    """Merge registered users, the allow-list and admin emails into one table."""
    settings = get_settings()
    allowed = {a.email: a for a in db.scalars(select(AllowedEmail)).all()}
    rows: dict[str, dict] = {}
    for u in db.scalars(select(User).order_by(User.created_at)).all():
        email = access.normalize(u.email)
        a = allowed.get(email)
        is_admin = settings.is_admin(email)
        rows[email] = {
            "email": email,
            "name": u.name,
            "user_id": u.id,
            "registered": True,
            "banned": u.banned,
            "is_admin": is_admin,
            "source": "env" if is_admin else (a.source if a else "-"),
            "added": (a.added_at if a else u.created_at),
            "status": "admin" if is_admin else ("banned" if u.banned else "active"),
        }
    for email, a in allowed.items():
        if email not in rows:
            rows[email] = {
                "email": email, "name": "", "user_id": None, "registered": False, "banned": False,
                "is_admin": settings.is_admin(email), "source": a.source, "added": a.added_at,
                "status": "not signed in yet",
            }
    for email in settings.admin_email_set:
        if email not in rows:
            rows[email] = {
                "email": email, "name": "", "user_id": None, "registered": False, "banned": False,
                "is_admin": True, "source": "env", "added": None, "status": "admin",
            }
    return sorted(rows.values(), key=lambda r: (not r["is_admin"], r["email"]))


# ---------- Page ----------

@router.get("/admin", response_class=HTMLResponse)
def admin_page(request: Request, user: User = Depends(page_admin), db: Session = Depends(get_db)):
    invites = db.scalars(select(Invite).order_by(Invite.created_at.desc(), Invite.id.desc())).all()
    return templates.TemplateResponse(
        request,
        "admin.html",
        {"user": user, "rows": user_rows(db), "invites": [_invite_out(i) for i in invites]},
    )


# ---------- Allow-list ----------

@api.get("/users")
def list_users(_: User = Depends(admin_user), db: Session = Depends(get_db)):
    return user_rows(db)


@api.post("/allowed", status_code=201)
def add_allowed(body: EmailIn, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    if db.scalar(select(AllowedEmail.id).where(AllowedEmail.email == body.email)):
        raise HTTPException(409, "This email is already on the list")
    row = access.allow(db, body.email, source="admin")
    db.commit()
    return {"id": row.id, "email": row.email}


@api.delete("/allowed/{email}", status_code=204)
def remove_allowed(email: str, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    email = access.normalize(email)
    if access.user_by_email(db, email):
        raise HTTPException(400, "This user has an account: use Remove on the user instead")
    result = db.execute(delete(AllowedEmail).where(AllowedEmail.email == email))
    if result.rowcount == 0:
        raise HTTPException(404, "Email not on the list")
    db.commit()
    return Response(status_code=204)


# ---------- Users ----------

def _target_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found")
    if get_settings().is_admin(user.email):
        raise HTTPException(400, "Admins cannot be banned or removed")
    return user


@api.post("/users/{user_id}/ban")
def ban_user(user_id: int, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    user = _target_user(db, user_id)
    user.banned = True
    db.commit()
    return {"id": user.id, "banned": True}


@api.post("/users/{user_id}/unban")
def unban_user(user_id: int, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    user = _target_user(db, user_id)
    user.banned = False
    db.commit()
    return {"id": user.id, "banned": False}


@api.delete("/users/{user_id}", status_code=204)
def delete_user(user_id: int, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    access.remove_user(db, _target_user(db, user_id))
    return Response(status_code=204)


# ---------- Invites ----------

@api.get("/invites")
def list_invites(_: User = Depends(admin_user), db: Session = Depends(get_db)):
    invites = db.scalars(select(Invite).order_by(Invite.created_at.desc(), Invite.id.desc())).all()
    return [_invite_out(i) for i in invites]


@api.post("/invites", status_code=201)
def create_invite(body: InviteIn, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    note = body.note.strip() if body.note else None
    return _invite_out(access.new_invite(db, admin, note))


@api.delete("/invites/{invite_id}", status_code=204)
def revoke_invite(invite_id: int, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    inv = db.get(Invite, invite_id)
    if inv is None:
        raise HTTPException(404, "Invite not found")
    if inv.used_at is not None:
        raise HTTPException(400, "This invite has already been used")
    db.delete(inv)
    db.commit()
    return Response(status_code=204)
