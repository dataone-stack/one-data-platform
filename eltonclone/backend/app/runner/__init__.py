"""Executes one connection run (stand-in for the Airflow DAG until Airflow is deployed).

Task ids match the DAG Elton generates: extract_data -> process_<entity>.load_data_<entity>.
Runs are queued by the Run button or the scheduler and executed by the worker process (app.worker, see app.jobs).
"""
import hashlib
import json
import os
import shutil
import tempfile
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select

from .. import config, jobs
from ..airflow import planned_tasks, source_entities
from ..db import SessionLocal
from ..models import Pipeline, PipelineRun
from ..oauth.facebook import FacebookError
from ..security import decrypt_secrets, encrypt_secrets
from . import facebook_ads as fb
from . import pancake_chat as pch
from . import pancake_pos as pc
from . import rdbms as rd
from . import shopee as sp
from . import tiktok_ads as tta
from . import tiktok_shop as tts
from . import vietful as vf
from .bigquery_load import Loader

MAX_LOG_LINES = 200


class RunError(RuntimeError):
    pass


def _expired(at: datetime | None) -> bool:
    if at is not None and at.tzinfo is None:
        at = at.replace(tzinfo=timezone.utc)
    return bool(at and at < datetime.now(timezone.utc))


# ---------- sources ----------
# Each source adapter: problems(p) for preflight, accounts(), extract(account, entity, start, end, full),
# skippable(error), load_mode(entity), key_columns / column_type, date_field and a cancellable sleep.
# load_mode: "window" = replace the scanned date window on date_field, "merge" = upsert rows by _row_key,
# "replace" = full snapshot, replaces every row of the account.

class _Facebook:
    date_field = "date_start"

    @staticmethod
    def problems(p: Pipeline) -> list[str]:
        src, sc, out = p.source, p.source_config or {}, []
        if not src.is_authorized or not decrypt_secrets(src.secrets_enc).get("access_token") or _expired(src.token_expires_at):
            out.append(f"Data source {src.name} is not authorized (or its token expired): authorize it first")
        if not sc.get("account_ids"):
            out.append("Select at least one ad account in Source Config")
        entities = sc.get("data_to_extract") or []
        if "ad_creatives" in entities and "ads" not in entities:
            out.append("Ad Creatives needs Ads to be selected too")
        return out

    def __init__(self, p: Pipeline, db, log, should_stop):
        self.sc = p.source_config or {}
        self.client = fb.Client(decrypt_secrets(p.source.secrets_enc)["access_token"], should_stop, log)
        self.sleep, self.key_columns, self.column_type = self.client._sleep, fb.key_columns, fb.column_type

    def accounts(self) -> list[str]:
        return [str(a).removeprefix("act_") for a in self.sc.get("account_ids") or []]

    @staticmethod
    def label(acc: str) -> str:
        return f"act_{acc}"

    def extract(self, acc: str, e: str, start: date, end: date, full: bool) -> list[dict]:
        if e == "ads_insights":
            return fb.extract_insights(self.client, acc, start, end, self.sc)
        return fb.extract_entity(self.client, acc, e)

    def skippable(self, err: Exception) -> bool:
        return isinstance(err, FacebookError) and self.sc.get("ignore_invalid_accounts", True) and err.code not in fb.RETRY_CODES

    @staticmethod
    def load_mode(e: str) -> str:
        return "window" if e == "ads_insights" else "replace"


class _PancakePos:
    """One shop per data source (Shop ID + API Key on the data source)."""
    date_field = None

    @staticmethod
    def problems(p: Pipeline) -> list[str]:
        src = p.source
        if not (src.config or {}).get("shop_id") or not decrypt_secrets(src.secrets_enc).get("api_key"):
            return [f"Data source {src.name} needs a Shop ID and an API Key"]
        return []

    def __init__(self, p: Pipeline, db, log, should_stop):
        self.shop_id = str(p.source.config["shop_id"]).strip()
        self.client = pc.Client(decrypt_secrets(p.source.secrets_enc)["api_key"].strip(), self.shop_id, should_stop, log)
        self.sleep, self.key_columns, self.column_type = self.client._sleep, pc.key_columns, pc.column_type
        self._name_shop = None

    def accounts(self) -> list[str]:
        return [self.shop_id]

    @staticmethod
    def label(acc: str) -> str:
        return f"shop {acc}"

    def name_shop(self) -> str:
        """The shop's name in Pancake, read once per run: lets queries tell shops apart by name."""
        if self._name_shop is None:
            self._name_shop = pc.shop(self.shop_id, self.client.api_key).get("name") or self.shop_id
            self.client.log(f"name_shop = {self._name_shop}")
        return self._name_shop

    def extract(self, acc: str, e: str, start: date, end: date, full: bool) -> list[dict]:
        name = self.name_shop()
        return ({**r, "name_shop": name} for r in pc.extract(self.client, e, start, end, full))

    @staticmethod
    def skippable(err: Exception) -> bool:
        return False

    @staticmethod
    def load_mode(e: str) -> str:
        return pc.ENTITIES[e]["mode"]


