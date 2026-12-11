"""PostgreSQL source: metadata (schemas, tables, columns, primary keys) and streaming table reads.

Sessions are read-only (default_transaction_read_only), so nothing a connection does, including its
Additional where clause, can change the source database. Rows are streamed with a server-side cursor.
"""
import base64
import json
import re
import uuid
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Iterator

from ..security import decrypt_secrets

FETCH_ROWS = 5000
# Column used for incremental loads when "Max field(s)" is left empty, first one found wins.
AUTO_WATERMARK = ("updated_at", "modified_at", "updated_on", "last_modified", "last_updated", "changed_at",
                  "update_time", "updated_time", "modified_date", "write_date")


class RdbmsError(RuntimeError):
    pass


def connect(src, timeout: int = 15):
    """Read-only connection to a PostgreSQL data source (host / port / user / password / database)."""
    import psycopg2
    secrets = decrypt_secrets(src.secrets_enc)
    try:
        conn = psycopg2.connect(host=src.host, port=int(src.port or 5432), user=src.username,
                                password=secrets.get("password"), dbname=src.database, connect_timeout=timeout,
                                options="-c default_transaction_read_only=on -c TimeZone=UTC",
                                application_name="data_platform")
    except psycopg2.Error as e:
        raise RdbmsError(f"Cannot connect to {src.host}:{src.port}/{src.database}: {str(e).strip()}")
    conn.set_session(readonly=True, autocommit=False)
    return conn


def _all(conn, sql: str, params=()) -> list[tuple]:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()
    conn.rollback()  # end the read-only transaction
    return rows


def schemas(conn) -> list[str]:
    return [r[0] for r in _all(conn, """
        SELECT schema_name FROM information_schema.schemata
        WHERE schema_name NOT IN ('pg_catalog', 'information_schema') AND schema_name NOT LIKE 'pg\\_%%'
        ORDER BY schema_name = 'public' DESC, schema_name""")]


def tables(conn, schema: str) -> list[dict]:
    rows = _all(conn, """
        SELECT c.relname, c.relkind, GREATEST(c.reltuples, 0)::bigint
        FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = %s AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
        ORDER BY c.relname""", (schema,))
    kinds = {"r": "table", "p": "table", "v": "view", "m": "materialized view", "f": "foreign table"}
    return [{"name": r[0], "kind": kinds[r[1]], "rows_estimate": int(r[2])} for r in rows]


def columns(conn, schema: str, table: str) -> list[dict]:
    rows = _all(conn, """
        SELECT a.attname, format_type(a.atttypid, a.atttypmod), t.typname, t.typcategory,
               information_schema._pg_numeric_precision(a.atttypid, a.atttypmod),
               information_schema._pg_numeric_scale(a.atttypid, a.atttypmod)
        FROM pg_attribute a
        JOIN pg_class c ON c.oid = a.attrelid JOIN pg_namespace n ON n.oid = c.relnamespace
        JOIN pg_type t ON t.oid = a.atttypid
        WHERE n.nspname = %s AND c.relname = %s AND a.attnum > 0 AND NOT a.attisdropped
        ORDER BY a.attnum""", (schema, table))
    return [{"name": r[0], "pg_type": r[1], "typname": r[2], "category": r[3], "precision": r[4], "scale": r[5]}
            for r in rows]


def primary_key(conn, schema: str, table: str) -> list[str]:
    return [r[0] for r in _all(conn, """
        SELECT a.attname FROM pg_index i
        JOIN pg_class c ON c.oid = i.indrelid JOIN pg_namespace n ON n.oid = c.relnamespace
        JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum = ANY(i.indkey)
        WHERE i.indisprimary AND n.nspname = %s AND c.relname = %s
        ORDER BY array_position(i.indkey, a.attnum)""", (schema, table))]


def bq_type(col: dict) -> str:
    """BigQuery type for a PostgreSQL column (arrays, json, ranges, enums... become STRING)."""
    t, cat = col["typname"], col["category"]
    if cat == "A":
        return "STRING"
    if t in ("int2", "int4", "int8", "oid"):
        return "INT64"
    if t in ("float4", "float8"):
        return "FLOAT64"
    if t == "numeric":
        p, s = col["precision"], col["scale"]
        return "NUMERIC" if p is not None and s is not None and s <= 9 and p - s <= 29 else "BIGNUMERIC"
    if t == "money":
        return "STRING"
    if t == "bool":
        return "BOOL"
    if t == "date":
        return "DATE"
    if t == "timestamp":
        return "DATETIME"
    if t == "timestamptz":
        return "TIMESTAMP"
    if t == "time":
        return "TIME"
    if t == "bytea":
        return "BYTES"
    return "STRING"


def bq_name(name: str) -> str:
    """BigQuery column names: letters, digits and underscores, not starting with a digit."""
    n = re.sub(r"[^A-Za-z0-9_]", "_", name)
    return f"_{n}" if not n or n[0].isdigit() else n


def to_json(v):
    """A PostgreSQL value as JSON for a BigQuery load."""
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, datetime):
        return v.isoformat(sep=" ")
    if isinstance(v, (date, time)):
        return v.isoformat()
    if isinstance(v, (bytes, memoryview)):
        return base64.b64encode(bytes(v)).decode()
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False, default=str)
    if isinstance(v, (uuid.UUID, timedelta)):
        return str(v)
    return str(v)


def watermark_column(cols: list[dict], wanted: str | None) -> str | None:
    names = {c["name"] for c in cols}
    if wanted:
        if wanted not in names:
            raise RdbmsError(f"Max field {wanted!r} is not a column of this table")
        return wanted
    return next((c for c in AUTO_WATERMARK if c in names), None)


def stream(conn, schema: str, table: str, cols: list[str], where: list[str], params: list) -> Iterator[dict]:
    """SELECT the columns with the given WHERE parts, yielding rows as dicts (server-side cursor)."""
    from psycopg2 import sql
    q = sql.SQL("SELECT {} FROM {}.{}").format(
        sql.SQL(", ").join(sql.Identifier(c) for c in cols), sql.Identifier(schema), sql.Identifier(table))
    if where:
        q = q + sql.SQL(" WHERE ") + sql.SQL(" AND ").join(sql.SQL(f"({w})") for w in where)
    with conn.cursor(name=f"dp_{uuid.uuid4().hex[:12]}") as cur:
        cur.itersize = FETCH_ROWS
        cur.execute(q, params)
        for row in cur:
            yield dict(zip(cols, row))
    conn.rollback()


def column_condition(col: str) -> str:
    """A safely quoted column name for a WHERE part built here (the value goes in as a parameter)."""
    return '"' + col.replace('"', '""') + '"'
