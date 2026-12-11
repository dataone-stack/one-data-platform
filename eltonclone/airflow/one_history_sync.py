"""Records ONE connection runs in Airflow, so the Airflow UI shows every run, not only those triggered from Airflow.

Every POLL seconds: asks the ONE API for runs that ended since the last check (GET /pipeline/runs/finished) and,
for each, triggers the connection's DAG with conf {"one_run_id": N}, run id one_run_N and the run's real start time
as the logical date. That DAG task only copies the run's result and step logs (see dags/one_connections.py); it
runs nothing. Runs the Airflow DAG asked for itself are left out by the API.

Started by start_airflow.sh next to `airflow standalone`, with the same environment. Only runs that end after the
first start are recorded; the cursor is kept in $AIRFLOW_HOME/one_history_cursor.txt so a restart catches up.
"""
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

API = os.environ.get("ONE_API_URL", "http://localhost:8000/api/v1").rstrip("/")
USER = os.environ.get("ONE_API_USER", "")
PASSWORD = os.environ.get("ONE_API_PASSWORD", "")
HOME = Path(os.environ.get("AIRFLOW_HOME", "."))
CURSOR = HOME / "one_history_cursor.txt"
DAG_IDS = Path(os.environ.get("AIRFLOW__CORE__DAGS_FOLDER", Path(__file__).with_name("dags"))) / ".dag_ids.json"
POLL = 30
OVERLAP = timedelta(minutes=2)  # re-read a little of the past each time; already-recorded runs are skipped


def log(msg: str):
    print(f"[history-sync {datetime.now():%Y-%m-%d %H:%M:%S}] {msg}", flush=True)


def parse(ts: str | None) -> datetime | None:
    if not ts:
        return None
    d = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


class Api:
    def __init__(self):
        self.token, self.at = None, 0.0

    def get(self, path: str, **params) -> dict:
        if not self.token or time.monotonic() - self.at > 3000:
            r = requests.post(f"{API}/user/login", json={"username": USER, "password": PASSWORD}, timeout=20)
            r.raise_for_status()
            self.token, self.at = r.json()["data"]["access_token"], time.monotonic()
        r = requests.get(f"{API}{path}", params=params, headers={"Authorization": f"Bearer {self.token}"}, timeout=60)
        if r.status_code == 401:
            self.token = None
        r.raise_for_status()
        return r.json().get("data") or {}


def record(run: dict, dag_ids: dict) -> str:
    from airflow.api.common.trigger_dag import trigger_dag
    from airflow.exceptions import DagNotFound, DagRunAlreadyExists

    dag_id = dag_ids.get(str(run["pipeline_id"]))
    if not dag_id:
        return "no DAG yet"
    try:
        trigger_dag(dag_id, run_id=f"one_run_{run['id']}", conf={"one_run_id": run["id"]},
                    execution_date=parse(run.get("start_time")) or parse(run.get("end_time")),
                    replace_microseconds=False)
        return f"recorded in {dag_id}"
    except DagRunAlreadyExists:
        return "already recorded"
    except DagNotFound:
        return f"DAG {dag_id} not loaded yet"


def main():
    api = Api()
    try:
        cursor = parse(CURSOR.read_text().strip())
    except (OSError, ValueError):
        cursor = None
    if cursor is None:
        cursor = datetime.now(timezone.utc)  # first start: from now on
        CURSOR.write_text(cursor.isoformat())
    log(f"recording ONE runs that ended after {cursor.isoformat()} (API {API})")
    while True:
        try:
            dag_ids = json.loads(DAG_IDS.read_text(encoding="utf-8")) if DAG_IDS.exists() else {}
            runs = api.get("/pipeline/runs/finished", since=(cursor - OVERLAP).isoformat()).get("runs") or []
            done = True
            for run in runs:
                outcome = record(run, dag_ids)
                if outcome.startswith(("no DAG", "DAG ")):
                    done = False  # a new connection whose DAG Airflow has not parsed yet: try again next time
                elif outcome != "already recorded":
                    log(f"run #{run['id']} ({run['status']}): {outcome}")
                if done:
                    cursor = max(cursor, parse(run.get("end_time")) or cursor)
            CURSOR.write_text(cursor.isoformat())
        except Exception as e:  # ONE API down, Airflow DB busy...: try again later
            log(f"will retry: {type(e).__name__}: {str(e)[:200]}")
        time.sleep(POLL)


if __name__ == "__main__":
    main()
