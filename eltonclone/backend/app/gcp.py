"""Google BigQuery access with a service account key stored on a data source."""
import json


class GcpError(RuntimeError):
    pass


def parse_credentials(raw: str | dict | None) -> dict:
    """Validate a service account key (the JSON file downloaded from GCP IAM)."""
    try:
        creds = raw if isinstance(raw, dict) else json.loads(raw or "{}")
    except json.JSONDecodeError:
        raise GcpError("JSON credentials is not valid JSON: paste the whole key file content")
    missing = {"type", "project_id", "private_key", "client_email"} - creds.keys()
    if missing:
        raise GcpError(f"JSON credentials missing: {', '.join(sorted(missing))}")
    if creds["type"] != "service_account":
        raise GcpError("JSON credentials must be a service account key")
    return creds


def derived_config(raw: str | None, project: str | None) -> dict:
    """Non-secret facts shown on the detail page; Project ID defaults to the key's project."""
    creds = parse_credentials(raw)
    return {"service_account_email": creds["client_email"], "project": project or creds["project_id"]}


def _short(e: Exception) -> str:
    msg = getattr(e, "message", None) or str(e)
    return msg.split("\n")[0][:300]


def client(raw: str | dict, project: str | None = None):
    from google.cloud import bigquery
    from google.oauth2 import service_account

    info = parse_credentials(raw)
    creds = service_account.Credentials.from_service_account_info(info)
    return bigquery.Client(project=project or info["project_id"], credentials=creds)


def list_datasets(raw: str | dict, project: str | None = None) -> list[dict]:
    bq = client(raw, project)
    try:
        # The list API already returns each dataset's location (not exposed as a property on DatasetListItem).
        return [{"id": d.dataset_id, "location": d._properties.get("location")} for d in bq.list_datasets()]
    except Exception as e:
        raise GcpError(_short(e))


def check(raw: str | dict, project: str | None = None) -> dict:
    """Run the permission checks a pipeline needs (loads go straight into BigQuery, no GCS staging)."""
    creds = parse_credentials(raw)
    project = project or creds["project_id"]
    bq = client(creds, project)
    checks = []

    def run(name, required, fn, hint):
        try:
            result = fn()
            checks.append({"name": name, "ok": True, "required": required, "message": "OK"})
            return result
        except Exception as e:
            checks.append({"name": name, "ok": False, "required": required, "message": f"{_short(e)} — {hint}"})

    datasets = run("BigQuery: list datasets", True, lambda: [d.dataset_id for d in bq.list_datasets()],
                   "grant the service account BigQuery Data Editor (or BigQuery Admin) on the project") or []
    run("BigQuery: run jobs", True, lambda: bq.query("SELECT 1", job_config=_dry_run()).total_bytes_processed,
        "grant the service account BigQuery Job User on the project")
    success = all(c["ok"] for c in checks if c["required"])
    return {"success": success, "project": project, "service_account_email": creds["client_email"],
            "message": f"Connected to project {project}" if success else "Some required permissions are missing",
            "checks": checks, "datasets": datasets}


def _dry_run():
    from google.cloud import bigquery
    return bigquery.QueryJobConfig(dry_run=True, use_query_cache=False)
