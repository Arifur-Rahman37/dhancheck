"""Settings and database tables.

Privacy rule: a saved result stores only the date, the disease and the upazila - never the photo or
the confidence. Money rule: platform_fee + officer_amount always equals the amount paid.
A contributed photo (research, opt-in per photo) is a different thing: it is kept only after the farmer ticks consent,
is re-encoded without location data, and is deleted with the farmer's account or on request.
A slot can have only ONE active booking: this is enforced by the database itself (partial unique
index), so two simultaneous requests can never both win.
"""
import os
import secrets
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

from sqlalchemy import (Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, create_engine, text)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker
from sqlalchemy.pool import StaticPool


def utcnow():
    return datetime.now(timezone.utc)


def as_utc(dt):
    """SQLite gives back naive datetimes; everything here is UTC."""
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def iso(dt):
    return as_utc(dt).strftime("%Y-%m-%dT%H:%M:%SZ") if dt else None


@dataclass
class Settings:
    db_url: str
    secret: str
    hold_minutes: int
    commission: float
    k_min: int
    demo: bool
    demo_seed: bool
    slot_minutes: int = 30


def _secret():
    s = os.getenv("DHAN_SECRET")
    if s:
        return s
    p = Path("data/.secret")
    try:
        if p.exists():
            return p.read_text().strip()
        p.parent.mkdir(parents=True, exist_ok=True)
        s = secrets.token_hex(32)
        p.write_text(s)
        return s
    except OSError:
        return secrets.token_hex(32)