class _Vietful:
    """One VietFul partner per data source (Realm + Client ID on the data source, Client Secret as a secret)."""
    date_field = None

    @staticmethod
    def problems(p: Pipeline) -> list[str]:
        src, out = p.source, []
        cfg = src.config or {}
        if not cfg.get("realm") or not cfg.get("client_id") or not decrypt_secrets(src.secrets_enc).get("client_secret"):
            out.append(f"Data source {src.name} needs a Realm, a Client ID and a Client Secret")
        entities = (p.source_config or {}).get("data_to_extract") or []
        if "outbound_request_finance" in entities and "outbound_request" not in entities:
            out.append("Outbound Request Finance needs Outbound Request to be selected too")
        return out

    def __init__(self, p: Pipeline, db, log, should_stop):
        cfg, self.sc = p.source.config, p.source_config or {}
        self.realm, self.client_id = str(cfg["realm"]).strip(), str(cfg["client_id"]).strip()
        self.client = vf.Client(self.realm, self.client_id, decrypt_secrets(p.source.secrets_enc)["client_secret"].strip(),
                                should_stop, log)
        self.sleep, self.column_type = self.client._sleep, vf.column_type
        self._ors: list[dict] | None = None  # outbound requests of the run, also used for their finance
        # VietFul has no endpoint giving the account's name: rows carry the data source name and the partner id
        # (from the login token) so accounts sharing a dataset can be told apart.
        self.name_account, self._partner_id = p.source.name, None

    def accounts(self) -> list[str]:
        return [f"{self.realm}:{self.client_id}"]

    @staticmethod
    def label(acc: str) -> str:
        return f"partner {acc}"

    def extract(self, acc: str, e: str, start: date, end: date, full: bool) -> list[dict]:
        if e in ("outbound_request", "outbound_request_finance") and self._ors is None:
            self._ors = vf.extract(self.client, "outbound_request", start, end, self.sc)
        if e == "outbound_request":
            rows = [dict(r) for r in self._ors]
        else:
            ids = [r["or_id"] for r in self._ors or [] if r.get("or_id") is not None]
            rows = vf.extract(self.client, e, start, end, self.sc, ids)
        if self._partner_id is None:
            self._partner_id = self.client.partner_id() or ""
            self.client.log(f"name_account = {self.name_account}, partner_id = {self._partner_id or 'not in token'}")
        for r in rows:
            r.update(name_account=self.name_account, partner_id=self._partner_id or None)
        return rows

    def key_columns(self, e: str, sc: dict) -> list[str]:
        return vf.key_columns(e, sc)

    @staticmethod
    def skippable(err: Exception) -> bool:
        return False

    def load_mode(self, e: str) -> str:
        return vf.load_mode(e, self.sc)

    def keeps_history(self, e: str) -> bool:
        return vf.keeps_history(e, self.sc)

    def partition(self, e: str) -> str | None:
        return "date_record" if self.keeps_history(e) else None


class _TikTokShop:
    """One seller authorization per data source; every shop it covers is an account (shop id)."""
    date_field = None

    @staticmethod
    def problems(p: Pipeline) -> list[str]:
        from ..oauth import tiktok_shop as auth
        src = p.source
        secrets = decrypt_secrets(src.secrets_enc)
        if not auth.configured(src):
            return [f"Data source {src.name} has no complete TikTok Shop app: set its App Key / App Secret / Service ID "
                    "(or the default app in backend/.env)"]
        if not src.is_authorized or not secrets.get("refresh_token") or _expired(src.token_expires_at):
            return [f"Data source {src.name} is not authorized (or its authorization expired): authorize it first"]
        return []

    def __init__(self, p: Pipeline, db, log, should_stop):
        from ..oauth import tiktok_shop as auth
        self.src, self.db, self.log = p.source, db, log
        s = decrypt_secrets(self.src.secrets_enc)

        def store(t: dict):
            result = auth.token_result(t)
            self.src.secrets_enc = encrypt_secrets({**decrypt_secrets(self.src.secrets_enc), **result["secrets"]})
            self.src.config = {**(self.src.config or {}), **result["config"]}
            self.src.token_expires_at = result["expires_at"] or self.src.token_expires_at
            db.commit()
            log(f"Access token refreshed, valid until {result['config']['tiktok_access_token_expires_at']}")

        self.client = tts.Client(auth.app(self.src), s["access_token"], s.get("refresh_token"), should_stop, log, store)
        self.sleep, self.key_columns, self.column_type = self.client._sleep, tts.key_columns, tts.column_type
        expires = (self.src.config or {}).get("tiktok_access_token_expires_at")
        if not expires or datetime.fromisoformat(expires) < datetime.now(timezone.utc) + timedelta(days=1):
            self.client.renew()  # 7-day token: renew a day ahead so a long run doesn't hit the expiry
        self._shops = None

    def shops(self) -> dict[str, dict]:
        if self._shops is None:
            found = self.client.shops()
            self._shops = {str(s["id"]): s for s in found}
            self.src.config = {**(self.src.config or {}), "tiktok_shops": [
                {k: s.get(k) for k in ("id", "name", "region", "code", "seller_type")} for s in found]}
            self.db.commit()
            self.log("Shops: " + ", ".join(f"{s.get('name')} ({s.get('region')})" for s in found))
        return self._shops

    def accounts(self) -> list[str]:
        return list(self.shops())

    def label(self, acc: str) -> str:
        return f"shop {self.shops().get(acc, {}).get('name') or acc}"

    def extract(self, acc: str, e: str, start: date, end: date, full: bool) -> list[dict]:
        shop = self.shops()[acc]
        rows = tts.extract(self.client, shop["cipher"], e, start, end, full)
        for r in rows:
            r.update(name_shop=shop.get("name"), shop_code=shop.get("code"))
        return rows

    @staticmethod
    def skippable(err: Exception) -> bool:
        return False

    @staticmethod
    def load_mode(e: str) -> str:
        return tts.ENTITIES[e]["mode"]


_SHOPEE_LOCKS: dict[int, threading.Lock] = {}


