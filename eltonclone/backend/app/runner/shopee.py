"""Shopee Open Platform API v2 (partner.shopeemobile.com), one shop authorization per data source.

Every request is signed: HMAC-SHA256 with the app's partner key over partner_id + path + timestamp (+ access_token +
shop_id for shop APIs), hex. The access token lasts 4 hours; a refresh returns a new access token AND a new refresh
token (each refresh token lasts 30 days), both stored at once. The shop's authorization itself lasts up to a year.

Tables follow Elton's names: shopee_<type>_<account name or shop name>. Orders are listed by update time (at most
15 days per call) and their details read 50 at a time; escrow, tracking number and tracking info are read for those
same orders. Wallet transactions, escrow releases and returns are listed by time in 15-day windows. Products are
listed by update time (all of them on a first load); product extra info (sales, views, likes, rating) is a daily
snapshot of every product, kept per day (date_record).
"""
import hashlib
import hmac
import json
import re
import time
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, time as dtime, timedelta, timezone
from typing import Callable
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import requests

from .. import config
from .facebook_ads import Cancelled

AUTH_PATH = "/api/v2/shop/auth_partner"
CHUNK_DAYS = 14  # list APIs take at most 15 days per call
BATCH = 50  # ids per detail call
TOKEN_ERRORS = {"error_auth", "invalid_access_token", "invalid_acceess_token", "error_invalid_token"}
DEFAULT_TRACKING_IGNORE = "UNPAID,CANCELLED,IN_CANCEL"
ORDER_FIELDS = ("buyer_user_id,buyer_username,estimated_shipping_fee,recipient_address,actual_shipping_fee,"
                "goods_to_declare,note,note_update_time,item_list,pay_time,dropshipper,dropshipper_phone,split_up,"
                "buyer_cancel_reason,cancel_by,cancel_reason,actual_shipping_fee_confirmed,buyer_cpf_id,"
                "fulfillment_flag,pickup_done_time,package_list,shipping_carrier,payment_method,total_amount,"
                "invoice_data,order_chargeable_weight_gram,return_request_due_date,edt")
ITEM_STATUSES = ["NORMAL", "BANNED", "UNLIST", "REVIEWING", "SELLER_DELETE", "SHOPEE_DELETE"]

# type of data -> key columns, load mode, partition column
ENTITIES = {
    "order_detail": {"keys": ["order_id"], "partition": "create_time"},
    "payment_escrow_detail": {"keys": ["order_id"], "partition": None},
    "payment_escrow_listing": {"keys": ["order_id"], "partition": "escrow_release_time"},
    "payment_wallet_transaction": {"keys": ["transaction_id"], "partition": "create_time"},
    "tracking_number": {"keys": ["order_id"], "partition": None},
    "tracking_info": {"keys": ["order_id", "package_number"], "partition": None},
    "product": {"keys": ["product_id"], "partition": "create_time"},
    "product_model": {"keys": ["product_id", "model_id"], "partition": None},
    "product_extra_info": {"keys": ["product_id", "date_record"], "partition": "date_record", "history": True},
    "return": {"keys": ["return_id"], "partition": "create_time"},
}
RENAME = {"order_sn": "order_id", "return_sn": "return_id", "item_id": "product_id"}


@dataclass(frozen=True)
class App:
    """A Shopee Open Platform app (Console → App List): Partner ID (live) + Partner Key (live)."""
    partner_id: str
    partner_key: str

    @property
    def complete(self) -> bool:
        return bool(self.partner_id and self.partner_key)


def app_for(cfg: dict | None, secrets: dict | None) -> App:
    cfg, secrets = cfg or {}, secrets or {}
    pid = str(cfg.get("partner_id") or "").strip()
    if pid:  # the data source's own app
        return App(pid, str(secrets.get("partner_key") or "").strip())
    return App(config.SHOPEE_PARTNER_ID, config.SHOPEE_PARTNER_KEY)


