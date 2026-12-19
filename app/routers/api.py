from datetime import date, datetime, timezone

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import pictograms
from app.db import get_db
from app.deps import current_user, user_today, writable_user
from app.models import Entry, Habit, HabitLevel, Tag, User, habit_tags, level_tags
from app.schemas import (
    EntryIn,
    EntryLevel,
    EntryOut,
    HabitIn,
    HabitOut,
    HabitPatch,
    LevelSpec,
)

router = APIRouter(prefix="/api")


def _own(db: Session, model, obj_id: int, user: User):
    obj = db.get(model, obj_id)
    if obj is None or obj.user_id != user.id:
        raise HTTPException(404, f"{model.__name__} not found")
    return obj


def _set_levels(db: Session, habit: Habit, specs: list[LevelSpec], user: User) -> None:
    """Make the habit's levels match the editor's list: update by id, create without id,
    remove the rest. Removing a level that calendar entries use is refused (400)."""
    current = {lvl.id: lvl for lvl in habit.levels}
    keep_ids = {s.id for s in specs if s.id is not None}
    unknown = keep_ids - current.keys()
    if unknown:
        raise HTTPException(404, "Level not found")
    for lvl in current.values():
        if lvl.id in keep_ids:
            continue
        used = db.scalar(select(func.count()).select_from(Entry).where(Entry.level_id == lvl.id))
        if used:
            raise HTTPException(
                400,
                f"Level '{lvl.label()}' is used by {used} calendar "
                f"{'entry' if used == 1 else 'entries'}; it can't be removed.",
            )
    levels = []
    tag_cache: dict = {}
    for pos, spec in enumerate(specs):
        lvl = current.get(spec.id) if spec.id is not None else HabitLevel()
        lvl.position = pos
        lvl.alias = spec.alias
        lvl.glow_color = spec.glow_color
        lvl.points = spec.points
        lvl.description = spec.description
        lvl.tags = _resolve_tags(db, user, spec.tags, tag_cache)
        levels.append(lvl)
    habit.levels = levels  # delete-orphan removes the dropped ones


def _habit_level(habit: Habit, level_id: int | None) -> HabitLevel:
    """The habit's level with this id (400 if it belongs elsewhere); None = the first level."""
    if level_id is None:
        return habit.levels[0]
    for lvl in habit.levels:
        if lvl.id == level_id:
            return lvl
    raise HTTPException(400, "That level does not belong to this habit")


def _resolve_tags(db: Session, user: User, names: list[str], cache: dict | None = None) -> list[Tag]:
    """The user's tags with these names, matched ignoring case; missing ones are created."""
    existing = cache if cache is not None else {}
    if not existing:
        existing.update({t.name.casefold(): t for t in db.scalars(select(Tag).where(Tag.user_id == user.id))})
        # The session doesn't autoflush: tags created earlier in this request are only in db.new.
        existing.update({o.name.casefold(): o for o in db.new if isinstance(o, Tag) and o.user_id == user.id})
    tags = []
    for name in names:
        tag = existing.get(name.casefold())
        if tag is None:
            tag = Tag(user_id=user.id, name=name)
            db.add(tag)
            existing[name.casefold()] = tag
        tags.append(tag)
    return tags


def _drop_unused_tags(db: Session, user: User) -> None:
    """Delete the user's tags that neither a habit nor a level uses."""
    db.flush()
    used = select(habit_tags.c.tag_id).union(select(level_tags.c.tag_id))
    for tag in db.scalars(select(Tag).where(Tag.user_id == user.id, Tag.id.not_in(used))):
        db.delete(tag)


def _set_tags(db: Session, habit: Habit, names: list[str], user: User) -> None:
    habit.tags = _resolve_tags(db, user, names)


# ---------- Pictograms ----------

@router.get("/pictograms")
def list_pictograms():
    return pictograms.catalogue()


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
    if any(spec.id is not None for spec in body.levels):
        raise HTTPException(400, "New habits can't reuse existing levels")
    habit = Habit(user_id=user.id, **body.model_dump(exclude={"tags", "levels"}))
    db.add(habit)
    _set_tags(db, habit, body.tags, user)  # habit tags first: their spelling wins
    _set_levels(db, habit, body.levels, user)
    _drop_unused_tags(db, user)
    db.commit()
    return habit


@router.patch("/habits/{habit_id}", response_model=HabitOut)
def patch_habit(habit_id: int, body: HabitPatch, user: User = Depends(writable_user), db: Session = Depends(get_db)):
    habit = _own(db, Habit, habit_id, user)
    data = body.model_dump(exclude_unset=True, exclude={"levels"})
    tags = data.pop("tags", None)
    if tags is not None:
        _set_tags(db, habit, tags, user)  # habit tags first: their spelling wins
    if body.levels is not None:
        _set_levels(db, habit, body.levels, user)
    if body.levels is not None or tags is not None:
        _drop_unused_tags(db, user)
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
        level_id=entry.level_id,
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
    level = _habit_level(habit, body.level_id)
    entry = Entry(
        user_id=user.id,
        habit_id=habit.id,
        level_id=level.id,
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


def _set_status(
    entry_id: int, status: str, user: User, db: Session, today: date, level_id: int | None = None
) -> EntryOut:
    entry = _own(db, Entry, entry_id, user)
    if status != "planned" and entry.date > today:
        raise HTTPException(400, "This day has not come yet")
    if level_id is not None:
        entry.level_id = _habit_level(entry.habit, level_id).id
    entry.status = status
    entry.approved_at = datetime.now(timezone.utc) if status == "done" else None
    db.commit()
    return _entry_out(entry, today)


@router.post("/entries/{entry_id}/approve", response_model=EntryOut)
def approve_entry(
    entry_id: int,
    body: EntryLevel | None = Body(default=None),
    user: User = Depends(writable_user),
    db: Session = Depends(get_db),
    today: date = Depends(user_today),
):
    """Mark done; for a multi-level habit the body may say which level was actually done."""
    return _set_status(entry_id, "done", user, db, today, body.level_id if body else None)


@router.patch("/entries/{entry_id}", response_model=EntryOut)
def set_entry_level(
    entry_id: int,
    body: EntryLevel,
    user: User = Depends(writable_user),
    db: Session = Depends(get_db),
    today: date = Depends(user_today),
):
    entry = _own(db, Entry, entry_id, user)
    entry.level_id = _habit_level(entry.habit, body.level_id).id
    db.commit()
    db.refresh(entry)
    return _entry_out(entry, today)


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
