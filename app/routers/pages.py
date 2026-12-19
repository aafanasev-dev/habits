import calendar
import hashlib
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from jinja2 import pass_context
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import access, pictograms
from app.config import get_settings
from app.db import get_db
from app.deps import page_user, user_today
from app.models import Entry, Habit, HabitLevel, Tag, User

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).resolve().parent.parent / "templates")


def picto_for(habit: Habit, state: str = "done", level: HabitLevel | None = None, title: str | None = None):
    """Render a habit's pictogram for a display state, glowing in the level's color when relevant.
    Without a level, the habit's first level is used."""
    level = level or (habit.levels[0] if habit.levels else None)
    glow = None
    if level and level.glow_color and state in ("pending", "done"):
        glow = level.glow_color
    return pictograms.render(habit.pictogram, css_class=state, glow=glow, title=title)


def levels_json(habit: Habit) -> list[dict]:
    return [
        {
            "id": lvl.id,
            "alias": lvl.alias,
            "label": lvl.label(),
            "glow_color": lvl.glow_color,
            "points": lvl.points,
            "description": lvl.description,
            "tags": lvl.tag_names,  # the level's own extra tags (editor)
            "effective_tags": lvl.effective_tags,  # habit + level tags (tag filter)
        }
        for lvl in habit.levels
    ]


def level_description(habit: Habit, level: HabitLevel | None) -> str:
    """The level's own description, else the habit's."""
    return (level.description if level and level.description else habit.description) or ""


def points_label(points: int | None) -> str:
    if points is None:
        return ""
    return f"+{points}" if points > 0 else str(points)


STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@lru_cache(maxsize=None)
def _static_version(path: str) -> str:
    """Short content hash: the URL changes on every deploy that changes the file."""
    try:
        return hashlib.sha256((STATIC_DIR / path).read_bytes()).hexdigest()[:10]
    except OSError:
        return "0"


@pass_context
def static_url(context, path: str) -> str:
    """URL of a static file with ?v=<hash>, so browsers never run a cached old copy after a deploy."""
    return f"{context['request'].url_for('static', path=path)}?v={_static_version(path)}"


templates.env.globals["static_url"] = static_url
templates.env.globals["picto_for"] = picto_for
templates.env.globals["levels_json"] = levels_json
templates.env.globals["level_description"] = level_description
templates.env.globals["points_label"] = points_label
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
            {
                "id": h.id,
                "name": h.name,
                "tags": h.all_tag_names,
                "svg": str(picto_for(h, "done")),
                "levels": [
                    {**lv, "svg": str(picto_for(h, "done", lvl))}
                    for lv, lvl in zip(levels_json(h), h.levels)
                ],
            }
            for h in habits
        ],
        "days": {
            d.isoformat(): [
                {
                    "id": e.id,
                    "habit_id": e.habit_id,
                    "name": e.habit.name,
                    "description": level_description(e.habit, e.level),
                    "tags": e.level.effective_tags,
                    "state": e.display_state(today),
                    "level_id": e.level_id,
                    "level_label": e.level.label() if len(e.habit.levels) > 1 or e.level.alias else "",
                    "points": points_label(e.level.points),
                    "levels": levels_json(e.habit),
                    "svg": str(picto_for(e.habit, e.display_state(today), e.level)),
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
    return templates.TemplateResponse(
        request,
        "habits.html",
        {
            "user": user,
            "habits": habits,
            "since": since,
            "tags": _user_tags(db, user),
            "catalogue": pictograms.catalogue(),
            "default_picto": pictograms.DEFAULT_KEY,
        },
    )


@router.get("/levels")
def levels_page():
    """Levels now live inside each habit (habit editor)."""
    return RedirectResponse("/habits", status_code=303)


# ---------- Stats ----------

def _period_bounds(period: str, anchor: date) -> tuple[date, date]:
    if period == "month":
        start = anchor.replace(day=1)
        return start, _shift_month(start, 1) - timedelta(days=1)
    start = anchor - timedelta(days=anchor.weekday())  # Monday
    return start, start + timedelta(days=6)


def _period_label(period: str, start: date, end: date) -> str:
    if period == "month":
        return start.strftime("%B %Y")
    if start.year != end.year:
        return f"{start:%d %b %Y} – {end:%d %b %Y}"
    if start.month != end.month:
        return f"{start:%d %b} – {end:%d %b %Y}"
    return f"{start:%d} – {end:%d %b %Y}"


def _stats_rows(entries: list[Entry], today: date) -> list[dict]:
    """Per habit: done / missed / waiting counts and points; per level for multi-level habits."""
    rows: dict[int, dict] = {}
    for e in entries:
        state = e.display_state(today)
        if state == "planned":  # future: not reported yet
            continue
        h = e.habit
        row = rows.get(h.id)
        if row is None:
            row = rows[h.id] = {
                "habit": h,
                "done": 0, "missed": 0, "waiting": 0, "points": 0,
                "has_points": any(lvl.points is not None for lvl in h.levels),
                "levels": {lvl.id: {"level": lvl, "done": 0, "points": 0} for lvl in h.levels},
            }
        if state == "done":
            row["done"] += 1
            pts = e.level.points or 0
            row["points"] += pts
            per = row["levels"].setdefault(e.level_id, {"level": e.level, "done": 0, "points": 0})
            per["done"] += 1
            per["points"] += pts
        elif state == "missed":
            row["missed"] += 1
        else:
            row["waiting"] += 1
    out = []
    for row in rows.values():
        row["multi"] = len(row["habit"].levels) > 1
        row["levels"] = [v for v in row["levels"].values()]
        out.append(row)
    out.sort(key=lambda r: (-r["points"], -r["done"], r["habit"].name.casefold()))
    return out


def _period_entries(db: Session, user: User, start: date, end: date) -> list[Entry]:
    return list(db.scalars(
        select(Entry)
        .where(Entry.user_id == user.id, Entry.date >= start, Entry.date <= end)
        .order_by(Entry.date, Entry.id)
    ))


@router.get("/stats", response_class=HTMLResponse)
def stats_page(
    request: Request,
    period: str = "week",
    date_: str | None = Query(default=None, alias="date"),
    user: User = Depends(page_user),
    db: Session = Depends(get_db),
    today: date = Depends(user_today),
):
    if period not in ("week", "month"):
        period = "week"
    try:
        anchor = date.fromisoformat(date_) if date_ else today
    except ValueError:
        anchor = today
    start, end = _period_bounds(period, anchor)
    prev_start, prev_end = _period_bounds(period, start - timedelta(days=1))
    next_start, _ = _period_bounds(period, end + timedelta(days=1))
    cur_start, _ = _period_bounds(period, today)

    rows = _stats_rows(_period_entries(db, user, start, end), today)
    prev_rows = _stats_rows(_period_entries(db, user, prev_start, prev_end), today)
    total = sum(r["points"] for r in rows)
    prev_total = sum(r["points"] for r in prev_rows)
    any_points = any(r["has_points"] for r in rows + prev_rows)

    return templates.TemplateResponse(
        request,
        "stats.html",
        {
            "user": user,
            "period": period,
            "label": _period_label(period, start, end),
            "start": start,
            "prev_start": prev_start,
            "next_start": next_start,
            "is_current": start == cur_start,
            "rows": rows,
            "total": total,
            "prev_total": prev_total,
            # For the client-side total under the tag filter.
            "prev_items": [{"points": r["points"], "tags": r["habit"].all_tag_names} for r in prev_rows],
            "any_points": any_points,
            "tags": _user_tags(db, user),
        },
    )
