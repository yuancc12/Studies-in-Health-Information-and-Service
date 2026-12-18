"""SQLAlchemy models + engine for HealthAgent.

Reads DATABASE_URL from env. Falls back to local SQL Express via Windows auth
so dev can just-work if .env not set.

Tables defined here match schema.sql one-to-one. If you change this file,
update schema.sql in lockstep (or regenerate schema.sql from these models).
"""
from __future__ import annotations

import os
from contextlib import contextmanager
from datetime import datetime
from typing import Iterator, Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Session, relationship, sessionmaker


# ─── engine ─────────────────────────────────────────────────────────────────
# Named instances (SERVER\INSTANCE) break SQLAlchemy's URL parser because of
# the backslash and the slash in DATABASE being confused as path separators.
# Use odbc_connect=<full ODBC connstr> to sidestep that.
from urllib.parse import quote_plus

DEFAULT_ODBC = (
    "DRIVER={ODBC Driver 18 for SQL Server};"
    "SERVER=.\\SQLEXPRESS;"
    "DATABASE=HealthAgent;"
    "Trusted_Connection=yes;"
    "TrustServerCertificate=yes;"
)

# Priority: DATABASE_URL (full SQLAlchemy URL) > DATABASE_ODBC (raw ODBC) > default
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
DATABASE_ODBC = os.getenv("DATABASE_ODBC", "").strip() or DEFAULT_ODBC

if DATABASE_URL:
    _engine_url = DATABASE_URL
else:
    _engine_url = f"mssql+pyodbc:///?odbc_connect={quote_plus(DATABASE_ODBC)}"

engine = create_engine(
    _engine_url,
    echo=False,
    pool_pre_ping=True,
    future=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    future=True,
)


@contextmanager
def session_scope() -> Iterator[Session]:
    """Context-managed session: commits on success, rolls back on error."""
    s = SessionLocal()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


# ─── models ─────────────────────────────────────────────────────────────────
class Base(DeclarativeBase):
    pass


class Patient(Base):
    __tablename__ = "Patient"

    patient_id = Column(Integer, primary_key=True, autoincrement=True)
    patient_no = Column(String(50), unique=True, nullable=False)
    name = Column(String(50), nullable=False)
    dob = Column(Date, nullable=True)
    id_last4 = Column(String(4), nullable=True)
    phone = Column(String(20), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, server_default=func.sysdatetime())
    updated_at = Column(DateTime, nullable=False, server_default=func.sysdatetime())

    line_bindings = relationship("LineBinding", back_populates="patient", cascade="all, delete-orphan")
    reminders = relationship("Reminder", back_populates="patient", cascade="all, delete-orphan")
    conversations = relationship("Conversation", back_populates="patient", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Patient #{self.patient_id} {self.patient_no} {self.name}>"


class LineBinding(Base):
    __tablename__ = "LineBinding"

    binding_id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(Integer, ForeignKey("Patient.patient_id", ondelete="CASCADE"), nullable=False)
    line_user_id = Column(String(50), unique=True, nullable=False)
    display_name = Column(String(100), nullable=True)
    verified = Column(Boolean, nullable=False, default=False)
    otp_code = Column(String(10), nullable=True)
    otp_expires_at = Column(DateTime, nullable=True)
    bound_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.sysdatetime())

    patient = relationship("Patient", back_populates="line_bindings")


class Reminder(Base):
    __tablename__ = "Reminder"
    __table_args__ = (
        CheckConstraint("reminder_type IN ('med', 'appointment', 'checkup', 'custom')", name="CK_Reminder_Type"),
    )

    reminder_id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(Integer, ForeignKey("Patient.patient_id", ondelete="CASCADE"), nullable=False)
    reminder_type = Column(String(20), nullable=False)
    title = Column(String(200), nullable=False)
    body = Column(Text, nullable=True)
    scheduled_at = Column(DateTime, nullable=False)
    repeat_rule = Column(String(50), nullable=True)
    next_fire_at = Column(DateTime, nullable=False)
    active = Column(Boolean, nullable=False, default=True)
    last_sent_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.sysdatetime())

    patient = relationship("Patient", back_populates="reminders")


class Conversation(Base):
    __tablename__ = "Conversation"

    conversation_id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(Integer, ForeignKey("Patient.patient_id", ondelete="CASCADE"), nullable=False)
    title = Column(String(200), nullable=True)
    started_at = Column(DateTime, nullable=False, server_default=func.sysdatetime())
    last_active_at = Column(DateTime, nullable=False, server_default=func.sysdatetime())

    patient = relationship("Patient", back_populates="conversations")
    messages = relationship("Message", back_populates="conversation", cascade="all, delete-orphan")