class ShopeeError(RuntimeError):
    def __init__(self, message: str, error: str | None = None, status: int | None = None):
        super().__init__(message)
        self.error, self.status = error or "", status

    @property
    def retryable(self) -> bool:
        e = self.error.lower()
        return (self.status in (429, 500, 502, 503, 504) or any(x in e for x in ("too_many", "busy", "server", "inner", "network", "timeout"))
                or (self.status is None and not self.error))

    @property
    def token_problem(self) -> bool:
        return self.error in TOKEN_ERRORS or "access_token" in str(self).lower() and "invalid" in str(self).lower()


def sign(key: str, *parts) -> str:
    return hmac.new(key.encode(), "".join(str(p) for p in parts).encode(), hashlib.sha256).hexdigest()


def _base() -> str:
    return config.SHOPEE_API_URL.rstrip("/")


def authorize_url(app: App, redirect: str) -> str:
    ts = int(time.time())
    q = {"partner_id": app.partner_id, "timestamp": ts, "sign": sign(app.partner_key, app.partner_id, AUTH_PATH, ts),
         "redirect": redirect}
    return f"{_base()}{AUTH_PATH}?{urlencode(q)}"


def _body(r: requests.Response, what: str) -> dict:
    try:
        body = r.json()
    except ValueError:
        raise ShopeeError(f"Shopee {what}: HTTP {r.status_code}, not JSON", status=r.status_code)
    if r.status_code >= 400 or body.get("error"):
        err = body.get("error") or ""
        raise ShopeeError(f"Shopee {what}: {body.get('message') or body.get('msg') or f'HTTP {r.status_code}'} ({err or r.status_code})",
                          err, r.status_code if r.status_code >= 400 else None)
    return body


def _token_call(app: App, path: str, body: dict) -> dict:
    ts = int(time.time())
    q = {"partner_id": app.partner_id, "timestamp": ts, "sign": sign(app.partner_key, app.partner_id, path, ts)}
    try:
        r = requests.post(f"{_base()}{path}", params=q, json={**body, "partner_id": int(app.partner_id)}, timeout=30)
    except requests.RequestException as e:
        raise ShopeeError(f"Shopee login unreachable: {e}")
    t = _body(r, "login")
    if not t.get("access_token"):
        raise ShopeeError("Shopee returned no access token")
    return t


def get_token(app: App, code: str, shop_id: str) -> dict:
    return _token_call(app, "/api/v2/auth/token/get", {"code": code, "shop_id": int(shop_id)})


def refresh_token(app: App, refresh: str, shop_id: str) -> dict:
    return _token_call(app, "/api/v2/auth/access_token/get", {"refresh_token": refresh, "shop_id": int(shop_id)})


class Client:
    """`renew` returns a fresh access token (refreshing and storing it, or one another run just stored)."""

    def __init__(self, app: App, shop_id: str, access_token: str, renew: Callable[[], str] | None = None,
                 should_stop: Callable[[], bool] = lambda: False, log: Callable[[str], None] = print):
        self.app, self.shop_id, self.access_token = app, str(shop_id), access_token
        self._renew, self.should_stop, self.log = renew, should_stop, log

    def renew(self):
        if not self._renew:
            raise ShopeeError("Shopee access token expired: re-authorize the data source")
        self.access_token = self._renew()

    def request(self, path: str, params: dict | None = None, body: dict | None = None, method: str = "GET") -> dict:
        """Whole response body (callers take ["response"]); lists in GET params are sent comma separated."""
        path = path if path.startswith("/api/") else f"/api/v2/{path}"
        renewed = False
        for attempt in range(6):
            if self.should_stop():
                raise Cancelled()
            ts = int(time.time())
            q = {k: (",".join(map(str, v)) if isinstance(v, (list, tuple)) and k != "item_status" else v)
                 for k, v in (params or {}).items() if v is not None}
            q.update(partner_id=self.app.partner_id, timestamp=ts, access_token=self.access_token, shop_id=self.shop_id,
                     sign=sign(self.app.partner_key, self.app.partner_id, path, ts, self.access_token, self.shop_id))
            try:
                r = requests.request(method, f"{_base()}{path}", params=q, json=body, timeout=90)
                return _body(r, path.removeprefix("/api/v2/"))
            except requests.RequestException as e:
                err = ShopeeError(f"Shopee unreachable: {e}")
            except ShopeeError as e:
                err = e
                if e.token_problem and not renewed:
                    renewed = True
                    self.log("Access token expired, refreshing it")
                    self.renew()
                    continue
            if not err.retryable or attempt == 5:
                raise err
            wait = min(60, 3 * 2 ** attempt)
            self.log(f"{path}: {err}, retrying in {wait}s")
            self._sleep(wait)

    def shop_info(self) -> dict:
        b = self.request("shop/get_shop_info")
        return b.get("response") or b

    def paged(self, path: str, params: dict, key: str) -> list[dict]:
        """page_no / page_size lists ("more" = another page). Starts at page 0; if the API wants 1, from 1."""
        rows, page = [], 0
        while True:
            try:
                b = self.request(path, {**params, "page_no": page, "page_size": 100})
            except ShopeeError as e:
                if page == 0 and "page" in str(e).lower():
                    page = 1
                    continue
                raise
            res = b.get("response") or {}
            got = res.get(key) or []
            rows += got
            if not res.get("more") or not got:
                return rows
            page += 1

    def _sleep(self, seconds: float):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self.should_stop():
                raise Cancelled()
            time.sleep(min(2, end - time.monotonic()))


