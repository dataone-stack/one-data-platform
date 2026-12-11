"""Pancake Chat extraction (pages.fm), one or more pages per data source.

Docs (OpenAPI): https://developer.pancake.biz/openapi/openapi.yaml

The data source holds a User Access Token (Pancake -> Account -> Personal Settings, valid up to 90 days). It lists
the user's pages together with each page's own page_access_token (returned to page admins only). The tokens are
only read, never regenerated: regenerating one would break every other tool using it.

Each selected page is an account. Conversations, customers and posts are fetched for the scanned window and
upserted by id; messages are fetched for the conversations updated in the window. The statistics are per day
(per hour for staff statistics) and upserted by date, so re-scanning a day replaces its numbers.
Tables are named pancake_<type>, like Elton's.
"""
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Iterable, Iterator
from zoneinfo import ZoneInfo

import requests

from .. import config
from .facebook_ads import Cancelled
from .pancake_pos import _ts, column_type as _pos_column_type, flatten as _pos_flatten

USER_API = "https://pages.fm/api/v1"
PAGE_API = "https://pages.fm/api/public_api/v1"
PAGE_API_V2 = "https://pages.fm/api/public_api/v2"
MIN_INTERVAL = 0.25  # seconds between calls for a page: Pancake allows 5 calls per page per second
CHUNK_DAYS = 30
CUSTOMER_PAGE_SIZE = 100  # maximum
POST_PAGE_SIZE = 30  # maximum
MESSAGES_PER_CALL = 30
PARALLEL = 4  # calls in flight per page (Pancake answers in ~1s, so one at a time is far below the limit)
PARALLEL_PAGES = 12  # pages read at once (the rate limit is per page)
MESSAGE_BATCH = 200  # conversations whose messages are fetched together
FAILING_PAUSE = 60  # seconds before conversations that kept answering 5xx are tried once more
FAILING_MAX = 20  # more conversations than this (or 1% of the page) still failing: Pancake is down, fail the page

# entity -> unique key of a row within a page (the page id is added by the runner)
KEYS = {
    "conversation": ["id"],
    "message": ["id"],
    "page_customer": ["id"],
    "page_post": ["id"],
    "statistics_customer_engagement": ["record_date"],
    "statistics_user_engagement": ["start_range", "user_id"],
    "statistics_user": ["user_id", "record_time"],
    "statistics_new_customer": ["record_date"],
}
ENGAGEMENT_SERIES = ("inbox", "comment", "total", "new_customer_replied", "customer_engagement_new_inbox",
                     "order_count", "old_order_count")


class PancakeChatError(RuntimeError):
    def __init__(self, message: str, status: int | None = None, code=None):
        super().__init__(message)
        self.status, self.code = status, code

    @property
    def retryable(self) -> bool:
        if self.status in (429, 500, 502, 503, 504) or self.status is None:
            return True
        # Pancake also answers HTTP 200 {"success": false, "message": "An error occurred. Please try again later."}
        # when it is busy: transient, like a 5xx.
        return "try again" in str(self).lower()


class PageError(PancakeChatError):
    """The page itself can't be read (no token, token revoked, no permission): the page is skipped, others go on."""


def _token_renewed(e: PancakeChatError) -> bool:
    """The page token was regenerated elsewhere (Pancake settings, another tool): a fresh one has to be read."""
    return "renew" in str(e).lower() or e.status == 401


def _get(url: str, params: dict) -> dict:
    try:
        r = requests.get(url, params=params, timeout=90)
    except requests.RequestException as e:
        raise PancakeChatError(f"Pancake unreachable: {e}")
    try:
        body = r.json()
    except ValueError:
        raise PancakeChatError(f"Pancake returned HTTP {r.status_code}", status=r.status_code)
    if r.status_code >= 400 or (isinstance(body, dict) and body.get("success") is False):
        msg = (body.get("message") if isinstance(body, dict) else None) or f"HTTP {r.status_code}"
        code = body.get("error_code") if isinstance(body, dict) else None
        status = r.status_code if r.status_code >= 400 else 200
        if r.status_code in (401, 403):
            raise PageError(msg, status, code)
        raise PancakeChatError(msg, status, code)
    return body


