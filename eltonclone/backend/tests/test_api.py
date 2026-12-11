import json
import os
import tempfile

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"

import pytest
from fastapi.testclient import TestClient

from app.db import Base, SessionLocal, engine
from sqlalchemy import select
from app.main import app
from app.models import Tenant, User
from app.schedule import ScheduleError, parse_custom
from app.security import hash_password
from app.seed import seed_types


@pytest.fixture(scope="module")
def api():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed_types(db)
        t = Tenant(code="acme", name="Acme")
        db.add(t)
        db.flush()
        db.add(User(tenant_id=t.id, email="a@acme.dev", password_hash=hash_password("pw"), roles=["Tenant Admin"]))
        db.commit()
    with TestClient(app) as c:
        tok = c.post("/api/v1/user/login", json={"username": "a@acme.dev", "password": "pw"}).json()["data"]["access_token"]
        c.headers["Authorization"] = f"Bearer {tok}"
        yield c


def test_login_rejects_bad_password():
    with TestClient(app) as c:
        r = c.post("/api/v1/user/login", json={"username": "a@acme.dev", "password": "nope"})
    assert r.status_code == 401 and r.json()["success"] is False


def test_type_catalog(api):
    src = api.get("/api/v1/datasource/type?is_destination=0").json()["data"]["datasource_types"]
    dst = api.get("/api/v1/datasource/type?is_destination=1").json()["data"]["datasource_types"]
    assert len(src) >= 90 and {t["code_name"] for t in dst} >= {"google_bigquery", "rdbms_postgres", "clickhouse"}
    shopee = api.get("/api/v1/datasource/type/18").json()["data"]["datasource_type"]
    assert shopee["auth_kind"] == "oauth"
    assert ["order_detail", "Order"] in shopee["source_config_schema"]["data_to_extract"]


def test_datasource_crud_and_secret_masking(api):
    r = api.post("/api/v1/datasource", json={"datasource_type_id": 2, "is_destination": True, "name": "PG", "config": {"host": "1.2.3.4"}})
    assert r.status_code == 400 and "Password" in r.json()["message"]

    r = api.post("/api/v1/datasource", json={"datasource_type_id": 2, "is_destination": True, "name": "PG",
                                             "config": {"host": "h", "port": "5432", "username": "u", "password": "s3cret", "database": "d"}})
    ds = r.json()["data"]["datasource"]
    assert ds["config"]["password"] == "**********" and ds["config"]["host"] == "h"

    # Editing without touching the masked password keeps the stored one.
    cfg = {**ds["config"], "host": "h2"}
    r = api.put(f"/api/v1/datasource/{ds['id']}", json={"name": "PG2", "config": cfg})
    assert r.status_code == 200 and r.json()["data"]["datasource"]["config"]["host"] == "h2"


SA_KEY = json.dumps({"type": "service_account", "project_id": "key-project", "private_key": "-----BEGIN PRIVATE KEY-----\nx\n-----END PRIVATE KEY-----\n",
                     "client_email": "loader@key-project.iam.gserviceaccount.com"})


def test_pipeline_flow(api):
    src = api.post("/api/v1/datasource", json={"datasource_type_id": 18, "name": "lyb_fashion", "config": {"account_name": "LYB Fashion"}}).json()["data"]["datasource"]
    assert src["is_authorized"] is False  # OAuth sources need authorizing after creation
    dst = api.post("/api/v1/datasource", json={"datasource_type_id": 1, "is_destination": True, "name": "BQ",
                                               "config": {"json_credentials": SA_KEY, "project": "p"}}).json()["data"]["datasource"]
    body = {"name": "lyb_shopee_dwh", "source_datasource_id": src["id"], "destination_datasource_id": dst["id"],
            "schedule_time": "custom", "custom_schedule": "every 4 hour from 6 to 22", "pipeline_config_mode": "basic",
            "source_config": {"data_to_extract": ["order_detail", "product"], "first_load_start_date": "2025-01-01", "backload_time_to_scan": 86400}}
    p = api.post("/api/v1/pipeline", json=body).json()["data"]
    assert p["dag_id"].startswith("acme-shopee-") and p["cron_resolved"] == ["0 6-22/4 * * *"]
    assert p["schedule_enabled"] is False and p["next_run"] is None  # schedules stay off until switched on
    assert p["destination_config"]["destination_dataset"] == "lyb_fashion_shopee_dwh"
    assert "staging_dataset" not in p["destination_config"]  # loads go straight to the destination dataset

    bad = api.post("/api/v1/pipeline", json={**body, "custom_schedule": "whenever"})
    assert bad.status_code == 400

    api.post("/api/v1/pipeline", json={**body, "name": "second"})
    lst = api.get("/api/v1/pipeline?page=0&limit=20").json()["data"]
    assert lst["total"] == 2 and lst["pipeline_statuses_stats"]["initial_pipelines"] == 2
    assert api.get("/api/v1/pipeline?page=0&limit=1").json()["data"]["total"] == 2

    # A run that can't start (here: no Shopee app, not authorized) is refused with the reason.
    r = api.post(f"/api/v1/pipeline/{p['id']}/run", json={})
    assert r.status_code == 400 and "no Shopee app" in r.json()["message"]
    graph = api.get(f"/api/v1/pipeline/{p['id']}/run-logs/latest").json()["data"]["graph"]
    assert [n["id"] for n in graph["nodes"]] == ["start", "extract_data", "process_order_detail.load_data_order_detail",
                                                 "process_product.load_data_product", "end"]
    assert api.post(f"/api/v1/pipeline/{p['id']}/terminate").status_code == 400
    assert api.post(f"/api/v1/pipeline/{p['id']}/toggle").json()["data"]["is_active"] is False
    stats = api.get("/api/v1/pipeline?page=0&limit=20").json()["data"]["pipeline_statuses_stats"]
    assert stats["disabled_pipelines"] == 1 and stats["initial_pipelines"] == 1
    assert api.get("/api/v1/pipeline?page=0&limit=20&status=disabled").json()["data"]["total"] == 1

    # A source in use cannot be deleted.
    assert api.delete(f"/api/v1/datasource/{src['id']}").status_code == 400


def test_finished_runs_for_airflow_history(api):
    from datetime import datetime, timedelta, timezone
    from app.models import PipelineRun
    p = api.get("/api/v1/pipeline?page=0&limit=1").json()["data"]["pipelines"][0]
    t0 = datetime(2026, 11, 9, 7, 0, tzinfo=timezone.utc)
    rows = [("manual__a", "success", 5), ("scheduled__b", "skipped", 1), ("airflow__manual__c", "success", 3),
            ("manual__d", "running", None), ("manual__old", "failed", -60)]
    with SessionLocal() as s:
        ids = {}
        for stamp, status, end in rows:
            r = PipelineRun(pipeline_id=p["id"], dag_run_id=stamp, run_type="manual", status=status, tasks=[],
                            start_time=t0, end_time=t0 + timedelta(minutes=end) if end is not None else None)
            s.add(r); s.flush(); ids[stamp] = r.id
        s.commit()
    got = api.get("/api/v1/pipeline/runs/finished", params={"since": t0.isoformat()}).json()["data"]["runs"]
    # ended runs only, oldest end first; the run Airflow asked for itself is left out; pipeline_id is given
    assert [r["id"] for r in got] == [ids["scheduled__b"], ids["manual__a"]]
    assert got[0]["pipeline_id"] == p["id"] and got[0]["status"] == "skipped" and got[0]["start_time"]