# ---------- values ----------

def _unix(day: date) -> int:
    return int(datetime.combine(day, dtime(0, 0), ZoneInfo(config.TIMEZONE)).timestamp())


def _chunks(start: date, end: date):
    """(from, to) unix seconds covering local days start..end, at most CHUNK_DAYS each."""
    a = start
    while a <= end:
        b = min(end, a + timedelta(days=CHUNK_DAYS - 1))
        yield _unix(a), _unix(b + timedelta(days=1)) - 1
        a = b + timedelta(days=1)


def _ts(v) -> str | None:
    if not isinstance(v, (int, float)) or isinstance(v, bool) or v <= 0:
        return None
    if v >= 100_000_000_000:
        v = v / 1000
    return (datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=v)).isoformat()


def _is_time(k: str) -> bool:
    return k.endswith(("_time", "_date")) or k in ("edt_from", "edt_to")


def flatten(row: dict) -> dict:
    """Elton's column names (order_sn → order_id, …); nested objects / lists as JSON text; unix times as UTC
    timestamps; empty strings as null."""
    out = {}
    for k, v in row.items():
        k = RENAME.get(k, k)
        if isinstance(v, (dict, list)):
            v = json.dumps(v, ensure_ascii=False) if v else None
        elif v == "":
            v = None
        elif _is_time(k) and isinstance(v, (int, float)) and not isinstance(v, bool):
            v = _ts(v)
        out[k] = v
    return out


def suffix(name: str) -> str:
    """Table suffix from a shop / account name: ascii lowercase, words joined by _."""
    s = unicodedata.normalize("NFKD", (name or "").replace("đ", "d").replace("Đ", "D"))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")


# ---------- reading ----------

