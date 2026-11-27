import enum
import uuid
from datetime import datetime, timezone
from sqlalchemy import DateTime, Enum, ForeignKey, ForeignKeyConstraint, Index, String, Float, Text, UniqueConstraint, text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .db import Base

def utc_now():
    return datetime.now(timezone.utc)

def new_id():
    return str(uuid.uuid4())

class EventStatus(str, enum.Enum):
    pending = "pending"
    confirmed = "confirmed"
    false_positive = "false_positive"
    authorized = "authorized"
    needs_investigation = "needs_investigation"

class Tenant(Base):
    __tablename__ = "tenants"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

class Site(Base):
    __tablename__ = "sites"
    __table_args__ = (UniqueConstraint("id", "tenant_id", name="uq_sites_id_tenant"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120))
    location_label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    timezone: Mapped[str] = mapped_column(String(64), default='UTC', nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

# Enforce normalized site name uniqueness for active sites at database level.
# Archived sites release their display names without losing historical IDs.
Index('uq_active_site_name', Site.tenant_id, func.lower(func.trim(Site.name)),
      unique=True, postgresql_where=Site.archived_at.is_(None),
      sqlite_where=Site.archived_at.is_(None))

class Camera(Base):
    __tablename__ = "cameras"
    __table_args__ = (
        UniqueConstraint("id", "tenant_id", name="uq_cameras_id_tenant"),
        UniqueConstraint("site_id", "name", name="uq_site_camera_name"),
        # Physical gateway path names are globally unique, even across tenants.
        Index('uq_camera_stream_owner', 'media_path', unique=True,
              postgresql_where=text("source_type <> 'rtsp' AND media_path IS NOT NULL"),
              sqlite_where=text("source_type <> 'rtsp' AND media_path IS NOT NULL")),
        # Enforces that camera and site belong to the same tenant.
        ForeignKeyConstraint(["site_id", "tenant_id"], ["sites.id", "sites.tenant_id"]),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    site_id: Mapped[str] = mapped_column(String(36), nullable=False)
    name: Mapped[str] = mapped_column(String(120))
    source_type: Mapped[str] = mapped_column(String(30), default="simulated")
    state: Mapped[str] = mapped_column(String(30), default="simulated")
    media_path: Mapped[str | None] = mapped_column(String(100), nullable=True)
    enabled: Mapped[bool] = mapped_column(default=True, nullable=False)
    access_version: Mapped[int] = mapped_column(default=1, nullable=False)
    cleanup_pending: Mapped[bool] = mapped_column(default=False, nullable=False)
    host: Mapped[str | None] = mapped_column(String(64), nullable=True)
    port: Mapped[int | None] = mapped_column(nullable=True)
    stream_path: Mapped[str | None] = mapped_column(String(300), nullable=True)
    username: Mapped[str | None] = mapped_column(String(120), nullable=True)
    encrypted_password: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_test_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    last_test_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class DetectionEvent(Base):
    __tablename__ = "detection_events"
    __table_args__ = (
        ForeignKeyConstraint(["camera_id", "tenant_id"], ["cameras.id", "cameras.tenant_id"]),
        Index("ix_events_tenant_created", "tenant_id", "created_at"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    camera_id: Mapped[str] = mapped_column(String(36), nullable=False)
    event_type: Mapped[str] = mapped_column(String(80))
    confidence: Mapped[float] = mapped_column(Float)
    status: Mapped[EventStatus] = mapped_column(Enum(EventStatus, name="event_status"), default=EventStatus.pending)
    model_identifier: Mapped[str | None] = mapped_column(String(100), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class CameraHealth(Base):
    __tablename__ = 'camera_health'
    camera_id: Mapped[str] = mapped_column(ForeignKey('cameras.id', ondelete='CASCADE'), primary_key=True)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default='unobserved')
    codecs: Mapped[str | None] = mapped_column(String(120), nullable=True)
    readers: Mapped[int] = mapped_column(default=0, nullable=False)
    last_checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    last_online_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class CameraHealthTransition(Base):
    __tablename__ = 'camera_health_transitions'
    __table_args__ = (Index('ix_camera_health_transitions_camera_at', 'camera_id', 'changed_at'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    camera_id: Mapped[str] = mapped_column(ForeignKey('cameras.id', ondelete='CASCADE'), nullable=False)
    previous_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class OperatorSession(Base):
    __tablename__ = 'operator_sessions'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    revoked: Mapped[bool] = mapped_column(default=False, nullable=False)
    media_cleanup_pending: Mapped[bool] = mapped_column(default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
