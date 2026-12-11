"""TikTok Shop Open API (open-api.tiktokglobalshop.com), one seller authorization per data source.

Docs: https://partner.tiktokshop.com/docv2/page/678e3a3d4ddec3030b238faf (signing),
https://partner.tiktokshop.com/docv2/page/678e3a3292b0f40314a92d75 (tokens) and each API's page.

Every request carries app_key + timestamp (+ shop_cipher for shop APIs) and a sign: HMAC-SHA256 with the app
secret over secret + path + sorted query {key}{value} (without sign / access_token) + body + secret. The access
token goes in the x-tts-access-token header; it lasts 7 days and is refreshed with the refresh token, which lasts
as long as the seller's authorization.

Orders, returns and products are searched by update time and upserted by id ("merge"); statement transactions
come from the statements generated in the scanned window; withdrawals by creation time. Statements (one per shop
per settlement day) and payments (transfers to the bank account) are read by statement / creation time, the last
FINANCE_LOOKBACK days again each run since their payment status changes after they are created. Affiliate orders (one
row per order SKU sold through a creator) are searched by creation time only, so the last AFFILIATE_LOOKBACK days
are read again each run to pick up their commission and settlement changes. Categories, warehouses and
unsettled transactions are snapshots reloaded whole each run ("replace").
"""
import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from datetime import date, datetime, time as dtime, timedelta, timezone
from typing import Callable
from zoneinfo import ZoneInfo

import requests

from .. import config
from .facebook_ads import Cancelled

API = "https://open-api.tiktokglobalshop.com"
AUTH = "https://auth.tiktok-shops.com"
TOKEN_CODES = {105001, 105002, 36004004}  # access token invalid / expired
RETRY_CODES = {36009003, 36009008}  # internal error / too many requests
WITHDRAWAL_TYPES = "WITHDRAW,SETTLE,TRANSFER,REVERSE"
AFFILIATE_LOOKBACK = 60  # days: an affiliate order's commission settles weeks after it is created
AFFILIATE_CHUNK = 89  # days: the API takes at most 3 months per search
FINANCE_LOOKBACK = 30  # days: statements / payments are re-read this far back to pick up their status changes

# entity -> how it is read, its key and load mode
ENTITIES = {
    "order": {"path": "/order/202309/orders/search", "method": "POST", "list": "orders", "page_size": 100,
              "sort": "update_time", "time": ("update_time_ge", "update_time_lt"), "keys": ["id"], "mode": "merge"},
    "return_order": {"path": "/return_refund/202602/returns/search", "method": "POST", "list": "return_orders",
                     "page_size": 50, "sort": "update_time", "time": ("update_time_ge", "update_time_lt"),
                     "keys": ["return_id"], "mode": "merge"},
    "product": {"path": "/product/202502/products/search", "method": "POST", "list": "products", "page_size": 100,
                "time": ("update_time_ge", "update_time_le"), "all_on_first_load": True, "keys": ["id"], "mode": "merge"},
    "product_category": {"path": "/product/202309/categories", "list": "categories", "keys": ["id"], "mode": "replace"},
    "warehouse": {"path": "/logistics/202309/warehouses", "list": "warehouses", "keys": ["id"], "mode": "replace"},
    "statement_transaction_order": {"keys": ["statement_id", "id"], "mode": "merge"},
    "unsettled_transaction": {"path": "/finance/202507/orders/unsettled", "list": "transactions", "page_size": 100,
                              "query": {"sort_field": "order_create_time"}, "keys": ["type", "id"], "mode": "replace"},
    "affiliate_order": {"path": "/affiliate_seller/202410/orders/search", "method": "POST", "list": "orders",
                        "page_size": 100, "keys": ["order_id", "sku_id"], "mode": "merge"},
    "statement": {"path": "/finance/202309/statements", "list": "statements", "page_size": 100, "sort": "statement_time",
                  "time": ("statement_time_ge", "statement_time_lt"), "in_query": True, "lookback": FINANCE_LOOKBACK,
                  "keys": ["id"], "mode": "merge"},
    "payment": {"path": "/finance/202309/payments", "list": "payments", "page_size": 100, "sort": "create_time",
                "time": ("create_time_ge", "create_time_lt"), "in_query": True, "lookback": FINANCE_LOOKBACK,
                "keys": ["id"], "mode": "merge"},
    "withdrawal": {"path": "/finance/202309/withdrawals", "list": "withdrawals", "page_size": 100,
                   "query": {"types": WITHDRAWAL_TYPES}, "time": ("create_time_ge", "create_time_lt"), "in_query": True,
                   "keys": ["id"], "mode": "merge"},
}


