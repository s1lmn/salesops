"""Persistent state. The demo is deliberately single-tenant; no caller selects a database."""

from typing import Any

from sqlalchemy import JSON, BigInteger, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

Payload = dict[str, Any]


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSON, list[dict[str, Any]]: JSON}


class Revision(Base):
    __tablename__ = "salesops_schema"
    version: Mapped[int] = mapped_column(primary_key=True)
    workspace: Mapped[str]


class Account(Base):
    __tablename__ = "account"
    role: Mapped[str] = mapped_column(primary_key=True)
    password_hash: Mapped[str]


class SessionKey(Base):
    __tablename__ = "session_key"
    digest: Mapped[str] = mapped_column(primary_key=True)
    role: Mapped[str]
    csrf: Mapped[str]
    expires: Mapped[int] = mapped_column(BigInteger)


class Connection(Base):
    __tablename__ = "crm_connection"
    id: Mapped[str] = mapped_column(primary_key=True)
    label: Mapped[str]
    state: Mapped[str] = mapped_column(default="ready")
    checked: Mapped[str | None]


class CRMRow(Base):
    """Records owned by *one* of the simulator services."""

    __tablename__ = "simulator_row"
    crm: Mapped[str] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(primary_key=True)
    uid: Mapped[str] = mapped_column(primary_key=True)
    body: Mapped[Payload]
    origin: Mapped[str]


class DestinationReceipt(Base):
    """Durable proof of a destination write, independent of the worker's checkpoint."""

    __tablename__ = "destination_receipt"
    job: Mapped[str] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(primary_key=True)
    uid: Mapped[str] = mapped_column(primary_key=True)
    request_hash: Mapped[str]
    result_hash: Mapped[str]
    outcome: Mapped[str]


class Snapshot(Base):
    __tablename__ = "entity_snapshot"
    id: Mapped[str] = mapped_column(primary_key=True)
    source: Mapped[str]
    destination: Mapped[str]
    created: Mapped[str]
    body: Mapped[Payload]
    errors: Mapped[list[Payload]]


class Job(Base):
    __tablename__ = "migration_job"
    id: Mapped[str] = mapped_column(primary_key=True)
    snapshot_id: Mapped[str]
    created: Mapped[str]
    status: Mapped[str]
    field_mapping: Mapped[Payload]
    stage_mapping: Mapped[Payload]
    user_mapping: Mapped[Payload]
    policy: Mapped[str]
    fault: Mapped[str]
    fault_seen: Mapped[bool] = mapped_column(default=False)
    preview: Mapped[Payload]
    checkpoint: Mapped[int] = mapped_column(default=0)
    total: Mapped[int]
    attempt: Mapped[int] = mapped_column(default=0)
    last_error: Mapped[str | None]
    updated: Mapped[float]
    cancel: Mapped[bool] = mapped_column(default=False)
    report: Mapped[Payload | None]


class MigrationItem(Base):
    __tablename__ = "migration_item"
    job: Mapped[str] = mapped_column(primary_key=True)
    seq: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str]
    source_id: Mapped[str]
    expected: Mapped[Payload]
    status: Mapped[str] = mapped_column(default="pending")
    __table_args__ = (UniqueConstraint("job", "kind", "source_id"),)


class IDMap(Base):
    __tablename__ = "external_id_map"
    job: Mapped[str] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(primary_key=True)
    source_id: Mapped[str] = mapped_column(primary_key=True)
    target_id: Mapped[str]
    outcome: Mapped[str]


class Duplicate(Base):
    __tablename__ = "duplicate_candidate"
    id: Mapped[str] = mapped_column(primary_key=True)
    job: Mapped[str] = mapped_column(index=True)
    left: Mapped[str]
    right: Mapped[str]
    reason: Mapped[str]
    decision: Mapped[str | None]


class Rule(Base):
    __tablename__ = "assignment_rule"
    id: Mapped[int] = mapped_column(primary_key=True)
    config: Mapped[Payload]
    cursors: Mapped[Payload]


class Lead(Base):
    __tablename__ = "lead_event"
    external_id: Mapped[str] = mapped_column(primary_key=True)
    title: Mapped[str]
    source: Mapped[str]
    consent: Mapped[bool]
    manager: Mapped[str | None]
    received: Mapped[str]
    arrived: Mapped[str]
    replied: Mapped[str | None]


class SLA(Base):
    __tablename__ = "sla_clock"
    external_id: Mapped[str] = mapped_column(primary_key=True)
    deadline: Mapped[str]
    reminder: Mapped[str | None]
    task: Mapped[str | None]


class Incident(Base):
    __tablename__ = "incident"
    key: Mapped[str] = mapped_column(primary_key=True)
    kind: Mapped[str]
    reference: Mapped[str]
    description: Mapped[str]
    resolved: Mapped[str | None]


class Template(Base):
    __tablename__ = "document_template"
    key: Mapped[str] = mapped_column(primary_key=True)
    seller: Mapped[str]
    details: Mapped[str]
    heading: Mapped[str]
    footer: Mapped[str]


class Proposal(Base):
    __tablename__ = "proposal"
    id: Mapped[str] = mapped_column(primary_key=True)
    lead: Mapped[str]
    buyer: Mapped[str]
    lines: Mapped[list[Payload]]
    total: Mapped[int] = mapped_column(BigInteger)
    created: Mapped[str]
    simulated: Mapped[str | None]


class Audit(Base):
    __tablename__ = "action_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    moment: Mapped[str]
    actor: Mapped[str]
    event: Mapped[str]
    reference: Mapped[str]


class LabClock(Base):
    __tablename__ = "demo_clock"
    id: Mapped[int] = mapped_column(primary_key=True)
    now: Mapped[str]
