"""Response helpers. Shapes follow Elton's API so the frontend contract stays identical."""
from datetime import datetime, timezone

from .models import Datasource, DatasourceType, Pipeline, PipelineRun, User

SECRET_MASK = "**********"


def ok(data=None, pagination=None, message="Success"):
    body = {"data": data, "message": message, "success": True}
    if pagination is not None:
        body["pagination"] = pagination
    return body


def paginate(page: int, page_size: int, total: int):
    return {"page": page, "page_size": page_size, "total": total, "total_pages": max(1, -(-total // page_size))}


def iso(dt):
    # SQLite drops tzinfo; all stored times are UTC, so say so explicitly for the browser.
    if dt and dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat() if dt else None


def type_out(t: DatasourceType, full=False):
    out = {
        "id": t.id, "code_name": t.code_name, "name": t.name, "image_source": t.image_source,
        "datasource_type_category": t.category, "auth_kind": t.auth_kind, "oauth_provider": t.oauth_provider,
        "can_be_source": t.can_be_source, "can_be_destination": t.can_be_destination,
        "can_hash_columns": t.can_hash_columns, "can_list_columns": t.can_list_columns,
        "can_test_connection": t.can_test_connection, "has_default_settings": t.has_default_settings,
        "ignore_destination_table_name_config": t.ignore_destination_table_name_config,
        "is_active": t.is_active, "is_hidden_ui": t.is_hidden_ui,
    }
    if full:
        out.update(source_form=t.source_form, destination_form=t.destination_form, source_config_schema=t.source_config_schema)
    return out


def is_authorized(d: Datasource) -> bool:
    """Authorized and the token (if it has an expiry) has not expired yet."""
    exp = d.token_expires_at
    if exp is not None and exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    return d.is_authorized and (exp is None or exp > datetime.now(timezone.utc))


def datasource_out(d: Datasource, counts: dict | None = None, detail=False):
    counts = counts or {}
    out = {
        "id": d.id, "name": d.name, "description": d.description, "is_destination": d.is_destination,
        "is_active": d.is_active, "is_authorized": is_authorized(d),
        "datasource_type_id": d.datasource_type_id, "datasource_type_code_name": d.type.code_name,
        "datasource_type_name": d.type.name, "datasource_image_source": d.type.image_source,
        "datasource_host": d.host, "datasource_port": d.port, "project": d.project,
        "active_connection_count": counts.get("active", 0), "failed_connection_count": counts.get("failed", 0),
        "created_on": iso(d.created_on), "changed_on": iso(d.changed_on),
    }
    if detail:
        form = (d.type.destination_form if d.is_destination else d.type.source_form) or []
        secret_keys = {f["key"] for f in form if f.get("secret")}
        values = {"host": d.host, "port": d.port, "database": d.database, "username": d.username, "project": d.project, **(d.config or {})}
        # Secrets are never returned; the UI shows a mask and only sends a new value when edited.
        values.update({k: SECRET_MASK for k in secret_keys})
        out.update(datasource_type=type_out(d.type, full=True), config=values, default_config=d.default_config,
                   token_expires_at=iso(d.token_expires_at), last_scan_metadata=d.last_scan_metadata)
    return out


def datasource_brief(d: Datasource):
    return {"id": d.id, "name": d.name, "image": d.type.image_source, "is_active": d.is_active,
            "is_destination": d.is_destination, "source_type_code_name": d.type.code_name}


def pipeline_out(p: Pipeline, detail=False):
    out = {
        "id": p.id, "name": p.name, "description": p.description, "status": "disabled" if not p.is_active else p.status,
        "is_active": p.is_active, "dag_id": p.dag_id, "tags": p.tags or [],
        "source_datasource": datasource_brief(p.source), "destination_datasource": datasource_brief(p.destination),
        "source_name": p.source.name, "destination_name": p.destination.name,
        "schedule_time": p.schedule_time, "custom_schedule": p.custom_schedule,
        "extra_config": {"custom_schedule": p.custom_schedule, "max_retry_attempts": p.max_retry_attempts,
                         "is_custom_schedule_valid": p.cron_resolved is not None or p.schedule_time != "custom"},
        "owner_id": p.owner_id, "owner": p.owner.email if p.owner else None,
        "last_run": iso(p.last_run), "next_run": iso(p.next_run) if p.schedule_enabled else None,
        "schedule_enabled": bool(p.schedule_enabled),
        "created_at": iso(p.created_at), "changed_at": iso(p.changed_at),
    }
    if detail:
        out.update(
            source_datasource_id=p.source_datasource_id, destination_datasource_id=p.destination_datasource_id,
            source_type_code_name=p.source.type.code_name, destination_type_code_name=p.destination.type.code_name,
            load_strategy=p.load_strategy, key_fields=p.key_fields, max_fields=p.max_fields, table_name=p.table_name,
            pipeline_config_mode=p.pipeline_config_mode, source_config=p.source_config, destination_config=p.destination_config,
            cron_resolved=p.cron_resolved,
        )
    return out


def run_out(r: PipelineRun):
    return {"id": r.id, "dag_run_id": r.dag_run_id, "run_type": r.run_type, "status": r.status,
            "start_time": iso(r.start_time), "end_time": iso(r.end_time), "duration": r.duration,
            "attempt": r.attempt or 1, "not_before": iso(r.not_before),
            "extra_data": {"error_message": r.error_message} if r.error_message else {}}


def user_out(u: User):
    return {"id": u.id, "email": u.email, "username": u.email, "first_name": u.first_name, "last_name": u.last_name,
            "full_name": u.full_name, "is_active": u.is_active, "roles": [{"name": r} for r in u.roles]}