@dataclass(frozen=True)
class App:
    """A TikTok Shop app: an in-house (seller) app can be authorized by its own shop only, so each shop's data
    source may carry its own app; empty fields fall back to the default app in backend/.env."""
    key: str
    secret: str
    service_id: str

    @property
    def complete(self) -> bool:
        return bool(self.key and self.secret and self.service_id)


def app_for(cfg: dict | None, secrets: dict | None) -> App:
    cfg, secrets = cfg or {}, secrets or {}
    key = str(cfg.get("app_key") or "").strip()
    if key:  # the data source's own app, all three fields from it
        return App(key, str(secrets.get("app_secret") or "").strip(), str(cfg.get("service_id") or "").strip())
    return App(config.TIKTOK_SHOP_APP_KEY, config.TIKTOK_SHOP_APP_SECRET, config.TIKTOK_SHOP_SERVICE_ID)


class TikTokError(RuntimeError):
    def __init__(self, message: str, code: int | None = None, status: int | None = None):
        super().__init__(message)
        self.code, self.status = code, status

    @property
    def retryable(self) -> bool:
        return self.code in RETRY_CODES or self.status in (429, 500, 502, 503, 504) or (self.status is None and self.code is None)


def sign(secret: str, path: str, query: dict, body: str = "") -> str:
    keys = sorted(k for k in query if k not in ("sign", "access_token"))
    base = path + "".join(f"{k}{query[k]}" for k in keys) + body
    return hmac.new(secret.encode(), f"{secret}{base}{secret}".encode(), hashlib.sha256).hexdigest()


def _body(r: requests.Response, what: str) -> dict:
    try:
        body = r.json()
    except ValueError:
        raise TikTokError(f"TikTok Shop {what}: HTTP {r.status_code}, not JSON", status=r.status_code)
    if r.status_code >= 400 or body.get("code") not in (0, None):
        code = body.get("code")
        raise TikTokError(f"TikTok Shop {what}: {body.get('message') or f'HTTP {r.status_code}'} (code {code})",
                          code, r.status_code if r.status_code >= 400 else None)
    return body.get("data") or {}


def _token_call(app: App, path: str, params: dict) -> dict:
    """token/get or token/refresh: access + refresh tokens with their expiry (unix seconds)."""
    try:
        r = requests.get(f"{AUTH}{path}", params={"app_key": app.key, "app_secret": app.secret, **params}, timeout=30)
    except requests.RequestException as e:
        raise TikTokError(f"TikTok Shop login unreachable: {e}")
    return _body(r, "login")


def get_token(app: App, auth_code: str) -> dict:
    return _token_call(app, "/api/v2/token/get", {"auth_code": auth_code, "grant_type": "authorized_code"})


def refresh_token(app: App, refresh: str) -> dict:
    return _token_call(app, "/api/v2/token/refresh", {"refresh_token": refresh, "grant_type": "refresh_token"})