def get_settings():
    return Settings(
        db_url=os.getenv("DHAN_DB_URL", "sqlite:///data/dhancheck.db"), secret=_secret(),
        hold_minutes=int(os.getenv("DHAN_HOLD_MINUTES", "10")), commission=float(os.getenv("DHAN_COMMISSION", "0.10")),
        k_min=int(os.getenv("DHAN_K_MIN", "5")), demo=os.getenv("DHAN_DEMO", "1") == "1",
        demo_seed=os.getenv("DHAN_DEMO_SEED", "0") == "1")


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(300))
    role: Mapped[str] = mapped_column(String(20), default="farmer")  # farmer | officer | upazila | admin
    upazila: Mapped[str | None] = mapped_column(String(60), nullable=True)
    district: Mapped[str | None] = mapped_column(String(60), nullable=True)
    language: Mapped[str] = mapped_column(String(2), default="bn")
    share_default: Mapped[bool] = mapped_column(Boolean, default=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    officer: Mapped["Officer | None"] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")
    results: Mapped[list["SavedResult"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    contributions: Mapped[list["Contribution"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class Officer(Base):
    __tablename__ = "officers"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    languages: Mapped[str] = mapped_column(String(20), default="bn")          # comma separated
    specialties: Mapped[str] = mapped_column(String(300), default="")         # comma separated disease keys
    experience_years: Mapped[int] = mapped_column(Integer, default=0)
    bio: Mapped[str] = mapped_column(Text, default="")
    fee_bdt: Mapped[int] = mapped_column(Integer, default=300)
    license_no: Mapped[str | None] = mapped_column(String(60), nullable=True)  # checked by hand by the platform owner
    status: Mapped[str] = mapped_column(String(10), default="pending")        # pending | approved | rejected
    reject_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    user: Mapped[User] = relationship(back_populates="officer")
    slots: Mapped[list["Slot"]] = relationship(back_populates="officer", cascade="all, delete-orphan")


class Slot(Base):
    __tablename__ = "slots"
    id: Mapped[int] = mapped_column(primary_key=True)
    officer_id: Mapped[int] = mapped_column(ForeignKey("officers.id"), index=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    duration_min: Mapped[int] = mapped_column(Integer, default=30)
    removed: Mapped[bool] = mapped_column(Boolean, default=False)   # officer took the free time off (history is kept)
    officer: Mapped[Officer] = relationship(back_populates="slots")


class Booking(Base):
    __tablename__ = "bookings"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    slot_id: Mapped[int] = mapped_column(ForeignKey("slots.id"), index=True)
    # pending_payment | confirmed | cancelled | expired | payment_failed
    status: Mapped[str] = mapped_column(String(20), default="pending_payment")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    case_disease: Mapped[str | None] = mapped_column(String(40), nullable=True)
    case_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    share_identity: Mapped[bool] = mapped_column(Boolean, default=False)
    user: Mapped[User | None] = relationship()
    slot: Mapped[Slot] = relationship()
    payment: Mapped["Payment"] = relationship(back_populates="booking", uselist=False, cascade="all, delete-orphan")
    __table_args__ = (
        Index("uq_one_active_booking_per_slot", "slot_id", unique=True,
              sqlite_where=text("status IN ('pending_payment','confirmed')"),
              postgresql_where=text("status IN ('pending_payment','confirmed')")),
    )


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), unique=True)
    amount_bdt: Mapped[int] = mapped_column(Integer)
    platform_fee_bdt: Mapped[int] = mapped_column(Integer)
    officer_amount_bdt: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | paid | failed | refunded
    method: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    booking: Mapped[Booking] = relationship(back_populates="payment")


class SavedResult(Base):
    __tablename__ = "saved_results"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    disease: Mapped[str] = mapped_column(String(40), index=True)
    upazila: Mapped[str] = mapped_column(String(60), index=True)
    district: Mapped[str | None] = mapped_column(String(60), nullable=True)
    taken_on: Mapped[date] = mapped_column(Date, index=True)
    share_to_area: Mapped[bool] = mapped_column(Boolean, default=False)
    simulated: Mapped[bool] = mapped_column(Boolean, default=False)  # demo data, not real farmers
    user: Mapped[User | None] = relationship(back_populates="results")


def contrib_dir():
    """Where contributed photos live (DHAN_CONTRIB_DIR, default data/contributions). Read on every call, so tests can move it."""
    return Path(os.getenv("DHAN_CONTRIB_DIR", "data/contributions"))


class Contribution(Base):
    """A leaf photo the farmer chose to give for research, waiting for (or done with) expert labels."""
    __tablename__ = "contributions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    file_name: Mapped[str] = mapped_column(String(60), unique=True)       # random name inside contrib_dir()
    upazila: Mapped[str | None] = mapped_column(String(60), nullable=True)
    district: Mapped[str | None] = mapped_column(String(60), nullable=True)
    taken_on: Mapped[date] = mapped_column(Date)
    consent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    consent_version: Mapped[str] = mapped_column(String(10), default="v1")
    # what the live model said about exactly this stored file (computed on the server, never taken from the phone)
    model_tag: Mapped[str | None] = mapped_column(String(80), nullable=True)
    model_status: Mapped[str | None] = mapped_column(String(20), nullable=True)   # ok | not_sure | not_rice_leaf
    model_label: Mapped[str | None] = mapped_column(String(40), nullable=True)
    model_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="pending")   # pending | final | disputed | rejected
    final_label: Mapped[str | None] = mapped_column(String(30), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    user: Mapped[User | None] = relationship(back_populates="contributions")
    labels: Mapped[list["ContributionLabel"]] = relationship(back_populates="contribution", cascade="all, delete-orphan",
                                                               order_by="ContributionLabel.id")
    __table_args__ = (UniqueConstraint("user_id", "sha256", name="uq_contribution_once_per_user"),)


class ContributionLabel(Base):
    """One officer's blind label (the officer never sees what the model said)."""
    __tablename__ = "contribution_labels"
    id: Mapped[int] = mapped_column(primary_key=True)
    contribution_id: Mapped[int] = mapped_column(ForeignKey("contributions.id"), index=True)
    officer_id: Mapped[int] = mapped_column(ForeignKey("officers.id"), index=True)
    label: Mapped[str] = mapped_column(String(30))
    confidence: Mapped[str] = mapped_column(String(10), default="probably")     # sure | probably | unsure
    note: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    contribution: Mapped[Contribution] = relationship(back_populates="labels")
    __table_args__ = (UniqueConstraint("contribution_id", "officer_id", name="uq_one_label_per_officer"),)


def settle(c):
    """Decide a photo's status from its officer labels. Two matching labels make it final ('Unreadable' twice rejects it).
    Two different labels leave it open for a third officer; three different labels stay disputed and are never exported."""
    labels = [x.label for x in c.labels]
    top, n = Counter(labels).most_common(1)[0] if labels else (None, 0)
    if n >= 2:
        c.status, c.final_label = ("rejected", None) if top == "Unreadable" else ("final", top)
    elif len(labels) >= 2:
        c.status, c.final_label = "disputed", None
    else:
        c.status, c.final_label = "pending", None
    return c


def remove_contribution_files(contributions):
    """Delete the photo files of these contributions (the database rows are deleted by the caller)."""
    for c in contributions:
        try:
            (contrib_dir() / c.file_name).unlink(missing_ok=True)
        except OSError:
            pass


class CallSignal(Base):
    """One connection-setup message of a live voice call (offer, answer, ICE candidate, hello, bye).
    No audio is ever stored: the voice goes straight between the two phones (or through the relay, if one is set)."""
    __tablename__ = "call_signals"
    __table_args__ = {"sqlite_autoincrement": True}     # ids must never be reused: a client polls "after=<last id>", and a "bye" wipes the table
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), index=True)
    from_role: Mapped[str] = mapped_column(String(8))                         # farmer | officer
    type: Mapped[str] = mapped_column(String(10))                             # hello | offer | answer | candidate | bye
    payload: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class CallPresence(Base):
    """Who is on the call screen right now: refreshed by every poll, 'present' means seen in the last few seconds."""
    __tablename__ = "call_presence"
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(8))
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (UniqueConstraint("booking_id", "role", name="uq_call_presence_role"),)


def _check_schema(engine, url):
    """create_all never alters tables, so an old database file would fail in strange ways. Say so clearly."""
    from sqlalchemy import inspect
    insp = inspect(engine)
    for table in Base.metadata.sorted_tables:
        have = {c["name"] for c in insp.get_columns(table.name)}
        missing = {c.name for c in table.columns} - have
        if missing:
            raise RuntimeError(f"The database ({url}) is from an older version: table '{table.name}' lacks {sorted(missing)}. "
                               "For the demo, stop the server, delete the file data/dhancheck.db and start again.")


def normalise_url(url):
    for old in ("postgres://", "postgresql://"):
        if url.startswith(old):
            return "postgresql+psycopg://" + url[len(old):]
    return url


def make_session_factory(url):
    url = normalise_url(url)
    kwargs = {}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if ":memory:" in url or url == "sqlite://":
            kwargs["poolclass"] = StaticPool
        else:
            Path(url.split("///", 1)[-1]).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url, **kwargs)
    Base.metadata.create_all(engine)
    _check_schema(engine, url)
    return sessionmaker(engine, expire_on_commit=False)


def on_startup(app):
    """Optional demo data (DHAN_DEMO_SEED=1), only into an empty database."""
    s = app.state.settings
    app.state.jwt_secret = s.secret
    from .mailer import mailer_from_env
    from .ratelimit import RateLimiter
    app.state.mailer = mailer_from_env()
    app.state.limiter = RateLimiter()
    if s.demo_seed:
        from .seed import seed_if_empty
        seed_if_empty(app.state.session_factory, s)
