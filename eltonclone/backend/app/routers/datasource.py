"""Data Sources and Destinations (same table, split by `is_destination`)."""
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from .. import config
from .. import gcp
from ..connectors import test_connection
from ..oauth import PROVIDERS, facebook
from ..db import get_db
from ..models import Datasource, DatasourceType, Pipeline, User
from ..security import current_user, decrypt_secrets, encrypt_secrets
from ..serializers import SECRET_MASK, datasource_out, is_authorized, ok, paginate, type_out

router = APIRouter(prefix="/datasource", tags=["datasource"])
COLUMN_FIELDS = ("host", "port", "database", "username", "project")
CATEGORY_ORDER = ["Google Cloud", "Database", "API", "Pub Sub System", "Google Suite"]


# ---------- types ----------

@router.get("/type")
def list_types(is_destination: int | None = None, include_used_type_only: int = 0,
               user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(DatasourceType).where(DatasourceType.is_active, ~DatasourceType.is_hidden_ui)
    if is_destination == 1:
        q = q.where(DatasourceType.can_be_destination)
    elif is_destination == 0:
        q = q.where(DatasourceType.can_be_source)
    if include_used_type_only:
        used = select(Datasource.datasource_type_id).where(
            Datasource.tenant_id == user.tenant_id, ~Datasource.is_deleted, Datasource.is_destination == bool(is_destination))
        q = q.where(DatasourceType.id.in_(used))
    rows = db.scalars(q).all()
    rows.sort(key=lambda t: (CATEGORY_ORDER.index(t.category) if t.category in CATEGORY_ORDER else 99, t.name.lower()))
    return ok({"datasource_types": [type_out(t) for t in rows]})


@router.get("/type/{type_id}")
def get_type(type_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    t = db.get(DatasourceType, type_id) or _404("type")
    return ok({"datasource_type": type_out(t, full=True)})


# ---------- list / stats ----------

def _counts(db: Session, tenant_id: int, is_destination: bool) -> dict[int, dict]:
    col = Pipeline.destination_datasource_id if is_destination else Pipeline.source_datasource_id
    rows = db.execute(
        select(col, func.count(Pipeline.id),
               func.sum(case((Pipeline.is_active & (Pipeline.status == "failed"), 1), else_=0)))
        .where(Pipeline.tenant_id == tenant_id).group_by(col)
    ).all()
    return {r[0]: {"active": r[1], "failed": int(r[2] or 0)} for r in rows}


@router.get("")
def list_datasources(is_destination: int = 0, page: int = 1, page_size: int = 10, search: str = "",
                     datasource_type_id: int | None = None, status: str = "all", return_as_filter: int = 0,
                     order_by: str = "changed_on", order_direction: str = "descend",
                     user: User = Depends(current_user), db: Session = Depends(get_db)):
    if order_direction not in ("ascend", "descend"):
        raise HTTPException(400, "order_direction must be one of ascend, descend")
    q = select(Datasource).where(Datasource.tenant_id == user.tenant_id, ~Datasource.is_deleted,
                                 Datasource.is_destination == bool(is_destination))
    if return_as_filter:
        rows = db.scalars(q.order_by(Datasource.name)).all()
        return ok([{"id": d.id, "name": d.name, "datasource_type_id": d.datasource_type_id,
                    "datasource_type_code_name": d.type.code_name, "datasource_image_source": d.type.image_source,
                    "project": d.project} for d in rows])
    if search:
        q = q.where(or_(Datasource.name.ilike(f"%{search}%"), Datasource.host.ilike(f"%{search}%")))
    if datasource_type_id:
        q = q.where(Datasource.datasource_type_id == datasource_type_id)
    counts = _counts(db, user.tenant_id, bool(is_destination))
    if status == "needs_authorization":
        q = q.where(~Datasource.is_authorized | (Datasource.token_expires_at < datetime.now(timezone.utc)))
    elif status == "connections_failed":
        q = q.where(Datasource.id.in_([k for k, v in counts.items() if v["failed"]] or [-1]))
    elif status == "not_used":
        q = q.where(Datasource.id.notin_(list(counts) or [-1]))
    sort_col = {"changed_on": Datasource.changed_on, "name": Datasource.name}.get(order_by, Datasource.changed_on)
    q = q.order_by(sort_col.desc() if order_direction == "descend" else sort_col.asc())
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.offset((page - 1) * page_size).limit(page_size)).all()
    return ok([datasource_out(d, counts.get(d.id)) for d in rows], paginate(page, page_size, total))


@router.get("/stats")
def stats(is_destination: int = 0, user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Datasource).where(Datasource.tenant_id == user.tenant_id, ~Datasource.is_deleted,
                                               Datasource.is_destination == bool(is_destination))).all()
    counts = _counts(db, user.tenant_id, bool(is_destination))
    return ok({
        "all": len(rows),
        "needs_authorization": sum(1 for d in rows if not is_authorized(d)),
        "connections_failed": sum(1 for d in rows if counts.get(d.id, {}).get("failed")),
        "not_used": sum(1 for d in rows if d.id not in counts),
    })