class Client:
    """`on_token` is called with each new token set after a refresh, so the caller can store it."""

    def __init__(self, app: App, access_token: str, refresh: str | None = None, should_stop: Callable[[], bool] = lambda: False,
                 log: Callable[[str], None] = print, on_token: Callable[[dict], None] = lambda t: None):
        self.app, self.access_token, self.refresh = app, access_token, refresh
        self.should_stop, self.log, self.on_token = should_stop, log, on_token

    def renew(self):
        if not self.refresh:
            raise TikTokError("TikTok Shop access token expired and there is no refresh token: re-authorize the data source")
        t = refresh_token(self.app, self.refresh)
        self.access_token, self.refresh = t["access_token"], t.get("refresh_token") or self.refresh
        self.on_token(t)

    def request(self, path: str, query: dict | None = None, body: dict | None = None, method: str = "GET",
                cipher: str | None = None) -> dict:
        payload = json.dumps(body, separators=(",", ":"), ensure_ascii=False) if body is not None else ""
        renewed = False
        for attempt in range(6):
            if self.should_stop():
                raise Cancelled()
            q = {**{k: v for k, v in (query or {}).items() if v is not None},
                 "app_key": self.app.key, "timestamp": int(time.time())}
            if cipher:
                q["shop_cipher"] = cipher
            q["sign"] = sign(self.app.secret, path, q, payload)
            try:
                r = requests.request(method, f"{API}{path}", params=q, data=payload.encode() if payload else None,
                                     headers={"x-tts-access-token": self.access_token, "content-type": "application/json"},
                                     timeout=90)
                return _body(r, path)
            except requests.RequestException as e:
                err = TikTokError(f"TikTok Shop unreachable: {e}")
            except TikTokError as e:
                err = e
                if e.code in TOKEN_CODES and not renewed:
                    renewed = True
                    self.log("Access token expired, refreshing it")
                    self.renew()
                    continue
            if not err.retryable or attempt == 5:
                raise err
            wait = min(60, 3 * 2 ** attempt)
            self.log(f"{path}: {err}, retrying in {wait}s")
            self._sleep(wait)

    def shops(self) -> list[dict]:
        return self.request("/authorization/202309/shops").get("shops") or []

    def pages(self, path: str, key: str, cipher: str, query: dict | None = None, body: dict | None = None,
              method: str = "GET", page_size: int | None = None) -> list[dict]:
        """Every page of a cursor list (next_page_token), one after another."""
        rows, token, n = [], None, 0
        while True:
            q = {**(query or {}), "page_token": token}
            if page_size:
                q["page_size"] = page_size
            data = self.request(path, q, body, method, cipher)
            rows += data.get(key) or []
            n += 1
            if n % 20 == 0:
                self.log(f"{path}: page {n}, {len(rows)} rows so far")
            token = data.get("next_page_token")
            if not token or not data.get(key):
                return rows

    def _sleep(self, seconds: float):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self.should_stop():
                raise Cancelled()
            time.sleep(min(2, end - time.monotonic()))


def _unix(day: date) -> int:
    """Start of a local day as unix seconds."""
    return int(datetime.combine(day, dtime(0, 0), ZoneInfo(config.TIMEZONE)).timestamp())


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return v


EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def _utc(v: int) -> str | None:
    """Unix time as UTC ISO. Some fields are in milliseconds; adding to the epoch (not fromtimestamp) also works
    for far-future placeholder dates, which Windows' fromtimestamp rejects with [Errno 22]."""
    if v <= 0:
        return None
    if v >= 100_000_000_000:  # seconds this large would be past year 5000: milliseconds
        v = v / 1000
    try:
        return (EPOCH + timedelta(seconds=v)).isoformat()
    except OverflowError:
        return None


def flatten(row: dict) -> dict:
    """Top-level fields as columns; nested objects / lists as JSON text; ids as text; unix *_time as UTC
    timestamps; money (*_amount, strings in the API) as numbers."""
    out = {}
    for k, v in row.items():
        if isinstance(v, (dict, list)):
            v = json.dumps(v, ensure_ascii=False) if v else None
        elif v == "":
            v = None
        elif k == "id" or k.endswith("_id"):
            v = None if v is None else str(v)
        elif k.endswith("_time") and isinstance(v, int) and not isinstance(v, bool):
            v = _utc(v)
        elif k.endswith("_amount") or k in ("amount", "estimated_settlement"):
            v = _num(v)
        out[k] = v
    return out