class Shop:
    """One shop's reads for one run; orders and products in the window are listed once and shared by the types
    that need them."""

    def __init__(self, client: Client, start: date, end: date, full: bool, sc: dict):
        self.c, self.start, self.end, self.full, self.sc = client, start, end, full, sc
        self._orders: list[dict] | None = None
        self._details: dict[str, dict] = {}
        self._items: dict[bool, list[int]] = {}
        self._models: dict[int, dict] = {}

    # orders
    def orders(self) -> list[dict]:
        """[{order_sn, order_status}] updated in the window."""
        if self._orders is None:
            seen, out = set(), []
            for lo, hi in _chunks(self.start, self.end):
                cursor = ""
                while True:
                    b = self.c.request("order/get_order_list", {
                        "time_range_field": "update_time", "time_from": lo, "time_to": hi, "page_size": 100,
                        "cursor": cursor, "response_optional_fields": "order_status"})
                    res = b.get("response") or {}
                    for o in res.get("order_list") or []:
                        if o["order_sn"] not in seen:
                            seen.add(o["order_sn"])
                            out.append(o)
                    cursor = res.get("next_cursor") or ""
                    if not res.get("more") or not cursor:
                        break
            self.c.log(f"{len(out)} order(s) updated {self.start} → {self.end}")
            self._orders = out
        return self._orders

    def order_detail(self) -> list[dict]:
        sns = [o["order_sn"] for o in self.orders()]
        rows = []
        for i in range(0, len(sns), BATCH):
            b = self.c.request("order/get_order_detail", {"order_sn_list": sns[i:i + BATCH],
                                                          "response_optional_fields": ORDER_FIELDS})
            for o in (b.get("response") or {}).get("order_list") or []:
                edt = o.pop("edt", None)
                if isinstance(edt, dict):
                    o.update(edt_from=edt.get("edt_from"), edt_to=edt.get("edt_to"))
                rows.append(flatten(o))
            if i and i % 2000 == 0:
                self.c.log(f"order details: {i}/{len(sns)}")
        return rows

    def escrow_detail(self) -> list[dict]:
        sns, rows, missing = [o["order_sn"] for o in self.orders()], [], 0
        batch_ok = True
        for i in range(0, len(sns), BATCH):
            part, got = sns[i:i + BATCH], None
            if batch_ok:
                try:
                    b = self.c.request("payment/get_escrow_detail_batch", body={"order_sn_list": part}, method="POST")
                    got = [x.get("escrow_detail") or x for x in (b.get("response") or [])]
                except ShopeeError as e:
                    if e.retryable:
                        raise
                    batch_ok = False
                    self.c.log(f"Escrow batch call not available ({e}), reading one order at a time")
            if got is None:
                got = []
                for sn in part:
                    try:
                        got.append(self.c.request("payment/get_escrow_detail", {"order_sn": sn}).get("response") or {})
                    except ShopeeError as e:
                        if e.retryable or e.token_problem:
                            raise
                        missing += 1
            for d in got:
                if d.get("order_sn"):
                    rows.append(_escrow_row(d))
            if i and i % 2000 == 0:
                self.c.log(f"escrow details: {i}/{len(sns)}")
        if missing:
            self.c.log(f"{missing} order(s) have no escrow detail yet")
        return rows

    def _tracked(self) -> list[str]:
        ignore = {s.strip().upper() for s in (self.sc.get("tracking_number_ignore_status") or DEFAULT_TRACKING_IGNORE).split(",") if s.strip()}
        return [o["order_sn"] for o in self.orders() if (o.get("order_status") or "").upper() not in ignore]

    def per_order(self, path: str, params: dict, what: str) -> list[dict]:
        rows, skipped = [], 0
        sns = self._tracked()
        for n, sn in enumerate(sns, 1):
            try:
                res = self.c.request(path, {"order_sn": sn, **params}).get("response") or {}
            except ShopeeError as e:
                if e.retryable or e.token_problem:
                    raise
                skipped += 1  # e.g. not shipped yet
                continue
            rows.append(flatten({"order_sn": sn, **res}))
            if n % 1000 == 0:
                self.c.log(f"{what}: {n}/{len(sns)}")
        if skipped:
            self.c.log(f"{what}: {skipped} order(s) had none")
        return rows

    # products
    def items(self, everything: bool) -> list[int]:
        """Product ids updated in the window, or all of them."""
        key = everything or self.full
        if key not in self._items:
            ids, offset = [], 0
            p = {"item_status": ITEM_STATUSES, "page_size": 100}
            if not key:
                p.update(update_time_from=_unix(self.start), update_time_to=_unix(self.end + timedelta(days=1)) - 1)
            while True:
                res = self.c.request("product/get_item_list", {**p, "offset": offset}).get("response") or {}
                ids += [x["item_id"] for x in res.get("item") or []]
                if not res.get("has_next_page"):
                    break
                offset = res.get("next_offset") or offset + 100
            self._items[key] = list(dict.fromkeys(ids))
            self.c.log(f"{len(ids)} product(s)" + ("" if key else f" updated {self.start} → {self.end}"))
        return self._items[key]

    def models(self, item_id: int) -> dict:
        if item_id not in self._models:
            self._models[item_id] = self.c.request("product/get_model_list", {"item_id": item_id}).get("response") or {}
        return self._models[item_id]

    def product(self) -> list[dict]:
        ids, rows = self.items(False), []
        for i in range(0, len(ids), BATCH):
            b = self.c.request("product/get_item_base_info", {"item_id_list": ids[i:i + BATCH]})
            for it in (b.get("response") or {}).get("item_list") or []:
                if it.get("has_model"):
                    it["product_model"] = self.models(it["item_id"])
                rows.append(flatten(it))
        return rows

    def product_model(self) -> list[dict]:
        rows = []
        for item_id in self.items(False):
            m = self.models(item_id)
            for x in m.get("model") or []:
                price = (x.pop("price_info", None) or [{}])[0]
                x.update({k: price.get(k) for k in ("current_price", "original_price", "inflated_price_of_current_price",
                                                     "inflated_price_of_original_price", "currency")})
                rows.append(flatten({"item_id": item_id, **x}))
        return rows

    def product_extra_info(self) -> list[dict]:
        ids, rows, today = self.items(True), [], datetime.now(ZoneInfo(config.TIMEZONE)).date().isoformat()
        for i in range(0, len(ids), BATCH):
            b = self.c.request("product/get_item_extra_info", {"item_id_list": ids[i:i + BATCH]})
            for it in (b.get("response") or {}).get("item_list") or []:
                rows.append(flatten({**it, "date_record": today}))
        return rows

    # lists by time
    def listed(self, path: str, key: str, frm: str, to: str, extra: dict | None = None) -> list[dict]:
        rows = []
        for lo, hi in _chunks(self.start, self.end):
            rows += self.c.paged(path, {frm: lo, to: hi, **(extra or {})}, key)
        return [flatten(r) for r in rows]

    def extract(self, entity: str) -> list[dict]:
        if entity == "order_detail":
            return self.order_detail()
        if entity == "payment_escrow_detail":
            return self.escrow_detail()
        if entity == "payment_escrow_listing":
            return self.listed("payment/get_escrow_list", "escrow_list", "release_time_from", "release_time_to")
        if entity == "payment_wallet_transaction":
            return self.listed("payment/get_wallet_transaction_list", "transaction_list", "create_time_from", "create_time_to")
        if entity == "return":
            return self.listed("returns/get_return_list", "return", "update_time_from", "update_time_to")
        if entity == "tracking_number":
            return self.per_order("logistics/get_tracking_number", {"response_optional_fields": "first_mile_tracking_number"},
                                  "tracking numbers")
        if entity == "tracking_info":
            return [{**r, "package_number": r.get("package_number") or ""}
                    for r in self.per_order("logistics/get_tracking_info", {}, "tracking info")]
        if entity == "product":
            return self.product()
        if entity == "product_model":
            return self.product_model()
        if entity == "product_extra_info":
            return self.product_extra_info()
        raise ShopeeError(f"Unknown type of data: {entity}")