# ---------- CRUD ----------

class DatasourceIn(BaseModel):
    datasource_type_id: int | None = None
    is_destination: bool = False
    name: str
    description: str = ""
    config: dict = {}
    default_config: dict | None = None


def _apply_config(d: Datasource, form: list[dict], values: dict):
    """Split submitted form values into columns, plain config and encrypted secrets."""
    secret_keys = {f["key"] for f in form if f.get("secret")}
    secrets = decrypt_secrets(d.secrets_enc)
    plain = dict(d.config or {})
    old_app = (plain.get("app_key") or "").strip()
    for k, v in values.items():
        if k in secret_keys:
            if v != SECRET_MASK:  # unchanged secrets come back masked
                secrets[k] = v
        elif k in COLUMN_FIELDS:
            setattr(d, k, v)
        else:
            plain[k] = v
    if d.type.code_name == "tiktok_shop" and d.is_authorized and (plain.get("app_key") or "").strip() != old_app:
        d.is_authorized = False  # tokens belong to the app that was authorized: authorize the new one
    def current(key):
        return getattr(d, key) if key in COLUMN_FIELDS else plain.get(key) or secrets.get(key)

    missing = [f["label"] for f in form if f.get("required") and not current(f["key"])]
    if missing:
        raise HTTPException(400, f"Missing required fields: {', '.join(missing)}")
    if d.type.code_name == "google_bigquery":
        try:
            derived = gcp.derived_config(secrets.get("json_credentials"), d.project)
        except gcp.GcpError as e:
            raise HTTPException(400, str(e))
        d.project, plain["service_account_email"] = derived["project"], derived["service_account_email"]
    d.config, d.secrets_enc = plain, encrypt_secrets(secrets)


def _get(db: Session, user: User, ds_id: int) -> Datasource:
    d = db.get(Datasource, ds_id)
    if not d or d.tenant_id != user.tenant_id or d.is_deleted:
        _404("datasource")
    return d


def _404(what):
    raise HTTPException(404, f"{what} not found")