def test_facebook_oauth_flow(api, monkeypatch):
    from datetime import datetime, timezone
    from urllib.parse import parse_qs, urlparse
    from app import config
    from app.oauth import facebook

    ds = api.post("/api/v1/datasource", json={"datasource_type_id": 13, "name": "fb"}).json()["data"]["datasource"]
    assert ds["is_authorized"] is False

    monkeypatch.setattr(config, "FACEBOOK_APP_ID", "")
    r = api.get(f"/api/v1/datasource/{ds['id']}/oauth/authorize-url")
    assert r.status_code == 501 and "backend/.env" in r.json()["message"]

    monkeypatch.setattr(config, "FACEBOOK_APP_ID", "123")
    monkeypatch.setattr(config, "FACEBOOK_APP_SECRET", "s")
    url = api.get(f"/api/v1/datasource/{ds['id']}/oauth/authorize-url").json()["data"]["url"]
    q = parse_qs(urlparse(url).query)
    assert url.startswith("https://www.facebook.com/") and q["client_id"] == ["123"] and "ads_read" in q["scope"][0]
    assert q["redirect_uri"] == ["http://localhost:8000/api/v1/oauth/callback/facebook_ads"]

    monkeypatch.setattr(facebook, "exchange_code", lambda code, redirect_uri, ds=None: {
        "secrets": {"access_token": "EAAB-long"}, "config": {"facebook_user_id": "9", "facebook_user_name": "Tien"},
        "expires_at": datetime(2027, 1, 1, tzinfo=timezone.utc)})
    r = api.get("/api/v1/oauth/callback/facebook_ads", params={"code": "c", "state": q["state"][0]}, follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"].endswith(f"/app/datasource/{ds['id']}?authorized=1")
    d = api.get(f"/api/v1/datasource/{ds['id']}").json()["data"]["datasource"]
    assert d["is_authorized"] is True and d["config"]["facebook_user_name"] == "Tien"
    assert "EAAB-long" not in str(d)  # token is stored encrypted and never returned

    monkeypatch.setattr(facebook, "ad_accounts", lambda token: [{"account_id": "111", "name": "BC 01", "account_status": 1, "currency": "VND"}]
                        if token == "EAAB-long" else [])
    accts = api.get(f"/api/v1/datasource/{ds['id']}/facebook/ad-accounts").json()["data"]
    assert accts == [{"id": "111", "name": "BC 01", "status": 1, "currency": "VND"}]

    r = api.get("/api/v1/oauth/callback/facebook_ads", params={"code": "c", "state": "forged"}, follow_redirects=False)
    assert "auth_error=" in r.headers["location"]
    r = api.get("/api/v1/oauth/callback/facebook_ads", params={"state": q["state"][0], "error_description": "Permissions error"}, follow_redirects=False)
    assert r.headers["location"].endswith("auth_error=Permissions%20error")



def _fake_graph(perms=("ads_read", "business_management"), expires_at=0, invalid=False):
    """Stand-in for facebook._get keyed by Graph path."""
    from app.oauth import facebook

    def get(path, **params):
        if invalid:
            raise facebook.FacebookError("Error validating access token: Session has expired", 190)
        return {
            "me": {"id": "77", "name": "System User BI"},
            "me/permissions": {"data": [{"permission": p, "status": "granted"} for p in perms]},
            "debug_token": {"data": {"is_valid": True, "expires_at": expires_at, "data_access_expires_at": 0}},
        }[path]
    return get


def test_facebook_pasted_token_and_check(api, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from app import config
    from app.models import Datasource
    from app.oauth import facebook
    from app.db import SessionLocal

    monkeypatch.setattr(config, "FACEBOOK_APP_ID", "123")
    monkeypatch.setattr(config, "FACEBOOK_APP_SECRET", "s")
    ds = api.post("/api/v1/datasource", json={"datasource_type_id": 13, "name": "fb-sys"}).json()["data"]["datasource"]

    # A token without ads permission is rejected and nothing is stored.
    monkeypatch.setattr(facebook, "_get", _fake_graph(perms=("public_profile",)))
    r = api.post(f"/api/v1/datasource/{ds['id']}/facebook/token", json={"access_token": "EAAsys"})
    assert r.status_code == 400 and "ads_read" in r.json()["message"]

    # A never-expiring System User token (expires_at 0).
    monkeypatch.setattr(facebook, "_get", _fake_graph())
    d = api.post(f"/api/v1/datasource/{ds['id']}/facebook/token", json={"access_token": " EAAsys "}).json()["data"]["datasource"]
    assert d["is_authorized"] is True and d["token_expires_at"] is None
    assert d["config"]["facebook_token_source"] == "manual" and d["config"]["facebook_user_name"] == "System User BI"
    assert "EAAsys" not in str(d)

    monkeypatch.setattr(facebook, "ad_accounts", lambda token: [{"account_id": "1", "name": "A", "account_status": 1, "currency": "VND"}]
                        if token == "EAAsys" else [])
    chk = api.post(f"/api/v1/datasource/{ds['id']}/facebook/check").json()["data"]
    assert chk["success"] is True and chk["accounts"][0]["id"] == "1"

    # Revoked token: check fails and the source drops back to Needs Authorization.
    monkeypatch.setattr(facebook, "_get", _fake_graph(invalid=True))
    chk = api.post(f"/api/v1/datasource/{ds['id']}/facebook/check").json()["data"]
    assert chk["success"] is False and "expired" in chk["message"]
    assert api.get(f"/api/v1/datasource/{ds['id']}").json()["data"]["datasource"]["is_authorized"] is False

    # An expired token counts as not authorized even if the flag is still set.
    with SessionLocal() as db:
        row = db.get(Datasource, ds["id"])
        row.is_authorized, row.token_expires_at = True, datetime.now(timezone.utc) - timedelta(days=1)
        db.commit()
    assert api.get(f"/api/v1/datasource/{ds['id']}").json()["data"]["datasource"]["is_authorized"] is False
    ids = [x["id"] for x in api.get("/api/v1/datasource", params={"status": "needs_authorization"}).json()["data"]]
    assert ds["id"] in ids



def test_bigquery_destination(api, monkeypatch):
    from app import gcp

    bad = api.post("/api/v1/datasource", json={"datasource_type_id": 1, "is_destination": True, "name": "bad",
                                               "config": {"json_credentials": "not json"}})
    assert bad.status_code == 400 and "valid JSON" in bad.json()["message"]
    bad = api.post("/api/v1/datasource", json={"datasource_type_id": 1, "is_destination": True, "name": "bad",
                                               "config": {"json_credentials": json.dumps({"type": "authorized_user"})}})
    assert bad.status_code == 400 and "missing" in bad.json()["message"]

    # Project ID left empty falls back to the key's project; the service account email is shown, the key is not.
    d = api.post("/api/v1/datasource", json={"datasource_type_id": 1, "is_destination": True, "name": "BQ2",
                                             "config": {"json_credentials": SA_KEY, "project": ""}}).json()["data"]["datasource"]
    assert d["project"] == "key-project" and d["config"]["service_account_email"].startswith("loader@")
    assert "PRIVATE KEY" not in str(d)

    # Saving with the masked key keeps the stored one.
    d = api.put(f"/api/v1/datasource/{d['id']}", json={"name": "BQ2", "config": {"json_credentials": "**********", "project": "other"}}).json()["data"]["datasource"]
    assert d["project"] == "other"

    seen = {}
    def fake_check(raw, project):
        seen.update(raw=raw, project=project)
        return {"success": True, "project": project, "service_account_email": "x", "message": "ok",
                "checks": [{"name": "BigQuery: list datasets", "ok": True, "required": True, "message": "OK"}],
                "datasets": ["dwh"], "buckets": []}
    monkeypatch.setattr(gcp, "check", fake_check)
    r = api.post(f"/api/v1/datasource/{d['id']}/google/check").json()["data"]
    assert r["success"] and r["datasets"] == ["dwh"] and seen == {"raw": SA_KEY, "project": "other"}

    # Test connection while editing uses the stored key behind the mask.
    r = api.post("/api/v1/datasource/test-connection", json={"datasource_type_id": 1, "datasource_id": d["id"],
                                                             "config": {"json_credentials": "**********", "project": "other"}}).json()["data"]
    assert r["success"] is True and seen["raw"] == SA_KEY

    monkeypatch.setattr(gcp, "list_datasets", lambda raw, project: [{"id": "dwh", "location": "asia-southeast1"}])
    assert api.get(f"/api/v1/datasource/{d['id']}/google/bigquery/datasets").json()["data"][0]["location"] == "asia-southeast1"



def test_facebook_to_bigquery_run(api, monkeypatch):
    from datetime import date
    from app import config, runner
    from app.oauth import facebook
    from app.oauth.facebook import FacebookError
    from app.runner import facebook_ads as fbx

    monkeypatch.setattr(config, "FACEBOOK_APP_ID", "123")
    monkeypatch.setattr(config, "FACEBOOK_APP_SECRET", "s")
    monkeypatch.setattr(facebook, "_get", _fake_graph())
    src = api.post("/api/v1/datasource", json={"datasource_type_id": 13, "name": "fb-run"}).json()["data"]["datasource"]
    api.post(f"/api/v1/datasource/{src['id']}/facebook/token", json={"access_token": "EAArun"})
    dst = api.post("/api/v1/datasource", json={"datasource_type_id": 1, "is_destination": True, "name": "BQ-run",
                                               "config": {"json_credentials": SA_KEY}}).json()["data"]["datasource"]
    body = {"name": "fb_run", "source_datasource_id": src["id"], "destination_datasource_id": dst["id"],
            "source_config": {"data_to_extract": ["campaigns", "ads_insights"], "account_ids": [],
                              "first_load_start_date": "2026-10-01", "backload_time_to_scan": 259200,
                              "facebook_ads_insights_level": "ad", "delay_between_account": 0},
            "destination_config": {"destination_dataset": "dp_fb_dwh"}}
    p = api.post("/api/v1/pipeline", json=body).json()["data"]

    # Nothing starts until the setup is complete.
    r = api.post(f"/api/v1/pipeline/{p['id']}/run", json={})
    assert r.status_code == 400 and "ad account" in r.json()["message"]
    body["source_config"]["account_ids"] = ["act_111", "222"]
    api.put(f"/api/v1/pipeline/{p['id']}", json=body)
    r = api.post(f"/api/v1/pipeline/{p['id']}/run", json={"mode": "partial_reload"})
    assert r.status_code == 400 and "start and end date" in r.json()["message"]

    def entity(client, acc, e):
        if acc == "222":
            raise FacebookError("Ad account owner has NOT grant ads_management or ads_read permission", 200)
        return [fbx.flatten({"id": "c1", "name": "Camp", "account_id": acc, "created_time": "2026-10-01T10:00:00+0700"})]
    windows = []
    def insights(client, acc, start, end, sc):
        windows.append((start, end))
        return [fbx.flatten({"ad_id": "a1", "date_start": "2026-10-29", "impressions": "10", "spend": "1.5", "account_id": acc,
                             "actions": [{"action_type": "purchase", "value": "1"}]})]
    loads = []
    class FakeLoader:
        def __init__(self, raw, project, location, log=print):
            self.log = log
        def load(self, **kw):
            with open(kw["path"], encoding="utf-8") as f:
                kw["rows"] = [json.loads(line) for line in f]
            loads.append(kw)
            return kw["count"]
    monkeypatch.setattr(fbx, "extract_entity", entity)
    monkeypatch.setattr(fbx, "extract_insights", insights)
    monkeypatch.setattr(runner, "Loader", FakeLoader)
    monkeypatch.setattr(runner, "_today", lambda: date(2026, 10, 30))
    monkeypatch.setattr(runner, "start", lambda rid, conf: runner.execute(rid, conf))  # run synchronously

    assert api.post(f"/api/v1/pipeline/{p['id']}/run", json={}).status_code == 200
    latest = api.get(f"/api/v1/pipeline/{p['id']}/run-logs/latest").json()["data"]
    assert latest["status"] == "success", latest
    assert {t["task_id"]: t["status"] for t in latest["tasks"]} == {
        "extract_data": "success", "process_campaigns.load_data_campaigns": "success",
        "process_ads_insights.load_data_ads_insights": "success"}
    assert any("Skipped act_222" in line for line in latest["tasks"][0]["logs"])
    assert windows == [(date(2026, 10, 1), date(2026, 10, 30))]  # first run loads since first_load_start_date

    ins = next(l for l in loads if l["table"] == "ads_insights")
    assert ins["dataset"] == "dp_fb_dwh" and ins["partition_field"] == "date_start" and ins["accounts"] == ["111"]
    assert ins["window"] == (date(2026, 10, 1), date(2026, 10, 30))
    assert ins["rows"][0]["_extracted_at"] == ins["run_ts"].isoformat()
    schema = dict(ins["schema"])
    assert schema["impressions"] == "INT64" and schema["spend"] == "FLOAT64" and schema["date_start"] == "DATE"
    assert schema["actions"] == "STRING" and schema["_extracted_at"] == "TIMESTAMP"
    row = ins["rows"][0]
    assert row["impressions"] == 10 and row["_account_id"] == "111" and len(row["_row_key"]) == 40
    camp = next(l for l in loads if l["table"] == "campaigns")
    assert camp["window"] is None and camp["rows"][0]["created_time"] == "2026-10-01T03:00:00+00:00"
    assert dict(camp["schema"])["created_time"] == "TIMESTAMP"

    # Later runs only rescan the configured time range.
    loads.clear(); windows.clear()
    assert api.post(f"/api/v1/pipeline/{p['id']}/run", json={}).status_code == 200
    assert windows == [(date(2026, 10, 27), date(2026, 10, 30))]

    # Full reload replaces every date of the accounts.
    loads.clear()
    api.post(f"/api/v1/pipeline/{p['id']}/run", json={"mode": "full_reload"})
    assert next(l for l in loads if l["table"] == "ads_insights")["window"] is None

    # A failing load marks that task and the run failed, other entities still load.
    class BrokenLoader(FakeLoader):
        def load(self, **kw):
            if kw["table"] == "campaigns":
                raise RuntimeError("Dataset dp_fb_dwh already exists and was not created by this platform")
            return super().load(**kw)
    monkeypatch.setattr(runner, "Loader", BrokenLoader)
    api.post(f"/api/v1/pipeline/{p['id']}/run", json={})
    latest = api.get(f"/api/v1/pipeline/{p['id']}/run-logs/latest").json()["data"]
    assert latest["status"] == "failed" and "not created by this platform" in latest["extra_data"]["error_message"]
    assert {t["task_id"]: t["status"] for t in latest["tasks"]}["process_ads_insights.load_data_ads_insights"] == "success"
    assert api.get(f"/api/v1/pipeline/{p['id']}").json()["data"]["status"] == "failed"


def test_bigquery_loader_appends_then_replaces(tmp_path):
    """Loader against a fake BigQuery client: no staging, append first, then delete older rows in scope."""
    from datetime import date, datetime, timezone
    from types import SimpleNamespace
    from google.api_core.exceptions import NotFound
    from google.cloud import bigquery
    from app.runner.bigquery_load import Loader, LoadError

    calls = []
    class FakeBQ:
        project = "proj"
        def __init__(self):
            self.datasets, self.tables = {"proj.elton_dwh": {"owner": "elton"}}, {}
        def get_dataset(self, ref):
            if ref not in self.datasets:
                raise NotFound(ref)
            return SimpleNamespace(labels=self.datasets[ref])
        def create_dataset(self, ds):
            calls.append(("create_dataset", ds.dataset_id, ds.location))
            self.datasets[f"proj.{ds.dataset_id}"] = ds.labels
        def get_table(self, ref):
            if ref not in self.tables:
                raise NotFound(ref)
            return SimpleNamespace(schema=self.tables[ref])
        def load_table_from_file(self, f, ref, location, job_config):
            calls.append(("load", ref, job_config))
            self.tables[ref] = job_config.schema
            return SimpleNamespace(result=lambda: None)
        def query(self, sql, location, job_config):
            calls.append(("query", sql, {q.name: getattr(q, "value", getattr(q, "values", None)) for q in job_config.query_parameters}))
            return SimpleNamespace(result=lambda: None, num_dml_affected_rows=3)

    loader = Loader.__new__(Loader)
    loader.bq, loader.project, loader.location, loader.log, loader._checked = FakeBQ(), "proj", "asia-southeast1", lambda m: None, set()
    path = tmp_path / "rows.ndjson"
    path.write_text('{"_row_key": "k", "_account_id": "1", "date_start": "2026-10-29"}\n')
    ts = datetime(2026, 10, 30, 1, tzinfo=timezone.utc)
    schema = [("_row_key", "STRING"), ("_account_id", "STRING"), ("_extracted_at", "TIMESTAMP"), ("date_start", "DATE")]

    with pytest.raises(LoadError, match="not created by this platform"):
        loader.load(dataset="elton_dwh", table="ads_insights", path=str(path), count=1, schema=schema, run_ts=ts, accounts=["1"])
    assert calls == []  # never touches a dataset it did not create

    loader.load(dataset="dp_dwh", table="ads_insights", path=str(path), count=1, schema=schema, run_ts=ts,
                accounts=["1"], partition_field="date_start", window=(date(2026, 10, 27), date(2026, 10, 30)))
    assert calls[0] == ("create_dataset", "dp_dwh", "asia-southeast1")
    kind, ref, cfg = calls[1]
    assert kind == "load" and ref == "proj.dp_dwh.ads_insights"
    assert cfg.write_disposition == bigquery.WriteDisposition.WRITE_APPEND and cfg.time_partitioning.field == "date_start"
    kind, sql, params = calls[2]
    assert sql.startswith("DELETE FROM `proj.dp_dwh.ads_insights`") and "_extracted_at != @run_ts" in sql and "`date_start` BETWEEN" in sql
    assert params["accounts"] == ["1"] and params["run_ts"] == ts and params["start"] == date(2026, 10, 27)
    assert not any("staging" in str(c) for c in calls)

    # Existing table: new columns are added, old ones kept; no window = replace all rows of the accounts.
    calls.clear()
    loader.load(dataset="dp_dwh", table="ads_insights", path=str(path), count=1, schema=schema + [("age", "STRING")],
                run_ts=ts, accounts=["1"])
    cfg = calls[0][2]
    assert [f.name for f in cfg.schema][-1] == "age" and cfg.schema_update_options == [bigquery.SchemaUpdateOption.ALLOW_FIELD_ADDITION]
    assert "date_start BETWEEN" not in calls[1][1]

    # No rows and no table yet: nothing to do.
    calls.clear()
    assert loader.load(dataset="dp_dwh", table="campaigns", path=str(path), count=0, schema=schema, run_ts=ts, accounts=["1"]) == 0
    assert calls == []

    # Merge: only older versions of the loaded rows are deleted; values are fitted to the column types.
    calls.clear()
    path.write_text('{"_row_key": "k", "_account_id": "1", "total_price": 5, "status": 2, "note": 12}\n')
    loader.load(dataset="dp_dwh", table="order", path=str(path), count=1, merge=True, run_ts=ts, accounts=["1"],
                schema=[("_row_key", "STRING"), ("_account_id", "STRING"), ("_extracted_at", "TIMESTAMP"),
                        ("total_price", "FLOAT64"), ("status", "INT64"), ("note", "STRING")])
    assert json.loads(path.read_text()) == {"_row_key": "k", "_account_id": "1", "total_price": 5.0, "status": 2, "note": "12"}
    sql = calls[1][1]
    assert "_row_key IN (SELECT _row_key FROM `proj.dp_dwh.order` WHERE _extracted_at = @run_ts)" in sql and "BETWEEN" not in sql
    calls.clear()
    assert loader.load(dataset="dp_dwh", table="order", path=str(path), count=0, merge=True, schema=schema, run_ts=ts, accounts=["1"]) == 0
    assert calls == []  # nothing changed: existing rows stay


def test_pancake_pos_to_bigquery_run(api, monkeypatch):
    from datetime import date
    from urllib.parse import urlparse
    import requests as rq
    from app import runner

    seen = []
    def fake_get(url, params=None, timeout=None):
        path = urlparse(url).path.removeprefix("/api/v1/")
        seen.append((path, dict(params)))
        if params["api_key"] != "pk-good":
            body, status = {"success": False, "message": "Invalid api_key", "error_code": 105}, 403
        else:
            status = 200
            if path == "shops/777":
                body = {"success": True, "shop": {"id": 777, "name": "LYB Fashion"}}
            elif path == "shops/777/orders":
                page = params["page_number"]
                rows = [{"id": 1, "inserted_at": "2026-10-29T04:51:42", "updated_at": "2026-10-30T01:00:00", "status": 1,
                         "total_price": 150000, "items": [{"variation_id": "v1", "quantity": 2}], "note": ""}] if page == 1 else [
                        {"id": 2, "inserted_at": "2026-10-30T02:00:00", "status": 3, "total_price": 99.5, "items": []}]
                body = {"success": True, "data": rows, "page_number": page, "total_pages": 2}
            elif path == "shops/777/customers":
                body = {"success": True, "data": [{"id": "c-1", "name": "Lan", "phone_numbers": ["0901"]}]}
            elif path == "shops/777/brand":
                body, status = {"success": False, "message": "Không thể truy cập chức năng này"}, 403
            elif path == "shops/777/categories":
                body = {"success": True, "data": [{"id": 10, "text": "Áo", "nodes": [{"id": 11, "text": "Áo thun", "nodes": []}]}]}
            else:
                raise AssertionError(path)

        class R:
            status_code = status
            @staticmethod
            def json():
                return body
        return R()
    monkeypatch.setattr(rq, "get", fake_get)

    t = api.get("/api/v1/datasource/type/38").json()["data"]["datasource_type"]
    assert t["can_test_connection"] and ["order", "Đơn hàng"] in t["source_config_schema"]["data_to_extract"]
    r = api.post("/api/v1/datasource/test-connection", json={"datasource_type_id": 38, "config": {"shop_id": "777", "api_key": "bad"}}).json()["data"]
    assert not r["success"] and "Shop ID and API Key" in r["message"]
    r = api.post("/api/v1/datasource/test-connection", json={"datasource_type_id": 38, "config": {"shop_id": "777", "api_key": "pk-good"}}).json()["data"]
    assert r["success"] and "LYB Fashion" in r["message"]

    src = api.post("/api/v1/datasource", json={"datasource_type_id": 38, "name": "lyb-pos",
                                               "config": {"shop_id": "777", "api_key": "pk-good"}}).json()["data"]["datasource"]
    assert src["config"]["api_key"] == "**********"
    dst = api.post("/api/v1/datasource", json={"datasource_type_id": 1, "is_destination": True, "name": "BQ-pos",
                                               "config": {"json_credentials": SA_KEY}}).json()["data"]["datasource"]
    body = {"name": "lyb_pos", "source_datasource_id": src["id"], "destination_datasource_id": dst["id"],
            "source_config": {"data_to_extract": ["order", "customer", "product_category"],
                              "first_load_start_date": "2026-10-01", "backload_time_to_scan": 86400},
            "destination_config": {"destination_dataset": "dp_pos_dwh"}}
    p = api.post("/api/v1/pipeline", json=body).json()["data"]

    loads = []
    class FakeLoader:
        def __init__(self, raw, project, location, log=print):
            self.log = log
        def load(self, **kw):
            with open(kw["path"], encoding="utf-8") as f:
                kw["rows"] = [json.loads(line) for line in f]
            loads.append(kw)
            return kw["count"]
    monkeypatch.setattr(runner, "Loader", FakeLoader)
    monkeypatch.setattr(runner, "_today", lambda: date(2026, 10, 30))
    monkeypatch.setattr(runner, "start", lambda rid, conf: runner.execute(rid, conf))

    assert api.post(f"/api/v1/pipeline/{p['id']}/run", json={}).status_code == 200
    latest = api.get(f"/api/v1/pipeline/{p['id']}/run-logs/latest").json()["data"]
    assert latest["status"] == "success", latest

    orders = [s for s in seen if s[0] == "shops/777/orders"]
    assert [o[1]["page_number"] for o in orders] == [1, 2] and orders[0][1]["updateStatus"] == "updated_at"
    assert orders[0][1]["startDateTime"] == 1790787600 and orders[0][1]["endDateTime"] == 1793379599  # 01/10 → 30/10, GMT+7
    first_customers = [s for s in seen if s[0] == "shops/777/customers"]
    assert "start_time_updated_at" not in first_customers[0][1]  # first load: every customer

    order = next(l for l in loads if l["table"] == "order")
    assert order["merge"] and order["window"] is None and order["partition_field"] is None
    by_id = {r["id"]: r for r in order["rows"]}
    assert by_id["1"]["inserted_at"] == "2026-10-29T04:51:42+00:00" and by_id["1"]["note"] is None
    assert {r["name_shop"] for l in loads for r in l["rows"]} == {"LYB Fashion"}  # shop name straight from Pancake
    assert dict(order["schema"])["name_shop"] == "STRING"
    assert json.loads(by_id["1"]["items"]) == [{"variation_id": "v1", "quantity": 2}]
    schema = dict(order["schema"])
    assert schema["id"] == "STRING" and schema["inserted_at"] == "TIMESTAMP" and schema["status"] == "INT64"
    assert schema["total_price"] == "FLOAT64" and schema["items"] == "STRING"  # 150000 then 99.5 widens to FLOAT64
    cats = next(l for l in loads if l["table"] == "product_category")
    assert not cats["merge"] and [(r["text"], r["parent_id"], r["level"]) for r in cats["rows"]] == [("Áo", None, 0), ("Áo thun", "10", 1)]

    # Later runs only fetch what changed in the scanned range.
    seen.clear(); loads.clear()
    api.post(f"/api/v1/pipeline/{p['id']}/run", json={})
    cust = next(s for s in seen if s[0] == "shops/777/customers")[1]
    assert cust["start_time_updated_at"] == 1793206800 and cust["end_time_updated_at"] == 1793379599  # 29/10 → 30/10
    assert next(l for l in loads if l["table"] == "customer")["merge"]

    # A full reload replaces everything.
    loads.clear()
    api.post(f"/api/v1/pipeline/{p['id']}/run", json={"mode": "full_reload"})
    assert not any(l["merge"] for l in loads)

    # A type of data the shop cannot access fails alone; the others still load.
    body["source_config"]["data_to_extract"] = ["order", "product_brand", "customer"]
    api.put(f"/api/v1/pipeline/{p['id']}", json=body)
    loads.clear()
    api.post(f"/api/v1/pipeline/{p['id']}/run", json={})
    latest = api.get(f"/api/v1/pipeline/{p['id']}/run-logs/latest").json()["data"]
    tasks = {t["task_id"]: t for t in latest["tasks"]}
    assert latest["status"] == "failed" and tasks["extract_data"]["status"] == "success"
    brand = tasks["process_product_brand.load_data_product_brand"]
    assert brand["status"] == "failed" and "no access to this feature" in brand["error_message"]
    assert tasks["process_order.load_data_order"]["status"] == "success" == tasks["process_customer.load_data_customer"]["status"]
    assert sorted(l["table"] for l in loads) == ["customer", "order"]


def test_pancake_chat_to_bigquery_run(api, monkeypatch):
    from datetime import date
    from urllib.parse import urlparse
    import requests as rq
    from app import runner
    from app.runner import pancake_chat as pch

    monkeypatch.setattr(pch, "MIN_INTERVAL", 0)
    seen = []
    def fake_get(url, params=None, timeout=None):
        u = urlparse(url)
        seen.append((u.path, dict(params)))
        status, body = 200, None
        if u.path == "/api/v1/pages":
            assert params["access_token"] == "user-tok" and "settings{page_access_token}" in params["fields"]
            body = {"success": True, "categorized": {"activated": [
                {"id": "p1", "name": "ChaChing", "platform": "facebook", "settings": {"page_access_token": "tok1"}},
                {"id": "pzl_2", "name": "Zalo cá nhân", "platform": "personal_zalo", "settings": {}}]}}
        else:
            assert params["page_access_token"] == "tok1", u.path
            path = u.path.split("/pages/p1/")[1]
            if path == "conversations":
                assert u.path.startswith("/api/public_api/v2/") and params["order_by"] == "updated_at"
                body = {"success": True, "conversations": [] if params.get("last_conversation_id") else [
                    {"id": "c1", "type": "INBOX", "message_count": 31, "from": {"id": "f1", "name": "Lan"},
                     "inserted_at": "2026-10-29T03:00:00", "updated_at": "2026-10-30T01:00:00", "tags": [1, 2]},
                    {"id": "c2", "type": "COMMENT", "message_count": 1, "updated_at": "2026-10-29T05:00:00"}]}
            elif path == "conversations/c1/messages":
                n = params.get("current_count", 0)
                msgs = [{"id": f"m{i}", "message": "hi", "from": {"id": "f1"},
                         "inserted_at": "2026-10-29T03:00:00" if i < 30 else "2026-10-20T03:00:00"}  # m30: before the window
                        for i in (range(30) if n == 0 else [30])]
                body = {"success": True, "conversation_id": "c1", "messages": msgs, "customers": [{"id": "x"}]}
            elif path == "conversations/c2/messages":
                body = {"success": True, "messages": [{"id": "k1", "message": "ok", "inserted_at": "2026-10-29T05:00:00"}]}
            elif path == "page_customers":
                body = {"success": True, "total": 1, "customers": [{"id": "pc1", "name": "Lan", "phone_numbers": ["0901"],
                                                                    "inserted_at": "2026-10-29T03:00:00"}]}
            elif path == "posts":
                assert params["page_size"] == 30
                body = {"success": True, "total": 1, "posts": [{"id": "p1_9", "from": {"id": "p1"}, "message": "Sale",
                                                                "reactions": {"like_count": 3}, "inserted_at": "2026-10-29T08:00:00"}]}
            elif path == "statistics/customer_engagements":
                one_day = params["date_range"] in ("29/10/2026 00:00:00 - 29/10/2026 23:59:59",
                                                   "30/10/2026 00:00:00 - 30/10/2026 23:59:59")
                assert one_day or params["date_range"] == "29/10/2026 00:00:00 - 30/10/2026 23:59:59"
                body = {"success": True, "data": {"categories": ["30/10/2026", "29/10/2026"],
                                                  "series": [{"name": "inbox", "data": [3, 1]}, {"name": "total", "data": [5, 2]}]},
                        "users_engagements": [{"user_id": "u1", "name": "An", "inbox_count": 4, "total_engagement": 4}]}
            elif path == "statistics/users":
                body = {"success": True, "data": {"statistics": {"u1": [{"hour": "2026-10-29T17:00:00", "inbox_count": 2,
                                                                         "average_response_time": 7000}]},
                                                  "users": {"u1": {"user_name": "An", "user_fb_id": "99"}}}}
            elif path == "statistics/pages":
                body = {"success": True, "data": [{"hour": "2026-10-29T16:00:00", "new_customer_count": 1},
                                                  {"hour": "2026-10-29T18:00:00", "new_customer_count": 2, "phone_number_count": 1}]}
            else:
                raise AssertionError(u.path)

        class R:
            status_code = status
            @staticmethod
            def json():
                return body
        return R()
    monkeypatch.setattr(rq, "get", fake_get)

    src = api.post("/api/v1/datasource", json={"datasource_type_id": 46, "name": "pancake-chat",
                                               "config": {"access_token": "user-tok"}}).json()["data"]["datasource"]
    assert src["config"]["access_token"] == "**********"
    pages = api.get(f"/api/v1/datasource/{src['id']}/pancake/pages").json()["data"]
    assert pages == [{"id": "p1", "name": "ChaChing", "platform": "facebook", "has_token": True},
                     {"id": "pzl_2", "name": "Zalo cá nhân", "platform": "personal_zalo", "has_token": False}]
    assert "tok1" not in json.dumps(pages)  # page tokens never leave the server

    dst = api.post("/api/v1/datasource", json={"datasource_type_id": 1, "is_destination": True, "name": "BQ-chat",
                                               "config": {"json_credentials": SA_KEY}}).json()["data"]["datasource"]
    entities = ["conversation", "message", "page_customer", "page_post", "statistics_customer_engagement",
                "statistics_user_engagement", "statistics_user", "statistics_new_customer"]
    body = {"name": "pancake_chat", "source_datasource_id": src["id"], "destination_datasource_id": dst["id"],
            "source_config": {"data_to_extract": entities, "pancake_page_ids": ["p1", "pzl_2"],
                              "first_load_start_date": "2026-10-29", "backload_time_to_scan": 86400},
            "destination_config": {"destination_dataset": "dp_pancake_dwh"}}
    p = api.post("/api/v1/pipeline", json=body).json()["data"]

    loads = []
    class FakeLoader:
        def __init__(self, raw, project, location, log=print):
            self.log = log
        def load(self, **kw):
            with open(kw["path"], encoding="utf-8") as f:
                kw["rows"] = [json.loads(line) for line in f]
            loads.append(kw)
            return kw["count"]
    monkeypatch.setattr(runner, "Loader", FakeLoader)
    monkeypatch.setattr(runner, "_today", lambda: date(2026, 10, 30))
    monkeypatch.setattr(runner, "start", lambda rid, conf: runner.execute(rid, conf))

    assert api.post(f"/api/v1/pipeline/{p['id']}/run", json={}).status_code == 200
    latest = api.get(f"/api/v1/pipeline/{p['id']}/run-logs/latest").json()["data"]
    assert latest["status"] == "success", latest
    ex_logs = " ".join(next(t for t in latest["tasks"] if t["task_id"] == "extract_data")["logs"])
    assert "Skipped page Zalo cá nhân (pzl_2)" in ex_logs and "admin" in ex_logs  # no page token: skipped, others load

    t = {l["table"]: l for l in loads}
    assert sorted(t) == sorted(f"pancake_{e}" for e in entities)
    assert all(l["merge"] and l["accounts"] == ["p1"] for l in loads)
    conv = {r["id"]: r for r in t["pancake_conversation"]["rows"]}
    assert set(conv) == {"c1", "c2"} and json.loads(conv["c1"]["from_info"]) == {"id": "f1", "name": "Lan"}
    assert conv["c1"]["page_name"] == "ChaChing" and conv["c1"]["platform"] == "facebook"
    assert conv["c1"]["updated_at"] == "2026-10-30T01:00:00+00:00" and "from" not in conv["c1"]
    msgs = t["pancake_message"]["rows"]
    assert len(msgs) == 31 and {m["conversation_id"] for m in msgs} == {"c1", "c2"}  # 30 for c1 (m30 is older), 1 for c2
    assert "m30" not in {m["id"] for m in msgs}
    assert [s[1].get("current_count") for s in seen if s[0].endswith("c1/messages")] == [None, 30]
    conv_calls = [s for s in seen if s[0].endswith("/conversations")]
    assert len(conv_calls) == 2  # read once for conversations and messages, second call is the empty next page
    assert conv_calls[0][1]["since"] == 1793206800 and conv_calls[0][1]["until"] == 1793379599  # 29/10 → 30/10, GMT+7

    eng = sorted(t["pancake_statistics_customer_engagement"]["rows"], key=lambda r: r["record_date"])
    assert [(r["record_date"], r["inbox"], r["total"]) for r in eng] == [("2026-10-29", 1, 2), ("2026-10-30", 3, 5)]
    assert dict(t["pancake_statistics_customer_engagement"]["schema"])["record_date"] == "DATE"
    ue = t["pancake_statistics_user_engagement"]["rows"]
    assert sorted(r["start_range"] for r in ue) == ["2026-10-29", "2026-10-30"] and ue[0]["breakdown_period"] == "day"
    su = t["pancake_statistics_user"]["rows"]
    assert su == [{**su[0], "user_id": "u1", "user_name": "An", "user_fb_id": "99", "record_time": "2026-10-29T17:00:00+00:00",
                   "record_date": "2026-10-30", "hour_in_integer": 0, "inbox_count": 2}]
    nc = {r["record_date"]: r for r in t["pancake_statistics_new_customer"]["rows"]}
    assert nc["2026-10-29"]["new_customer_count"] == 1 and nc["2026-10-30"]["new_customer_count"] == 2
    assert nc["2026-10-30"]["phone_number_count"] == 1
    assert not any("generate_page_access_token" in s[0] for s in seen)  # tokens are only read, never regenerated

    # Later runs: only new messages of updated conversations (stops once older than the scanned window).
    seen.clear(); loads.clear()
    monkeypatch.setattr(runner, "_today", lambda: date(2026, 11, 2))
    api.post(f"/api/v1/pipeline/{p['id']}/run", json={})
    assert [s[1].get("current_count") for s in seen if s[0].endswith("c1/messages")] == [None]


def test_pancake_chat_renewed_page_token(monkeypatch):
    """A page token regenerated elsewhere mid-run: the new one is read from the page list and the call retried;
    a page whose token stays stale becomes a PageError (that page is skipped, not the whole type of data)."""
    import requests as rq
    from urllib.parse import urlparse
    from app.runner import pancake_chat as pch

    monkeypatch.setattr(pch, "MIN_INTERVAL", 0)
    tokens = {"p1": "old1", "p2": "old2"}
    lists = []
    def fake_get(url, params=None, timeout=None):
        path = urlparse(url).path
        if path == "/api/v1/pages":
            lists.append(dict(tokens))
            body = {"categorized": {"activated": [{"id": k, "name": k, "platform": "facebook",
                                                   "settings": {"page_access_token": v}} for k, v in tokens.items()]}}
        else:
            page = path.split("/pages/")[1].split("/")[0]
            current = "new1" if page == "p1" else "old2-but-rejected"
            body = {"success": True, "posts": [], "total": 0} if params["page_access_token"] == current else \
                {"success": False, "message": "access_token renewed please use new access_token"}
        class R:
            status_code = 200
            @staticmethod
            def json():
                return body
        return R()
    monkeypatch.setattr(rq, "get", fake_get)

    c = pch.Client("user-tok", log=lambda m: None)
    c.pages()
    tokens["p1"] = "new1"  # renewed in Pancake after the run started
    assert c.request("p1", "posts", {})["success"] and len(lists) == 2
    with pytest.raises(pch.PageError, match="renewed"):
        c.request("p2", "posts", {})


def test_pancake_chat_deleted_conversation_skipped(monkeypatch):
    """A conversation deleted/merged in Pancake after it was listed: only that conversation is skipped."""
    import requests as rq
    from urllib.parse import urlparse
    from app.runner import pancake_chat as pch

    monkeypatch.setattr(pch, "MIN_INTERVAL", 0)
    def fake_get(url, params=None, timeout=None):
        path = urlparse(url).path
        if path == "/api/v1/pages":
            body = {"categorized": {"activated": [{"id": "p1", "name": "P", "platform": "facebook",
                                                   "settings": {"page_access_token": "t"}}]}}
        elif "/conversations/gone/" in path:
            body = {"success": False, "message": "conversation_id not found"}
        else:
            body = {"success": True, "messages": [{"id": "m-" + path.split("/")[-2],
                                                   "inserted_at": "2026-08-02T01:00:00"}]}
        class R:
            status_code = 200
            @staticmethod
            def json():
                return body
        return R()
    monkeypatch.setattr(rq, "get", fake_get)

    logs = []
    c = pch.Client("user-tok", log=logs.append)
    c.pages()
    rows = list(pch._all_messages(c, "p1", [{"id": "a"}, {"id": "gone"}, {"id": "b"}], None))
    assert sorted(r["id"] for r in rows) == ["m-a", "m-b"]
    assert any("1 conversation(s) no longer in Pancake" in m for m in logs)


def test_pancake_chat_failing_conversation_skipped(monkeypatch):
    """A conversation answering HTTP 500 on every try: retried at the end, then skipped with a warning;
    a page where many conversations keep failing still fails (Pancake down)."""
    import requests as rq
    from urllib.parse import urlparse
    from app.runner import pancake_chat as pch

    monkeypatch.setattr(pch, "MIN_INTERVAL", 0)
    monkeypatch.setattr(pch.Client, "_sleep", lambda self, s: None)
    flaky = {"n": 0}
    def fake_get(url, params=None, timeout=None):
        path, status = urlparse(url).path, 200
        if path == "/api/v1/pages":
            body = {"categorized": {"activated": [{"id": "p1", "name": "P", "platform": "facebook",
                                                   "settings": {"page_access_token": "t"}}]}}
        elif "/conversations/bad" in path:
            body, status = {"message": "boom"}, 500
        elif "/conversations/flaky/" in path and flaky["n"] < 6:  # fails all 6 tries of the first pass only
            flaky["n"] += 1
            body, status = {"message": "boom"}, 500
        else:
            body = {"success": True, "messages": [{"id": "m-" + path.split("/")[-2],
                                                   "inserted_at": "2026-08-02T01:00:00"}]}
        class R:
            status_code = status
            @staticmethod
            def json():
                return body
        return R()
    monkeypatch.setattr(rq, "get", fake_get)
    logs = []
    c = pch.Client("user-tok", log=logs.append)
    rows = list(pch._all_messages(c, "p1", [{"id": "a"}, {"id": "bad"}, {"id": "flaky"}, {"id": "b"}], None))
    assert sorted(r["id"] for r in rows) == ["m-a", "m-b", "m-flaky"]
    assert any("WARNING 1 conversation(s) skipped" in m and "bad" in m for m in logs)
    monkeypatch.setattr(pch, "FAILING_MAX", 1)
    with pytest.raises(pch.PancakeChatError, match="Pancake looks down"):
        list(pch._all_messages(c, "p1", [{"id": "a"}, {"id": "bad1"}, {"id": "bad2"}], None))


def test_pancake_chat_busy_is_retried(monkeypatch):
    """HTTP 200 {"success": false, "message": "An error occurred. Please try again later."} is retried."""
    import requests as rq
    from urllib.parse import urlparse
    from app.runner import pancake_chat as pch

    monkeypatch.setattr(pch, "MIN_INTERVAL", 0)
    monkeypatch.setattr(pch.Client, "_sleep", lambda self, s: None)
    calls = {"n": 0}
    def fake_get(url, params=None, timeout=None):
        if urlparse(url).path == "/api/v1/pages":
            body = {"categorized": {"activated": [{"id": "p1", "name": "P", "platform": "facebook",
                                                   "settings": {"page_access_token": "t"}}]}}
        else:
            calls["n"] += 1
            body = ({"success": False, "message": "An error occurred. Please try again later."} if calls["n"] < 3
                    else {"success": True, "conversations": []})
        class R:
            status_code = 200
            @staticmethod
            def json():
                return body
        return R()
    monkeypatch.setattr(rq, "get", fake_get)
    logs = []
    c = pch.Client("user-tok", log=logs.append)
    assert list(pch.conversations(c, "p1", date(2026, 10, 1), date(2026, 10, 2))) == []
    assert calls["n"] == 3 and sum("retrying" in m for m in logs) == 2
    assert not pch.PancakeChatError("conversation_id not found", 200).retryable


@pytest.mark.parametrize("text,cron", [
    ("every 4 hour from 6 to 22", ["0 6-22/4 * * *"]),
    ("every day at 2:00, 7:15", ["0 2 * * *", "15 7 * * *"]),
    ("every day at hour 5, 17", ["0 5,17 * * *"]),
    ("every 30 minutes from 5 to 22", ["*/30 5-22 * * *"]),
    ("every 2 hours at minutes 30", ["30 */2 * * *"]),
    ("every hour from 11 to 15 at minutes 15", ["15 11-15 * * *"]),
    ("every Monday", ["0 0 * * 1"]),
])
def test_custom_schedule(text, cron):
    assert parse_custom(text) == cron


def test_next_run_uses_local_time():
    from datetime import datetime, timezone
    from app.schedule import next_run
    # 2026-10-30 02:33 UTC = 09:33 in Vietnam; "every day at 2:00, 7:15" next fires 02:00 VN on the 31st = 19:00 UTC on the 30th.
    base = datetime(2026, 10, 30, 2, 33, tzinfo=timezone.utc)
    assert next_run(["0 2 * * *", "15 7 * * *"], base) == datetime(2026, 10, 30, 19, 0, tzinfo=timezone.utc)


def test_custom_schedule_rejects_garbage():
    with pytest.raises(ScheduleError):
        parse_custom("every day at 25:00")


def test_queue_scheduler_limits_and_locks(api, monkeypatch):
    import threading
    import time as _time
    from datetime import datetime, timedelta, timezone
    from app import config, jobs, runner
    from app.models import Pipeline, PipelineRun
    from app.schedule import jitter

    monkeypatch.setattr(config, "MAX_RUNS_PER_SOURCE", 1)
    mk = lambda name, shop: api.post("/api/v1/datasource", json={"datasource_type_id": 38, "name": name,
                                                                 "config": {"shop_id": shop, "api_key": "k"}}).json()["data"]["datasource"]
    s1, s2 = mk("pos-q1", "1"), mk("pos-q2", "2")
    dst = api.post("/api/v1/datasource", json={"datasource_type_id": 1, "is_destination": True, "name": "BQ-q",
                                               "config": {"json_credentials": SA_KEY}}).json()["data"]["datasource"]
    def pipe(name, src):
        return api.post("/api/v1/pipeline", json={
            "name": name, "source_datasource_id": src["id"], "destination_datasource_id": dst["id"],
            "schedule_time": "custom", "custom_schedule": "every day at 2:00", "max_retry_attempts": 1,
            "source_config": {"data_to_extract": ["order"], "first_load_start_date": "2026-10-01"},
            "destination_config": {"destination_dataset": "dp_q_dwh"}}).json()["data"]
    a, b, c = pipe("q_a", s1), pipe("q_b", s1), pipe("q_c", s2)

    # Nothing is scheduled until switched on; on, the first run is the next 2:00 (local) plus the jitter.
    assert jobs.schedule_tick() == []
    on = api.post(f"/api/v1/pipeline/{a['id']}/schedule", json={"enabled": True}).json()["data"]
    nxt = datetime.fromisoformat(on["next_run"])
    assert on["schedule_enabled"] and nxt.astimezone(timezone(timedelta(hours=7))).hour == 2
    assert (nxt.minute * 60 + nxt.second) == jitter(a["id"]).total_seconds()
    for x in (b, c):
        api.post(f"/api/v1/pipeline/{x['id']}/schedule", json={"enabled": True})

    # Time comes: one queued run each; ticking again queues nothing more.
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        for x in (a, b, c):
            db.get(Pipeline, x["id"]).next_run = now - timedelta(seconds=5)
        db.commit()
    queued = jobs.schedule_tick(now)
    assert len(queued) == 3 and jobs.schedule_tick(now) == []
    assert api.post(f"/api/v1/pipeline/{a['id']}/run", json={}).status_code == 409  # already queued

    # Still queued when the next slot comes: that slot is skipped, not piled up.
    with SessionLocal() as db:
        db.get(Pipeline, a["id"]).next_run = now - timedelta(seconds=1)
        db.commit()
    jobs.schedule_tick(now)
    with SessionLocal() as db:
        skipped = db.scalars(select(PipelineRun).where(PipelineRun.pipeline_id == a["id"], PipelineRun.status == "skipped")).all()
        assert len(skipped) == 1 and "still running" in skipped[0].error_message

    # Claims: oldest first, at most MAX_RUNS_PER_SOURCE per source (a and b share s1).
    first = jobs.claim("w1")
    second = jobs.claim("w1")
    assert jobs.claim("w1") is None
    with SessionLocal() as db:
        got = {db.get(PipelineRun, first).pipeline_id, db.get(PipelineRun, second).pipeline_id}
    assert got == {a["id"], c["id"]}

    # A worker that dies: its run fails after the heartbeat timeout, a scheduled run is retried later,
    # and the source slot it held frees up for b.
    with SessionLocal() as db:
        r = db.get(PipelineRun, first)
        r.heartbeat_at = now - timedelta(seconds=config.HEARTBEAT_TIMEOUT_SECONDS + 5)
        db.commit()
    jobs.reap_lost_runs()
    with SessionLocal() as db:
        lost = db.get(PipelineRun, first)
        assert lost.status == "failed" and "worker" in lost.error_message
        retry = db.scalars(select(PipelineRun).where(PipelineRun.pipeline_id == a["id"], PipelineRun.status == "queued")).one()
        assert retry.attempt == 2 and jobs._aware(retry.not_before) > now
    third = jobs.claim("w1")
    with SessionLocal() as db:
        assert db.get(PipelineRun, third).pipeline_id == b["id"]
    assert jobs.claim("w1") is None  # the retry waits for its delay

    # A permanent error (bad key) is not retried; a manual run is never retried on its own.
    with SessionLocal() as db:
        for rid, msg, kind in ((third, "shop 1: Invalid api_key — check the Shop ID and API Key", "scheduled"),
                               (second, "boom", "manual")):
            r = db.get(PipelineRun, rid)
            r.status, r.error_message, r.run_type = "failed", msg, kind
            db.commit()
            assert jobs.maybe_retry(db, db.get(Pipeline, r.pipeline_id), r) is None

    # Two runs writing the same BigQuery table take turns.
    order = []
    def load(run_id, hold):
        with jobs.table_lock("bigquery:1:dp_q_dwh.order", run_id, poll=0.05):
            order.append(("in", run_id))
            _time.sleep(hold)
            order.append(("out", run_id))
    with SessionLocal() as db:  # both holders must be running for their lock to count
        for rid in (second, third):
            db.get(PipelineRun, rid).status = "running"
        db.commit()
    t1 = threading.Thread(target=load, args=(second, 0.3)); t1.start(); _time.sleep(0.05)
    t2 = threading.Thread(target=load, args=(third, 0))
    t2.start(); t1.join(); t2.join()
    assert order == [("in", second), ("out", second), ("in", third), ("out", third)]

    # Terminate cancels a queued run too.
    assert api.post(f"/api/v1/pipeline/{a['id']}/terminate").status_code == 200
    with SessionLocal() as db:
        assert db.scalars(select(PipelineRun).where(PipelineRun.pipeline_id == a["id"], PipelineRun.status == "queued")).all() == []

    # Switching the schedule off clears the next run.
    off = api.post(f"/api/v1/pipeline/{a['id']}/schedule", json={"enabled": False}).json()["data"]
    assert off["schedule_enabled"] is False and off["next_run"] is None


def test_postgres_types_and_values():
    from datetime import date, datetime, timezone
    from decimal import Decimal
    from app.runner import rdbms as rd
    col = lambda typname, cat="N", p=None, s=None: {"typname": typname, "category": cat, "precision": p, "scale": s}
    assert rd.bq_type(col("int8")) == "INT64" and rd.bq_type(col("float8")) == "FLOAT64"
    assert rd.bq_type(col("numeric", p=12, s=2)) == "NUMERIC" and rd.bq_type(col("numeric")) == "BIGNUMERIC"
    assert rd.bq_type(col("timestamp", "D")) == "DATETIME" and rd.bq_type(col("timestamptz", "D")) == "TIMESTAMP"
    assert rd.bq_type(col("jsonb", "U")) == "STRING" and rd.bq_type(col("_int4", "A")) == "STRING"
    assert rd.bq_type(col("bool", "B")) == "BOOL" and rd.bq_type(col("date", "D")) == "DATE" and rd.bq_type(col("bytea", "U")) == "BYTES"
    assert rd.to_json(Decimal("12.50")) == "12.50" and rd.to_json(date(2026, 11, 1)) == "2026-11-01"
    assert rd.to_json(datetime(2026, 11, 1, 3, 4, 5, tzinfo=timezone.utc)) == "2026-11-01 03:04:05+00:00"
    assert rd.to_json({"a": [1]}) == '{"a": [1]}' and rd.to_json(b"\x00\x01") == "AAE="
    assert rd.bq_name("Mã đơn") == "M____n" and rd.bq_name("1st") == "_1st"
    cols = [{"name": "id"}, {"name": "write_date"}]
    assert rd.watermark_column(cols, None) == "write_date" and rd.watermark_column(cols, "id") == "id"


def test_postgres_to_bigquery_run(api, monkeypatch):
    from datetime import date, datetime
    from app import runner
    from app.runner import rdbms as rd

    src = api.post("/api/v1/datasource", json={"datasource_type_id": 2, "name": "crm-pg", "config": {
        "host": "db.local", "port": "5432", "username": "reader", "password": "pw", "database": "crm"}}).json()["data"]["datasource"]
    dst = api.post("/api/v1/datasource", json={"datasource_type_id": 1, "is_destination": True, "name": "BQ-pg",
                                               "config": {"json_credentials": SA_KEY}}).json()["data"]["datasource"]
    body = {"name": "crm_pg", "source_datasource_id": src["id"], "destination_datasource_id": dst["id"],
            "table_name": "orders,ghost", "load_strategy": "merge", "key_fields": "", "max_fields": "",
            "source_config": {"catalog": "sales", "extract_mode": "incremental"},
            "destination_config": {"destination_dataset": "dp_crm_dwh"}}
    p = api.post("/api/v1/pipeline", json=body).json()["data"]
    assert [n["id"] for n in api.get(f"/api/v1/pipeline/{p['id']}/run-logs/latest").json()["data"]["graph"]["nodes"]] == [
        "start", "check_connection", "orders.check_table_state", "orders.extract_data", "orders.load_data_orders",
        "ghost.check_table_state", "ghost.extract_data", "ghost.load_data_ghost", "end"]

    # Incremental + Overwrite would drop every row not changed since the last run: refused up front.
    r = api.put(f"/api/v1/pipeline/{p['id']}", json={**body, "load_strategy": "overwrite"})
    assert api.post(f"/api/v1/pipeline/{p['id']}/run", json={}).json()["message"].count("Overwrite") == 1
    api.put(f"/api/v1/pipeline/{p['id']}", json=body)

    rows = [{"id": 1, "total": __import__("decimal").Decimal("10.50"), "updated_at": datetime(2026, 11, 1, 8, 0), "Ghi chú": "a"},
            {"id": 2, "total": None, "updated_at": datetime(2026, 11, 1, 9, 30), "Ghi chú": None}]
    queries = []
    class Conn:
        def close(self):
            pass
    monkeypatch.setattr(rd, "connect", lambda src, timeout=15: Conn())
    monkeypatch.setattr(rd, "_all", lambda conn, sql, params=(): [("16.4",)])
    def columns(conn, schema, table):
        assert schema == "sales"
        if table == "ghost":
            return []
        return [{"name": "id", "pg_type": "bigint", "typname": "int8", "category": "N", "precision": 64, "scale": 0},
                {"name": "total", "pg_type": "numeric(12,2)", "typname": "numeric", "category": "N", "precision": 12, "scale": 2},
                {"name": "updated_at", "pg_type": "timestamp", "typname": "timestamp", "category": "D", "precision": None, "scale": None},
                {"name": "Ghi chú", "pg_type": "text", "typname": "text", "category": "S", "precision": None, "scale": None}]
    monkeypatch.setattr(rd, "columns", columns)
    monkeypatch.setattr(rd, "primary_key", lambda conn, schema, table: ["id"])
    def stream(conn, schema, table, cols, where, params):
        queries.append((table, list(where), list(params)))
        yield from rows
    monkeypatch.setattr(rd, "stream", stream)
    loads = []
    class FakeLoader:
        def __init__(self, raw, project, location, log=print):
            self.log = log
        def load(self, **kw):
            with open(kw["path"], encoding="utf-8") as f:
                kw["rows"] = [json.loads(line) for line in f]
            loads.append(kw)
            return kw["count"]
    monkeypatch.setattr(runner, "Loader", FakeLoader)
    monkeypatch.setattr(runner, "start", lambda rid, conf: runner.execute(rid, conf))

    # First run: whole table (no watermark yet), merged on the primary key; the missing table fails alone.
    assert api.post(f"/api/v1/pipeline/{p['id']}/run", json={}).status_code == 200
    latest = api.get(f"/api/v1/pipeline/{p['id']}/run-logs/latest").json()["data"]
    tasks = {t["task_id"]: t for t in latest["tasks"]}
    assert latest["status"] == "failed" and tasks["check_connection"]["status"] == "success"
    assert tasks["orders.load_data_orders"]["status"] == "success" and tasks["orders.load_data_orders"]["rows"] == 2
    assert tasks["ghost.check_table_state"]["status"] == "failed" and "not found" in tasks["ghost.check_table_state"]["error_message"]
    assert tasks["ghost.extract_data"]["status"] == "upstream_failed"
    assert queries == [("orders", [], [])]
    load = loads[0]
    assert load["table"] == "orders" and load["merge"] and not load["append"] and load["accounts"] == [str(src["id"])]
    schema = dict(load["schema"])
    assert schema["id"] == "INT64" and schema["total"] == "NUMERIC" and schema["updated_at"] == "DATETIME" and schema["Ghi_ch_"] == "STRING"
    assert load["rows"][0]["total"] == "10.50" and load["rows"][0]["updated_at"] == "2026-11-01 08:00:00"
    assert load["rows"][0]["_row_key"] != load["rows"][1]["_row_key"]
    assert api.get(f"/api/v1/pipeline/{p['id']}").json()["data"]["status"] == "failed"

    # Next run: only rows at or past the saved watermark.
    queries.clear(); loads.clear()
    api.put(f"/api/v1/pipeline/{p['id']}", json={**body, "table_name": "orders"})
    api.post(f"/api/v1/pipeline/{p['id']}/run", json={})
    assert queries == [("orders", ['"updated_at" >= %s'], ["2026-11-01 09:30:00"])]
    assert api.get(f"/api/v1/pipeline/{p['id']}/run-logs/latest").json()["data"]["status"] == "success"

    # Partial reload re-reads the chosen days and merges; full reload reads everything and replaces.
    queries.clear(); loads.clear()
    api.post(f"/api/v1/pipeline/{p['id']}/run", json={"mode": "partial_reload", "start_date": "2026-10-01", "end_date": "2026-10-31"})
    assert queries == [("orders", ['"updated_at" >= %s AND "updated_at" < %s'], ["2026-10-01", "2026-11-01"])] and loads[0]["merge"]
    queries.clear(); loads.clear()
    api.post(f"/api/v1/pipeline/{p['id']}/run", json={"mode": "full_reload"})
    assert queries == [("orders", [], [])] and not loads[0]["merge"] and not loads[0]["append"]

    # Full extract + Append adds every run; the user's where clause is kept (with % escaped for the driver).
    queries.clear(); loads.clear()
    api.put(f"/api/v1/pipeline/{p['id']}", json={**body, "table_name": "orders", "load_strategy": "append",
                                                  "source_config": {"catalog": "sales", "extract_mode": "full",
                                                                    "additional_where_clause": "status LIKE 'done%'"}})
    api.post(f"/api/v1/pipeline/{p['id']}/run", json={})
    assert queries == [("orders", ["status LIKE 'done%%'"], [])] and loads[0]["append"]


def test_vietful_to_bigquery_run(api, monkeypatch):
    from datetime import date
    from urllib.parse import urlparse
    import requests as rq
    from app import runner
    from app.runner import vietful as vf

    import base64
    tok = "h." + base64.urlsafe_b64encode(json.dumps({"pid": 89, "cid": 1186}).encode()).decode().rstrip("=") + ".sig"
    logins, seen = [], []
    def fake_post(url, data=None, timeout=None):
        logins.append(url)
        ok = data["client_secret"] == "s-good"
        class R:
            status_code = 200 if ok else 401
            @staticmethod
            def json():
                return {"access_token": tok, "expires_in": 86400} if ok else {"error": "unauthorized_client",
                                                                                 "error_description": "Invalid client secret"}
        return R()

    def fake_get(url, params=None, headers=None, timeout=None):
        path = urlparse(url).path.removeprefix("/api/v1/")
        params = dict(params or {})
        seen.append((path, params))
        assert headers["Authorization"] == f"Bearer {tok}"
        page = params.get("PageIndex", 0)
        paged = lambda items, total=1: {"pageIndex": page, "totalPages": total, "totalCount": len(items), "items": items}
        if path == "Warehouses":
            body = [{"code": "KQ7", "name": "Kho Q7"}]
        elif path == "ors":
            body = paged([{"orId": 10 + page, "partnerORCode": f"P{page}", "codAmount": 150000, "isHold": False,
                           "createdDate": "2026-10-29T10:20:30.1234567", "details": [{"partnerSKU": "A", "qty": 1}]}], 2)
        elif path == "ors/finances":
            body = [{"orId": int(i), "totalAmount": 99.5, "orFinanceDetails": []} for i in params["ORIds"].split(",")]
        elif path == "Products":
            body = [{"productId": 1, "partnerSKU": "A", "productName": "Áo", "units": ["PCS"]}]
        elif path == "Products/inventories":
            body = paged([{"warehouseCode": "KQ7", "partnerSKU": "A", "sku": "A1", "unitCode": "PCS",
                           "conditionTypeCode": "NEW", "physicalQty": 5, "lastUpdatedDate": "2026-10-30T01:00:00Z"}])
        else:
            raise AssertionError(path)
        class R:
            status_code = 200
            @staticmethod
            def json():
                return body
        return R()
    monkeypatch.setattr(rq, "post", fake_post)
    monkeypatch.setattr(rq, "get", fake_get)

    assert vf.snake("partnerORCode") == "partner_or_code" and vf.snake("partnerSKU") == "partner_sku" and vf.snake("irId") == "ir_id"
    t = api.get("/api/v1/datasource/type/60").json()["data"]["datasource_type"]
    assert t["can_test_connection"]
    cfg = {"realm": "lyb", "client_id": "ext-lyb", "client_secret": "bad"}
    r = api.post("/api/v1/datasource/test-connection", json={"datasource_type_id": 60, "config": cfg}).json()["data"]
    assert not r["success"] and "Client Secret" in r["message"]
    r = api.post("/api/v1/datasource/test-connection", json={"datasource_type_id": 60, "config": {**cfg, "client_secret": "s-good"}}).json()["data"]
    assert r["success"] and "KQ7" in r["message"] and "partner id 89" in r["message"]
    assert logins[-1].endswith("/auth/realms/lyb/protocol/openid-connect/token")

    src = api.post("/api/v1/datasource", json={"datasource_type_id": 60, "name": "lyb-vf",
                                               "config": {**cfg, "client_secret": "s-good"}}).json()["data"]["datasource"]
    assert src["config"]["client_secret"] == "**********"
    dst = api.post("/api/v1/datasource", json={"datasource_type_id": 1, "is_destination": True, "name": "BQ-vf",
                                               "config": {"json_credentials": SA_KEY}}).json()["data"]["datasource"]
    body = {"name": "lyb_vf", "source_datasource_id": src["id"], "destination_datasource_id": dst["id"],
            "source_config": {"data_to_extract": ["outbound_request_finance", "product", "product_inventory"],
                              "first_load_start_date": "2026-09-01", "product_inventory_granularity": "day"},
            "destination_config": {"destination_dataset": "dp_vf_dwh"}}
    p = api.post("/api/v1/pipeline", json=body).json()["data"]
    assert "Outbound Request" in api.post(f"/api/v1/pipeline/{p['id']}/run", json={}).json()["message"]
    body["source_config"]["data_to_extract"].append("outbound_request")
    api.put(f"/api/v1/pipeline/{p['id']}", json=body)

    loads = []
    class FakeLoader:
        def __init__(self, raw, project, location, log=print):
            self.log = log
        def load(self, **kw):
            with open(kw["path"], encoding="utf-8") as f:
                kw["rows"] = [json.loads(line) for line in f]
            loads.append(kw)
            return kw["count"]
    monkeypatch.setattr(runner, "Loader", FakeLoader)
    monkeypatch.setattr(runner, "_today", lambda: date(2026, 10, 30))
    monkeypatch.setattr(vf, "today", lambda: date(2026, 10, 30))
    monkeypatch.setattr(runner, "start", lambda rid, conf: runner.execute(rid, conf))

    assert api.post(f"/api/v1/pipeline/{p['id']}/run", json={}).status_code == 200
    latest = api.get(f"/api/v1/pipeline/{p['id']}/run-logs/latest").json()["data"]
    assert latest["status"] == "success", latest

    # Outbound requests: searched by update date in ≤30-day chunks, fetched once even though finance comes first.
    ors = [s[1] for s in seen if s[0] == "ors"]
    assert [(o["FromDate"], o["ToDate"], o["PageIndex"]) for o in ors] == [
        ("2026-09-01", "2026-09-30", 0), ("2026-09-01", "2026-09-30", 1), ("2026-09-30", "2026-10-29", 0),
        ("2026-09-30", "2026-10-29", 1), ("2026-10-29", "2026-10-31", 0), ("2026-10-29", "2026-10-31", 1)]
    assert ors[0]["SearchDateOption"] == 2 and ors[0]["WithProduct"] == "true"
    by = {l["table"]: l for l in loads}
    orl = by["outbound_request"]
    assert orl["merge"] and len(orl["rows"]) == 2  # the overlapping day is read twice and kept once
    schema = dict(orl["schema"])
    assert schema["or_id"] == "INT64" and schema["partner_or_code"] == "STRING" and schema["is_hold"] == "BOOL"
    assert schema["created_date"] == "DATETIME" and json.loads(orl["rows"][0]["details"]) == [{"partnerSKU": "A", "qty": 1}]
    assert [s[1]["ORIds"] for s in seen if s[0] == "ors/finances"] == ["10,11"]
    assert {r["or_id"] for r in by["outbound_request_finance"]["rows"]} == {10, 11}
    inv = by["product_inventory"]
    assert inv["merge"] and inv["partition_field"] == "date_record" and inv["rows"][0]["date_record"] == "2026-10-30"
    assert dict(inv["schema"])["date_record"] == "DATE" and dict(inv["schema"])["last_updated_date"] == "TIMESTAMP"
    assert by["product"]["merge"] is False and by["product"]["rows"][0]["partner_sku"] == "A"
    assert {l["accounts"][0] for l in loads} == {"lyb:ext-lyb"}
    # Several VietFul accounts can share a dataset: every row says which one it came from.
    assert {(r["name_account"], r["partner_id"]) for l in loads for r in l["rows"]} == {("lyb-vf", "89")}
    assert dict(orl["schema"])["partner_id"] == "STRING"

    # Full reload replaces snapshots but keeps the daily inventory history (merged on date_record).
    loads.clear()
    api.post(f"/api/v1/pipeline/{p['id']}/run", json={"mode": "full_reload"})
    by = {l["table"]: l for l in loads}
    assert by["product_inventory"]["merge"] and not by["outbound_request"]["merge"]


def test_cast_trims_dotnet_fractions():
    from app.runner.bigquery_load import _cast
    assert _cast("2026-10-29T10:20:30.1234567", "DATETIME") == "2026-10-29T10:20:30.123456"
    assert _cast("2026-10-29T10:20:30.1234567+07:00", "TIMESTAMP") == "2026-10-29T10:20:30.123456+07:00"


def test_tiktok_shop_sign():
    from app.runner import tiktok_shop as tts
    import hashlib, hmac
    q = {"app_key": "k", "timestamp": 1700000000, "shop_cipher": "C1", "page_size": 100, "sign": "x", "access_token": "t"}
    base = "/order/202309/orders/search" + "app_keykpage_size100shop_cipherC1timestamp1700000000" + '{"a":1}'
    expected = hmac.new(b"sec", f"sec{base}sec".encode(), hashlib.sha256).hexdigest()
    assert tts.sign("sec", "/order/202309/orders/search", q, '{"a":1}') == expected


def test_tiktok_shop_oauth_and_run(api, monkeypatch):
    from datetime import date, datetime, timezone
    from urllib.parse import urlparse, parse_qs
    import requests as rq
    from app import config, runner
    from app.runner import tiktok_shop as tts

    for k in ("TIKTOK_SHOP_APP_KEY", "TIKTOK_SHOP_APP_SECRET", "TIKTOK_SHOP_SERVICE_ID"):
        monkeypatch.setattr(config, k, "")
    ds = api.post("/api/v1/datasource", json={"datasource_type_id": 8, "name": "lyb-tts", "config": {}}).json()["data"]["datasource"]
    assert api.get(f"/api/v1/datasource/{ds['id']}/oauth/authorize-url").status_code == 501  # no app anywhere
    monkeypatch.setattr(config, "TIKTOK_SHOP_APP_KEY", "appk")
    monkeypatch.setattr(config, "TIKTOK_SHOP_APP_SECRET", "apps")
    monkeypatch.setattr(config, "TIKTOK_SHOP_SERVICE_ID", "svc1")
    url = api.get(f"/api/v1/datasource/{ds['id']}/oauth/authorize-url").json()["data"]["url"]
    q = parse_qs(urlparse(url).query)
    assert url.startswith("https://services.tiktokshop.com/open/authorize?") and q["service_id"] == ["svc1"]

    now = int(datetime.now(timezone.utc).timestamp())
    tokens = {"n": 0}
    calls = []

    def tok(expire_access):
        tokens["n"] += 1
        n = tokens["n"]
        return {"access_token": f"act{n}", "refresh_token": f"rft{n}", "access_token_expire_in": expire_access,
                "refresh_token_expire_in": now + 300 * 86400, "open_id": "o1", "seller_name": "LYB Seller"}

    def fake_request(method, url, params=None, data=None, headers=None, timeout=None):
        u = urlparse(url)
        params = dict(params or {})
        body = json.loads(data) if data else None
        calls.append((method, u.path, params, body, (headers or {}).get("x-tts-access-token")))
        if u.netloc == "auth.tiktok-shops.com":
            assert params["app_key"] == "appk" and params["app_secret"] == "apps"
            if u.path == "/api/v2/token/get":
                assert params == {"app_key": "appk", "app_secret": "apps", "auth_code": "code1", "grant_type": "authorized_code"}
                payload = {"code": 0, "data": tok(now + 3600)}  # expires within a day: the run refreshes first
            else:
                assert params["grant_type"] == "refresh_token" and params["refresh_token"] == "rft1"
                payload = {"code": 0, "data": tok(now + 7 * 86400)}
        else:
            assert params["app_key"] == "appk" and len(params["sign"]) == 64
            assert params["sign"] == tts.sign("apps", u.path, params, data.decode() if data else "")
            p = u.path
            if p == "/authorization/202309/shops":
                payload = {"code": 0, "data": {"shops": [{"id": "7001", "name": "LYB Official", "region": "VN",
                                                          "cipher": "ROW_c1", "code": "VNLYB"}]}}
            elif p == "/order/202309/orders/search":
                assert params["shop_cipher"] == "ROW_c1" and params["page_size"] == 100 and params["sort_field"] == "update_time"
                first = "page_token" not in params
                orders = [{"id": "5771", "create_time": 1793000000, "update_time": 1793100000, "status": "COMPLETED",
                           "payment": {"total_amount": "150000"}, "line_items": [{"sku_id": "s1"}]}] if first else [
                          {"id": "5772", "create_time": 1793000500, "update_time": 1793100500, "status": "AWAITING_SHIPMENT",
                           "is_cod": True}]
                payload = {"code": 0, "data": {"orders": orders, "next_page_token": "p2" if first else "", "total_count": 2}}
            elif p == "/finance/202309/statements":
                assert params["sort_field"] == "statement_time"
                payload = {"code": 0, "data": {"statements": [{"id": "st9", "statement_time": 1793200000, "payment_status": "PAID"}]}}
            elif p == "/finance/202501/statements/st9/statement_transactions":
                payload = {"code": 0, "data": {"transactions": [{"id": "tx1", "type": "ORDER", "order_id": "5771",
                                                                 "settlement_amount": "120000.5", "fee_tax_breakdown": {"fee": "1"}}]}}
            elif p == "/product/202309/categories":
                payload = {"code": 0, "data": {"categories": [{"id": "c1", "parent_id": "0", "local_name": "Áo", "is_leaf": True}]}}
            else:
                raise AssertionError(p)

        class R:
            status_code = 200

            @staticmethod
            def json():
                return payload
        return R()
    monkeypatch.setattr(rq, "request", fake_request)
    monkeypatch.setattr(rq, "get", lambda url, params=None, timeout=None: fake_request("GET", url, params))

    r = api.get("/api/v1/oauth/callback/tiktok_shop", params={"code": "code1", "state": q["state"][0]}, follow_redirects=False)
    assert r.status_code in (302, 307) and "authorized=1" in r.headers["location"]
    d = api.get(f"/api/v1/datasource/{ds['id']}").json()["data"]["datasource"]
    assert d["is_authorized"] and d["config"]["tiktok_shops"][0]["name"] == "LYB Official"
    assert d["config"].get("access_token") in (None, "**********")

    dst = api.post("/api/v1/datasource", json={"datasource_type_id": 1, "is_destination": True, "name": "BQ-tts",
                                               "config": {"json_credentials": SA_KEY}}).json()["data"]["datasource"]
    body = {"name": "lyb_tts", "source_datasource_id": ds["id"], "destination_datasource_id": dst["id"],
            "source_config": {"data_to_extract": ["order", "statement_transaction_order", "product_category"],
                              "first_load_start_date": "2026-10-01"},
            "destination_config": {"destination_dataset": "dp_tts_dwh"}}
    p = api.post("/api/v1/pipeline", json=body).json()["data"]
    loads = []

    class FakeLoader:
        def __init__(self, raw, project, location, log=print):
            self.log = log

        def load(self, **kw):
            with open(kw["path"], encoding="utf-8") as f:
                kw["rows"] = [json.loads(line) for line in f]
            loads.append(kw)
            return kw["count"]
    monkeypatch.setattr(runner, "Loader", FakeLoader)
    monkeypatch.setattr(runner, "_today", lambda: date(2026, 10, 30))
    monkeypatch.setattr(runner, "start", lambda rid, conf: runner.execute(rid, conf))
    calls.clear()
    assert api.post(f"/api/v1/pipeline/{p['id']}/run", json={}).status_code == 200
    latest = api.get(f"/api/v1/pipeline/{p['id']}/run-logs/latest").json()["data"]
    assert latest["status"] == "success", latest

    # The token expired within a day: refreshed before any API call, then used (and stored) for the run.
    assert calls[0][1] == "/api/v2/token/refresh" and {c[4] for c in calls[1:]} == {"act2"}
    with runner.SessionLocal() as s:
        from app.models import Datasource
        src = s.get(Datasource, ds["id"])
        assert runner.decrypt_secrets(src.secrets_enc)["refresh_token"] == "rft2"
    orders = [c for c in calls if c[1] == "/order/202309/orders/search"]
    assert orders[0][3] == {"update_time_ge": 1790787600, "update_time_lt": 1793379600}  # 01/10 → end of 30/10, GMT+7
    assert orders[1][2]["page_token"] == "p2"
    by = {l["table"]: l for l in loads}
    o = by["order"]
    assert o["merge"] and len(o["rows"]) == 2 and o["accounts"] == ["7001"]
    schema = dict(o["schema"])
    assert schema["id"] == "STRING" and schema["create_time"] == "TIMESTAMP" and schema["is_cod"] == "BOOL"
    assert o["rows"][0]["create_time"] == "2026-10-26T07:33:20+00:00" and json.loads(o["rows"][0]["payment"]) == {"total_amount": "150000"}
    assert {r["name_shop"] for l in loads for r in l["rows"]} == {"LYB Official"}
    tx = by["statement_transaction_order"]["rows"][0]
    assert tx["statement_id"] == "st9" and tx["settlement_amount"] == 120000.5 and tx["statement_payment_status"] == "PAID"
    assert by["product_category"]["merge"] is False


def test_tiktok_shop_own_app_per_data_source(api, monkeypatch):
    """An in-house app only accepts its own shop: each shop's data source can carry its own app."""
    from urllib.parse import urlparse, parse_qs
    import requests as rq
    from app import config
    from app.routers import datasource as dsr
    monkeypatch.setattr(config, "TIKTOK_SHOP_APP_KEY", "envkey")
    monkeypatch.setattr(config, "TIKTOK_SHOP_APP_SECRET", "envsecret")
    monkeypatch.setattr(config, "TIKTOK_SHOP_SERVICE_ID", "envsvc")

    own = api.post("/api/v1/datasource", json={"datasource_type_id": 8, "name": "lyb-own-app", "config": {
        "app_key": "lybkey", "app_secret": "lybsecret", "service_id": "lybsvc"}}).json()["data"]["datasource"]
    assert own["config"]["app_secret"] == "**********" and own["config"]["app_key"] == "lybkey"
    q = parse_qs(urlparse(api.get(f"/api/v1/datasource/{own['id']}/oauth/authorize-url").json()["data"]["url"]).query)
    assert q["service_id"] == ["lybsvc"]
    default = api.post("/api/v1/datasource", json={"datasource_type_id": 8, "name": "chaching-env-app", "config": {}}).json()["data"]["datasource"]
    q2 = parse_qs(urlparse(api.get(f"/api/v1/datasource/{default['id']}/oauth/authorize-url").json()["data"]["url"]).query)
    assert q2["service_id"] == ["envsvc"]

    # App Key without its secret: not usable, said so instead of falling back to another shop's app.
    half = api.post("/api/v1/datasource", json={"datasource_type_id": 8, "name": "half", "config": {"app_key": "k2"}}).json()["data"]["datasource"]
    assert api.get(f"/api/v1/datasource/{half['id']}/oauth/authorize-url").status_code == 501

    seen = []
    def fake_get(url, params=None, timeout=None):
        seen.append((urlparse(url).path, dict(params or {})))
        class R:
            status_code = 200
            @staticmethod
            def json():
                return {"code": 0, "data": {"access_token": "a", "refresh_token": "r", "refresh_token_expire_in": 4102444800}}
        return R()
    def fake_request(method, url, params=None, data=None, headers=None, timeout=None):
        seen.append((urlparse(url).path, dict(params or {})))
        class R:
            status_code = 200
            @staticmethod
            def json():
                return {"code": 0, "data": {"shops": [{"id": "9", "name": "LYB", "cipher": "c9"}]}}
        return R()
    monkeypatch.setattr(rq, "get", fake_get)
    monkeypatch.setattr(rq, "request", fake_request)
    api.get("/api/v1/oauth/callback/tiktok_shop", params={"code": "x", "state": q["state"][0]}, follow_redirects=False)
    token = next(p for path, p in seen if path == "/api/v2/token/get")
    assert token["app_key"] == "lybkey" and token["app_secret"] == "lybsecret"
    assert next(p for path, p in seen if path == "/authorization/202309/shops")["app_key"] == "lybkey"
    assert api.get(f"/api/v1/datasource/{own['id']}").json()["data"]["datasource"]["is_authorized"]

    # Changing the app drops the authorization: the tokens belong to the old app.
    api.put(f"/api/v1/datasource/{own['id']}", json={"name": "lyb-own-app", "config": {
        "app_key": "other", "app_secret": "**********", "service_id": "lybsvc"}})
    assert api.get(f"/api/v1/datasource/{own['id']}").json()["data"]["datasource"]["is_authorized"] is False


def test_tiktok_shop_affiliate_orders():
    from datetime import date, timedelta
    from app.runner import tiktok_shop as tts

    class FakeClient:
        def __init__(self):
            self.windows = []

        def pages(self, path, key, cipher, query, body, method, page_size):
            assert path == "/affiliate_seller/202410/orders/search" and key == "orders" and method == "POST"
            self.windows.append((body["create_time_ge"], body["create_time_lt"]))
            if len(self.windows) > 1:
                return []
            return [{"id": "5771", "create_time": 1793000000, "delivery_time": 1793100000, "skus": [
                {"sku_id": "s1", "product_id": "p1", "creator_username": "kol_a", "content_type": "LIVE",
                 "content_id": "live9", "quantity": 2, "price": {"amount": "150000", "currency": "VND"},
                 "commission_rate": "1550", "partner_commission_rate": "", "settlement_status": "PENDING",
                 "estimated_paid_commission": {"amount": "23250", "currency": "VND"}},
                {"sku_id": "s2", "product_id": "p2", "content_type": "VIDEO", "commission_rate": "1000",
                 "price": {"amount": "99000", "currency": "VND"}}]}]

    c = FakeClient()
    rows = tts.extract(c, "ROW_c1", "affiliate_order", date(2026, 11, 3), date(2026, 11, 3), False)
    # The last 60 days are read again, in searches of at most 89 days.
    assert c.windows[0][0] == tts._unix(date(2026, 11, 3) - timedelta(days=60))
    assert c.windows[-1][1] == tts._unix(date(2026, 11, 4))
    assert all(lt - ge <= 89 * 86400 + 3600 for ge, lt in c.windows)
    assert [r["sku_id"] for r in rows] == ["s1", "s2"] and {r["order_id"] for r in rows} == {"5771"}
    r = rows[0]
    assert r["create_time"] == "2026-10-26T07:33:20+00:00" and r["content_type"] == "LIVE"
    assert r["price"] == 150000.0 and r["price_currency"] == "VND" and r["estimated_paid_commission"] == 23250.0
    assert r["commission_rate"] == 15.5 and r["partner_commission_rate"] is None and rows[1]["commission_rate"] == 10.0
    assert tts.key_columns("affiliate_order", {}) == ["order_id", "sku_id"]


def test_tiktok_shop_millisecond_times():
    from app.runner import tiktok_shop as tts
    r = tts.flatten({"create_time": 1793000000, "recommended_shipping_time": 1788541199000, "rts_time": 0,
                     "far_time": 99999999999})
    assert r["create_time"] == "2026-10-26T07:33:20+00:00"
    assert r["recommended_shipping_time"] == "2026-09-04T16:59:59+00:00"
    assert r["rts_time"] is None and r["far_time"].startswith("5138-")


# ---------- TikTok Ads ----------
import requests as _rq_tt
from datetime import date
from urllib.parse import parse_qs, urlparse
from app.runner import tiktok_ads as tta


def _resp(body, status=200):
    class R:
        status_code = status
        @staticmethod
        def json():
            return body
    return R()


def _fake_tiktok_ads(seen):
    def fake_post(url, json=None, timeout=None):
        assert urlparse(url).path == "/open_api/v1.3/oauth2/access_token/"
        assert json == {"app_id": "app-1", "secret": "sec-1", "auth_code": "ac-1"}
        return _resp({"code": 0, "message": "OK", "data": {"access_token": "tt-long", "advertiser_ids": ["701", "702"],
                                                           "scope": [4, 5]}})

    def fake_get(url, params=None, headers=None, timeout=None):
        path = urlparse(url).path.removeprefix("/open_api/v1.3/").strip("/")
        p = dict(params or {})
        seen.append((path, p))
        assert headers == {"Access-Token": "tt-long"}
        if path == "oauth2/advertiser/get":
            assert p["app_id"] == "app-1" and p["secret"] == "sec-1"
            return _resp({"code": 0, "data": {"list": [{"advertiser_id": 701, "advertiser_name": "LYB Ads"},
                                                       {"advertiser_id": 702, "advertiser_name": "UME Ads"}]}})
        if p.get("advertiser_id") == "702":
            return _resp({"code": 40001, "message": "No permission to operate advertiser 702"})
        if path == "report/integrated/get":
            assert json.loads(p["dimensions"]) == ["ad_id", "stat_time_day"] and p["data_level"] == "AUCTION_AD"
            assert "spend" in json.loads(p["metrics"])
            # deleted ads counted too, or the ad level falls short of the account's spend
            assert json.loads(p["filtering"]) == [{"field_name": "ad_status", "filter_type": "IN",
                                                   "filter_value": '["STATUS_ALL"]'}]
            ad_id = "9001" if p["page"] == 1 else "9002"
            rows = [{"dimensions": {"ad_id": ad_id, "stat_time_day": f"{p['start_date']} 00:00:00"},
                     "metrics": {"spend": "12.5", "impressions": "100", "clicks": "3", "ctr": "3.00", "cpc": "-",
                                 "onsite_shopping": "2"}}]
            return _resp({"code": 0, "data": {"list": rows, "page_info": {"page": p["page"], "total_page": 2}}})
        if path == "ad/get":
            assert json.loads(p["filtering"]) == {"primary_status": "STATUS_ALL"}  # deleted ads too
            return _resp({"code": 0, "data": {"list": [{"ad_id": "9001", "ad_name": "Ad A", "campaign_id": "11",
                                                        "create_time": "2026-10-01 08:00:00", "image_ids": ["i1"],
                                                        "is_aco": False}],
                                              "page_info": {"total_page": 1}}})
        if path == "gmv_max/store/list":
            return _resp({"code": 0, "data": {"store_list": [
                {"store_id": "7495", "store_name": "LYB Official", "store_authorized_bc_id": "66"},
                {"store_id": "7495", "store_name": "LYB Official", "store_authorized_bc_id": "77"},  # 2nd BC
                {"store_id": "8000", "store_name": "Not picked"},
                {"store_id": "9000", "store_name": "No GMV Max", "is_gmv_max_available": False}]}})
        if path == "gmv_max/report/get":
            assert json.loads(p["store_ids"]) == ["7495"]
            dims, filt = json.loads(p["dimensions"]), json.loads(p.get("filtering") or "{}")
            day = {"stat_time_day": f"{p['start_date']} 00:00:00"}
            sales = {"cost": "50.5", "orders": "4", "gross_revenue": "300", "roi": "5.9"}
            if dims == ["advertiser_id", "stat_time_day"]:  # overview
                assert not filt
                row = {"dimensions": {**day, "advertiser_id": "701"}, "metrics": sales}
            elif dims == ["campaign_id"]:  # listing the window's LIVE campaigns
                assert filt == {"gmv_max_promotion_types": ["LIVE"]} and p["start_date"] == "2026-11-01"
                row = {"dimensions": {"campaign_id": "55"}, "metrics": {"campaign_name": "Live 1", "cost": "9"}}
            elif dims == ["campaign_id", "stat_time_day"]:
                assert filt == {"gmv_max_promotion_types": ["LIVE"]}
                row = {"dimensions": {**day, "campaign_id": "55"},
                       "metrics": {**sales, "10_second_live_views": "12", "campaign_name": "Live 1"}}
            elif dims == ["room_id", "stat_time_day"]:  # one campaign at a time, so attributes come back
                assert filt == {"campaign_ids": ["55"]}
                row = {"dimensions": {**day, "room_id": "8801"}, "metrics": {**sales, "live_name": "Flash sale"}}
            else:
                raise AssertionError(dims)
            return _resp({"code": 0, "data": {"list": [row], "page_info": {"total_page": 1}}})
        raise AssertionError(path)
    return fake_post, fake_get


def test_tiktok_ads_to_bigquery_run(api, monkeypatch):
    from app import runner

    seen = []
    fake_post, fake_get = _fake_tiktok_ads(seen)
    monkeypatch.setattr(_rq_tt, "post", fake_post)
    monkeypatch.setattr(_rq_tt, "get", fake_get)

    ds = api.post("/api/v1/datasource", json={"datasource_type_id": 19, "name": "tiktok-ads",
                                              "config": {"app_id": "app-1", "app_secret": "sec-1"}}).json()["data"]["datasource"]
    url = api.get(f"/api/v1/datasource/{ds['id']}/oauth/authorize-url").json()["data"]["url"]
    q = parse_qs(urlparse(url).query)
    assert url.startswith("https://business-api.tiktok.com/portal/auth?") and q["app_id"] == ["app-1"]
    assert q["redirect_uri"] == ["http://localhost:8000/api/v1/oauth/callback/tiktok_ads"]
    r = api.get("/api/v1/oauth/callback/tiktok_ads", params={"auth_code": "ac-1", "state": q["state"][0]},
                follow_redirects=False)
    assert r.status_code == 307 and "authorized=1" in r.headers["location"], r.headers["location"]
    d = api.get(f"/api/v1/datasource/{ds['id']}").json()["data"]["datasource"]
    assert d["is_authorized"] and "tt-long" not in json.dumps(d) and "sec-1" not in json.dumps(d)
    assert api.get(f"/api/v1/datasource/{ds['id']}/tiktok_ads/advertisers").json()["data"] == [
        {"id": "701", "name": "LYB Ads"}, {"id": "702", "name": "UME Ads"}]

    dst = api.post("/api/v1/datasource", json={"datasource_type_id": 1, "is_destination": True, "name": "BQ-ttads",
                                               "config": {"json_credentials": SA_KEY}}).json()["data"]["datasource"]
    loads = []

    class FakeLoader:
        def __init__(self, raw, project, location, log=print):
            self.log = log

        def load(self, **kw):
            with open(kw["path"], encoding="utf-8") as f:
                kw["rows"] = [json.loads(line) for line in f]
            loads.append(kw)
            return kw["count"]
    monkeypatch.setattr(runner, "Loader", FakeLoader)
    monkeypatch.setattr(runner, "_today", lambda: date(2026, 11, 4))
    monkeypatch.setattr(runner, "start", lambda rid, conf: runner.execute(rid, conf))

    # BASIC: ad x day report + the ads; advertiser 702 has no permission and is skipped.
    body = {"name": "tiktok_ads_basic", "source_datasource_id": ds["id"], "destination_datasource_id": dst["id"],
            "source_config": {"account_ids": ["701", "702"], "ignore_invalid_accounts": True, "report_type": "BASIC",
                              "data_level": "AUCTION_AD", "dimensions": "ad_id, stat_time_day",
                              "metrics": "spend,impressions,clicks,ctr,cpc,onsite_shopping",
                              "first_load_start_date": "2026-09-01", "backload_time_to_scan": 86400},
            "destination_config": {"destination_dataset": "dp_tiktok_ads_dwh", "destination_table": "lyb_tiktok_ads"}}
    p = api.post("/api/v1/pipeline", json=body).json()["data"]
    assert api.post(f"/api/v1/pipeline/{p['id']}/run", json={}).status_code == 200
    latest = api.get(f"/api/v1/pipeline/{p['id']}/run-logs/latest").json()["data"]
    assert latest["status"] == "success", latest
    assert [t["task_id"] for t in latest["tasks"]] == [
        "extract_data", "process_general_report.load_data_general_report", "process_ad_report.load_data_ad_report"]
    assert "Skipped advertiser UME Ads (702)" in " ".join(latest["tasks"][0]["logs"])
    t = {x["table"]: x for x in loads}
    assert sorted(t) == ["lyb_tiktok_ads", "lyb_tiktok_ads_ad"]
    rep = t["lyb_tiktok_ads"]
    assert rep["merge"] and rep["partition_field"] == "stat_time_day" and rep["accounts"] == ["701"]
    # 2026-09-01 .. 2026-11-04 = 65 days -> 3 calls of at most 30 days, 2 pages each
    first_pages = [s[1] for s in seen if s[0] == "report/integrated/get" and s[1]["page"] == 1
                   and s[1]["advertiser_id"] == "701"]
    assert [(x["start_date"], x["end_date"]) for x in first_pages] == [
        ("2026-09-01", "2026-09-30"), ("2026-10-01", "2026-10-30"), ("2026-10-31", "2026-11-04")]
    row = next(r for r in rep["rows"] if r["ad_id"] == 9001 and r["stat_time_day"].startswith("2026-09-01"))
    assert row["account_id"] == 701 and row["account_name"] == "LYB Ads" and row["spend"] == 12.5
    assert row["impressions"] == 100 and row["onsite_shopping"] == 2 and row["cpc"] is None
    assert row["stat_time_day"] == "2026-09-01T00:00:00+00:00" and len(rep["rows"]) == 6
    cols = dict(rep["schema"])
    assert cols["spend"] == "FLOAT64" and cols["impressions"] == "INT64" and cols["stat_time_day"] == "TIMESTAMP"
    assert cols["cpc"] == "FLOAT64"  # only "-" in this run, still a number column (Elton made such columns STRING)
    ad = t["lyb_tiktok_ads_ad"]
    assert ad["partition_field"] == "create_time"  # as Elton's <table>_ad
    assert not ad["merge"] and ad["rows"][0]["image_ids"] == '["i1"]' and ad["rows"][0]["is_aco"] is False
    assert ad["rows"][0]["create_time"] == "2026-10-01T08:00:00+00:00"

    # GMV Max: per store of the advertiser, Elton's table names, 10_second_live_views renamed.
    loads.clear()
    body = {**body, "name": "tiktok_gmv_max", "source_config": {
        **body["source_config"], "account_ids": ["701"], "report_type": "GMV_MAX", "first_load_start_date": "2026-11-01",
        "gmv_max_stores": ["7495"],
        "gmv_max_reports": ["gmv_max_campaign_overview_report", "gmv_max_live_campaign_report",
                            "gmv_max_live_livestream_report"]},
        "destination_config": {"destination_dataset": "dp_tiktok_gmvmax_dwh"}}
    st = api.get(f"/api/v1/datasource/{ds['id']}/tiktok_ads/stores", params={"advertiser_ids": "701,702"}).json()["data"]
    assert st == {"stores": [{"id": "7495", "name": "LYB Official", "bc_id": "66", "advertisers": 1},
                             {"id": "8000", "name": "Not picked", "bc_id": "", "advertisers": 1}],
                  "failed_advertisers": 1}
    p = api.post("/api/v1/pipeline", json=body).json()["data"]
    assert api.post(f"/api/v1/pipeline/{p['id']}/run", json={}).status_code == 200
    latest = api.get(f"/api/v1/pipeline/{p['id']}/run-logs/latest").json()["data"]
    assert latest["status"] == "success", latest
    assert "GMV Max stores LYB Official (7495)" in " ".join(latest["tasks"][0]["logs"])
    t = {x["table"]: x for x in loads}
    assert sorted(t) == ["tiktok_ads_gmv_max_campaign_overview_report", "tiktok_ads_gmv_max_live_campaign_report",
                         "tiktok_ads_gmv_max_live_livestream_report"]
    ov = t["tiktok_ads_gmv_max_campaign_overview_report"]["rows"][0]
    assert ov["store_id"] == 7495 and ov["store_name"] == "LYB Official" and ov["account_id"] == 701
    assert ov["cost"] == 50.5 and ov["orders"] == 4 and "advertiser_id" not in ov
    live = t["tiktok_ads_gmv_max_live_campaign_report"]["rows"][0]
    assert live["campaign_id"] == 55 and live["metric_10_second_live_views"] == 12 and live["campaign_name"] == "Live 1"
    room = t["tiktok_ads_gmv_max_live_livestream_report"]["rows"][0]
    assert room["campaign_id"] == 55 and room["campaign_name"] == "Live 1" and room["room_id"] == 8801
    assert room["live_name"] == "Flash sale" and room["store_id"] == 7495
    assert t["tiktok_ads_gmv_max_live_livestream_report"]["rows"][0]["_row_key"]


def test_tiktok_ads_gmv_max_reads_whole_window():
    """No history cap: product / creative / livestream levels read the whole window, like the overview."""
    g = tta.GmvMax(None, "701", date(2025, 1, 1), date(2026, 11, 4))
    for report in tta.GMV_MAX_REPORTS:
        assert g.window(report) == (date(2025, 1, 1), date(2026, 11, 4))


def test_tiktok_ads_keeps_19_digit_ids():
    row = tta.flatten({"store_id": "7496212133321148443", "item_id": "-1", "campaign_id": 1849000000000000001,
                       "orders": "4", "cost": "1.5"})
    assert row["store_id"] == 7496212133321148443 and row["item_id"] == -1
    assert row["campaign_id"] == 1849000000000000001 and row["orders"] == 4 and row["cost"] == 1.5


def test_tiktok_ads_config_problems():
    assert tta.problems({"report_type": "BASIC", "dimensions": "ad_id", "metrics": "spend"}) == [
        "Dimensions need stat_time_day (or stat_time_hour) to load day by day"]
    assert tta.problems({"report_type": "GMV_MAX"}) == ["Select at least one GMV Max report"]
    assert tta.entities({"report_type": "BASIC", "data_level": "AUCTION_CAMPAIGN"}) == ["general_report"]
    assert tta.key_columns("gmv_max_campaign_overview_report", {}) == ["account_id", "store_id", "stat_time_day"]
    assert tta.key_columns("gmv_max_live_livestream_report", {}) == ["account_id", "store_id", "campaign_id", "room_id", "stat_time_day"]


def test_shopee_oauth_and_run(api, monkeypatch):
    import hashlib, hmac
    from datetime import date
    from urllib.parse import urlparse, parse_qs
    import requests as rq
    from app import config, runner
    from app.runner import shopee as sp

    monkeypatch.setattr(config, "SHOPEE_PARTNER_ID", "")
    monkeypatch.setattr(config, "SHOPEE_PARTNER_KEY", "")
    ds = api.post("/api/v1/datasource", json={"datasource_type_id": 18, "name": "lyb-shopee",
                                              "config": {"partner_id": "2001", "partner_key": "pk"}}).json()["data"]["datasource"]
    assert ds["config"]["partner_key"] == "**********"
    url = api.get(f"/api/v1/datasource/{ds['id']}/oauth/authorize-url").json()["data"]["url"]
    q = parse_qs(urlparse(url).query)
    assert url.startswith("https://partner.shopeemobile.com/api/v2/shop/auth_partner?") and q["partner_id"] == ["2001"]
    assert q["sign"] == [hmac.new(b"pk", f"2001/api/v2/shop/auth_partner{q['timestamp'][0]}".encode(), hashlib.sha256).hexdigest()]
    redirect = q["redirect"][0]
    assert redirect.startswith("http://localhost:8000/api/v1/oauth/callback/shopee/")

    calls, tokens = [], {"n": 0}

    def resp(payload):
        class R:
            status_code = 200

            @staticmethod
            def json():
                return payload
        return R()

    def fake_post(url, params=None, json=None, timeout=None):
        u = urlparse(url)
        assert params["partner_id"] == "2001"
        assert params["sign"] == sp.sign("pk", "2001", u.path, params["timestamp"])
        assert json["partner_id"] == 2001 and json["shop_id"] == 9001
        calls.append(("POST", u.path, params, json, None))
        if u.path == "/api/v2/auth/token/get":
            assert json["code"] == "c1"
        else:
            assert json["refresh_token"] == f"rf{tokens['n']}"
        tokens["n"] += 1
        n = tokens["n"]
        return resp({"error": "", "access_token": f"ac{n}", "refresh_token": f"rf{n}", "expire_in": 600 if n == 1 else 14400})

    def fake_request(method, url, params=None, json=None, timeout=None):
        u = urlparse(url)
        p, path = dict(params), u.path.removeprefix("/api/v2/")
        assert p["sign"] == sp.sign("pk", "2001", u.path, p["timestamp"], p["access_token"], "9001") and p["shop_id"] == "9001"
        calls.append((method, path, p, json, p["access_token"]))
        if path == "shop/get_shop_info":
            return resp({"error": "", "shop_name": "LYB Official", "region": "VN", "expire_time": 1830000000})
        if path == "order/get_order_list":
            assert p["time_range_field"] == "update_time" and p["time_to"] - p["time_from"] < 15 * 86400
            first = p["time_from"] == 1790787600 and not p["cursor"]
            lst = [{"order_sn": "SN1", "order_status": "COMPLETED"}] if first else []
            if p["cursor"] == "c2":
                lst = [{"order_sn": "SN2", "order_status": "UNPAID"}]
            return resp({"error": "", "response": {"order_list": lst, "more": first, "next_cursor": "c2" if first else ""}})
        if path == "order/get_order_detail":
            assert p["order_sn_list"] == "SN1,SN2" and "item_list" in p["response_optional_fields"]
            return resp({"error": "", "response": {"order_list": [
                {"order_sn": "SN1", "create_time": 1793000000, "total_amount": 150000, "cod": False,
                 "item_list": [{"item_id": 11}], "edt": {"edt_from": 1793100000, "edt_to": 1793200000}, "note": ""},
                {"order_sn": "SN2", "create_time": 1793000500, "total_amount": 99000.5, "cod": True}]}})
        if path == "payment/get_escrow_detail_batch":
            return resp({"error": "error_not_found", "message": "Wrong API path"})
        if path == "payment/get_escrow_detail":
            if p["order_sn"] == "SN2":
                return resp({"error": "error_param", "message": "order not paid"})
            return resp({"error": "", "response": {"order_sn": "SN1", "buyer_user_name": "b",
                                                   "order_income": {"escrow_amount": 120000, "items": [{"item_id": 11}]},
                                                   "buyer_payment_info": {"buyer_payment_method": "COD"}}})
        if path == "payment/get_wallet_transaction_list":
            if p["page_no"] == 0:
                return resp({"error": "error_param", "message": "page_no should be greater than 0"})
            rows = [{"transaction_id": 77, "order_sn": "SN1", "amount": 120000, "create_time": 1793300000}] if p["create_time_from"] == 1790787600 else []
            return resp({"error": "", "response": {"transaction_list": rows, "more": False}})
        if path == "logistics/get_tracking_number":
            assert p["order_sn"] == "SN1"  # SN2 is UNPAID: skipped
            return resp({"error": "", "response": {"tracking_number": "VN123", "first_mile_tracking_number": ""}})
        if path == "product/get_item_list":
            assert "update_time_from" not in p  # first load: every product
            return resp({"error": "", "response": {"item": [{"item_id": 11}, {"item_id": 12}], "has_next_page": False}})
        if path == "product/get_item_base_info":
            return resp({"error": "", "response": {"item_list": [
                {"item_id": 11, "item_name": "Áo", "has_model": True, "create_time": 1700000000},
                {"item_id": 12, "item_name": "Quần", "has_model": False}]}})
        if path == "product/get_model_list":
            if p["item_id"] != 11:
                return resp({"error": "", "response": {"tier_variation": [], "model": []}})
            return resp({"error": "", "response": {"tier_variation": [], "model": [
                {"model_id": 5, "model_sku": "A-S", "price_info": [{"current_price": 100000, "original_price": 120000, "currency": "VND"}]}]}})
        if path == "product/get_item_extra_info":
            return resp({"error": "", "response": {"item_list": [{"item_id": 11, "sale": 3, "views": 10, "rating_star": 4.5}]}})
        raise AssertionError(path)
    monkeypatch.setattr(rq, "post", fake_post)
    monkeypatch.setattr(rq, "request", fake_request)

    state = redirect.rsplit("/", 1)[1]
    r = api.get(f"/api/v1/oauth/callback/shopee/{state}", params={"code": "c1", "shop_id": "9001"}, follow_redirects=False)
    assert r.status_code in (302, 307) and "authorized=1" in r.headers["location"], r.headers["location"]
    d = api.get(f"/api/v1/datasource/{ds['id']}").json()["data"]["datasource"]
    assert d["is_authorized"] and d["config"]["shopee_shop_name"] == "LYB Official" and d["config"]["shopee_shop_id"] == "9001"

    dst = api.post("/api/v1/datasource", json={"datasource_type_id": 1, "is_destination": True, "name": "BQ-sp",
                                               "config": {"json_credentials": SA_KEY}}).json()["data"]["datasource"]
    body = {"name": "lyb_shopee", "source_datasource_id": ds["id"], "destination_datasource_id": dst["id"],
            "source_config": {"data_to_extract": ["order_detail", "payment_escrow_detail", "payment_wallet_transaction",
                                                  "tracking_number", "product", "product_model", "product_extra_info"],
                              "first_load_start_date": "2026-10-01"},
            "destination_config": {"destination_dataset": "dp_shopee_dwh"}}
    p = api.post("/api/v1/pipeline", json=body).json()["data"]
    loads = []

    class FakeLoader:
        def __init__(self, raw, project, location, log=print):
            self.log = log

        def load(self, **kw):
            with open(kw["path"], encoding="utf-8") as f:
                kw["rows"] = [json.loads(line) for line in f]
            loads.append(kw)
            return kw["count"]
    monkeypatch.setattr(runner, "Loader", FakeLoader)
    monkeypatch.setattr(runner, "_today", lambda: date(2026, 10, 30))
    monkeypatch.setattr(runner, "start", lambda rid, conf: runner.execute(rid, conf))
    calls.clear()
    assert api.post(f"/api/v1/pipeline/{p['id']}/run", json={}).status_code == 200
    latest = api.get(f"/api/v1/pipeline/{p['id']}/run-logs/latest").json()["data"]
    assert latest["status"] == "success", latest

    # The 10-minute token was refreshed before any call; the new refresh token is stored.
    assert calls[0][1] == "/api/v2/auth/access_token/get" and {c[4] for c in calls[1:]} == {"ac2"}
    with runner.SessionLocal() as s:
        from app.models import Datasource
        assert runner.decrypt_secrets(s.get(Datasource, ds["id"]).secrets_enc)["refresh_token"] == "rf2"
    by = {l["table"]: l for l in loads}
    assert set(by) == {f"shopee_{e}_lyb_official" for e in body["source_config"]["data_to_extract"]}
    o = by["shopee_order_detail_lyb_official"]
    assert o["merge"] and o["partition_field"] == "create_time" and [r["order_id"] for r in o["rows"]] == ["SN1", "SN2"]
    schema = dict(o["schema"])
    assert schema["order_id"] == "STRING" and schema["create_time"] == "TIMESTAMP" and schema["total_amount"] == "FLOAT64"
    assert schema["cod"] == "BOOL" and schema["edt_from"] == "TIMESTAMP" and o["rows"][0]["note"] is None
    assert json.loads(o["rows"][0]["item_list"]) == [{"item_id": 11}] and o["rows"][0]["name_shop"] == "LYB Official"
    esc = by["shopee_payment_escrow_detail_lyb_official"]
    assert len(esc["rows"]) == 1 and esc["rows"][0]["escrow_amount"] == 120000 and esc["rows"][0]["buyer_payment_method"] == "COD"
    assert dict(esc["schema"])["escrow_amount"] == "FLOAT64"
    w = by["shopee_payment_wallet_transaction_lyb_official"]
    assert [x["transaction_id"] for x in w["rows"]] == [77] and dict(w["schema"])["transaction_id"] == "STRING"
    assert [x["tracking_number"] for x in by["shopee_tracking_number_lyb_official"]["rows"]] == ["VN123"]
    pr = {x["product_id"]: x for x in by["shopee_product_lyb_official"]["rows"]}
    assert json.loads(pr[11]["product_model"])["model"][0]["model_id"] == 5 and "product_model" not in pr[12]
    m = by["shopee_product_model_lyb_official"]["rows"]
    assert len([c for c in calls if c[1] == "product/get_model_list"]) == 2  # once per product, shared by both tables
    assert len(m) == 1 and m[0]["product_id"] == 11 and m[0]["model_id"] == 5 and m[0]["current_price"] == 100000
    x = by["shopee_product_extra_info_lyb_official"]
    assert x["partition_field"] == "date_record" and dict(x["schema"])["date_record"] == "DATE" and x["rows"][0]["sale"] == 3


def test_shopee_table_suffix():
    from app.runner import shopee as sp
    assert sp.suffix("Chaching Brand") == "chaching_brand"
    assert sp.suffix("Cà phê Đậm  Đà!") == "ca_phe_dam_da"


def test_tiktok_statement_and_payment():
    from datetime import date
    from app.runner import tiktok_shop as tts
    calls = []

    class FakeClient:
        def pages(self, path, key, cipher, query=None, body=None, method="GET", page_size=None):
            calls.append((path, dict(query or {})))
            if key == "statements":
                return [{"id": 501, "statement_time": 1793000000, "payment_status": "PAID", "currency": "VND",
                         "revenue_amount": "599000", "fee_amount": "-60000", "shipping_cost_amount": "-20000",
                         "settlement_amount": "519000", "payment_id": 9}]
            return [{"id": 9, "create_time": 1793000000, "paid_time": 1793100000, "status": "PAID",
                     "amount": {"value": "519000", "currency": "VND"}, "bank_account": "****1234",
                     "settlement_amount": {"value": "519000", "currency": "VND"}}]
    c = FakeClient()
    st = tts.extract(c, "cx", "statement", date(2026, 11, 10), date(2026, 11, 12), False)
    pm = tts.extract(c, "cx", "payment", date(2026, 11, 10), date(2026, 11, 12), False)
    assert calls[0][0] == "/finance/202309/statements" and calls[1][0] == "/finance/202309/payments"
    q = calls[0][1]
    assert q["sort_field"] == "statement_time" and q["statement_time_lt"] - q["statement_time_ge"] == 30 * 86400
    assert calls[1][1]["create_time_lt"] - calls[1][1]["create_time_ge"] == 30 * 86400
    assert st[0]["id"] == "501" and st[0]["payment_id"] == "9" and st[0]["settlement_amount"] == 519000.0
    assert st[0]["statement_time"].startswith("2026-")
    assert pm[0]["amount"] == 519000.0 and pm[0]["amount_currency"] == "VND" and pm[0]["paid_time"].startswith("2026-")
    assert tts.key_columns("statement", {}) == ["id"] and tts.ENTITIES["payment"]["mode"] == "merge"


def test_tiktok_ads_throttle_and_denied_ad(monkeypatch):
    import requests as rq
    from app.runner import tiktok_ads as tta

    def resp(body):
        class R:
            status_code = 200

            @staticmethod
            def json():
                return body
        return R()
    seq = [{"code": 40000, "message": "Request too frequent."}] * 7 + [{"code": 0, "data": {"list": [1]}}]
    monkeypatch.setattr(rq, "get", lambda *a, **k: resp(seq.pop(0)))
    pauses = []
    c = tta.Client(tta.App("a", "s"), "tok", log=lambda m: None)
    monkeypatch.setattr(c, "_sleep", pauses.append)
    assert c.get("gmv_max/report/get") == {"list": [1]} and pauses == [15, 30, 60, 120, 180, 180, 180]
    monkeypatch.setattr(rq, "get", lambda *a, **k: resp({"code": 40000, "message": "Invalid param"}))
    try:
        c.get("gmv_max/report/get"); assert False
    except tta.TikTokAdsError as e:
        assert not e.retryable
    monkeypatch.setattr(rq, "get", lambda *a, **k: resp(
        {"code": 40002, "message": "Invalid Value: no permission to access this ad or id not exist."}))
    try:
        c.get("ad/get"); assert False
    except tta.AdvertiserError:
        pass