def list_pages(user_token: str) -> list[dict]:
    """The user's active pages: id, name, platform and (for pages the user administers) page_access_token."""
    params = {"access_token": user_token, "fields": "activated{id,name,platform,settings{page_access_token}}"}
    try:
        body = _get(f"{USER_API}/pages", params)
    except PageError as e:
        raise PancakeChatError(f"{e} — the Access Token is invalid or expired: paste a new one "
                               "(Pancake → Account → Personal Settings)", e.status)
    groups = body.get("categorized") or body.get("pages") or {}
    found = groups.get("activated") if isinstance(groups, dict) else groups
    out = []
    for p in found or []:
        if not isinstance(p, dict) or not p.get("id"):
            continue
        out.append({"id": str(p["id"]), "name": p.get("name") or "", "platform": p.get("platform") or "",
                    "page_access_token": ((p.get("settings") or {}).get("page_access_token")) or None})
    return out


class Client:
    def __init__(self, user_token: str, should_stop: Callable[[], bool] = lambda: False,
                 log: Callable[[str], None] = print):
        self.user_token, self.should_stop, self.log = user_token, should_stop, log
        self._pages: dict[str, dict] | None = None
        self._next_slot: dict[str, float] = {}
        self._lock = threading.Lock()

    def pages(self) -> dict[str, dict]:
        with self._lock:
            if self._pages is None:
                self._pages = {p["id"]: p for p in list_pages(self.user_token)}
            return self._pages

    def refresh_token(self, page_id: str, stale: str) -> bool:
        """Reads the page list again for a page whose token was renewed elsewhere; True if a new token came."""
        with self._lock:
            if (self._pages or {}).get(page_id, {}).get("page_access_token") != stale:
                return True  # another thread already got the new one
            self._pages = {p["id"]: p for p in list_pages(self.user_token)}
            fresh = self._pages.get(page_id, {}).get("page_access_token")
        if fresh and fresh != stale:
            self.log(f"page {page_id}: its page token was renewed in Pancake, using the new one")
            return True
        return False

    def _wait_turn(self, page_id: str):
        """At most one call per MIN_INTERVAL per page, across threads."""
        with self._lock:
            now = time.monotonic()
            slot = max(now, self._next_slot.get(page_id, 0))
            self._next_slot[page_id] = slot + MIN_INTERVAL
        if slot > now:
            time.sleep(slot - now)

    def page(self, page_id: str) -> dict:
        p = self.pages().get(page_id)
        if not p:
            raise PageError(f"page {page_id} is not an active page of this Access Token's user")
        if not p.get("page_access_token"):
            raise PageError(f"page {p['name'] or page_id}: no page access token — the token's user must be an admin "
                            "of the page in Pancake")
        return p

    def request(self, page_id: str, path: str, params: dict | None = None, v2: bool = False) -> dict:
        url = f"{PAGE_API_V2 if v2 else PAGE_API}/pages/{page_id}/{path}"
        renewed = False
        for attempt in range(6):
            if self.should_stop():
                raise Cancelled()
            token = self.page(page_id)["page_access_token"]
            self._wait_turn(page_id)
            try:
                return _get(url, {**(params or {}), "page_access_token": token})
            except PancakeChatError as e:
                if _token_renewed(e):
                    if not renewed and self.refresh_token(page_id, token):
                        renewed = True
                        continue
                    raise PageError(f"{e} — the page token was renewed and no new one could be read: "
                                    "the Access Token's user must be an admin of the page", e.status, e.code)
                if isinstance(e, PageError):
                    raise
                if not e.retryable or attempt == 5:
                    raise
                pause = min(60, 3 * 2 ** attempt)
                self.log(f"{path}: {e}, retrying in {pause}s")
                self._sleep(pause)

    def _sleep(self, seconds: float):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self.should_stop():
                raise Cancelled()
            time.sleep(min(2, end - time.monotonic()))


