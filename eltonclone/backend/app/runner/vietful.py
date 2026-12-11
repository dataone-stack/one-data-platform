"""VietFul (FAI fulfillment) extraction, one partner per data source (Realm + Client ID + Client Secret).

Docs: https://ext.stg.vnfai.com/doc/index.html (OpenAPI at /swagger/v1/swagger.json); production runs on
ext-api.vnfai.com with Keycloak at auth.vnfai.com. Access tokens come from the client_credentials grant on the
partner's realm and last a day, so each run asks for one and asks again on a 401.

Inbound / outbound requests are searched by update date (30 days per call) and upserted by id ("merge"), so a
request that changes status is reloaded when it falls in the scanned window. Stock transfers are searched by
date the same way. Products and the expiry-lot inventory are snapshots reloaded whole each run ("replace").
Inventory is either the latest snapshot ("replace") or one snapshot per day kept as history (granularity "day",
keyed by date_record). Outbound finance is read for the outbound requests of the run, 50 ids per call.
"""
import base64
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from typing import Callable
from zoneinfo import ZoneInfo

import requests

from .. import config
from .facebook_ads import Cancelled

PAGE_SIZE = 100
PARALLEL_PAGES = 4
CHUNK_DAYS = 29  # the API allows at most 30 days between FromDate and ToDate
FINANCE_BATCH = 50  # ORIds per finance call (API maximum)
UPDATED_DATE = 2  # SearchDateOption: None(0), CreatedDate(1), UpdatedDate(2)

# entity -> path, dated search, key fields (snake_case), load mode
ENTITIES = {
    "product": {"path": "Products", "keys": ["product_id"], "mode": "replace"},
    "product_inventory": {"path": "Products/inventories",
                          "keys": ["date_record", "warehouse_code", "sku", "unit_code", "condition_type_code"]},
    "product_inventory_by_expired": {"path": "Products/inventory/expire", "mode": "replace",
                                     "keys": ["warehouse_code", "sku", "unit_code", "condition_type_code", "lot_number",
                                              "expired_date"]},
    "inbound_request": {"path": "irs", "dated": True, "keys": ["ir_id"], "mode": "merge",
                        "params": {"WithProduct": "true", "SearchDateOption": UPDATED_DATE}},
    "outbound_request": {"path": "ors", "dated": True, "keys": ["or_id"], "mode": "merge",
                         "params": {"WithProduct": "true", "SearchDateOption": UPDATED_DATE}},
    "outbound_request_finance": {"path": "ors/finances", "keys": ["or_id"], "mode": "merge"},
    "stock_transfer": {"path": "stock-transfers", "dated": True, "keys": ["stock_transfer_id"], "mode": "merge"},
}


class VietfulError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status

    @property
    def retryable(self) -> bool:
        return self.status in (429, 500, 502, 503, 504) or self.status is None


def _message(r: requests.Response) -> str:
    try:
        body = r.json()
    except ValueError:
        return (r.text or "").strip()[:300] or f"HTTP {r.status_code}"
    if isinstance(body, dict):
        msg = body.get("error_description") or body.get("message") or body.get("title") or body.get("error")
        if body.get("errors"):
            msg = f"{msg or 'Invalid request'}: {json.dumps(body['errors'], ensure_ascii=False)[:300]}"
        return str(msg or body)[:500]
    return str(body)[:500]


def token(realm: str, client_id: str, client_secret: str) -> str:
    url = f"{config.VIETFUL_AUTH_BASE}/auth/realms/{realm}/protocol/openid-connect/token"
    try:
        r = requests.post(url, data={"grant_type": "client_credentials", "client_id": client_id,
                                     "client_secret": client_secret}, timeout=30)
    except requests.RequestException as e:
        raise VietfulError(f"VietFul login unreachable: {e}")
    if r.status_code == 404:
        raise VietfulError(f"Realm '{realm}' does not exist on VietFul — check the Realm on the data source", 404)
    if r.status_code in (400, 401):
        raise VietfulError(f"VietFul login refused ({_message(r)}) — check the Client ID and Client Secret", r.status_code)
    if r.status_code >= 400:
        raise VietfulError(f"VietFul login failed: HTTP {r.status_code} {_message(r)}", r.status_code)
    try:
        return r.json()["access_token"]
    except (ValueError, KeyError):
        raise VietfulError(f"VietFul login answered without an access token (HTTP {r.status_code})", r.status_code)


