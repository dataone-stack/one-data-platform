"""Thin client for the Airflow 2 REST API. When AIRFLOW_URL is unset, calls are no-ops so the
app can be developed without an Airflow instance."""
import requests

from . import config
from .models import Pipeline


class AirflowError(RuntimeError):
    pass


def enabled() -> bool:
    return bool(config.AIRFLOW_URL)


def _call(method: str, path: str, **kw):
    if not enabled():
        return None
    r = requests.request(method, config.AIRFLOW_URL.rstrip("/") + path,
                         auth=(config.AIRFLOW_USER, config.AIRFLOW_PASSWORD), timeout=20, **kw)
    if r.status_code >= 400:
        raise AirflowError(f"Airflow {method} {path} -> {r.status_code}: {r.text[:300]}")
    return r.json() if r.content else None


def health():
    return _call("GET", "/health")


def trigger(dag_id: str, conf: dict | None = None):
    return _call("POST", f"/dags/{dag_id}/dagRuns", json={"conf": conf or {}})


def set_paused(dag_id: str, paused: bool):
    return _call("PATCH", f"/dags/{dag_id}", json={"is_paused": paused})


def terminate(dag_id: str, dag_run_id: str):
    return _call("PATCH", f"/dags/{dag_id}/dagRuns/{dag_run_id}", json={"state": "failed"})


def task_instances(dag_id: str, dag_run_id: str) -> list[dict]:
    res = _call("GET", f"/dags/{dag_id}/dagRuns/{dag_run_id}/taskInstances")
    return (res or {}).get("task_instances", [])


def source_entities(p: Pipeline) -> list[str]:
    """Types of data a connection loads (one table each). TikTok Ads derives them from its report settings."""
    sc = p.source_config or {}
    if p.source.type.code_name == "tiktok_ads":
        from .runner.tiktok_ads import entities
        return entities(sc)
    return sc.get("data_to_extract") or []


def planned_tasks(p: Pipeline) -> list[str]:
    """Task ids the DAG factory generates for this pipeline (see airflow/dags/elton_factory.py)."""
    kind = (p.source.type.auth_kind, p.source.type.code_name)
    if p.source.type.code_name.startswith("rdbms_"):
        tasks = ["check_connection"]
        for t in [x.strip() for x in (p.table_name or "").split(",") if x.strip()]:
            tasks += [f"{t}.check_table_state", f"{t}.extract_data", f"{t}.load_data_{t}"]
        return tasks
    if kind[1] == "google_bigquery":
        return ["transfer_data"]
    entities = source_entities(p)
    if not entities:
        return ["extract_data", "load_data"]
    return ["extract_data"] + [f"process_{e}.load_data_{e}" for e in entities]


def graph(p: Pipeline, task_states: dict[str, dict]) -> dict:
    """React Flow graph in Elton's shape: start -> tasks -> end, node type carries status."""
    tasks = planned_tasks(p)
    nodes = [{"id": "start", "task_id": "start", "task_name": "Start", "type": "start", "data": {"label": "Start"}}]
    edges = []

    def node(tid):
        st = task_states.get(tid, {})
        status = st.get("status")
        return {"id": tid, "task_id": tid, "task_name": tid, "type": f"task_{status}" if status else "task",
                "data": {"label": tid, "error_message": st.get("error_message"), "attempted_number": st.get("attempted_number")}}

    if tasks and tasks[0] in ("extract_data", "check_connection"):
        head, rest = tasks[0], tasks[1:]
        nodes.append(node(head))
        edges.append({"id": f"start->{head}", "source": "start", "target": head})
        if p.source.type.code_name.startswith("rdbms_"):
            # per table: check_table_state -> extract_data -> load
            for i in range(0, len(rest), 3):
                chain = rest[i:i + 3]
                for tid in chain:
                    nodes.append(node(tid))
                edges.append({"id": f"{head}->{chain[0]}", "source": head, "target": chain[0]})
                for a, b in zip(chain, chain[1:]):
                    edges.append({"id": f"{a}->{b}", "source": a, "target": b})
                edges.append({"id": f"{chain[-1]}->end", "source": chain[-1], "target": "end"})
        else:
            for tid in rest:
                nodes.append(node(tid))
                edges.append({"id": f"{head}->{tid}", "source": head, "target": tid})
                edges.append({"id": f"{tid}->end", "source": tid, "target": "end"})
            if not rest:
                edges.append({"id": f"{head}->end", "source": head, "target": "end"})
    else:
        for tid in tasks:
            nodes.append(node(tid))
            edges += [{"id": f"start->{tid}", "source": "start", "target": tid}, {"id": f"{tid}->end", "source": tid, "target": "end"}]
    nodes.append({"id": "end", "task_id": "end", "task_name": "End", "type": "end", "data": {"label": "End"}})
    for e in edges:
        e.update(animated=True, type="default")
    return {"nodes": nodes, "edges": edges}
