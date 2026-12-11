#!/usr/bin/env bash
# Starts Airflow (web UI on http://localhost:8080) with the ONE connection DAGs. Run inside Ubuntu (WSL).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
[ -f "$HERE/.env" ] || { echo "Missing $HERE/.env (copy .env.example and fill it in)"; exit 1; }
set -a; . <(tr -d '\r' < "$HERE/.env"); set +a
export AIRFLOW_HOME="$HOME/airflow-one/home"
export AIRFLOW__CORE__DAGS_FOLDER="$HERE/dags"
export AIRFLOW__CORE__LOAD_EXAMPLES=False
export AIRFLOW__CORE__DEFAULT_TIMEZONE=Asia/Ho_Chi_Minh
export AIRFLOW__WEBSERVER__DEFAULT_UI_TIMEZONE=Asia/Ho_Chi_Minh
export AIRFLOW__SCHEDULER__DAG_DIR_LIST_INTERVAL=60
export AIRFLOW__CORE__MIN_SERIALIZED_DAG_UPDATE_INTERVAL=30
curl -sf -o /dev/null "$ONE_API_URL/../../docs" || echo "Warning: the ONE API at $ONE_API_URL does not answer yet (start the ONE app on Windows)."
. "$HOME/airflow-one/venv/bin/activate"
echo "Airflow UI: http://localhost:8080  (user admin, password in $AIRFLOW_HOME/standalone_admin_password.txt)"
# Records runs started in the ONE app in Airflow too (see one_history_sync.py); stops with this script.
python "$HERE/one_history_sync.py" &
SYNC_PID=$!
trap 'kill $SYNC_PID 2>/dev/null' EXIT
airflow standalone