def claims(access_token: str) -> dict:
    """Claims of the access token (read only, not verified): pid is the partner id, cid the client id."""
    try:
        part = access_token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
    except (IndexError, ValueError):
        return {}


def snake(name: str) -> str:
    """partnerORCode -> partner_or_code, partnerSKU -> partner_sku, irId -> ir_id."""
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", name)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s).lower()


def flatten(row: dict) -> dict:
    """Top-level fields as snake_case columns; nested objects / lists as JSON text; empty strings as null."""
    out = {}
    for k, v in row.items():
        if isinstance(v, (dict, list)):
            v = json.dumps(v, ensure_ascii=False) if v else None
        elif v == "":
            v = None
        out[snake(k)] = v
    return out


def _chunks(start: date, end: date):
    while start <= end:
        stop = min(end, start + timedelta(days=CHUNK_DAYS - 1))
        yield start, stop
        start = stop + timedelta(days=1)


class Client:
    def __init__(self, realm: str, client_id: str, client_secret: str, should_stop: Callable[[], bool] = lambda: False,
                 log: Callable[[str], None] = print):
        self.realm, self.client_id, self._secret = realm, client_id, client_secret
        self.should_stop, self.log = should_stop, log
        self._token = None

    def request(self, path: str, params: dict | None = None):
        for attempt in range(6):
            if self.should_stop():
                raise Cancelled()
            if self._token is None:
                self._token = token(self.realm, self.client_id, self._secret)
            try:
                r = requests.get(f"{config.VIETFUL_API_BASE}/api/v1/{path}", params=params,
                                 headers={"Authorization": f"Bearer {self._token}"}, timeout=120)
            except requests.RequestException as e:
                err = VietfulError(f"VietFul API unreachable: {e}")
            else:
                if r.status_code == 401 and attempt == 0:
                    self._token = None  # expired: log in again once
                    continue
                if r.status_code < 400:
                    try:
                        return r.json()
                    except ValueError:
                        raise VietfulError(f"VietFul {path}: the API answered with a non-JSON page (HTTP {r.status_code}) "
                                           f"— check VIETFUL_API_BASE ({config.VIETFUL_API_BASE})", r.status_code)
                err = VietfulError(f"VietFul {path}: HTTP {r.status_code} {_message(r)}", r.status_code)
                if r.status_code == 403:
                    err = VietfulError(f"VietFul {path}: this client has no access to it (HTTP 403) — "
                                       "remove this type of data from the connection", 403)
            if not err.retryable or attempt == 5:
                raise err
            wait = min(60, 3 * 2 ** attempt)
            self.log(f"{path}: {err}, retrying in {wait}s")
            self._sleep(wait)

    def partner_id(self) -> str | None:
        if self._token is None:
            self._token = token(self.realm, self.client_id, self._secret)
        pid = claims(self._token).get("pid")
        return None if pid is None else str(pid)

    def pages(self, path: str, params: dict | None = None) -> list[dict]:
        """All pages of a list. Paged responses ({items, totalPages}) fetch the remaining pages PARALLEL_PAGES at
        a time; plain lists are read page by page until a short page."""
        params = dict(params or {})
        get = lambda n: self.request(path, {**params, "PageIndex": n, "PageSize": PAGE_SIZE})
        first = get(0)
        if isinstance(first, dict) and "items" in first:
            rows, total = list(first.get("items") or []), int(first.get("totalPages") or 0)
            if total > 1:
                with ThreadPoolExecutor(PARALLEL_PAGES) as pool:
                    for i, body in enumerate(pool.map(get, range(1, total)), start=2):  # keeps page order
                        rows += body.get("items") or []
                        if i % 20 == 0:
                            self.log(f"{path}: page {i}/{total}, {len(rows)} rows so far")
            return rows
        rows = _items(first)
        page, last = 0, rows
        while len(last) >= PAGE_SIZE:
            page += 1
            batch = _items(get(page))
            if not batch or batch == last:  # empty, or the endpoint ignores the page number: done
                break
            rows += batch
            last = batch
            if page % 20 == 0:
                self.log(f"{path}: page {page + 1}, {len(rows)} rows so far")
        return rows

    def _sleep(self, seconds: float):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self.should_stop():
                raise Cancelled()
            time.sleep(min(2, end - time.monotonic()))