def extract(client: Client, cipher: str, entity: str, start: date, end: date, full: bool) -> list[dict]:
    """`start`..`end` are local days (end inclusive); `full` is a first or full load."""
    lo, hi = _unix(start), _unix(end + timedelta(days=1))
    if entity == "statement_transaction_order":
        return _statement_transactions(client, cipher, lo, hi)
    if entity == "affiliate_order":
        return _affiliate_orders(client, cipher, min(start, end - timedelta(days=AFFILIATE_LOOKBACK)), end)
    spec = ENTITIES[entity]
    if spec.get("lookback"):
        lo = min(lo, hi - spec["lookback"] * 86400)
    query, body = dict(spec.get("query") or {}), {} if spec.get("method") == "POST" else None
    if spec.get("sort"):
        query.update(sort_field=spec["sort"], sort_order="ASC")
    if spec.get("time") and not (full and spec.get("all_on_first_load")):
        ge, lt = spec["time"]
        window = {ge: lo, lt: hi - (1 if lt.endswith("_le") else 0)}
        (query if spec.get("in_query") else body).update(window)
    if entity == "product":
        body["status"] = "ALL"
    if not spec.get("page_size"):
        rows = client.request(spec["path"], query, body, spec.get("method", "GET"), cipher).get(spec["list"]) or []
    else:
        rows = client.pages(spec["path"], spec["list"], cipher, query, body, spec.get("method", "GET"), spec["page_size"])
    if entity == "payment":
        rows = [_money(r) for r in rows]
    return [flatten(r) for r in rows]


def _statement_transactions(client: Client, cipher: str, lo: int, hi: int) -> list[dict]:
    """Order-level transactions of every statement generated in the window, each tagged with its statement."""
    statements = client.pages("/finance/202309/statements", "statements", cipher,
                              {"sort_field": "statement_time", "statement_time_ge": lo, "statement_time_lt": hi},
                              page_size=100)
    client.log(f"{len(statements)} statement(s) in the window")
    rows = []
    for s in statements:
        txs = client.pages(f"/finance/202501/statements/{s['id']}/statement_transactions", "transactions", cipher,
                           {"sort_field": "order_create_time"}, page_size=100)
        for t in txs:
            rows.append(flatten({**t, "statement_id": s["id"], "statement_time": s.get("statement_time"),
                                 "statement_payment_status": s.get("payment_status")}))
    return rows


def _money(row: dict) -> dict:
    """{"amount" | "value": "1000", "currency": "VND"} fields become <name> (number) and <name>_currency."""
    out = {}
    for k, v in row.items():
        if isinstance(v, dict) and v and (set(v) <= {"amount", "currency"} or set(v) <= {"value", "currency"}):
            out[k], out[f"{k}_currency"] = _num(v.get("amount", v.get("value"))), v.get("currency")
        else:
            out[k] = v
    return out


def _affiliate_orders(client: Client, cipher: str, start: date, end: date) -> list[dict]:
    """One row per SKU of each affiliate order created between `start` and `end`, with the order's fields."""
    rows, a = [], start
    while a <= end:
        b = min(end, a + timedelta(days=AFFILIATE_CHUNK - 1))
        orders = client.pages(ENTITIES["affiliate_order"]["path"], "orders", cipher, {},
                              {"create_time_ge": _unix(a), "create_time_lt": _unix(b + timedelta(days=1))},
                              "POST", ENTITIES["affiliate_order"]["page_size"])
        for o in orders:
            head = {"order_id": o.get("id"), "create_time": o.get("create_time"), "delivery_time": o.get("delivery_time")}
            for sku in o.get("skus") or []:
                row = flatten({**head, **_money(sku)})
                for k in [k for k in row if k.endswith("commission_rate")]:
                    rate = _num(row[k])  # hundredths of a percent: 1550 is 15.50%
                    row[k] = rate / 100 if isinstance(rate, float) else rate
                rows.append(row)
        a = b + timedelta(days=1)
    return rows


def key_columns(entity: str, sc: dict) -> list[str]:
    return ENTITIES[entity]["keys"]


def column_type(name: str, value=None) -> str:
    if name == "_extracted_at":
        return "TIMESTAMP"
    if name == "id" or name.endswith("_id") or name.startswith("_"):
        return "STRING"
    if isinstance(value, bool):
        return "BOOL"
    if isinstance(value, int):
        return "INT64"
    if isinstance(value, float):
        return "FLOAT64"
    if name.endswith("_time") and isinstance(value, str) and value[:4].isdigit() and "T" in value:
        return "TIMESTAMP"
    return "STRING"
