from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Column,
    String,
    Table,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

ENTRY_STATUSES = ("planned", "done", "missed")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    google_sub: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    name: Mapped[str] = mapped_column(String(255), default="")
    avatar_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    banned: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AllowedEmail(Base):
    """Emails allowed to sign in (admins from ADMIN_EMAILS are always allowed)."""

    __tablename__ = "allowed_emails"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    source: Mapped[str] = mapped_column(String(10), nullable=False, default="admin")  # admin | invite | migrated
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Invite(Base):
    """One-time invite code. Used when `used_at` is set."""

    __tablename__ = "invites"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    used_by_email: Mapped[str | None] = mapped_column(String(320), nullable=True)


class Tag(Base):
    __tablename__ = "tags"
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_tag_user_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(50), nullable=False)


habit_tags = Table(
    "habit_tags",
    Base.metadata,
    Column("habit_id", ForeignKey("habits.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)


level_tags = Table(
    "level_tags",
    Base.metadata,
    Column("level_id", ForeignKey("habit_levels.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)


def _sorted_names(names) -> list[str]:
    return sorted(set(names), key=str.casefold)


class Habit(Base):
    __tablename__ = "habits"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    pictogram: Mapped[str] = mapped_column(String(50), nullable=False)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    levels: Mapped[list["HabitLevel"]] = relationship(
        lazy="selectin",
        order_by="HabitLevel.position",
        cascade="all, delete-orphan",
        back_populates="habit",
    )
    tags: Mapped[list[Tag]] = relationship(secondary=habit_tags, lazy="selectin", order_by=Tag.name)

    @property
    def tag_names(self) -> list[str]:
        """The habit's own tags (shared by all its levels)."""
        return _sorted_names(t.name for t in self.tags)

    @property
    def all_tag_names(self) -> list[str]:
        """Habit tags plus every level's extra tags: what the tag filter matches on for the habit."""
        return _sorted_names([t.name for t in self.tags] + [t.name for lvl in self.levels for t in lvl.tags])


class HabitLevel(Base):
    """One level of a habit. A habit has 1+ levels; with one level it behaves like a plain habit."""

    __tablename__ = "habit_levels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    habit_id: Mapped[int] = mapped_column(ForeignKey("habits.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    alias: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # Hex color "#RRGGBB"; NULL means "no glow".
    glow_color: Mapped[str | None] = mapped_column(String(7), nullable=True)
    points: Mapped[int | None] = mapped_column(Integer, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    habit: Mapped["Habit"] = relationship(back_populates="levels")
    # Extra tags on top of the habit's own tags.
    tags: Mapped[list[Tag]] = relationship(secondary=level_tags, lazy="selectin", order_by=Tag.name)

    @property
    def tag_names(self) -> list[str]:
        return _sorted_names(t.name for t in self.tags)

    @property
    def effective_tags(self) -> list[str]:
        """Habit tags plus this level's tags: what an entry of this level is filtered by."""
        return _sorted_names([t.name for t in self.habit.tags] + [t.name for t in self.tags])

    def label(self) -> str:
        return self.alias or f"Level {self.position + 1}"


class Entry(Base):
    __tablename__ = "entries"
    __table_args__ = (
        UniqueConstraint("habit_id", "date", name="uq_entry_habit_date"),
        CheckConstraint(
            "status IN ('planned', 'done', 'missed')", name="ck_entry_status"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    habit_id: Mapped[int] = mapped_column(ForeignKey("habits.id", ondelete="CASCADE"), index=True)
    level_id: Mapped[int] = mapped_column(ForeignKey("habit_levels.id"), index=True, nullable=False)
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="planned")
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    habit: Mapped[Habit] = relationship(lazy="joined")
    level: Mapped[HabitLevel] = relationship(lazy="joined")

    def display_state(self, today: date) -> str:
        """planned (future), pending (due, not approved), done, missed."""
        if self.status == "planned":
            return "pending" if self.date <= today else "planned"
        return self.status
