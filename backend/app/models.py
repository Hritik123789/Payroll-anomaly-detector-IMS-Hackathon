from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def uid() -> str:
    return str(uuid4())


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    settings: Mapped[dict] = mapped_column(JSON, default=dict)


class Tenant:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    created_at: Mapped[str] = mapped_column(String(32), default=now)


class User(Tenant, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(20))
    password_hash: Mapped[str] = mapped_column(String(300))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class LoginSession(Tenant, Base):
    __tablename__ = "login_sessions"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    refresh_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires: Mapped[int] = mapped_column(Integer)


class Import(Tenant, Base):
    __tablename__ = "payroll_imports"
    filename: Mapped[str] = mapped_column(String(255))
    content_hash: Mapped[str] = mapped_column(String(64))
    sheets: Mapped[dict] = mapped_column(JSON)
    original: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    uploaded_by: Mapped[str] = mapped_column(ForeignKey("users.id"))


class MappingProfile(Tenant, Base):
    __tablename__ = "mapping_profiles"
    __table_args__ = (UniqueConstraint("org_id", "name"),)
    name: Mapped[str] = mapped_column(String(96))
    mapping: Mapped[dict] = mapped_column(JSON)


class Rule(Tenant, Base):
    __tablename__ = "rules"
    key: Mapped[str] = mapped_column(String(64))
    active_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latest_version: Mapped[int] = mapped_column(Integer, default=1)
    __table_args__ = (UniqueConstraint("org_id", "key"),)


class RuleVersion(Tenant, Base):
    __tablename__ = "rule_versions"
    rule_id: Mapped[str] = mapped_column(ForeignKey("rules.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    definition: Mapped[dict] = mapped_column(JSON)
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (UniqueConstraint("rule_id", "version"),)


class Run(Tenant, Base):
    __tablename__ = "payroll_runs"
    import_id: Mapped[str | None] = mapped_column(ForeignKey("payroll_imports.id"), nullable=True)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("payroll_runs.id"), nullable=True)
    period: Mapped[str] = mapped_column(String(7), index=True)
    name: Mapped[str] = mapped_column(String(170))
    status: Mapped[str] = mapped_column(String(20), default="queued")
    progress: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    rules: Mapped[list] = mapped_column(JSON)
    options: Mapped[dict] = mapped_column(JSON, default=dict)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    issue: Mapped[str | None] = mapped_column(String(300), nullable=True)


class PayrollRow(Base):
    __tablename__ = "payroll_rows"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("payroll_runs.id"), index=True)
    source_row: Mapped[int] = mapped_column(Integer)
    employee_id: Mapped[str] = mapped_column(String(120), index=True)
    department: Mapped[str] = mapped_column(String(120))
    values: Mapped[dict] = mapped_column(JSON)
    errors: Mapped[list] = mapped_column(JSON)
    evaluations: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    __table_args__ = (UniqueConstraint("run_id", "source_row"),)


class Anomaly(Tenant, Base):
    __tablename__ = "anomalies"
    run_id: Mapped[str] = mapped_column(ForeignKey("payroll_runs.id"), index=True)
    row_id: Mapped[int] = mapped_column(ForeignKey("payroll_rows.id"), index=True)
    employee_id: Mapped[str] = mapped_column(String(120))
    department: Mapped[str] = mapped_column(String(120))
    title: Mapped[str] = mapped_column(String(150))
    kind: Mapped[str] = mapped_column(String(20))
    severity: Mapped[str] = mapped_column(String(12))
    score: Mapped[int] = mapped_column(Integer)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(22, 2), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="open")
    evidence: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (Index("ix_anomaly_run_severity", "run_id", "severity"),)


class Correction(Tenant, Base):
    __tablename__ = "corrections"
    anomaly_id: Mapped[str] = mapped_column(ForeignKey("anomalies.id"), index=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("payroll_runs.id"), index=True)
    row_id: Mapped[int] = mapped_column(ForeignKey("payroll_rows.id"))
    field: Mapped[str] = mapped_column(String(64))
    before: Mapped[Decimal] = mapped_column(Numeric(22, 2))
    after: Mapped[Decimal] = mapped_column(Numeric(22, 2))
    status: Mapped[str] = mapped_column(String(20), default="pending")
    reason: Mapped[str] = mapped_column(Text)
    requested_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[str | None] = mapped_column(String(32), nullable=True)


class Audit(Tenant, Base):
    __tablename__ = "audit_events"
    actor: Mapped[str] = mapped_column(String(36))
    action: Mapped[str] = mapped_column(String(64))
    resource: Mapped[str] = mapped_column(String(48))
    resource_id: Mapped[str] = mapped_column(String(100))
    details: Mapped[dict] = mapped_column(JSON)
    request_id: Mapped[str] = mapped_column(String(36))


class Notification(Tenant, Base):
    __tablename__ = "notifications"
    title: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(30))
    link: Mapped[str] = mapped_column(String(200))


class NotificationRead(Base):
    __tablename__ = "notification_reads"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    notification_id: Mapped[str] = mapped_column(ForeignKey("notifications.id"), primary_key=True)


class Scenario(Tenant, Base):
    __tablename__ = "simulations"
    run_id: Mapped[str] = mapped_column(ForeignKey("payroll_runs.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(100))
    definition: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict] = mapped_column(JSON)


class InvestigationNote(Tenant, Base):
    __tablename__ = "investigation_notes"
    anomaly_id: Mapped[str] = mapped_column(ForeignKey("anomalies.id"), index=True)
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(24))
    note: Mapped[str] = mapped_column(Text)
    confirmed_cause: Mapped[str | None] = mapped_column(String(100), nullable=True)


class KnowledgeDocument(Tenant, Base):
    __tablename__ = "knowledge_documents"
    name: Mapped[str] = mapped_column(String(160))
    filename: Mapped[str] = mapped_column(String(255))
    version: Mapped[int] = mapped_column(Integer)
    effective: Mapped[str | None] = mapped_column(String(10), nullable=True)
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (UniqueConstraint("org_id", "name", "version"),)


class KnowledgeChunk(Tenant, Base):
    __tablename__ = "knowledge_chunks"
    document_id: Mapped[str] = mapped_column(ForeignKey("knowledge_documents.id", ondelete="CASCADE"), index=True)
    section: Mapped[str] = mapped_column(String(48))
    position: Mapped[int] = mapped_column(Integer)
    body: Mapped[str] = mapped_column(Text)


class Conversation(Tenant, Base):
    __tablename__ = "ai_conversations"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("payroll_runs.id"), index=True)
    title: Mapped[str] = mapped_column(String(120))


class ConversationMessage(Tenant, Base):
    __tablename__ = "ai_messages"
    conversation_id: Mapped[str] = mapped_column(ForeignKey("ai_conversations.id", ondelete="CASCADE"), index=True)
    question: Mapped[str] = mapped_column(Text)
    response: Mapped[dict] = mapped_column(JSON)