class _Shopee:
    """One shop authorization per data source (one account: the shop). Tables are shopee_<type>_<suffix> as in
    Elton, the suffix being the data source's Account name or else the shop name."""
    date_field = None

    @staticmethod
    def problems(p: Pipeline) -> list[str]:
        from ..oauth import shopee as auth
        src = p.source
        if not auth.configured(src):
            return [f"Data source {src.name} has no Shopee app: set its Partner ID / Partner Key (or SHOPEE_PARTNER_ID / "
                    "SHOPEE_PARTNER_KEY in backend/.env)"]
        if (not src.is_authorized or not decrypt_secrets(src.secrets_enc).get("refresh_token")
                or not (src.config or {}).get("shopee_shop_id") or _expired(src.token_expires_at)):
            return [f"Data source {src.name} is not authorized (or its authorization expired): authorize it first"]
        return []

    def __init__(self, p: Pipeline, db, log, should_stop):
        from ..oauth import shopee as auth
        self.src, self.sc, self.log = p.source, p.source_config or {}, log
        cfg = self.src.config or {}
        self.shop_id = str(cfg["shopee_shop_id"])
        self.app = auth.app(self.src)
        self.client = sp.Client(self.app, self.shop_id, decrypt_secrets(self.src.secrets_enc)["access_token"],
                                self._renew, should_stop, log)
        self.sleep, self.column_type = self.client._sleep, sp.column_type
        expires = cfg.get("shopee_access_token_expires_at")
        if not expires or datetime.fromisoformat(expires) < datetime.now(timezone.utc) + timedelta(minutes=30):
            self.client.renew()  # 4-hour token
        self._info: dict | None = None
        self._shop: sp.Shop | None = None

    def _renew(self) -> str:
        """Refresh tokens are single use: one refresh at a time per data source, and a token another run just
        stored is used instead of refreshing again."""
        from ..models import Datasource
        from ..oauth import shopee as auth
        lock = _SHOPEE_LOCKS.setdefault(self.src.id, threading.Lock())
        with lock, SessionLocal() as s:
            d = s.get(Datasource, self.src.id)
            sec, cfg = decrypt_secrets(d.secrets_enc), d.config or {}
            exp = cfg.get("shopee_access_token_expires_at")
            if (sec.get("access_token") and sec["access_token"] != self.client.access_token and exp
                    and datetime.fromisoformat(exp) > datetime.now(timezone.utc) + timedelta(minutes=10)):
                return sec["access_token"]
            if not sec.get("refresh_token"):
                raise sp.ShopeeError("Shopee access token expired and there is no refresh token: re-authorize the data source")
            t = sp.refresh_token(self.app, sec["refresh_token"], self.shop_id)
            auth_exp = cfg.get("shopee_auth_expires_at")
            result = auth.token_result(t, self.shop_id, None, datetime.fromisoformat(auth_exp) if auth_exp else None)
            d.secrets_enc = encrypt_secrets({**sec, **result["secrets"]})
            d.config = {**cfg, **result["config"]}
            d.token_expires_at = result["expires_at"]
            s.commit()
            self.log(f"Access token refreshed, valid until {result['config']['shopee_access_token_expires_at']}")
            return t["access_token"]

    def info(self) -> dict:
        if self._info is None:
            try:
                self._info = self.client.shop_info()
            except sp.ShopeeError as e:
                if e.retryable:
                    raise
                self.log(f"Shop info not read: {e}")
                self._info = {}
            if self._info.get("shop_name"):
                self.log(f"Shop: {self._info['shop_name']} ({self._info.get('region')}, ID {self.shop_id})")
        return self._info

    def accounts(self) -> list[str]:
        self.info()
        return [self.shop_id]

    def label(self, acc: str) -> str:
        return f"shop {self.shop_name or acc}"

    @property
    def shop_name(self) -> str:
        return (self._info or {}).get("shop_name") or (self.src.config or {}).get("shopee_shop_name") or ""

    def extract(self, acc: str, e: str, start: date, end: date, full: bool):
        if self._shop is None:
            self._shop = sp.Shop(self.client, start, end, full, self.sc)
        rows = self._shop.extract(e)
        for r in rows:
            r["name_shop"] = self.shop_name
        return rows

    def done_account(self, acc: str):
        self._shop = None

    @staticmethod
    def key_columns(e: str, sc: dict) -> list[str]:
        return sp.key_columns(e, sc)

    @staticmethod
    def skippable(err: Exception) -> bool:
        return False

    @staticmethod
    def load_mode(e: str) -> str:
        return "merge"

    @staticmethod
    def keeps_history(e: str) -> bool:
        return bool(sp.ENTITIES[e].get("history"))

    @staticmethod
    def partition(e: str) -> str | None:
        return sp.ENTITIES[e]["partition"]

    def table(self, e: str) -> str:
        name = sp.suffix((self.src.config or {}).get("account_name") or self.shop_name) or self.shop_id
        return f"shopee_{e}_{name}"


