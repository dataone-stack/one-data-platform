"""Seed the type catalog, a tenant and an admin user.

    python -m app.seed --email admin@example.com --password secret [--tenant onegroup]
"""
import argparse
import json
from pathlib import Path

from sqlalchemy import select

from .db import Base, SessionLocal, engine
from .models import DatasourceType, Tenant, User
from .security import hash_password

SEED = Path(__file__).parent / "seed_data"


def seed_types(db):
    catalog = json.loads((SEED / "datasource_types.json").read_text(encoding="utf-8"))
    schemas = json.loads((SEED / "source_config_schemas.json").read_text(encoding="utf-8"))
    ranges = schemas.pop("_time_ranges")
    rdbms = schemas.pop("_rdbms")
    for t in catalog:
        code = t["code_name"]
        sc = schemas.get(code) or (rdbms if code.startswith("rdbms_") else None)
        if sc is not None:
            sc = {**sc, "time_ranges": ranges.get(code, ranges["default"])}
        row = db.get(DatasourceType, t["id"]) or DatasourceType(id=t["id"])
        for k in ("code_name", "name", "category", "image_source", "auth_kind", "oauth_provider", "can_be_source",
                  "can_be_destination", "can_hash_columns", "can_list_columns", "can_test_connection",
                  "has_default_settings", "ignore_destination_table_name_config", "source_form", "destination_form"):
            setattr(row, k, t[k])
        row.source_config_schema = sc
        db.merge(row)
    return len(catalog)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tenant", default="onegroup")
    ap.add_argument("--email", required=True)
    ap.add_argument("--password", required=True)
    args = ap.parse_args()

    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        n = seed_types(db)
        tenant = db.scalar(select(Tenant).where(Tenant.code == args.tenant))
        if not tenant:
            tenant = Tenant(code=args.tenant, name=args.tenant)
            db.add(tenant)
            db.flush()
        user = db.scalar(select(User).where(User.email == args.email))
        if not user:
            db.add(User(tenant_id=tenant.id, email=args.email, password_hash=hash_password(args.password),
                        first_name="Admin", roles=["Tenant Admin", "Data Practitioner"]))
        db.commit()
    print(f"Seeded {n} datasource types, tenant '{args.tenant}', user {args.email}")


if __name__ == "__main__":
    main()