# ---------- helpers ----------

def _name(client: "Client", page_id: str) -> str:
    name = ((client._pages or {}).get(page_id) or {}).get("name")
    return f"page {name} ({page_id})" if name else f"page {page_id}"


def _tz() -> ZoneInfo:
    return ZoneInfo(config.TIMEZONE)


def _unix(day: date, end: bool = False) -> int:
    t = datetime.combine(day, datetime.max.time() if end else datetime.min.time(), _tz())
    return int(t.replace(microsecond=0).timestamp())


def _chunks(start: date, end: date, days: int = CHUNK_DAYS):
    while start <= end:
        stop = min(end, start + timedelta(days=days - 1))
        yield start, stop
        start = stop + timedelta(days=1)


def _date_range(a: date, b: date) -> str:
    """Statistics take a range in the page's local time: DD/MM/YYYY HH:MM:SS - DD/MM/YYYY HH:MM:SS."""
    return f"{a:%d/%m/%Y} 00:00:00 - {b:%d/%m/%Y} 23:59:59"


def _day(label: str) -> date | None:
    """Engagement chart labels are D/M/YYYY."""
    try:
        d, m, y = (int(x) for x in str(label).split("/"))
        return date(y, m, d)
    except (ValueError, TypeError):
        return None


def _local(value: str | None) -> datetime | None:
    """A UTC time from Pancake (no zone) in the local timezone."""
    iso = _ts(value)
    if not iso or not isinstance(iso, str):
        return None
    try:
        return datetime.fromisoformat(iso).astimezone(_tz())
    except ValueError:
        return None


def flatten(row: dict) -> dict:
    """Like Pancake POS: nested values as JSON text, ids as text, *_at as UTC. `from` is a reserved word in SQL,
    so it becomes from_info (as in Elton's tables)."""
    if "from" in row:
        row = {("from_info" if k == "from" else k): v for k, v in row.items()}
    return _pos_flatten(row)


def column_type(name: str, value=None) -> str:
    if name in ("record_date", "start_range", "end_range"):
        return "DATE"
    if name == "record_time":
        return "TIMESTAMP"
    return _pos_column_type(name, value)


# ---------- extraction ----------

def conversations(client: Client, page_id: str, start: date, end: date) -> Iterator[dict]:
    """Conversations updated in the window, newest first, 60 per call (paged by last_conversation_id)."""
    params = {"since": _unix(start), "until": _unix(end, True), "order_by": "updated_at"}
    last, n = None, 0
    while True:
        body = client.request(page_id, "conversations", {**params, **({"last_conversation_id": last} if last else {})}, v2=True)
        batch = body.get("conversations") or []
        if not batch or batch[-1].get("id") == last:
            return
        for c in batch:
            yield c
        n += len(batch)
        last = batch[-1].get("id")
        if n % 1200 == 0:
            client.log(f"{_name(client, page_id)}: {n} conversations so far")


def messages(client: Client, page_id: str, conv: dict, since: datetime | None) -> Iterator[dict]:
    """Messages of a conversation, 30 per call going back in time (current_count = how many were read).
    With `since`, stops once a call reaches messages older than it, and leaves those older ones out."""
    count, total = 0, conv.get("message_count")
    while True:
        params = {"current_count": count} if count else {}
        batch = client.request(page_id, f"conversations/{conv['id']}/messages", params).get("messages") or []
        if not batch:
            return
        times = [t for t in (_local(m.get("inserted_at")) for m in batch) if t]
        yield from (m for m in batch if not since or not (_local(m.get("inserted_at")) or since) < since)
        count += len(batch)
        if len(batch) < MESSAGES_PER_CALL or (total and count >= total) or (since and times and min(times) < since):
            return