class _PancakeChat:
    """One Pancake user (User Access Token on the data source); every selected page is an account.
    Pancake limits calls per page, so several pages are read at once."""
    date_field = None
    parallel_accounts = pch.PARALLEL_PAGES

    @staticmethod
    def problems(p: Pipeline) -> list[str]:
        src, out = p.source, []
        if not decrypt_secrets(src.secrets_enc).get("access_token"):
            out.append(f"Data source {src.name} needs an Access Token (Pancake → Account → Personal Settings)")
        if not (p.source_config or {}).get("pancake_page_ids"):
            out.append("Select at least one page in Source Config")
        return out

    def __init__(self, p: Pipeline, db, log, should_stop):
        self.sc = p.source_config or {}
        self.client = pch.Client(decrypt_secrets(p.source.secrets_enc)["access_token"].strip(), should_stop, log)
        self.sleep, self.column_type = self.client._sleep, pch.column_type
        self._convs: dict[str, list[dict]] = {}

    def accounts(self) -> list[str]:
        pages = self.client.pages()
        self.client.log(f"{len(pages)} active page(s) for this token, "
                        f"{sum(1 for x in pages.values() if x.get('page_access_token'))} with a page token")
        return [str(x) for x in self.sc.get("pancake_page_ids") or []]

    def label(self, acc: str) -> str:
        page = (self.client._pages or {}).get(acc)
        return f"page {page['name']} ({acc})" if page and page.get("name") else f"page {acc}"

    def extract(self, acc: str, e: str, start: date, end: date, full: bool):
        def convs() -> list[dict]:
            # Read once per page, used by both conversations and messages (dropped once the page is done).
            if acc not in self._convs:
                self._convs[acc] = list(pch.conversations(self.client, acc, start, end))
                self.client.log(f"{self.label(acc)}: {len(self._convs[acc])} conversations in the window")
            return self._convs[acc]
        return pch.extract(self.client, acc, e, start, end, full, convs)

    def done_account(self, acc: str):
        self._convs.pop(acc, None)

    @staticmethod
    def key_columns(e: str, sc: dict) -> list[str]:
        return pch.KEYS[e]

    @staticmethod
    def skippable(err: Exception) -> bool:
        return isinstance(err, pch.PageError)  # this page can't be read: skip it, load the others

    @staticmethod
    def load_mode(e: str) -> str:
        return "merge"

    @staticmethod
    def table(e: str) -> str:
        return f"pancake_{e}"  # Elton's table names


class _TikTokAds:
    """One advertiser authorization per data source (long-term access token); every selected advertiser is an
    account. Tables and their keys depend on the report type (see runner/tiktok_ads.py)."""
    date_field = "stat_time_day"

    @staticmethod
    def problems(p: Pipeline) -> list[str]:
        src, sc, out = p.source, p.source_config or {}, []
        if not decrypt_secrets(src.secrets_enc).get("access_token"):
            out.append(f"Data source {src.name} is not authorized: authorize it first")
        if not sc.get("account_ids"):
            out.append("Select at least one advertiser in Source Config")
        return out + tta.problems(sc)

    def __init__(self, p: Pipeline, db, log, should_stop):
        from ..oauth import tiktok_ads as auth
        self.sc, self.dc, self.src = p.source_config or {}, p.destination_config or {}, p.source
        self.client = tta.Client(auth.app(p.source), decrypt_secrets(p.source.secrets_enc)["access_token"],
                                 should_stop, log)
        self.sleep, self.column_type = self.client._sleep, tta.column_type
        self._names: dict[str, str] | None = None
        self._stores: dict[str, list[dict]] = {}
        self._gmv: dict[str, tta.GmvMax] = {}

    def names(self) -> dict[str, str]:
        if self._names is None:
            try:
                self._names = {a["advertiser_id"]: a["advertiser_name"] for a in self.client.advertisers()}
            except tta.TikTokAdsError as e:
                self.client.log(f"Advertiser names not read: {e}")
                self._names = {}
        return self._names

    def accounts(self) -> list[str]:
        accs = [str(a) for a in self.sc.get("account_ids") or []]
        names = self.names()
        missing = [a for a in accs if names and a not in names]
        if missing:
            self.client.log(f"Not authorized for this token: {', '.join(missing)}")
        return accs

    def label(self, acc: str) -> str:
        name = (self._names or {}).get(acc)
        return f"advertiser {name} ({acc})" if name else f"advertiser {acc}"

    def extract(self, acc: str, e: str, start: date, end: date, full: bool):
        def stores() -> list[dict]:
            # The advertiser's GMV Max stores; with stores picked in Source Config, only those.
            if acc not in self._stores:
                found, picked = self.client.stores(acc), {str(x) for x in self.sc.get("gmv_max_stores") or []}
                self._stores[acc] = [x for x in found if not picked or str(x["store_id"]) in picked]
                self.client.log(f"{self.label(acc)}: GMV Max stores " + (", ".join(
                    f"{x.get('store_name') or x['store_id']} ({x['store_id']})" for x in self._stores[acc]) or "none"))
            return self._stores[acc]
        def gmv() -> tta.GmvMax:
            if acc not in self._gmv:
                self._gmv[acc] = tta.GmvMax(self.client, acc, start, end)
            return self._gmv[acc]
        return tta.extract(self.client, {"advertiser_id": acc, "advertiser_name": self.names().get(acc)},
                           e, start, end, self.sc, stores, gmv)

    def done_account(self, acc: str):
        self._stores.pop(acc, None)
        self._gmv.pop(acc, None)

    @staticmethod
    def key_columns(e: str, sc: dict) -> list[str]:
        return tta.key_columns(e, sc)

    def skippable(self, err: Exception) -> bool:
        return isinstance(err, tta.AdvertiserError) and bool(self.sc.get("ignore_invalid_accounts", True))

    @staticmethod
    def load_mode(e: str) -> str:
        return "replace" if e == "ad_report" else "merge"

    @staticmethod
    def partition(e: str) -> str | None:
        return "create_time" if e == "ad_report" else "stat_time_day"  # as Elton's <table> / <table>_ad

    def table(self, e: str) -> str:
        return tta.table(e, self.dc)


