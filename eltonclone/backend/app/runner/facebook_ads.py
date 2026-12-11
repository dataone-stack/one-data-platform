"""Facebook Ads extractor: Graph API -> one list of flat rows per entity (ad_account, campaigns, ..., ads_insights)."""
import json
import time
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Iterator

import requests

from .. import config
from ..oauth.facebook import FacebookError

# Graph error codes worth retrying: 1/2 transient, 4/17/32/613/80000-80014 rate limits.
RETRY_CODES = {1, 2, 4, 17, 32, 341, 613} | set(range(80000, 80015))
INSIGHTS_CHUNK_DAYS = 30
PAGE_LIMIT = 200

# Column types for BigQuery; anything not listed (e.g. breakdowns) is STRING. *_time columns become TIMESTAMP.
INT = "INT64"
FLOAT = "FLOAT64"
TYPES = {
    "impressions": INT, "reach": INT, "clicks": INT, "unique_clicks": INT, "inline_link_clicks": INT,
    "unique_inline_link_clicks": INT, "inline_post_engagement": INT, "account_status": INT,
    "spend": FLOAT, "cpc": FLOAT, "cpm": FLOAT, "cpp": FLOAT, "ctr": FLOAT, "unique_ctr": FLOAT, "frequency": FLOAT,
    "inline_link_click_ctr": FLOAT, "cost_per_inline_link_click": FLOAT, "amount_spent": FLOAT, "spend_cap": FLOAT,
    "daily_budget": FLOAT, "lifetime_budget": FLOAT, "budget_remaining": FLOAT,
    "date_start": "DATE", "date_stop": "DATE",
}

ENTITIES = {
    "ad_account": {"edge": None, "fields": [
        "id", "account_id", "name", "account_status", "currency", "timezone_name", "business", "amount_spent",
        "spend_cap", "disable_reason", "created_time"]},
    "campaigns": {"edge": "campaigns", "fields": [
        "id", "account_id", "name", "objective", "status", "effective_status", "buying_type", "bid_strategy",
        "daily_budget", "lifetime_budget", "budget_remaining", "special_ad_categories", "start_time", "stop_time",
        "created_time", "updated_time"]},
    "ad_sets": {"edge": "adsets", "fields": [
        "id", "account_id", "campaign_id", "name", "status", "effective_status", "optimization_goal", "billing_event",
        "bid_strategy", "bid_amount", "daily_budget", "lifetime_budget", "budget_remaining", "destination_type",
        "promoted_object", "targeting", "start_time", "end_time", "created_time", "updated_time"]},
    "ads": {"edge": "ads", "fields": [
        "id", "account_id", "campaign_id", "adset_id", "name", "status", "effective_status", "creative",
        "tracking_specs", "conversion_specs", "created_time", "updated_time"]},
    "ad_creatives": {"edge": "adcreatives", "fields": [
        "id", "account_id", "name", "title", "body", "object_type", "status", "call_to_action_type", "thumbnail_url",
        "image_url", "image_hash", "video_id", "link_url", "url_tags", "object_story_id", "effective_object_story_id",
        "object_story_spec", "asset_feed_spec"]},
}

INSIGHT_FIELDS = [
    "account_id", "account_name", "account_currency", "campaign_id", "campaign_name", "adset_id", "adset_name",
    "ad_id", "ad_name", "objective", "optimization_goal", "buying_type", "date_start", "date_stop",
    "impressions", "reach", "frequency", "clicks", "unique_clicks", "ctr", "unique_ctr", "cpc", "cpm", "cpp", "spend",
    "inline_link_clicks", "unique_inline_link_clicks", "inline_link_click_ctr", "cost_per_inline_link_click",
    "inline_post_engagement", "actions", "action_values", "unique_actions", "cost_per_action_type",
    "cost_per_unique_action_type", "conversions", "conversion_values", "cost_per_conversion", "purchase_roas",
    "website_purchase_roas", "outbound_clicks", "video_play_actions", "video_p25_watched_actions",
    "video_p50_watched_actions", "video_p75_watched_actions", "video_p100_watched_actions",
    "video_thruplay_watched_actions",
]
# Ids that identify one insights row at each level (plus date and breakdown values).
LEVEL_ID = {"ad": "ad_id", "adset": "adset_id", "campaign": "campaign_id", "account": "account_id"}


class Cancelled(Exception):
    pass


