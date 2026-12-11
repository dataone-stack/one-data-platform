"""Copy every table of the current database (DATABASE_URL, e.g. the SQLite file) into another one (PostgreSQL).

    set TARGET_DATABASE_URL=postgresql+psycopg2://user:password@localhost:5432/eltonclone
    python -m app.copy_db

The target database must exist and be empty; tables are created there. Then point DATABASE_URL at it in
backend/.env and restart the API and the worker. Encrypted secrets are copied as they are, so keep FERNET_KEY.
"""
import os
import sys

from sqlalchemy import create_engine, func, select, text

from .db import Base, engine as source, migrate


def main():
    target_url = os.getenv("TARGET_DATABASE_URL", "")
    if not target_url:
        sys.exit("Set TARGET_DATABASE_URL to the PostgreSQL database to copy into")
    migrate()  # bring the source up to the current tables / columns first
    target = create_engine(target_url)
    Base.metadata.create_all(target)
    with source.connect() as src, target.begin() as dst:
        for table in Base.metadata.sorted_tables:  # parents before children (foreign keys)
            if dst.execute(select(func.count()).select_from(table)).scalar():
                sys.exit(f"Target table {table.name} is not empty: copy into an empty database")
        for table in Base.metadata.sorted_tables:
            rows = [dict(r._mapping) for r in src.execute(select(table))]
            if rows:
                dst.execute(table.insert(), rows)
            print(f"{table.name}: {len(rows)} rows")
        if target.dialect.name == "postgresql":
            # Continue ids after the copied rows.
            for table in Base.metadata.sorted_tables:
                pk = list(table.primary_key.columns)
                if len(pk) == 1 and pk[0].autoincrement in (True, "auto") and str(pk[0].type) == "INTEGER":
                    dst.execute(text(f"SELECT setval(pg_get_serial_sequence('{table.name}', '{pk[0].name}'), "
                                     f"COALESCE((SELECT MAX({pk[0].name}) FROM {table.name}), 0) + 1, false)"))
    print("Done. Set DATABASE_URL to the target in backend/.env and restart the API and the worker.")


if __name__ == "__main__":
    main()