class Message(Base):
    __tablename__ = "Message"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant', 'system')", name="CK_Message_Role"),
    )

    message_id = Column(BigInteger, primary_key=True, autoincrement=True)
    conversation_id = Column(Integer, ForeignKey("Conversation.conversation_id", ondelete="CASCADE"), nullable=False)
    role = Column(String(10), nullable=False)
    content = Column(Text, nullable=False)
    tokens = Column(Integer, nullable=True)
    model = Column(String(50), nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.sysdatetime())

    conversation = relationship("Conversation", back_populates="messages")


class AuditLog(Base):
    __tablename__ = "AuditLog"

    audit_id = Column(BigInteger, primary_key=True, autoincrement=True)
    patient_id = Column(Integer, ForeignKey("Patient.patient_id", ondelete="SET NULL"), nullable=True)
    action = Column(String(50), nullable=False)
    actor = Column(String(100), nullable=True)
    payload = Column(Text, nullable=True)
    ip_address = Column(String(45), nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.sysdatetime())


class Alert(Base):
    """AI-triaged clinical safety alert raised during a LINE chat turn."""
    __tablename__ = "Alert"
    __table_args__ = (
        CheckConstraint(
            "severity IN ('info', 'warning', 'urgent')", name="CK_Alert_Severity",
        ),
        CheckConstraint(
            "status IN ('new', 'acked', 'dismissed')", name="CK_Alert_Status",
        ),
    )

    alert_id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(Integer, ForeignKey("Patient.patient_id", ondelete="CASCADE"), nullable=False)
    # NO ACTION on message_id — SQL Server rejects multiple cascade paths to
    # Patient (one via patient_id, another via Message→Conversation→Patient).
    # patient_id CASCADE already removes Alert rows when Patient is deleted,
    # so message_id FK never needs to fire in practice.
    message_id = Column(BigInteger, ForeignKey("Message.message_id"), nullable=True)
    severity = Column(String(10), nullable=False)
    category = Column(String(50), nullable=True)
    summary = Column(String(500), nullable=False)
    rationale = Column(Text, nullable=True)
    user_text = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default="new")
    acked_by = Column(String(100), nullable=True)
    acked_at = Column(DateTime, nullable=True)
    model = Column(String(50), nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.sysdatetime())

    patient = relationship("Patient")


class AgentAction(Base):
    """Autonomous agent run triggered by an Alert.

    One row per agent invocation. `trace` holds the full tool-call log as JSON text.
    """
    __tablename__ = "AgentAction"
    __table_args__ = (
        CheckConstraint("status IN ('running', 'completed', 'failed')", name="CK_AgentAction_Status"),
    )

    agent_action_id = Column(Integer, primary_key=True, autoincrement=True)
    alert_id = Column(Integer, ForeignKey("Alert.alert_id"), nullable=True)
    patient_id = Column(Integer, ForeignKey("Patient.patient_id", ondelete="CASCADE"), nullable=False)
    severity = Column(String(10), nullable=True)   # mirror of alert at trigger time
    status = Column(String(20), nullable=False, default="running")
    plan = Column(Text, nullable=True)             # initial AI-stated plan
    trace = Column(Text, nullable=True)            # JSON array of {name, args, result}
    final_summary = Column(Text, nullable=True)
    model = Column(String(50), nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.sysdatetime())
    finished_at = Column(DateTime, nullable=True)

    patient = relationship("Patient")


# ─── helpers ────────────────────────────────────────────────────────────────
def check_connection() -> tuple[bool, str]:
    """Quick smoke test: is the DB reachable?"""
    try:
        with session_scope() as s:
            count = s.query(Patient).count()
        return True, f"OK — {count} 位病患"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def audit(
    action: str,
    patient_id: Optional[int] = None,
    actor: Optional[str] = None,
    payload: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> None:
    """Write an audit log entry. Silent on failure (don't break the main flow)."""
    try:
        with session_scope() as s:
            s.add(AuditLog(
                patient_id=patient_id,
                action=action,
                actor=actor,
                payload=payload,
                ip_address=ip_address,
            ))
    except Exception:
        pass


if __name__ == "__main__":
    ok, detail = check_connection()
    print(f"[{'OK' if ok else 'FAIL'}] {detail}")
    if ok:
        with session_scope() as s:
            for p in s.query(Patient).order_by(Patient.patient_id).all():
                print(f"  #{p.patient_id}  {p.patient_no}  {p.name}  dob={p.dob}  active={p.is_active}")