class Client:
    """Graph API calls with paging, retries on rate limits and a cancel check between requests."""

    def __init__(self, token: str, should_stop: Callable[[], bool] = lambda: False, log: Callable[[str], None] = print):
        self.token, self.should_stop, self.log = token, should_stop, log
        self.base = f"https://graph.facebook.com/{config.FACEBOOK_GRAPH_VERSION}"

    def request(self, method: str, url: str, params: dict | None = None) -> dict:
        if not url.startswith("http"):
            url = f"{self.base}/{url.lstrip('/')}"
        params = dict(params or {})
        if "access_token=" not in url:
            params["access_token"] = self.token
        for attempt in range(6):
            if self.should_stop():
                raise Cancelled()
            try:
                r = requests.request(method, url, params=params, timeout=120)
                body = r.json() if r.content else {}
            except (requests.RequestException, ValueError) as e:
                body, r = {"error": {"message": str(e), "code": 2}}, None
            err = body.get("error")
            if not err and r is not None and r.status_code < 400:
                return body
            code = (err or {}).get("code")
            if code in RETRY_CODES and attempt < 5:
                wait = min(60 * (attempt + 1), 300) if code not in (1, 2) else 5 * (attempt + 1)
                self.log(f"Facebook busy ({(err or {}).get('message', 'error')}), retrying in {wait}s")
                self._sleep(wait)
                continue
            raise FacebookError((err or {}).get("message") or f"Facebook API error {r.status_code if r else ''}", code)
        raise FacebookError("Facebook API kept failing after retries")

    def pages(self, path: str, params: dict) -> Iterator[dict]:
        body = self.request("GET", path, {**params, "limit": PAGE_LIMIT})
        while True:
            yield from body.get("data", [])
            nxt = body.get("paging", {}).get("next")
            if not nxt:
                return
            body = self.request("GET", nxt)

    def _sleep(self, seconds: float):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self.should_stop():
                raise Cancelled()
            time.sleep(min(2, end - time.monotonic()))


def _ts(value: str | None) -> str | None:
    """Graph times look like 2024-05-01T10:00:00+0700; store them as UTC ISO for BigQuery TIMESTAMP."""
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%S%z").astimezone(timezone.utc).isoformat()
    except ValueError:
        return value


def flatten(row: dict) -> dict:
    out = {}
    for k, v in row.items():
        if k == "creative" and isinstance(v, dict):
            out["creative_id"] = v.get("id")
        elif isinstance(v, (dict, list)):
            out[k] = json.dumps(v, ensure_ascii=False)
        elif k.endswith("_time"):
            out[k] = _ts(v)
        elif TYPES.get(k) == INT and v not in (None, ""):
            out[k] = int(float(v))
        elif TYPES.get(k) == FLOAT and v not in (None, ""):
            out[k] = float(v)
        else:
            out[k] = v
    return out


def column_type(name: str, value=None) -> str:
    if name.endswith("_time") or name == "_extracted_at":
        return "TIMESTAMP"
    return TYPES.get(name, "STRING")


def extract_entity(client: Client, account_id: str, entity: str) -> list[dict]:
    spec = ENTITIES[entity]
    path = f"act_{account_id}" + (f"/{spec['edge']}" if spec["edge"] else "")
    params = {"fields": ",".join(spec["fields"])}
    if spec["edge"] in ("campaigns", "adsets", "ads"):
        # Include paused/archived objects so history lines up with insights; deleted ones are not returned.
        params["effective_status"] = json.dumps(["ACTIVE", "PAUSED", "ARCHIVED", "CAMPAIGN_PAUSED", "ADSET_PAUSED",
                                                 "IN_PROCESS", "WITH_ISSUES", "PENDING_REVIEW", "DISAPPROVED",
                                                 "PREAPPROVED", "PENDING_BILLING_INFO"])
    rows = [client.request("GET", path, params)] if not spec["edge"] else list(client.pages(path, params))
    for r in rows:
        r.setdefault("account_id", account_id)
    return [flatten(r) for r in rows]


def _date_chunks(start: date, end: date) -> Iterator[tuple[date, date]]:
    while start <= end:
        stop = min(start + timedelta(days=INSIGHTS_CHUNK_DAYS - 1), end)
        yield start, stop
        start = stop + timedelta(days=1)


def extract_insights(client: Client, account_id: str, start: date, end: date, sc: dict) -> list[dict]:
    """Daily insights via async report jobs (robust for large accounts), one job per 30-day chunk."""
    level = sc.get("facebook_ads_insights_level") or "ad"
    breakdowns = [b for b in sc.get("facebook_ads_insights_breakdowns") or [] if b]
    params = {"level": level, "fields": ",".join(INSIGHT_FIELDS), "time_increment": 1}
    if breakdowns:
        params["breakdowns"] = ",".join(breakdowns)
    windows = [w for w in sc.get("facebook_ads_action_attribution_windows") or [] if w and w != "default"]
    if sc.get("custom_attribution_windows") and windows:
        params["action_attribution_windows"] = json.dumps(windows)
    rows = []
    for a, b in _date_chunks(start, end):
        job = client.request("POST", f"act_{account_id}/insights",
                             {**params, "time_range": json.dumps({"since": a.isoformat(), "until": b.isoformat()})})
        run_id = job["report_run_id"]
        while True:
            st = client.request("GET", run_id, {"fields": "async_status,async_percent_completion"})
            if st.get("async_status") == "Job Completed":
                break
            if st.get("async_status") in ("Job Failed", "Job Skipped"):
                raise FacebookError(f"Insights report {st.get('async_status')} for act_{account_id} {a}..{b}")
            client._sleep(5)
        rows += [flatten(r) for r in client.pages(f"{run_id}/insights", {})]
    return rows


def key_columns(entity: str, sc: dict) -> list[str]:
    """Columns identifying one row; insights rows are one per object per day per breakdown value."""
    if entity != "ads_insights":
        return ["id"]
    level = sc.get("facebook_ads_insights_level") or "ad"
    return [LEVEL_ID[level], "date_start", *[b for b in sc.get("facebook_ads_insights_breakdowns") or [] if b]]
