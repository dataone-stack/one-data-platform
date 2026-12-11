"""BigQuery loader: NDJSON file -> destination table directly (no staging dataset).

Each load appends the new rows (all stamped with this run's _extracted_at), then deletes the older rows in the
same scope (the run's accounts, and for insights the scanned date window). If the append fails nothing is
deleted, so a failed run never leaves a hole.

Only datasets created by this platform (label managed_by=data_platform) are written to, so a name that clashes
with an existing dataset (e.g. one Elton writes to) fails the run instead of touching someone else's data.
"""
import json
import os
import re
import time
from datetime import date, datetime
from typing import Callable

from .. import gcp

LABEL = {"managed_by": "data_platform"}


class LoadError(RuntimeError):
    pass


def _ident(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", name)


def _cast(value, field_type: str):
    """Fit a JSON value to its BigQuery column type (a column can hold mixed values across rows or runs)."""
    if value is None:
        return None
    try:
        if field_type == "STRING":
            if isinstance(value, (dict, list)):
                return json.dumps(value, ensure_ascii=False)
            return str(value).lower() if isinstance(value, bool) else str(value)
        if field_type in ("INT64", "INTEGER"):
            f = float(value)
            return int(f) if f.is_integer() else None
        if field_type in ("FLOAT64", "FLOAT", "NUMERIC"):
            return float(value)
        if field_type in ("BOOL", "BOOLEAN"):
            return value if isinstance(value, bool) else str(value).lower() in ("true", "1")
        if field_type in ("DATETIME", "TIMESTAMP") and isinstance(value, str):
            return re.sub(r"(\.\d{6})\d+", r"\1", value)  # BigQuery takes at most microseconds (.NET sends 7 digits)
    except (TypeError, ValueError):
        return None
    return value


def _coerce(path: str, types: dict[str, str]):
    """Rewrite the NDJSON file so every value matches the load schema."""
    tmp = path + ".tmp"
    with open(path, encoding="utf-8") as src, open(tmp, "w", encoding="utf-8") as out:
        for line in src:
            row = json.loads(line)
            out.write(json.dumps({k: _cast(v, types.get(k, "STRING")) for k, v in row.items()}, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


class Loader:
    def __init__(self, raw_creds: str, project: str | None, location: str | None, log: Callable[[str], None] = print):
        self.bq = gcp.client(raw_creds, project)
        self.project, self.location, self.log = self.bq.project, location or "US", log
        self._checked: set[str] = set()

    def table_id(self, dataset: str, table: str) -> str:
        return f"{self.project}.{_ident(dataset)}.{_ident(table)}"

    def ensure_dataset(self, name: str):
        from google.api_core.exceptions import NotFound
        from google.cloud import bigquery

        name = _ident(name)
        if name in self._checked:
            return
        try:
            ds = self.bq.get_dataset(f"{self.project}.{name}")
            if (ds.labels or {}).get("managed_by") != LABEL["managed_by"]:
                raise LoadError(f"Dataset {name} already exists in {self.project} and was not created by this platform "
                                f"(it may belong to another tool). Choose another dataset name in the connection settings.")
        except NotFound:
            ds = bigquery.Dataset(f"{self.project}.{name}")
            ds.location, ds.labels = self.location, dict(LABEL)
            self.bq.create_dataset(ds)
            self.log(f"Created dataset {name} ({self.location})")
        self._checked.add(name)

    def _exists(self, table_id: str):
        from google.api_core.exceptions import NotFound
        try:
            return self.bq.get_table(table_id)
        except NotFound:
            return None

    def _upload(self, path: str, dst: str, cfg, tries: int = 3):
        """Send the file and start the load job. A dropped upload (e.g. OSError [Errno 22] on Windows) is sent
        again: no job exists until the upload completes, so a retry cannot load the rows twice."""
        for i in range(tries):
            try:
                with open(path, "rb") as f:
                    return self.bq.load_table_from_file(f, dst, location=self.location, job_config=cfg)
            except (OSError, ConnectionError) as err:
                if i == tries - 1:
                    raise
                self.log(f"Upload to {dst} failed ({err}), retrying")
                time.sleep(10 * (i + 1))

    def load(self, *, dataset: str, table: str, path: str, count: int, schema: list[tuple[str, str]],
             run_ts: datetime, accounts: list[str], partition_field: str | None = None,
             window: tuple[date, date] | None = None, window_field: str = "date_start", merge: bool = False,
             append: bool = False) -> int:
        """Replace the rows of `accounts` (within `window` on `window_field`, if given) with the file's rows.

        With `merge`, only older rows having the same _row_key as a loaded row are replaced (upsert).
        With `append`, nothing is replaced.
        """
        from google.cloud import bigquery

        self.ensure_dataset(dataset)
        dst = self.table_id(dataset, table)
        dest = self._exists(dst)

        if count:
            cfg = bigquery.LoadJobConfig(source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
                                         write_disposition=bigquery.WriteDisposition.WRITE_APPEND)
            if dest is None:
                cfg.schema = [bigquery.SchemaField(c, t) for c, t in schema]
                cfg.clustering_fields = ["_account_id"]
                if partition_field:
                    cfg.time_partitioning = bigquery.TimePartitioning(field=partition_field)
            else:
                # Keep the table's columns as they are and add any new ones.
                existing = {f.name for f in dest.schema}
                cfg.schema = list(dest.schema) + [bigquery.SchemaField(c, t) for c, t in schema if c not in existing]
                cfg.schema_update_options = [bigquery.SchemaUpdateOption.ALLOW_FIELD_ADDITION]
                for c in (c for c, _ in schema if c not in existing):
                    self.log(f"New column {c} in {dataset}.{table}")
            _coerce(path, {f.name: f.field_type for f in cfg.schema})
            self._upload(path, dst, cfg).result()

        if dest is None and not count:
            return 0  # nothing loaded and nothing to replace
        if append:
            self.log(f"{dataset}.{table}: +{count} rows (append)")
            return count
        where = "_account_id IN UNNEST(@accounts) AND _extracted_at != @run_ts"
        params = [bigquery.ArrayQueryParameter("accounts", "STRING", accounts),
                  bigquery.ScalarQueryParameter("run_ts", "TIMESTAMP", run_ts)]
        if merge:
            if not count:
                return 0  # nothing new: keep every existing row
            where += f" AND _row_key IN (SELECT _row_key FROM `{dst}` WHERE _extracted_at = @run_ts)"
        elif window:
            where += f" AND `{_ident(window_field)}` BETWEEN @start AND @end"
            params += [bigquery.ScalarQueryParameter("start", "DATE", window[0]),
                       bigquery.ScalarQueryParameter("end", "DATE", window[1])]
        job = self.bq.query(f"DELETE FROM `{dst}` WHERE {where}", location=self.location,
                            job_config=bigquery.QueryJobConfig(query_parameters=params))
        job.result()
        replaced = job.num_dml_affected_rows or 0
        self.log(f"{dataset}.{table}: +{count} rows, replaced {replaced} old rows")
        return count