class _Postgres:
    """Database source: one task group per table (check_table_state -> extract_data -> load_data_<table>)."""
    kind = "rdbms"

    @staticmethod
    def problems(p: Pipeline) -> list[str]:
        src, out = p.source, []
        if not (src.host and src.database and src.username and decrypt_secrets(src.secrets_enc).get("password")):
            out.append(f"Data source {src.name} needs host, database, user and password")
        if not _tables(p):
            out.append("Select at least one table in Source Config")
        if p.load_strategy not in ("merge", "overwrite", "append"):
            out.append("Choose a load strategy")
        if (p.source_config or {}).get("extract_mode") == "incremental" and p.load_strategy == "overwrite":
            out.append("Incremental extract cannot use the Overwrite strategy (it would keep only the new rows): use Merge or Append")
        return out


SOURCES = {"facebook_ads": _Facebook, "pancake_pos": _PancakePos, "pancake": _PancakeChat, "vietful": _Vietful, "tiktok_shop": _TikTokShop, "tiktok_ads": _TikTokAds, "shopee": _Shopee,
           "rdbms_postgres": _Postgres}
DESTINATIONS = {"google_bigquery"}


def supported(p: Pipeline) -> bool:
    return p.source.type.code_name in SOURCES and p.destination.type.code_name in DESTINATIONS


def preflight(p: Pipeline) -> list[str]:
    """Problems that would make a run fail right away; checked before starting so the user sees them on Run."""
    if not supported(p):
        return [f"Running {p.source.type.name} → {p.destination.type.name} is not supported yet"]
    problems = SOURCES[p.source.type.code_name].problems(p)
    if getattr(SOURCES[p.source.type.code_name], "kind", "api") == "api" and not source_entities(p):
        problems.append("Select at least one type of data in Source Config")
    if not decrypt_secrets(p.destination.secrets_enc).get("json_credentials"):
        problems.append(f"Destination {p.destination.name} has no JSON credentials")
    if not (p.destination_config or {}).get("destination_dataset"):
        problems.append("Set the destination dataset")
    return problems


def start(run_id: int, conf: dict):
    """Called once a run is queued. The worker process picks queued runs up, so there is nothing to do here
    (tests replace this with a synchronous execute)."""


# ---------- window ----------

def _today() -> date:
    return datetime.now(ZoneInfo(config.TIMEZONE)).date()