def _items(body) -> list[dict]:
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for k in ("items", "data", "result"):
            if isinstance(body.get(k), list):
                return body[k]
    return []


def warehouses(client: Client) -> list[dict]:
    return _items(client.request("Warehouses"))


def today() -> date:
    return datetime.now(ZoneInfo(config.TIMEZONE)).date()


def extract(client: Client, entity: str, start: date, end: date, sc: dict, or_ids: list | None = None) -> list[dict]:
    """`or_ids` (outbound_request_finance only): the outbound requests whose finance details are read."""
    spec = ENTITIES[entity]
    if entity == "outbound_request_finance":
        ids = list(dict.fromkeys(str(i) for i in or_ids or []))  # the chunks' overlap day repeats some
        batches = [ids[i:i + FINANCE_BATCH] for i in range(0, len(ids), FINANCE_BATCH)]
        rows = []
        with ThreadPoolExecutor(PARALLEL_PAGES) as pool:
            for n, body in enumerate(pool.map(lambda b: client.request(spec["path"], {"ORIds": ",".join(b)}), batches), 1):
                rows += _items(body)
                if n % 20 == 0:
                    client.log(f"{spec['path']}: {n}/{len(batches)} batches, {len(rows)} rows so far")
        return [flatten(r) for r in rows]
    if not spec.get("dated"):
        rows = [flatten(r) for r in client.pages(spec["path"], spec.get("params"))]
        if entity == "product_inventory":
            stamp = today().isoformat()  # granularity "day" keeps one snapshot per day, "latest" only the last
            for r in rows:
                r["date_record"] = stamp
        return rows
    rows = []
    for a, b in _chunks(start, end):
        # ToDate one day past the chunk, in case it is exclusive; the overlap is dropped as a duplicate row.
        rows += client.pages(spec["path"], {**(spec.get("params") or {}), "FromDate": a.isoformat(),
                                            "ToDate": (b + timedelta(days=1)).isoformat()})
    return [flatten(r) for r in rows]


def load_mode(entity: str, sc: dict) -> str:
    if entity == "product_inventory":
        return "merge" if sc.get("product_inventory_granularity", "day") == "day" else "replace"
    return ENTITIES[entity]["mode"]


def keeps_history(entity: str, sc: dict) -> bool:
    """Daily inventory snapshots can't be fetched again for past days: a full reload must not drop them."""
    return entity == "product_inventory" and load_mode(entity, sc) == "merge"


def key_columns(entity: str, sc: dict) -> list[str]:
    return ENTITIES[entity]["keys"]


_TS = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}")


def column_type(name: str, value=None) -> str:
    if name == "_extracted_at":
        return "TIMESTAMP"
    if name.startswith("_"):
        return "STRING"
    if name == "date_record":
        return "DATE"
    if isinstance(value, bool):
        return "BOOL"
    if isinstance(value, int):
        return "INT64"
    if isinstance(value, float):
        return "FLOAT64"
    if isinstance(value, str) and _TS.match(value):
        # With a zone it is a moment (TIMESTAMP); without one, the time as VietFul shows it (DATETIME).
        return "TIMESTAMP" if re.search(r"(Z|[+-]\d{2}:?\d{2})$", value) else "DATETIME"
    return "STRING"