def _escrow_row(d: dict) -> dict:
    """Escrow detail with its order_income (and buyer payment info) fields as columns, like Elton's table."""
    d = dict(d)
    income = d.pop("order_income", None) or {}
    pay = d.pop("buyer_payment_info", None) or {}
    return flatten({**d, **{k: v for k, v in pay.items() if k not in d}, **income})


def key_columns(entity: str, sc: dict) -> list[str]:
    return ENTITIES[entity]["keys"]


INT_NAMES = {"buyer_user_id", "product_id", "category_id", "model_id", "brand_id", "promotion_id", "withdrawal_id",
             "root_withdrawal_id", "size_chart_id", "days_to_ship"}


def column_type(name: str, value=None) -> str:
    if name == "_extracted_at":
        return "TIMESTAMP"
    if name.startswith("_") or name in ("order_id", "return_id", "transaction_id", "package_number", "tracking_number"):
        return "STRING"
    if name == "date_record":
        return "DATE"
    if isinstance(value, bool):
        return "BOOL"
    if isinstance(value, int):
        return "INT64" if name in INT_NAMES or name.endswith(("_count", "_gram", "_status", "_type")) or name in (
            "sale", "views", "likes", "item_dangerous", "order_chargeable_weight") else "FLOAT64"
    if isinstance(value, float):
        return "FLOAT64"
    if _is_time(name) and isinstance(value, str) and value[:4].isdigit() and "T" in value:
        return "TIMESTAMP"
    return "STRING"