def window(p: Pipeline, conf: dict, has_loaded: bool) -> tuple[date, date]:
    sc, today = p.source_config or {}, _today()
    mode = conf.get("run_type", "manual")
    if mode == "partial_reload":
        if not conf.get("start_date") or not conf.get("end_date"):
            raise RunError("Partial reload needs a start and end date")
        return date.fromisoformat(conf["start_date"][:10]), date.fromisoformat(conf["end_date"][:10])
    first = date.fromisoformat(str(sc.get("first_load_start_date") or (today - timedelta(days=1)))[:10])
    if mode == "full_reload" or not has_loaded:
        return first, today
    days = max(1, int(sc.get("backload_time_to_scan") or 86400) // 86400)
    return max(first, today - timedelta(days=days)), today


# ---------- execution ----------

class _State:
    """Run row + task list, persisted after every change so the UI can poll progress."""

    def __init__(self, db, run: PipelineRun, task_ids: list[str]):
        self.db, self.run = db, run
        self._lock = threading.RLock()  # accounts read in parallel log from several threads
        self.tasks = {t: {"task_id": t, "label": t, "status": None, "attempted_number": 0, "error_message": None,
                          "rows": None, "start_time": None, "end_time": None, "logs": []} for t in task_ids}
        self.save()

    def save(self):
        with self._lock:
            self.run.tasks = [dict(t) for t in self.tasks.values()]
            self.db.commit()

    def log(self, task_id: str, line: str):
        with self._lock:
            t = self.tasks[task_id]
            t["logs"] = (t["logs"] + [f"{datetime.now(ZoneInfo(config.TIMEZONE)):%H:%M:%S} {line}"])[-MAX_LOG_LINES:]
            self.save()

    def set(self, task_id: str, status: str, error: str | None = None, rows: int | None = None):
        with self._lock:
            t, now = self.tasks[task_id], datetime.now(timezone.utc).isoformat()
            if status == "running":
                t.update(start_time=now, attempted_number=t["attempted_number"] + 1)
            elif status in ("success", "failed", "skipped", "upstream_failed", "terminated"):
                t["end_time"] = now
            t.update(status=status, error_message=error)
            if rows is not None:
                t["rows"] = rows
            self.save()

    def stopped(self) -> bool:
        with SessionLocal() as s:
            return s.scalar(select(PipelineRun.status).where(PipelineRun.id == self.run.id)) == "terminated"


def _widen(old: str | None, new: str) -> str:
    """Column type that holds both: ints and floats become FLOAT64, anything else mixed becomes STRING."""
    if old is None or old == new:
        return new
    if {old, new} <= {"INT64", "FLOAT64"}:
        return "FLOAT64"
    return "STRING"


def _row_key(acc: str, row: dict, cols: list[str]) -> str:
    return hashlib.sha1(json.dumps([acc] + [row.get(c) for c in cols], default=str).encode()).hexdigest()


def execute(run_id: int, conf: dict | None = None):
    db = SessionLocal()
    workdir = tempfile.mkdtemp(prefix=f"run{run_id}_")
    run = db.get(PipelineRun, run_id)
    p = db.get(Pipeline, run.pipeline_id)
    conf = conf or run.conf or {"run_type": run.run_type}
    if run.status == "queued":  # claimed by jobs.claim normally; executed directly in tests
        run.status, run.start_time = "running", datetime.now(timezone.utc)
        p.status, p.last_run = "running", run.start_time
    state = _State(db, run, planned_tasks(p))
    error = None
    try:
        if getattr(SOURCES.get(p.source.type.code_name), "kind", "api") == "rdbms":
            _execute_rdbms(p, run, conf, state, workdir)
        else:
            _execute(p, run, conf, state, workdir)
    except fb.Cancelled:
        error = "Terminated by user"
    except Exception as e:  # anything unexpected fails the run with its message
        error = str(e) or e.__class__.__name__
        traceback.print_exc()
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
        db.refresh(run)
        terminated = run.status == "terminated"
        for t in state.tasks.values():
            if t["status"] == "running" and error and not terminated:
                t["error_message"] = t.get("error_message") or error[:1000]  # the step that broke shows why
            if t["status"] in (None, "running"):
                t["status"] = "terminated" if terminated else ("failed" if t["status"] == "running" else "upstream_failed")
        failed = [t for t in state.tasks.values() if t["status"] == "failed"]
        now = datetime.now(timezone.utc)
        if not terminated:
            run.status = "failed" if (error or failed) else "success"
            run.end_time = now
            run.duration = (now - run.start_time.replace(tzinfo=run.start_time.tzinfo or timezone.utc)).total_seconds()
            run.error_message = error or (f"{len(failed)} task(s) failed: " + "; ".join(
                f"{t['task_id']}: {t['error_message']}" for t in failed) if failed else None)
        p.status = run.status
        state.save()
        try:
            retry = jobs.maybe_retry(db, p, run)
            if retry:
                print(f"run {run.id} failed, retry {retry.attempt} queued for {retry.not_before}")
        finally:
            db.close()


def _execute(p: Pipeline, run: PipelineRun, conf: dict, state: _State, workdir: str):
    sc, dc = p.source_config or {}, p.destination_config or {}
    entities = source_entities(p)
    with SessionLocal() as s:
        has_loaded = s.scalar(select(PipelineRun.id).where(PipelineRun.pipeline_id == p.id, PipelineRun.status == "success").limit(1)) is not None
    start, end = window(p, conf, has_loaded)
    full_reload = conf.get("run_type") == "full_reload"
    full_load = full_reload or not has_loaded
    run_ts = datetime.now(timezone.utc)
    extracted_at = run_ts.isoformat()

    # ----- extract_data -----
    ex = "extract_data"
    state.set(ex, "running")
    src = SOURCES[p.source.type.code_name](p, state.db, lambda m: state.log(ex, m), state.stopped)
    accounts = src.accounts()
    state.log(ex, f"{len(accounts)} account(s), data {', '.join(entities)}; {start} → {end} ({conf.get('run_type', 'manual')})")
    files = {e: open(os.path.join(workdir, f"{e}.ndjson"), "w", encoding="utf-8") for e in entities}
    counts, columns = {e: 0 for e in entities}, {e: {} for e in entities}
    ok_accounts, delay = [], float(sc.get("delay_between_account") or 0) * 60
    # A type of data that cannot be read (e.g. a feature the shop has no access to) fails on its own: it is not
    # loaded at all (a partial load would replace good rows), the other types still load.
    failed: dict[str, str] = {}

    def read_account(i: int, acc: str):
        """Reads every type of one account, each written as it is read (a large list never sits in memory) to
        a file of its own for this account. Returns (rows per type, column types, failed types), or the error
        that made the whole account be skipped."""
        per, cols, bad = {}, {e: {} for e in entities}, {}
        try:
            for e in entities:
                if e in failed or e in bad:
                    continue
                part = os.path.join(workdir, f"{e}.{i}.part")
                try:
                    per[e] = _write_rows(src, acc, e, src.extract(acc, e, start, end, full_load), part,
                                         src.key_columns(e, sc), set(), cols[e], extracted_at)
                except fb.Cancelled:
                    raise
                except Exception as err:
                    if src.skippable(err):
                        raise
                    traceback.print_exc()
                    bad[e] = f"{src.label(acc)}: {str(err) or repr(err)}"
                    state.log(ex, f"{e} failed — {bad[e]}")
        except fb.Cancelled:
            raise
        except Exception as err:
            return str(err) or repr(err)
        finally:
            getattr(src, "done_account", lambda acc: None)(acc)
        return per, cols, bad

    def merge(i: int, acc: str, result):
        """Adds an account's files to the run's, once the whole account has been read."""
        parts = [os.path.join(workdir, f) for f in os.listdir(workdir) if f.endswith(f".{i}.part")]
        if isinstance(result, str):
            state.log(ex, f"Skipped {src.label(acc)}: {result}")
            for part in parts:
                os.remove(part)
            return
        per, cols, bad = result
        for e, msg in bad.items():
            failed.setdefault(e, msg)
        ok_accounts.append(acc)
        for e, n in per.items():
            part = os.path.join(workdir, f"{e}.{i}.part")
            if e not in failed:
                with open(part, encoding="utf-8") as f:
                    shutil.copyfileobj(f, files[e])
                counts[e] += n
                for c, t in cols[e].items():
                    if t is None:
                        columns[e].setdefault(c, None)
                    else:
                        columns[e][c] = _widen(columns[e].get(c), t)
            os.remove(part)
        state.log(ex, f"{src.label(acc)}: " + ", ".join(f"{e} {n}" for e, n in per.items() if e not in failed))

    try:
        workers = min(len(accounts), max(1, int(getattr(src, "parallel_accounts", 1))))
        if workers <= 1:
            for i, acc in enumerate(accounts):
                if i and delay:
                    state.log(ex, f"Waiting {delay / 60:g} min before the next account")
                    src.sleep(delay)
                merge(i, acc, read_account(i, acc))
        else:
            # Sources whose rate limit is per account (e.g. per Pancake page) read several accounts at once.
            state.log(ex, f"Reading {workers} accounts at a time")
            with ThreadPoolExecutor(workers) as pool:
                futures = {pool.submit(read_account, i, acc): (i, acc) for i, acc in enumerate(accounts)}
                for fut in as_completed(futures):
                    i, acc = futures[fut]
                    merge(i, acc, fut.result())
    finally:
        for f in files.values():
            f.close()
    if not ok_accounts:
        raise RunError("No account could be read (all were skipped)")
    if len(failed) == len(entities):
        raise RunError("; ".join(f"{e}: {m}" for e, m in failed.items()))
    state.set(ex, "success", rows=sum(c for e, c in counts.items() if e not in failed))

    # ----- load per entity -----
    loader = Loader(decrypt_secrets(p.destination.secrets_enc)["json_credentials"], p.destination.project,
                    (p.destination.default_config or {}).get("location"))
    for e in entities:
        tid = f"process_{e}.load_data_{e}"
        if e in failed:
            state.set(tid, "running")
            state.log(tid, f"Not loaded, extraction failed: {failed[e]}")
            state.set(tid, "failed", error=f"Extraction failed: {failed[e]}"[:1000])
            continue
        state.set(tid, "running")
        loader.log = lambda m, tid=tid: state.log(tid, m)
        try:
            schema = [("_row_key", "STRING"), ("_account_id", "STRING"), ("_extracted_at", "TIMESTAMP")] + [
                (c, t or src.column_type(c)) for c, t in columns[e].items() if not c.startswith("_")]
            # A full reload fetched everything again, so it replaces all rows of the accounts whatever the mode,
            # except history the source can't give again (e.g. past daily inventory snapshots).
            history = getattr(src, "keeps_history", lambda e: False)(e)
            mode = "replace" if full_reload and not history else src.load_mode(e)
            dated = src.load_mode(e) == "window"
            partition = src.date_field if dated else getattr(src, "partition", lambda e: None)(e)
            # Connections sharing a table (e.g. several shops into one dataset) take turns writing it.
            table = getattr(src, "table", lambda e: e)(e)
            lock = f"bigquery:{p.destination_datasource_id}:{dc['destination_dataset']}.{table}"
            with jobs.table_lock(lock, run.id, state.stopped, lambda m, tid=tid: state.log(tid, m)):
                n = loader.load(
                    dataset=dc["destination_dataset"], table=table, path=os.path.join(workdir, f"{e}.ndjson"), count=counts[e],
                    schema=schema, run_ts=run_ts, accounts=ok_accounts,
                    partition_field=None if dc.get("ignore_partition") else partition,
                    window=(start, end) if mode == "window" else None, window_field=src.date_field or "date_start",
                    merge=mode == "merge")
            state.log(tid, f"{n} rows → {dc['destination_dataset']}.{table}")
            state.set(tid, "success", rows=n)
        except fb.Cancelled:
            raise
        except Exception as err:
            traceback.print_exc()
            state.log(tid, str(err) or repr(err))
            state.set(tid, "failed", error=(str(err) or repr(err))[:1000])
        if state.stopped():
            raise fb.Cancelled()


# ---------- database sources ----------

def _write_rows(src, acc: str, e: str, rows, path: str, keys, seen: set, columns: dict, extracted_at: str) -> int:
    """Stamp each row and write it to `path` as it comes; returns the number written."""
    n = 0
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            r.update(_row_key=_row_key(acc, r, keys), _account_id=acc, _extracted_at=extracted_at)
            if r["_row_key"] in seen:
                continue  # the same row twice (e.g. paging overlap): keep the first
            seen.add(r["_row_key"])
            for c, v in r.items():
                if v is not None:  # typed from the values; rows that disagree widen the type
                    columns[c] = _widen(columns.get(c), src.column_type(c, v))
                else:
                    columns.setdefault(c, None)
            f.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")
            n += 1
    return n


def _tables(p: Pipeline) -> list[str]:
    return [t.strip() for t in (p.table_name or "").split(",") if t.strip()]


def _execute_rdbms(p: Pipeline, run: PipelineRun, conf: dict, state: _State, workdir: str):
    """Each table on its own: a table that fails does not stop the others.

    Extract mode Full reads the whole table; Incremental reads rows whose Max field is at or past the
    watermark kept from the last successful load. Load strategy Merge upserts by Key fields (or the
    primary key), Overwrite replaces the rows of the table, Append only adds. A Full reload reads everything
    again and replaces; a Partial reload re-reads the Max field between the chosen dates and merges.
    """
    sc, dc = p.source_config or {}, p.destination_config or {}
    run_type = conf.get("run_type", "manual")
    schema = sc.get("catalog") or "public"
    incremental = sc.get("extract_mode") == "incremental"
    account = str(p.source_datasource_id)
    run_ts = datetime.now(timezone.utc)
    extracted_at = run_ts.isoformat()
    sync = dict(p.sync_state or {})

    state.set("check_connection", "running")
    conn = rd.connect(p.source)
    try:
        version = rd._all(conn, "SHOW server_version")[0][0]
        state.log("check_connection", f"Connected to {p.source.host}/{p.source.database} (PostgreSQL {version}), read-only")
        state.set("check_connection", "success")
        loader = Loader(decrypt_secrets(p.destination.secrets_enc)["json_credentials"], p.destination.project,
                        (p.destination.default_config or {}).get("location"))
        for t in _tables(p):
            ck, ex, ld = f"{t}.check_table_state", f"{t}.extract_data", f"{t}.load_data_{t}"
            step = ck
            try:
                # ----- check_table_state -----
                state.set(ck, "running")
                cols = rd.columns(conn, schema, t)
                if not cols:
                    raise RunError(f"Table {schema}.{t} not found (or no access to it)")
                keys = [k.strip() for k in (p.key_fields or "").split(",") if k.strip()] or rd.primary_key(conn, schema, t)
                missing = [k for k in keys if k not in {c["name"] for c in cols}]
                if missing:
                    raise RunError(f"Key field(s) {', '.join(missing)} not in {schema}.{t}")
                mode = "replace" if run_type == "full_reload" or p.load_strategy == "overwrite" else (
                    "merge" if p.load_strategy == "merge" or run_type == "partial_reload" else "append")
                if mode == "merge" and not keys:
                    raise RunError(f"{schema}.{t} has no primary key: set Key fields to merge, or use Overwrite / Append")
                wm_col = rd.watermark_column(cols, (p.max_fields or "").strip() or None)
                if (incremental or run_type == "partial_reload") and not wm_col:
                    raise RunError(f"{schema}.{t}: set Max field(s) (e.g. updated_at) for incremental loads")
                last = ((sync.get(t) or {}).get("watermark")
                        if incremental and run_type not in ("full_reload", "partial_reload") else None)
                state.log(ck, f"{len(cols)} columns; key {', '.join(keys) or '-'}; load {mode}"
                              + (f"; incremental on {wm_col} from {last or 'the beginning'}" if incremental else ""))
                state.set(ck, "success")

                # ----- extract_data -----
                step = ex
                state.set(ex, "running")
                where, params = [], []
                if (sc.get("additional_where_clause") or "").strip():
                    where.append(sc["additional_where_clause"].strip().replace("%", "%%"))
                if run_type == "partial_reload":
                    where.append(f"{rd.column_condition(wm_col)} >= %s AND {rd.column_condition(wm_col)} < %s")
                    params += [conf["start_date"][:10], (date.fromisoformat(conf["end_date"][:10]) + timedelta(days=1)).isoformat()]
                elif last is not None:
                    # >= with merge so rows sharing the last value are not missed (the merge drops the repeat).
                    where.append(f"{rd.column_condition(wm_col)} {'>=' if mode == 'merge' else '>'} %s")
                    params.append(last)
                names = [c["name"] for c in cols]
                out_cols = {c["name"]: rd.bq_name(c["name"]) for c in cols}
                path = os.path.join(workdir, f"{t}.ndjson")
                count, top = 0, last
                with open(path, "w", encoding="utf-8") as f:
                    for row in rd.stream(conn, schema, t, names, where, params):
                        if count % 1000 == 0 and state.stopped():
                            raise fb.Cancelled()
                        if wm_col and row.get(wm_col) is not None:
                            v = row[wm_col]
                            top = v if top is None or _later(v, top) else top
                        rec = {out_cols[k]: rd.to_json(v) for k, v in row.items()}
                        rec.update(_row_key=_row_key(account, row, keys) if keys else None, _account_id=account,
                                   _extracted_at=extracted_at)
                        f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
                        count += 1
                        if count % 100000 == 0:
                            state.log(ex, f"{count} rows read")
                state.log(ex, f"{count} rows from {schema}.{t}" + (f" (where {' AND '.join(where)})" if where else ""))
                state.set(ex, "success", rows=count)

                # ----- load_data -----
                step = ld
                state.set(ld, "running")
                loader.log = lambda m, ld=ld: state.log(ld, m)
                schema_bq = [("_row_key", "STRING"), ("_account_id", "STRING"), ("_extracted_at", "TIMESTAMP")] + [
                    (out_cols[c["name"]], rd.bq_type(c)) for c in cols]
                lock = f"bigquery:{p.destination_datasource_id}:{dc['destination_dataset']}.{t}"
                with jobs.table_lock(lock, run.id, state.stopped, lambda m, ld=ld: state.log(ld, m)):
                    n = loader.load(dataset=dc["destination_dataset"], table=t, path=path, count=count, schema=schema_bq,
                                    run_ts=run_ts, accounts=[account], merge=mode == "merge", append=mode == "append")
                state.log(ld, f"{n} rows -> {dc['destination_dataset']}.{t} ({mode})")
                state.set(ld, "success", rows=n)
                if wm_col and top is not None:
                    sync[t] = {"watermark": rd.to_json(top) if not isinstance(top, str) else top, "column": wm_col,
                               "at": extracted_at}
                    p.sync_state = dict(sync)  # saved with the run state, only once the table loaded
                    state.save()
            except fb.Cancelled:
                raise
            except Exception as err:
                state.log(step, str(err))
                state.set(step, "failed", error=str(err)[:1000])
                for later in (ck, ex, ld):
                    if state.tasks[later]["status"] is None:
                        state.set(later, "upstream_failed")
            if state.stopped():
                raise fb.Cancelled()
    finally:
        conn.close()


def _later(v, top) -> bool:
    """v > top for a watermark; top may be the stored text form of the last run's value."""
    try:
        return v > top
    except TypeError:
        return str(rd.to_json(v)) > str(top)
