import calendar
from datetime import date, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import access, pictograms
from app.config import get_settings
from app.db import get_db
from app.deps import page_user, user_today
from app.models import Entry, Habit, Level, Tag, User

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).resolve().parent.parent / "templates")


def picto_for(habit: Habit, state: str = "done", title: str | None = None):
    """Render a habit's pictogram for a display state, with its level glow when relevant."""
    glow = None
    if habit.level and habit.level.glow_color and state in ("pending", "done"):
        glow = habit.level.glow_color
    return pictograms.render(habit.pictogram, css_class=state, glow=glow, title=title)


templates.env.globals["picto_for"] = picto_for
templates.env.globals["render_picto"] = pictograms.render
templates.env.globals["is_admin"] = lambda user: bool(user) and get_settings().is_admin(user.email)

LOGIN_ERRORS = {
    "not_invited": "Your account isn't on the list. Ask the admin for an invite link.",
    "google_unreachable": "Couldn't reach Google to finish signing in. Please try again.",
}


def _user_tags(db: Session, user: User) -> list[str]:
    return sorted(db.scalars(select(Tag.name).where(Tag.user_id == user.id)), key=str.casefold)


def _parse_month(value: str | None, today: date) -> date:
    if value:
        try:
            y, m = value.split("-")
            return date(int(y), int(m), 1)
        except ValueError:
            pass
    return today.replace(day=1)


def _shift_month(d: date, delta: int) -> date:
    m = d.month - 1 + delta
    return date(d.year + m // 12, m % 12 + 1, 1)


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, error: str | None = None):
    if request.session.get("user_id"):
        return RedirectResponse("/", status_code=303)
    s = get_settings()
    return templates.TemplateResponse(
        request,
        "login.html",
        {
            "dev_login": s.dev_login,
            "google_configured": bool(s.google_client_id),
            "user": None,
            "error": LOGIN_ERRORS.get(error or ""),
        },
    )


@router.get("/invite/{code}", response_class=HTMLResponse)
def invite_page(code: str, request: Request, db: Session = Depends(get_db)):
    if request.session.get("user_id"):
        return RedirectResponse("/", status_code=303)  # already signed in: keep the invite unused
    valid = access.invite_is_usable(db, code)
    if valid:
        request.session["invite_code"] = code
    s = get_settings()
    return templates.TemplateResponse(
        request,
        "invite.html",
        {
            "valid": valid,
            "dev_login": s.dev_login,
            "google_configured": bool(s.google_client_id),
            "user": None,
        },
        status_code=200 if valid else 404,
    )


@router.get("/", response_class=HTMLResponse)
def calendar_page(
    request: Request,
    month: str | None = None,
    user: User = Depends(page_user),
    db: Session = Depends(get_db),
    today: date = Depends(user_today),
):
    first = _parse_month(month, today)
    weeks = calendar.Calendar(firstweekday=0).monthdatescalendar(first.year, first.month)
    grid_start, grid_end = weeks[0][0], weeks[-1][-1]

    entries = db.scalars(
        select(Entry)
        .where(Entry.user_id == user.id, Entry.date >= grid_start, Entry.date <= grid_end)
        .order_by(Entry.date, Entry.id)
    ).all()
    by_day: dict[date, list[Entry]] = {}
    for e in entries:
        by_day.setdefault(e.date, []).append(e)

    pending = db.scalars(
        select(Entry)
        .where(Entry.user_id == user.id, Entry.status == "planned", Entry.date <= today)
        .order_by(Entry.date, Entry.id)
    ).all()

    habits = db.scalars(
        select(Habit).where(Habit.user_id == user.id, Habit.archived.is_(False)).order_by(Habit.name)
    ).all()

    # Data for the day panel (calendar.js).
    js_data = {
        "today": today.isoformat(),
        "habits": [
            {"id": h.id, "name": h.name, "tags": h.tag_names, "svg": str(picto_for(h, "done"))}
            for h in habits
        ],
        "days": {
            d.isoformat(): [
                {
                    "id": e.id,
                    "habit_id": e.habit_id,
                    "name": e.habit.name,
                    "description": e.habit.description,
                    "tags": e.habit.tag_names,
                    "state": e.display_state(today),
                    "svg": str(picto_for(e.habit, e.display_state(today))),
                }
                for e in items
            ]
            for d, items in by_day.items()
        },
    }

    return templates.TemplateResponse(
        request,
        "calendar.html",
        {
            "user": user,
            "today": today,
            "month": first,
            "prev_month": _shift_month(first, -1),
            "next_month": _shift_month(first, 1),
            "weeks": weeks,
            "by_day": by_day,
            "pending": pending,
            "habits": habits,
            "tags": _user_tags(db, user),
            "js_data": js_data,
            "weekday_names": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        },
    )


def _since_label(days: int | None) -> str:
    if days is None:
        return "Never"
    if days == 0:
        return "Today"
    return "1 day ago" if days == 1 else f"{days} days ago"


@router.get("/habits", response_class=HTMLResponse)
def habits_page(
    request: Request,
    user: User = Depends(page_user),
    db: Session = Depends(get_db),
    today: date = Depends(user_today),
):
    # Days since each habit was last done (approved); missed/pending/planned entries don't count.
    last_done = db.execute(
        select(Entry.habit_id, func.max(Entry.date))
        .where(Entry.user_id == user.id, Entry.status == "done", Entry.date <= today)
        .group_by(Entry.habit_id)
    ).all()
    since = {habit_id: _since_label((today - d).days) for habit_id, d in last_done}
    habits = db.scalars(
        select(Habit).where(Habit.user_id == user.id).order_by(Habit.archived, Habit.name)
    ).all()
    levels = db.scalars(
        select(Level).where(Level.user_id == user.id).order_by(Level.sort_order, Level.id)
    ).all()
    return templates.TemplateResponse(
        request,
        "habits.html",
        {
            "user": user,
            "habits": habits,
            "since": since,
            "levels": levels,
            "tags": _user_tags(db, user),
            "catalogue": pictograms.catalogue(),
            "default_picto": pictograms.DEFAULT_KEY,
        },
    )


@router.get("/levels", response_class=HTMLResponse)
def levels_page(request: Request, user: User = Depends(page_user), db: Session = Depends(get_db)):
    levels = db.scalars(
        select(Level).where(Level.user_id == user.id).order_by(Level.sort_order, Level.id)
    ).all()
    return templates.TemplateResponse(request, "levels.html", {"user": user, "levels": levels})