def _all_messages(client: Client, page_id: str, convs: list[dict], since: datetime | None) -> Iterator[dict]:
    """Messages of many conversations, PARALLEL conversations at a time (the per-page rate limit still holds)."""
    skipped: list[str] = []
    failing: list[dict] = []  # conversations Pancake kept answering 5xx for: tried again at the end

    def one(c: dict, retry_later: bool = True) -> list[dict]:
        out = []
        try:
            for m in messages(client, page_id, c, since):
                out.append({**m, "conversation_id": m.get("conversation_id") or c["id"]})
        except PageError:
            raise
        except PancakeChatError as e:
            if e.retryable:
                # Still failing after the client's retries: one broken conversation must not fail the page
                # (and every page's messages). Its partial messages are dropped and it is read again at the end.
                if retry_later:
                    failing.append(c)
                    return []
                raise
            # A conversation deleted or merged in Pancake after it was listed ("conversation_id not found"):
            # skip that one conversation instead of failing the whole page (and every page's messages).
            skipped.append(str(c.get("id")))
            if len(skipped) <= 5:
                client.log(f"{_name(client, page_id)}: conversation {c.get('id')} skipped — {e}")
        return out
    done = 0
    with ThreadPoolExecutor(PARALLEL) as pool:
        for i in range(0, len(convs), MESSAGE_BATCH):
            for batch in pool.map(one, convs[i:i + MESSAGE_BATCH]):
                yield from batch
            done = min(len(convs), i + MESSAGE_BATCH)
            if done % 2000 == 0 or done == len(convs):
                client.log(f"{_name(client, page_id)}: messages of {done}/{len(convs)} conversations read")
    if skipped:
        client.log(f"{_name(client, page_id)}: {len(skipped)} conversation(s) no longer in Pancake, skipped")
    if failing:
        client.log(f"{_name(client, page_id)}: {len(failing)} conversation(s) kept failing, "
                   f"trying them again in {FAILING_PAUSE}s")
        client._sleep(FAILING_PAUSE)
        broken: list[tuple[str, str]] = []
        for c in failing:
            try:
                yield from one(c, retry_later=False)
            except PageError:
                raise
            except PancakeChatError as e:
                broken.append((str(c.get("id")), str(e)))
        if broken:
            if len(broken) > max(FAILING_MAX, len(convs) // 100):
                raise PancakeChatError(f"{len(broken)} conversations keep failing ({broken[0][1]}): "
                                       "Pancake looks down, try again later")
            client.log(f"{_name(client, page_id)}: WARNING {len(broken)} conversation(s) skipped, Pancake keeps "
                       f"failing on them: {', '.join(i for i, _ in broken[:10])}")


def _paged(client: Client, page_id: str, path: str, key: str, params: dict, size: int) -> Iterator[dict]:
    page, n = 1, 0
    while True:
        body = client.request(page_id, path, {**params, "page_number": page, "page_size": size})
        batch = body.get(key) or []
        yield from batch
        n += len(batch)
        total = body.get("total")
        if not batch or len(batch) < size or (total is not None and n >= total):
            return
        page += 1


def page_customers(client: Client, page_id: str, start: date, end: date) -> Iterator[dict]:
    for a, b in _chunks(start, end):
        yield from _paged(client, page_id, "page_customers", "customers",
                          {"since": _unix(a), "until": _unix(b, True), "order_by": "updated_at"}, CUSTOMER_PAGE_SIZE)


def posts(client: Client, page_id: str, start: date, end: date) -> Iterator[dict]:
    for a, b in _chunks(start, end):
        yield from _paged(client, page_id, "posts", "posts", {"since": _unix(a), "until": _unix(b, True)}, POST_PAGE_SIZE)


def customer_engagement(client: Client, page_id: str, start: date, end: date) -> Iterator[dict]:
    """One row per day: the chart series (inbox, comment, total, ...) of the Engagement report."""
    for a, b in _chunks(start, end):
        data = client.request(page_id, "statistics/customer_engagements", {"date_range": _date_range(a, b)}).get("data") or {}
        days = [_day(c) for c in data.get("categories") or []]
        series = {s.get("name"): s.get("data") or [] for s in data.get("series") or []}
        for i, d in enumerate(days):
            if d is None or not (a <= d <= b):
                continue
            row = {"record_date": d.isoformat()}
            for name, values in series.items():
                if name:
                    row[name] = values[i] if i < len(values) else None
            yield row


def user_engagement(client: Client, page_id: str, start: date, end: date) -> Iterator[dict]:
    """One row per staff member per day, from the Engagement report's per-staff breakdown (one call per day)."""
    d = start
    while d <= end:
        body = client.request(page_id, "statistics/customer_engagements", {"date_range": _date_range(d, d)})
        for u in body.get("users_engagements") or []:
            yield {**u, "breakdown_period": "day", "date_range": _date_range(d, d),
                   "start_range": d.isoformat(), "end_range": d.isoformat()}
        d += timedelta(days=1)


def user_statistics(client: Client, page_id: str, start: date, end: date) -> Iterator[dict]:
    """One row per staff member per hour (the User report): record_time is the hour in UTC, record_date and
    hour_in_integer are in local time."""
    for a, b in _chunks(start, end, 7):
        data = client.request(page_id, "statistics/users", {"date_range": _date_range(a, b)}).get("data") or {}
        users = data.get("users") or {}
        for uid, hours in (data.get("statistics") or {}).items():
            info = users.get(uid) or {}
            for h in hours or []:
                local = _local(h.get("hour"))
                yield {"user_id": uid, "user_name": info.get("user_name"), "user_fb_id": info.get("user_fb_id"),
                       "record_time": _ts(h.get("hour")), "record_date": local.date().isoformat() if local else None,
                       "hour_in_integer": local.hour if local else None,
                       **{k: v for k, v in h.items() if k != "hour"}}


def new_customer_statistics(client: Client, page_id: str, start: date, end: date) -> Iterator[dict]:
    """One row per local day, summed from the hourly Page report (new customers, new inboxes, phone numbers...)."""
    for a, b in _chunks(start, end):
        hours = client.request(page_id, "statistics/pages", {"since": _unix(a), "until": _unix(b, True)}).get("data") or []
        days: dict[date, dict] = {}
        for h in hours:
            local = _local(h.get("hour"))
            if not local or not (a <= local.date() <= b):
                continue
            row = days.setdefault(local.date(), {})
            for k, v in h.items():
                if k != "hour" and isinstance(v, (int, float)) and not isinstance(v, bool):
                    row[k] = row.get(k, 0) + v
        for d in sorted(days):
            yield {"record_date": d.isoformat(), **days[d]}


STATS = {
    "statistics_customer_engagement": customer_engagement,
    "statistics_user_engagement": user_engagement,
    "statistics_user": user_statistics,
    "statistics_new_customer": new_customer_statistics,
}


def extract(client: Client, page_id: str, entity: str, start: date, end: date, full: bool,
            convs: Callable[[], list[dict]]) -> Iterable[dict]:
    """Rows of one type for one page, each with page_id / page_name / platform. `convs` gives the page's
    conversations of the window (read once, shared by conversation and message)."""
    page = client.page(page_id)
    stamp = {"page_id": page_id, "page_name": page["name"], "platform": page["platform"]}
    if entity == "conversation":
        rows = convs()
    elif entity == "message":
        # Only the messages of the scanned window, also on a first or full load: a conversation active in the
        # window can go back years, and its older messages are outside the dates the connection loads.
        since = datetime.combine(start, datetime.min.time(), _tz())
        rows = _all_messages(client, page_id, convs(), since)
    elif entity == "page_customer":
        rows = page_customers(client, page_id, start, end)
    elif entity == "page_post":
        rows = posts(client, page_id, start, end)
    elif entity in STATS:
        rows = STATS[entity](client, page_id, start, end)
    else:
        raise PancakeChatError(f"Unknown type of data: {entity}")
    return (flatten({**r, **stamp}) for r in rows)
