import logging

import httpx
from authlib.integrations.starlette_client import OAuth, OAuthError
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import access
from app.config import get_settings
from app.db import get_db
from app.models import User

router = APIRouter()
log = logging.getLogger(__name__)
settings = get_settings()

oauth = OAuth()
oauth.register(
    name="google",
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    client_id=settings.google_client_id,
    client_secret=settings.google_client_secret,
    # Server-to-Google calls (discovery, token exchange): allow for slow networks.
    client_kwargs={"scope": "openid email profile", "timeout": 20},
)


def _login_user(request: Request, db: Session, sub: str, email: str, name: str, picture: str | None):
    """Sign the user in if allowed (admin, allow-list, or a valid invite in the session).

    Returns a redirect response: to / on success, to /login?error=not_invited otherwise.
    """
    invite_code = request.session.pop("invite_code", None)
    if not access.is_allowed(db, email):
        if not (invite_code and access.consume_invite(db, invite_code, email)):
            request.session.pop("user_id", None)
            return RedirectResponse("/login?error=not_invited", status_code=303)
    user = db.scalar(select(User).where(User.google_sub == sub))
    if user is None:
        user = User(google_sub=sub, email=email, name=name or email, avatar_url=picture)
        db.add(user)
    else:
        user.email, user.name, user.avatar_url = email, name or email, picture
    db.commit()
    request.session.clear()
    request.session["user_id"] = user.id
    return RedirectResponse("/", status_code=303)


@router.get("/auth/google")
async def google_login(request: Request):
    if not settings.google_client_id:
        raise HTTPException(500, "GOOGLE_CLIENT_ID is not configured. See docs/google-oauth-setup.md")
    redirect_uri = f"{settings.base_url.rstrip('/')}/auth/google/callback"
    try:
        return await oauth.google.authorize_redirect(request, redirect_uri)
    except httpx.HTTPError as exc:
        log.warning("Cannot reach Google for sign-in: %r", exc)
        return RedirectResponse("/login?error=google_unreachable", status_code=303)


@router.get("/auth/google/callback")
async def google_callback(request: Request, db: Session = Depends(get_db)):
    try:
        token = await oauth.google.authorize_access_token(request)
    except OAuthError as exc:
        raise HTTPException(400, f"Google sign-in failed: {exc.error}") from exc
    except httpx.HTTPError as exc:
        # Network problem between this server and Google (timeout, DNS, ...): not the user's fault.
        log.warning("Google token exchange failed: %r", exc)
        return RedirectResponse("/login?error=google_unreachable", status_code=303)
    info = token.get("userinfo") or {}
    if not info.get("sub") or not info.get("email") or not info.get("email_verified", False):
        raise HTTPException(400, "Google did not return a verified email.")
    return _login_user(request, db, info["sub"], info["email"], info.get("name", ""), info.get("picture"))


@router.get("/auth/dev")
def dev_login(request: Request, email: str = "dev@example.com", db: Session = Depends(get_db)):
    """Local development login without Google. Only active when DEV_LOGIN=true."""
    if not settings.dev_login:
        raise HTTPException(404)
    return _login_user(request, db, f"dev:{email}", email, email.split("@")[0], None)


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=303)
