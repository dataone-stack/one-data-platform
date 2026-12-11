"""Pancake POS extraction (https://pos.pages.fm/api/v1, auth by ?api_key=), one shop per data source.

Docs: https://pos.pancake.vn/developers/api/en

Orders, returned orders, products and customers can be filtered by update time, so incremental runs fetch what
changed in the scanned window and upsert it by id ("merge"). Transactions are filtered by their own time and
merged too. The small lists (order sources, brands, categories, warehouses) and purchases have no date filter:
each run reloads them whole ("replace").
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time as dtime, timedelta, timezone
from typing import Callable, Iterable, Iterator
from zoneinfo import ZoneInfo

import requests

from .. import config
from .facebook_ads import Cancelled

BASE = "https://pos.pages.fm/api/v1"
PAGE_SIZE = 1000  # Pancake accepts 1000 on every list (checked); 10x fewer calls than 100
PARALLEL_PAGES = 4  # pages fetched at once per list, well under the 30 requests/second limit
CHUNK_DAYS = 30
RATE_LIMIT_CODE = 106
INVALID_KEY_CODE = 105

# entity -> (path, paging style, date filter params, fetch-all on first/full load, load mode)
# paging: "page_number" (page_number/page_size), "page" (page/page_size) or None (one call)
ENTITIES = {
    "order": {"path": "orders", "paging": "page_number", "updated": ("startDateTime", "endDateTime"),
              "extra": {"updateStatus": "updated_at"}, "mode": "merge"},
    "return_order": {"path": "orders_returned", "paging": "page", "updated": ("start_time", "end_time"),
                     "extra": {"update_status": "updated_at"}, "mode": "merge"},
    "transaction": {"path": "transactions", "paging": "page", "updated": ("startDateTime", "endDateTime"), "mode": "merge"},
    "product": {"path": "products/variations", "paging": "page_number", "updated": ("start_time_update", "end_time_update"),
                "all_on_first_load": True, "mode": "merge"},
    "customer": {"path": "customers", "paging": "page_number", "updated": ("start_time_updated_at", "end_time_updated_at"),
                 "all_on_first_load": True, "mode": "merge"},
    "order_source": {"path": "order_source", "paging": None, "mode": "replace"},
    "product_brand": {"path": "brand", "paging": "page", "mode": "replace"},
    "product_category": {"path": "categories", "paging": None, "mode": "replace"},
    "warehouse": {"path": "warehouses", "paging": None, "mode": "replace"},
    "purchase": {"path": "purchases", "paging": "page", "mode": "replace"},
}


class PancakeError(RuntimeError):
    def __init__(self, message: str, code: int | None = None, status: int | None = None):
        super().__init__(message)
        self.code, self.status = code, status

    @property
    def retryable(self) -> bool:
        return self.code == RATE_LIMIT_CODE or self.status in (429, 500, 502, 503, 504) or self.status is None


def get(path: str, api_key: str, params: dict | None = None) -> dict:
    try:
        r = requests.get(f"{BASE}/{path.lstrip('/')}", params={**(params or {}), "api_key": api_key}, timeout=90)
    except requests.RequestException as e:
        raise PancakeError(f"Pancake POS unreachable: {e}")
    try:
        body = r.json()
    except ValueError:
        raise PancakeError(f"Pancake POS returned HTTP {r.status_code}", status=r.status_code)
    if r.status_code >= 400 or body.get("success") is False:
        code = body.get("error_code")
        msg = body.get("message") or f"HTTP {r.status_code}"
        if code == INVALID_KEY_CODE or r.status_code == 401:
            msg += " — check the Shop ID and API Key on the data source"
        elif r.status_code == 403:
            msg += " — this shop has no access to this feature in Pancake: remove this type of data from the connection"
        raise PancakeError(msg, code, r.status_code)
    return body


def shop(shop_id: str, api_key: str) -> dict:
    return get(f"shops/{shop_id}", api_key).get("shop") or {}


class Client:
    def __init__(self, api_key: str, shop_id: str, should_stop: Callable[[], bool] = lambda: False,
                 log: Callable[[str], None] = print):
        self.api_key, self.shop_id, self.should_stop, self.log = api_key, shop_id, should_stop, log

    def request(self, path: str, params: dict | None = None) -> dict:
        for attempt in range(6):
            if self.should_stop():
                raise Cancelled()
            try:
                return get(f"shops/{self.shop_id}/{path}", self.api_key, params)
            except PancakeError as e:
                if not e.retryable or attempt == 5:
                    raise
                wait = min(60, 3 * 2 ** attempt)
                self.log(f"{path}: {e}, retrying in {wait}s")
                self._sleep(wait)

    def pages(self, path: str, paging: str | None, params: dict) -> Iterator[dict]:
        """All pages of a list, yielded page by page so a large list (100k+ purchases) is never held in memory
        at once. When the first page gives the page count, the rest are fetched PARALLEL_PAGES at a time;
        otherwise one by one until a page comes back empty (or the entry count is reached)."""
        if not paging:
            yield from _data(self.request(path, params))
            return
        get = lambda n: _data(self.request(path, {**params, paging: n, "page_size": PAGE_SIZE}))
        first = self.request(path, {**params, paging: 1, "page_size": PAGE_SIZE})
        batch = _data(first)
        total_pages, total_entries = first.get("total_pages"), first.get("total_entries")
        n = len(batch)
        yield from batch
        if total_pages:
            remaining = list(range(2, int(total_pages) + 1))
            with ThreadPoolExecutor(PARALLEL_PAGES) as pool:
                pending = {}
                for page in remaining[:PARALLEL_PAGES]:
                    pending[page] = pool.submit(get, page)
                for i, page in enumerate(remaining):
                    # Keep only PARALLEL_PAGES pages in flight, and hand them on in page order.
                    nxt = i + PARALLEL_PAGES
                    if nxt < len(remaining):
                        pending[remaining[nxt]] = pool.submit(get, remaining[nxt])
                    batch = pending.pop(page).result()
                    n += len(batch)
                    yield from batch
                    if page % 20 == 0:
                        self.log(f"{path}: page {page}/{total_pages}, {n} rows so far")
            return
        page, last_ids = 1, [r.get("id") for r in batch]
        while batch and (total_entries is None or n < total_entries):
            page += 1
            batch = get(page)
            ids = [r.get("id") for r in batch]
            if not batch or ids == last_ids:  # empty, or the endpoint ignores the page number: done
                break
            last_ids = ids
            n += len(batch)
            yield from batch
            if page % 20 == 0:
                self.log(f"{path}: page {page}, {n} rows so far")

    def _sleep(self, seconds: float):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self.should_stop():
                raise Cancelled()
            time.sleep(min(2, end - time.monotonic()))


def _data(body: dict) -> list[dict]:
    data = body.get("data")
    return data if isinstance(data, list) else [data] if isinstance(data, dict) else []


def _unix(day: date, end: bool = False) -> int:
    """Start (00:00:00) or end (23:59:59) of a local day as unix seconds."""
    t = dtime(23, 59, 59) if end else dtime(0, 0, 0)
    return int(datetime.combine(day, t, ZoneInfo(config.TIMEZONE)).timestamp())


def _chunks(start: date, end: date):
    while start <= end:
        stop = min(end, start + timedelta(days=CHUNK_DAYS - 1))
        yield start, stop
        start = stop + timedelta(days=1)


def _ts(value) -> str | None:
    """Pancake times are UTC, usually without a zone (2020-05-12T04:51:42); store them as UTC ISO."""
    if not value or not isinstance(value, str):
        return value
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return value
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).isoformat()


def flatten(row: dict) -> dict:
    """Top-level fields as columns; nested objects / lists as JSON text; ids as text; *_at as UTC timestamps."""
    out = {}
    for k, v in row.items():
        if isinstance(v, (dict, list)):
            v = json.dumps(v, ensure_ascii=False) if v else None
        elif v == "":
            v = None
        elif k == "id" or k.endswith("_id"):
            v = None if v is None else str(v)
        elif k.endswith("_at"):
            v = _ts(v)
        out[k] = v
    return out


def _categories(nodes: list[dict], parent: str | None = None, level: int = 0) -> list[dict]:
    """The category list is a tree (id, text, nodes): one row per category with its parent."""
    rows = []
    for n in nodes or []:
        children = n.get("nodes") or []
        rows.append(flatten({**{k: v for k, v in n.items() if k != "nodes"}, "parent_id": parent, "level": level}))
        rows += _categories(children, str(n.get("id")), level + 1)
    return rows


def extract(client: Client, entity: str, start: date, end: date, full: bool) -> Iterable[dict]:
    """`full` is a first or full load: master data (products, customers) is then fetched whole."""
    spec = ENTITIES[entity]
    if entity == "product_category":
        return _categories(_data(client.request(spec["path"])))
    params = dict(spec.get("extra") or {})
    if not spec.get("updated") or (full and spec.get("all_on_first_load")):
        return (flatten(r) for r in client.pages(spec["path"], spec["paging"], params))
    lo, hi = spec["updated"]
    return (flatten(r) for a, b in _chunks(start, end)
            for r in client.pages(spec["path"], spec["paging"], {**params, lo: _unix(a), hi: _unix(b, end=True)}))


def key_columns(entity: str, sc: dict) -> list[str]:
    return ["id"]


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
    if name.endswith("_at") and isinstance(value, str) and value[:4].isdigit() and "T" in value:
        return "TIMESTAMP"
    return "STRING"
