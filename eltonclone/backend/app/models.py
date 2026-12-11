"""Metadata model. Mirrors Elton: data sources and destinations share one `datasource` table."""
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow():
    return datetime.now(timezone.utc)


class Tenant(Base):
    __tablename__ = "tenant"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(255))
    settings: Mapped[dict] = mapped_column(JSON, default=lambda: {
        "allow_user_create_tags": True,
        "require_transformation_approval_on_create": False,
        "require_transformation_approval_on_edit": False,
    })


class User(Base):
    __tablename__ = "app_user"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    first_name: Mapped[str] = mapped_column(String(100), default="")
    last_name: Mapped[str] = mapped_column(String(100), default="")
    password_hash: Mapped[str] = mapped_column(String(255))
    roles: Mapped[list] = mapped_column(JSON, default=lambda: ["Data Practitioner"])
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip() or self.email


class Tag(Base):
    __tablename__ = "tag"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"))
    name: Mapped[str] = mapped_column(String(100))
    color: Mapped[str] = mapped_column(String(20), default="blue")


class DatasourceType(Base):
    __tablename__ = "datasource_type"
    id: Mapped[int] = mapped_column(primary_key=True)
    code_name: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(128))
    category: Mapped[str] = mapped_column(String(64))
    image_source: Mapped[str] = mapped_column(String(512), default="")
    auth_kind: Mapped[str] = mapped_column(String(16))  # oauth | key | db
    oauth_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    can_be_source: Mapped[bool] = mapped_column(Boolean, default=True)
    can_be_destination: Mapped[bool] = mapped_column(Boolean, default=False)
    can_hash_columns: Mapped[bool] = mapped_column(Boolean, default=False)
    can_list_columns: Mapped[bool] = mapped_column(Boolean, default=False)
    can_test_connection: Mapped[bool] = mapped_column(Boolean, default=False)
    has_default_settings: Mapped[bool] = mapped_column(Boolean, default=False)
    ignore_destination_table_name_config: Mapped[bool] = mapped_column(Boolean, default=False)
    is_hidden_ui: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    source_form: Mapped[list | None] = mapped_column(JSON, nullable=True)
    destination_form: Mapped[list | None] = mapped_column(JSON, nullable=True)
    # Options for the connection form: data_to_extract entities etc.
    source_config_schema: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class Datasource(Base):
    __tablename__ = "datasource"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    datasource_type_id: Mapped[int] = mapped_column(ForeignKey("datasource_type.id"))
    is_destination: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    is_authorized: Mapped[bool] = mapped_column(Boolean, default=False)
    host: Mapped[str | None] = mapped_column(String(255), nullable=True)
    port: Mapped[str | None] = mapped_column(String(16), nullable=True)
    database: Mapped[str | None] = mapped_column(String(255), nullable=True)
    username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    project: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Non-secret form values (e.g. account_name, region) and encrypted secrets, kept apart.
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    secrets_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    default_config: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_scan_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("app_user.id"), nullable=True)
    created_on: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    changed_on: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    type: Mapped[DatasourceType] = relationship(lazy="joined")


class Pipeline(Base):
    """A Connection: one source -> one destination, scheduled as one Airflow DAG."""
    __tablename__ = "pipeline"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text, default="")
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("app_user.id"), nullable=True)
    source_datasource_id: Mapped[int] = mapped_column(ForeignKey("datasource.id"), index=True)
    destination_datasource_id: Mapped[int] = mapped_column(ForeignKey("datasource.id"), index=True)
    dag_id: Mapped[str] = mapped_column(String(255), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # initial | ready | running | success | failed | skipped | terminated  (disabled = is_active false)
    status: Mapped[str] = mapped_column(String(20), default="initial", index=True)
    schedule_time: Mapped[str] = mapped_column(String(64), default="on_demand")
    custom_schedule: Mapped[str] = mapped_column(String(255), default="")
    cron_resolved: Mapped[list | None] = mapped_column(JSON, nullable=True)
    # The schedule only fires once switched on (off by default: runs start from the Run button until then).
    schedule_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    # Per source table progress between runs, e.g. {"orders": {"watermark": "2026-11-01 10:00:00"}} for incremental loads.
    sync_state: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    max_retry_attempts: Mapped[int | None] = mapped_column(Integer, nullable=True, default=1)
    load_strategy: Mapped[str] = mapped_column(String(20), default="merge")
    key_fields: Mapped[str | None] = mapped_column(String(512), nullable=True)
    max_fields: Mapped[str] = mapped_column(String(255), default="")
    table_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    pipeline_config_mode: Mapped[str] = mapped_column(String(16), default="advanced")
    source_config: Mapped[dict] = mapped_column(JSON, default=dict)
    destination_config: Mapped[dict] = mapped_column(JSON, default=dict)
    tags: Mapped[list] = mapped_column(JSON, default=list)
    last_run: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_run: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("app_user.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    changed_by: Mapped[int | None] = mapped_column(ForeignKey("app_user.id"), nullable=True)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    source: Mapped[Datasource] = relationship(foreign_keys=[source_datasource_id], lazy="joined")
    destination: Mapped[Datasource] = relationship(foreign_keys=[destination_datasource_id], lazy="joined")
    owner: Mapped[User | None] = relationship(foreign_keys=[owner_id], lazy="joined")


class PipelineRun(Base):
    __tablename__ = "pipeline_run"
    id: Mapped[int] = mapped_column(primary_key=True)
    pipeline_id: Mapped[int] = mapped_column(ForeignKey("pipeline.id", ondelete="CASCADE"), index=True)
    dag_run_id: Mapped[str] = mapped_column(String(255))
    run_type: Mapped[str] = mapped_column(String(20), default="manual")  # scheduled | manual | partial_reload | full_reload
    status: Mapped[str] = mapped_column(String(20), default="running")
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    end_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration: Mapped[float | None] = mapped_column(Float, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    tasks: Mapped[list] = mapped_column(JSON, default=list)  # [{task_id, label, status, attempted_number, error_message}]
    # Queue: status "queued" until a worker claims it (not before `not_before`); the worker heartbeats while running.
    conf: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    not_before: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    worker: Mapped[str | None] = mapped_column(String(128), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RunLock(Base):
    """A named lock held by one run, e.g. a BigQuery table while a run deletes/loads it (works across workers)."""
    __tablename__ = "run_lock"
    name: Mapped[str] = mapped_column(String(512), primary_key=True)
    run_id: Mapped[int] = mapped_column(Integer)
    acquired_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
