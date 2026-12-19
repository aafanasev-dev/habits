from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import pictograms
from app.db import get_db
from app.deps import current_user, user_today, writable_user
from app.models import Entry, Habit, Level, Tag, User, habit_tags
from app.schemas import (
    EntryIn,
    EntryOut,
    HabitIn,
    HabitOut,
    HabitPatch,
    LevelIn,
    LevelOut,
    LevelPatch,
)

router = APIRouter(prefix="/api")


def _own(db: Session, model, obj_id: int, user: User):
    obj = db.get(model, obj_id)
    if obj is None or obj.user_id != user.id:
        raise HTTPException(404, f"{model.__name__} not found")
    return obj


def _check_level(db: Session, level_id: int | None, user: User) -> None:
    if level_id is not None:
        _own(db, Level, level_id, user)


def _set_tags(db: Session, habit: Habit, names: list[str], user: User) -> None:
    """Point the habit at the user's tags with these names (created if new), then drop unused tags."""
    existing = {t.name.casefold(): t for t in db.scalars(select(Tag).where(Tag.user_id == user.id))}
    tags = []
    for name in names:
        tag = existing.get(name.casefold())
        if tag is None:
            tag = Tag(user_id=user.id, name=name)
            db.add(tag)
            existing[name.casefold()] = tag
        tags.append(tag)
    habit.tags = tags
    db.flush()
    used = select(habit_tags.c.tag_id)
    for tag in db.scalars(select(Tag).where(Tag.user_id == user.id, Tag.id.not_in(used))):
        db.delete(tag)


# ---------- Pictograms ----------

@router.get("/pictograms")
def list_pictograms():
    return pictograms.catalogue()


# ---------- Levels ----------

@router.get("/levels", response_model=list[LevelOut])
def list_levels(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalars(
        select(Level).where(Level.user_id == user.id).order_by(Level.sort_order, Level.id)
    ).all()


@router.post("/levels", response_model=LevelOut, status_code=201)
def create_level(body: LevelIn, user: User = Depends(writable_user), db: Session = Depends(get_db)):
    level = Level(user_id=user.id, **body.model_dump())
    db.add(level)
    db.commit()
    return level


@router.patch("/levels/{level_id}", response_model=LevelOut)
def patch_level(level_id: int, body: LevelPatch, user: User = Depends(writable_user), db: Session = Depends(get_db)):
    level = _own(db, Level, level_id, user)
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(level, key, value)
    db.commit()
    return level


@router.delete("/levels/{level_id}", status_code=204)
def delete_level(level_id: int, user: User = Depends(writable_user), db: Session = Depends(get_db)):
    level = _own(db, Level, level_id, user)
    db.execute(update(Habit).where(Habit.level_id == level.id).values(level_id=None))
    db.delete(level)
    db.commit()
    return Response(status_code=204)


# ---------- Tags ----------

@router.get("/tags", response_model=list[str])
def list_tags(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return sorted(db.scalars(select(Tag.name).where(Tag.user_id == user.id)), key=str.casefold)


# ---------- Habits ----------

@router.get("/habits", response_model=list[HabitOut])
def list_habits(
    include_archived: bool = False,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    q = select(Habit).where(Habit.user_id == user.id)
    if not include_archived:
        q = q.where(Habit.archived.is_(False))
    return db.scalars(q.order_by(Habit.name)).all()


@router.post("/habits", response_model=HabitOut, status_code=201)
def create_habit(body: HabitIn, user: User = Depends(writable_user), db: Session = Depends(get_db)):
    _check_level(db, body.level_id, user)
    habit = Habit(user_id=user.id, **body.model_dump(exclude={"tags"}))
    db.add(habit)
    _set_tags(db, habit, body.tags, user)
    db.commit()
    return habit


@router.patch("/habits/{habit_id}", response_model=HabitOut)
def patch_habit(habit_id: int, body: HabitPatch, user: User = Depends(writable_user), db: Session = Depends(get_db)):
    habit = _own(db, Habit, habit_id, user)
    data = body.model_dump(exclude_unset=True)
    if "level_id" in data:
        _check_level(db, data["level_id"], user)
    tags = data.pop("tags", None)
    if tags is not None:
        _set_tags(db, habit, tags, user)
    for key, value in data.items():
        setattr(habit, key, value)
    db.commit()
    return habit


@router.delete("/habits/{habit_id}", status_code=204)
def archive_habit(habit_id: int, user: User = Depends(writable_user), db: Session = Depends(get_db)):
    """Soft delete: the habit disappears from pickers but past entries keep showing."""
    habit = _own(db, Habit, habit_id, user)
    habit.archived = True
    db.commit()
    return Response(status_code=204)


# ---------- Entries ----------

def _entry_out(entry: Entry, today: date) -> EntryOut:
    return EntryOut(
        id=entry.id,
        habit_id=entry.habit_id,
        date=entry.date,
        status=entry.status,
        state=entry.display_state(today),
        note=entry.note,
    )


@router.get("/entries", response_model=list[EntryOut])
def list_entries(
    from_: date = Query(alias="from"),
    to: date = Query(),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    today: date = Depends(user_today),
):
    entries = db.scalars(
        select(Entry)
        .where(Entry.user_id == user.id, Entry.date >= from_, Entry.date <= to)
        .order_by(Entry.date, Entry.id)
    ).all()
    return [_entry_out(e, today) for e in entries]


@router.post("/entries", response_model=EntryOut, status_code=201)
def create_entry(
    body: EntryIn,
    user: User = Depends(writable_user),
    db: Session = Depends(get_db),
    today: date = Depends(user_today),
):
    habit = _own(db, Habit, body.habit_id, user)
    if habit.archived:
        raise HTTPException(400, "Habit is archived")
    is_future = body.date > today
    status = body.status or ("planned" if is_future else "done")
    if is_future and status != "planned":
        raise HTTPException(400, "Future days can only be planned, not approved")
    entry = Entry(
        user_id=user.id,
        habit_id=habit.id,
        date=body.date,
        status=status,
        note=body.note,
        approved_at=datetime.now(timezone.utc) if status == "done" else None,
    )
    db.add(entry)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This habit is already on that day")
    return _entry_out(entry, today)


def _set_status(entry_id: int, status: str, user: User, db: Session, today: date) -> EntryOut:
    entry = _own(db, Entry, entry_id, user)
    if status != "planned" and entry.date > today:
        raise HTTPException(400, "This day has not come yet")
    entry.status = status
    entry.approved_at = datetime.now(timezone.utc) if status == "done" else None
    db.commit()
    return _entry_out(entry, today)


@router.post("/entries/{entry_id}/approve", response_model=EntryOut)
def approve_entry(entry_id: int, user: User = Depends(writable_user), db: Session = Depends(get_db), today: date = Depends(user_today)):
    return _set_status(entry_id, "done", user, db, today)


@router.post("/entries/{entry_id}/miss", response_model=EntryOut)
def miss_entry(entry_id: int, user: User = Depends(writable_user), db: Session = Depends(get_db), today: date = Depends(user_today)):
    return _set_status(entry_id, "missed", user, db, today)


@router.post("/entries/{entry_id}/reset", response_model=EntryOut)
def reset_entry(entry_id: int, user: User = Depends(writable_user), db: Session = Depends(get_db), today: date = Depends(user_today)):
    return _set_status(entry_id, "planned", user, db, today)


@router.delete("/entries/{entry_id}", status_code=204)
def delete_entry(entry_id: int, user: User = Depends(writable_user), db: Session = Depends(get_db)):
    entry = _own(db, Entry, entry_id, user)
    db.delete(entry)
    db.commit()
    return Response(status_code=204)
