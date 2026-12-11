#!/usr/bin/env bash
# Run once inside Ubuntu (WSL): installs Airflow in its own virtual environment under ~/airflow-one.
set -euo pipefail
AIRFLOW_VERSION=2.10.5
sudo apt-get update
sudo apt-get install -y python3-venv python3-pip
PYV=$(python3 -c 'import sys; print(f"{sys.version_info[0]}.{sys.version_info[1]}")')
case "$PYV" in 3.9|3.10|3.11|3.12) ;; *) echo "Airflow $AIRFLOW_VERSION needs Python 3.9-3.12, this Ubuntu has $PYV"; exit 1;; esac
python3 -m venv "$HOME/airflow-one/venv"
"$HOME/airflow-one/venv/bin/pip" install --upgrade pip
"$HOME/airflow-one/venv/bin/pip" install "apache-airflow==${AIRFLOW_VERSION}" \
  --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-${AIRFLOW_VERSION}/constraints-${PYV}.txt"
echo "Airflow installed. Start it with: bash start_airflow.sh"
