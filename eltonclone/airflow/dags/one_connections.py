"""One Airflow DAG per ONE Data Platform connection, for running connections by hand from the Airflow UI.

The DAG does not move data itself: its task asks the ONE API to queue a run (the same as the Run button in
the app), then follows that run and copies its step logs into the Airflow log, failing if the run fails.
The ONE worker does the work, so table locks, the dataset safety check and "one run at a time" all still apply.
Marking the Airflow task failed / clearing it while it runs terminates the run in ONE.

History: runs started in the ONE app (Run button or the app's own schedule) are recorded here too.
airflow/one_history_sync.py watches for runs that ended and triggers the connection's DAG with
conf {"one_run_id": N} and the run's real start time as the logical date; the task then only copies that
run's result and logs (it does not run anything). Recording after the end, not following live, because
standalone Airflow runs one task at a time.

The DAGs have no schedule: schedules stay in the ONE app. Settings come from airflow/.env (ONE_API_URL,
ONE_API_USER, ONE_API_PASSWORD), read by start_airflow.sh.
"""
import json
import os
import re
import time
import unicodedata
from datetime import datetime
from pathlib import Path

import requests
from airflow import DAG
from airflow.exceptions import AirflowException, AirflowSkipException
from airflow.models.param import Param
from airflow.models.baseoperator import BaseOperator

API = os.environ.get("ONE_API_URL", "http://localhost:8000/api/v1").rstrip("/")
USER = os.environ.get("ONE_API_USER", "")
PASSWORD = os.environ.get("ONE_API_PASSWORD", "")
CACHE = Path(__file__).with_name(".connections_cache.json")  # last good list, used when the API is down
POLL = 15  # seconds between status checks
DONE = {"success", "failed", "terminated", "skipped"}
DAG_IDS = Path(__file__).with_name(".dag_ids.json")  # {connection id: dag id}, read by one_history_sync.py


def _token() -> str:
    r = requests.post(f"{API}/user/login", json={"username": USER, "password": PASSWORD}, timeout=20)
    r.raise_for_status()
    return r.json()["data"]["access_token"]


def _call(method: str, path: str, token: str, **kw) -> dict:
    r = requests.request(method, f"{API}{path}", headers={"Authorization": f"Bearer {token}"}, timeout=60, **kw)
    try:
        body = r.json()
    except ValueError:
        body = {}
    if r.status_code >= 400:
        raise AirflowException(f"ONE API {method} {path}: HTTP {r.status_code} {body.get('message') or body.get('detail') or r.text[:300]}")
    return body.get("data") or {}