@router.post("")
def create(body: DatasourceIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    t = db.get(DatasourceType, body.datasource_type_id) or _404("type")
    if body.is_destination and not t.can_be_destination or not body.is_destination and not t.can_be_source:
        raise HTTPException(400, f"{t.name} cannot be used as {'destination' if body.is_destination else 'data source'}")
    d = Datasource(tenant_id=user.tenant_id, datasource_type_id=t.id, is_destination=body.is_destination,
                   name=body.name.strip() or t.name, description=body.description, default_config=body.default_config,
                   created_by=user.id, is_authorized=t.auth_kind != "oauth", config={})
    d.type = t
    _apply_config(d, (t.destination_form if body.is_destination else t.source_form) or [], body.config)
    db.add(d)
    db.commit()
    return ok({"datasource": datasource_out(d, detail=True)})


@router.get("/{ds_id}")
def detail(ds_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = _get(db, user, ds_id)
    return ok({"datasource": datasource_out(d, _counts(db, user.tenant_id, d.is_destination).get(d.id), detail=True)})


@router.put("/{ds_id}")
def update(ds_id: int, body: DatasourceIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = _get(db, user, ds_id)
    d.name, d.description = body.name.strip() or d.name, body.description
    if body.default_config is not None:
        d.default_config = body.default_config
    _apply_config(d, (d.type.destination_form if d.is_destination else d.type.source_form) or [], body.config)
    db.commit()
    return ok({"datasource": datasource_out(d, detail=True)})


@router.delete("/{ds_id}")
def delete(ds_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = _get(db, user, ds_id)
    col = Pipeline.destination_datasource_id if d.is_destination else Pipeline.source_datasource_id
    if db.scalar(select(func.count(Pipeline.id)).where(col == d.id)):
        raise HTTPException(400, "Delete the connections using this data source first")
    d.is_deleted = True
    db.commit()
    return ok(message="Deleted")


@router.post("/{ds_id}/toggle")
def toggle(ds_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = _get(db, user, ds_id)
    d.is_active = not d.is_active
    db.commit()
    return ok({"is_active": d.is_active})


class TestIn(BaseModel):
    datasource_type_id: int
    config: dict
    datasource_id: int | None = None


@router.post("/test-connection")
def test(body: TestIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    t = db.get(DatasourceType, body.datasource_type_id) or _404("type")
    values = dict(body.config)
    if body.datasource_id:  # editing: fill masked secrets from storage
        d = _get(db, user, body.datasource_id)
        stored = {**decrypt_secrets(d.secrets_enc), **{k: getattr(d, k) for k in COLUMN_FIELDS}}
        values = {k: (stored.get(k) if v == SECRET_MASK else v) for k, v in values.items()}
    success, message = test_connection(t.code_name, values)
    return ok({"success": success, "message": message})


@router.get("/{ds_id}/oauth/authorize-url")
def authorize_url(ds_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = _get(db, user, ds_id)
    if d.type.auth_kind != "oauth":
        raise HTTPException(400, "This type does not use OAuth")
    provider = PROVIDERS.get(d.type.code_name)
    # Each provider needs your own partner app (Shopee Open Platform, TikTok Shop, Meta, Google Ads...).
    if not provider:
        raise HTTPException(501, f"OAuth for {d.type.name} is not supported yet")
    if not provider.configured(d):
        raise HTTPException(501, f"{d.type.name} app is not configured: set its App ID / App Secret on the data source or in backend/.env")
    state = jwt.encode({"ds": d.id, "tenant": d.tenant_id, "exp": datetime.now(timezone.utc) + timedelta(minutes=15)},
                       config.JWT_SECRET, algorithm="HS256")
    return ok({"url": provider.authorize_url(state, oauth_redirect_uri(d.type.code_name), d)})


def _facebook(db: Session, user: User, ds_id: int) -> Datasource:
    d = _get(db, user, ds_id)
    if d.type.code_name != "facebook_ads":
        raise HTTPException(400, "Not a Facebook Ads data source")
    return d


def _store_token(d: Datasource, result: dict):
    d.secrets_enc = encrypt_secrets({**decrypt_secrets(d.secrets_enc), **result["secrets"]})
    d.config = {**(d.config or {}), **result["config"]}
    d.token_expires_at = result["expires_at"]
    d.is_authorized = True


def _accounts_out(accounts: list[dict]) -> list[dict]:
    return [{"id": a["account_id"], "name": a.get("name", ""), "status": a.get("account_status"),
             "currency": a.get("currency")} for a in accounts]


class TokenIn(BaseModel):
    access_token: str


@router.post("/{ds_id}/facebook/token")
def facebook_set_token(ds_id: int, body: TokenIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Use a pasted token instead of the Authorize flow (e.g. a never-expiring System User token)."""
    d = _facebook(db, user, ds_id)
    try:
        result = facebook.inspect_token(body.access_token.strip(), source="manual")
    except facebook.FacebookError as e:
        raise HTTPException(400, f"Facebook: {e}")
    _store_token(d, result)
    db.commit()
    return ok({"datasource": datasource_out(d, detail=True)})


@router.post("/{ds_id}/facebook/check")
def facebook_check(ds_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Re-validate the stored token against Facebook and list the ad accounts it can read."""
    d = _facebook(db, user, ds_id)
    token = decrypt_secrets(d.secrets_enc).get("access_token")
    if not token:
        return ok({"success": False, "message": "Not authorized yet", "accounts": []})
    try:
        result = facebook.inspect_token(token, source=(d.config or {}).get("facebook_token_source", "login"))
        accounts = facebook.ad_accounts(token)
    except facebook.FacebookError as e:
        if e.token_invalid:  # revoked / expired / password changed: needs a new token
            d.is_authorized = False
            db.commit()
        return ok({"success": False, "message": f"Facebook: {e}", "accounts": []})
    _store_token(d, result)
    db.commit()
    return ok({"success": True, "message": f"Token is valid, {len(accounts)} ad accounts available",
               "accounts": _accounts_out(accounts)})


@router.get("/{ds_id}/facebook/ad-accounts")
def facebook_ad_accounts(ds_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = _facebook(db, user, ds_id)
    token = decrypt_secrets(d.secrets_enc).get("access_token")
    if not token:
        raise HTTPException(400, "Authorize this Facebook Ads data source first")
    try:
        accounts = facebook.ad_accounts(token)
    except facebook.FacebookError as e:
        raise HTTPException(502, f"Facebook: {e}")
    return ok(_accounts_out(accounts))


@router.get("/{ds_id}/tiktok_ads/advertisers")
def tiktok_ads_advertisers(ds_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Advertisers the data source's authorization covers (for the connection's account picker)."""
    from ..oauth import tiktok_ads as tta_auth
    from ..runner import tiktok_ads as tta
    d = _get(db, user, ds_id)
    if d.type.code_name != "tiktok_ads":
        raise HTTPException(400, "Not a TikTok Ads data source")
    token = decrypt_secrets(d.secrets_enc).get("access_token")
    if not token:
        raise HTTPException(400, "Authorize this TikTok Ads data source first")
    try:
        found = tta_auth.advertisers_out(tta.Client(tta_auth.app(d), token))
    except tta.TikTokAdsError as e:
        raise HTTPException(502, str(e))
    d.config = {**(d.config or {}), "tiktok_ads_advertisers": found}
    db.commit()
    return ok(found)


@router.get("/{ds_id}/tiktok_ads/stores")
def tiktok_ads_stores(ds_id: int, advertiser_ids: str = "", user: User = Depends(current_user),
                      db: Session = Depends(get_db)):
    """GMV Max stores (TikTok Shops) of the given advertisers, for the connection's store picker."""
    from concurrent.futures import ThreadPoolExecutor
    from ..oauth import tiktok_ads as tta_auth
    from ..runner import tiktok_ads as tta
    d = _get(db, user, ds_id)
    if d.type.code_name != "tiktok_ads":
        raise HTTPException(400, "Not a TikTok Ads data source")
    token = decrypt_secrets(d.secrets_enc).get("access_token")
    if not token:
        raise HTTPException(400, "Authorize this TikTok Ads data source first")
    ids = [x.strip() for x in advertiser_ids.split(",") if x.strip()]
    if not ids:
        raise HTTPException(400, "Select advertisers first")
    client = tta.Client(tta_auth.app(d), token, log=lambda m: None)

    def one(acc):
        try:
            return acc, client.stores(acc), None
        except tta.TikTokAdsError as e:
            return acc, [], str(e)
    stores, failed = {}, 0
    with ThreadPoolExecutor(8) as pool:
        for acc, found, err in pool.map(one, ids):
            failed += bool(err)
            for x in found:
                sid = str(x["store_id"])
                s = stores.setdefault(sid, {"id": sid, "name": x.get("store_name") or "",
                                            "bc_id": str(x.get("store_authorized_bc_id") or ""), "advertisers": 0})
                s["advertisers"] += 1
    return ok({"stores": sorted(stores.values(), key=lambda x: x["name"]), "failed_advertisers": failed})


@router.get("/{ds_id}/pancake/pages")
def pancake_pages(ds_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The Pancake Chat pages the data source's Access Token can see, for the connection's page picker.
    Page tokens stay on the server: only whether the page has one is returned."""
    from ..runner import pancake_chat
    d = _get(db, user, ds_id)
    if d.type.code_name != "pancake":
        raise HTTPException(400, "Not a Pancake Chat data source")
    token = (decrypt_secrets(d.secrets_enc).get("access_token") or "").strip()
    if not token:
        raise HTTPException(400, "Set the Access Token on this data source first")
    try:
        pages = pancake_chat.list_pages(token)
    except pancake_chat.PancakeChatError as e:
        raise HTTPException(502, f"Pancake: {e}")
    return ok([{"id": p["id"], "name": p["name"], "platform": p["platform"], "has_token": bool(p["page_access_token"])}
               for p in pages])


def _rdbms(db: Session, user: User, ds_id: int):
    """Read-only connection to a PostgreSQL data source, for the connection form pickers."""
    from ..runner import rdbms
    d = _get(db, user, ds_id)
    if d.type.code_name != "rdbms_postgres":
        raise HTTPException(400, "Not a PostgreSQL data source")
    try:
        return rdbms, rdbms.connect(d, timeout=10)
    except rdbms.RdbmsError as e:
        raise HTTPException(502, str(e))


@router.get("/{ds_id}/rdbms/schemas")
def rdbms_schemas(ds_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    rd, conn = _rdbms(db, user, ds_id)
    try:
        return ok(rd.schemas(conn))
    finally:
        conn.close()


@router.get("/{ds_id}/rdbms/tables")
def rdbms_tables(ds_id: int, schema: str = "public", user: User = Depends(current_user), db: Session = Depends(get_db)):
    rd, conn = _rdbms(db, user, ds_id)
    try:
        return ok(rd.tables(conn, schema))
    finally:
        conn.close()


@router.get("/{ds_id}/rdbms/columns")
def rdbms_columns(ds_id: int, table: str, schema: str = "public", user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    """Columns with their BigQuery type, the primary key and the column an incremental load would use."""
    rd, conn = _rdbms(db, user, ds_id)
    try:
        cols = rd.columns(conn, schema, table)
        if not cols:
            raise HTTPException(404, f"Table {schema}.{table} not found")
        return ok({"columns": [{"name": c["name"], "type": c["pg_type"], "bigquery_type": rd.bq_type(c)} for c in cols],
                   "primary_key": rd.primary_key(conn, schema, table),
                   "auto_watermark": rd.watermark_column(cols, None)})
    finally:
        conn.close()


def _google(db: Session, user: User, ds_id: int) -> tuple[Datasource, str]:
    d = _get(db, user, ds_id)
    if d.type.code_name != "google_bigquery":
        raise HTTPException(400, "Not a BigQuery data source")
    return d, decrypt_secrets(d.secrets_enc).get("json_credentials")


@router.post("/{ds_id}/google/check")
def google_check(ds_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Permission checklist plus the datasets the service account can see."""
    d, creds = _google(db, user, ds_id)
    try:
        return ok(gcp.check(creds, d.project))
    except gcp.GcpError as e:
        return ok({"success": False, "message": str(e), "checks": [], "datasets": []})


@router.get("/{ds_id}/google/bigquery/datasets")
def google_datasets(ds_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d, creds = _google(db, user, ds_id)
    try:
        return ok(gcp.list_datasets(creds, d.project))
    except gcp.GcpError as e:
        raise HTTPException(502, f"BigQuery: {e}")


def oauth_redirect_uri(code_name: str) -> str:
    return f"{config.API_PUBLIC_URL.rstrip('/')}/api/v1/oauth/callback/{code_name}"


oauth_router = APIRouter(prefix="/oauth", tags=["oauth"])


@oauth_router.get("/callback/{code_name}/{path_state}")
def oauth_callback_state_in_path(code_name: str, path_state: str, request: Request, code: str = "",
                                 error_description: str = "", db: Session = Depends(get_db)):
    """Providers without a state parameter (Shopee) get it in the redirect URL's path."""
    return oauth_callback(code_name, request, path_state, code, "", error_description, db)


@oauth_router.get("/callback/{code_name}")
def oauth_callback(code_name: str, request: Request, state: str = "", code: str = "", auth_code: str = "",
                   error_description: str = "", db: Session = Depends(get_db)):
    """Browser lands here after the provider's login page; store the token, then go back to the UI."""
    ui = config.FRONTEND_URL.rstrip("/")
    code = code or auth_code  # TikTok for Business sends auth_code
    try:
        payload = jwt.decode(state, config.JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        return RedirectResponse(f"{ui}/app/datasource?auth_error={quote('Authorization link expired, please try again')}")
    d = db.get(Datasource, payload["ds"])
    back = f"{ui}/app/{'destination' if d and d.is_destination else 'datasource'}/{payload['ds']}"
    if not d or d.tenant_id != payload["tenant"] or d.type.code_name != code_name:
        return RedirectResponse(f"{ui}/app/datasource?auth_error={quote('Data source not found')}")
    if not code:
        return RedirectResponse(f"{back}?auth_error={quote(error_description or 'Authorization was cancelled')}")
    try:
        provider = PROVIDERS[code_name]
        extra = {"params": dict(request.query_params)} if getattr(provider, "WANTS_PARAMS", False) else {}
        result = provider.exchange_code(code, oauth_redirect_uri(code_name), d, **extra)
    except Exception as e:  # provider errors go back to the UI as a message
        return RedirectResponse(f"{back}?auth_error={quote(str(e))}")
    _store_token(d, result)
    db.commit()
    return RedirectResponse(f"{back}?authorized=1")