def _connections() -> list[dict]:
    """The app's connections, fetched when the DAG file is parsed; the cached list if the API can't be reached."""
    try:
        token = _token()
        out, page = [], 0
        while True:
            d = _call("GET", f"/pipeline?page={page}&limit=100", token)
            out += [{k: p.get(k) for k in ("id", "name", "dag_id", "source_name", "destination_name", "is_active", "tags")}
                    for p in d.get("pipelines") or []]
            if len(out) >= (d.get("total") or 0) or not d.get("pipelines"):
                break
            page += 1
        CACHE.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        return out
    except Exception:
        try:
            return json.loads(CACHE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []


class OneRunOperator(BaseOperator):
    """Queues a run of a ONE connection and follows it until it ends."""
    ui_color = "#FFE3D6"

    def __init__(self, pipeline_id: int, **kw):
        super().__init__(**kw)
        self.pipeline_id = pipeline_id

    def execute(self, context):
        params = context["params"]
        token = _token()
        if params.get("one_run_id"):
            # Recording a run started in the ONE app: copy its result, run nothing.
            self.recording = True
            run_id = int(params["one_run_id"])
            self.log.info("Recording ONE run #%s, started in the ONE app", run_id)
        else:
            self.recording = False
            body = {"mode": params.get("mode") or "manual", "from_airflow": context["run_id"],
                    "start_date": params.get("start_date") or None, "end_date": params.get("end_date") or None}
            run_id = _call("POST", f"/pipeline/{self.pipeline_id}/run", token, json=body)["id"]
            self.log.info("Queued ONE run #%s (%s). Follow it here or in the ONE app.", run_id, body["mode"])
        printed: dict[str, int] = {}
        first = True
        renewed = time.monotonic()
        while True:
            if not first:
                time.sleep(POLL)
            first = False
            if time.monotonic() - renewed > 3000:  # the token lasts about an hour
                token, renewed = _token(), time.monotonic()
            d = _call("GET", f"/pipeline/{self.pipeline_id}/run-logs/{run_id}", token)
            for t in d.get("tasks") or []:
                logs = t.get("logs") or []
                for line in logs[printed.get(t["task_id"], 0):]:
                    self.log.info("[%s] %s", t["task_id"], line)
                printed[t["task_id"]] = len(logs)
            status = d.get("status")
            if status in DONE:
                self.log.info("ONE run #%s: %s, type %s, started %s, ended %s, took %ss", run_id, status,
                              d.get("run_type"), d.get("start_time"), d.get("end_time"), d.get("duration"))
                for t in d.get("tasks") or []:
                    rows = f", {t['rows']} rows" if t.get("rows") is not None else ""
                    self.log.info("  %s: %s%s", t["task_id"], t.get("status"), rows)
                if status == "skipped":
                    raise AirflowSkipException((d.get("extra_data") or {}).get("error_message") or "skipped")
                if status != "success":
                    err = (d.get("extra_data") or {}).get("error_message") or status
                    raise AirflowException(f"ONE run #{run_id} {status}: {err}")
                self.log.info("ONE run #%s succeeded", run_id)
                return run_id

    def on_kill(self):
        # The Airflow task was stopped by hand (marked failed / cleared): stop the ONE run too.
        if getattr(self, "recording", False):
            return  # only recording a run started in the ONE app: leave that run alone
        try:
            _call("POST", f"/pipeline/{self.pipeline_id}/terminate", _token())
            self.log.info("Terminated the ONE run")
        except Exception as e:
            self.log.warning("Could not terminate the ONE run: %s", e)


PARAMS = {
    "mode": Param("manual", enum=["manual", "partial_reload", "full_reload"],
                  description="manual: the connection's normal window · partial_reload: the dates below · "
                              "full_reload: everything again"),
    "start_date": Param("", type="string", description="Partial reload only, YYYY-MM-DD"),
    "end_date": Param("", type="string", description="Partial reload only, YYYY-MM-DD"),
    "one_run_id": Param(None, type=["null", "integer"],
                        description="Leave empty. Set by the history sync to record a run started in the ONE app"),
}

def _slug(name: str) -> str:
    """A readable DAG id from the connection name ("chaching tiktok shop dwh" -> chaching_tiktok_shop_dwh)."""
    s = unicodedata.normalize("NFKD", name.replace("đ", "d").replace("Đ", "D")).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_").lower() or "connection"


_seen: set[str] = set()
_ids: dict[str, str] = {}
for c in _connections():
    dag_id = _slug(c.get("name") or "")
    if dag_id in _seen:
        dag_id = f"{dag_id}_{c['id']}"
    _seen.add(dag_id)
    with DAG(
        dag_id=dag_id,
        description=f"{c.get('name')}: {c.get('source_name')} → {c.get('destination_name')}",
        schedule=None,  # run by hand only; schedules stay in the ONE app
        start_date=datetime(2026, 1, 1),
        catchup=False,
        is_paused_upon_creation=False,  # nothing runs on its own, so a manual trigger just starts
        max_active_runs=1,
        params=PARAMS,
        tags=["one"] + [t for t in (c.get("tags") or []) if isinstance(t, str)] + ([] if c.get("is_active") else ["disabled"]),
        doc_md=f"**{c.get('name')}** (ONE connection #{c['id']})\n\nTrigger with config to choose the mode. "
               f"The run is done by the ONE worker; its step logs appear in this task's log.",
    ) as _dag:
        OneRunOperator(task_id="run_connection", pipeline_id=c["id"])
    globals()[dag_id] = _dag
    _ids[str(c["id"])] = dag_id
globals().pop("_dag", None)
if _ids:
    try:
        if not DAG_IDS.exists() or json.loads(DAG_IDS.read_text(encoding="utf-8")) != _ids:
            DAG_IDS.write_text(json.dumps(_ids, ensure_ascii=False), encoding="utf-8")
    except (OSError, ValueError):
        pass  # no connections (API down on the first start): nothing to remove
