"""TikTok Ads (TikTok API for Business / Marketing API v1.3), one advertiser authorization per data source.

Docs: https://business-api.tiktok.com/portal/docs (Authentication, Reporting, GMV Max).

The data source holds a long-term access token from the advertiser authorization (sent as the Access-Token
header). Every selected advertiser is an account. Tables follow Elton's:
- BASIC report: the synchronous report (report/integrated/get) with the connection's data level, dimensions and
  metrics -> `<destination table>` (default tiktok_ads), plus the ads themselves (ad/get) -> `<table>_ad` when
  the data level is an ad level.
- GMV Max reports (gmv_max/report/get), per store of the advertiser -> `tiktok_ads_<report name>`.
Report rows carry account_id / account_name, their dimensions and metrics; they are upserted ("merge") on the
account and the report's dimensions, so the scanned window is refreshed without duplicates.
"""
import json
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Iterator

import requests

from .. import config
from .facebook_ads import Cancelled

API = "https://business-api.tiktok.com/open_api/v1.3"
AUTHORIZE_URL = "https://business-api.tiktok.com/portal/auth"
PAGE_SIZE = 1000  # report and ad/get maximum
DAY_CHUNK = 30  # days per report call with stat_time_day (the API allows at most 30)
HOUR_CHUNK = 1  # stat_time_hour: one day per call
RETRY_CODES = {40016, 40100, 40133, 50000, 50002, 51001, 51002, 51004, 51041, 51043, 60001}  # throttled / busy
TOKEN_CODES = {40102, 40104, 40105}  # access token expired / empty / invalid
# no permission for this advertiser, token not matching it, not the same company, deleted / unknown advertiser
ADVERTISER_CODES = {40001, 40106, 40119, 40300, 40301}

INT_METRICS = {
    "impressions", "clicks", "reach", "conversion", "result", "orders", "onsite_shopping", "complete_payment",
    "video_play_actions", "video_watched_2s", "video_watched_6s", "video_views_p25", "video_views_p50",
    "video_views_p75", "video_views_p100", "follows", "likes", "comments", "shares", "profile_visits",
    "live_views", "10_second_live_views", "live_follows", "product_impressions", "product_clicks",
    "total_onsite_shopping_value_count",
}
# Typed as numbers even when a run only sees "-" (no value) for them, e.g. the shopping metrics of an account
# without orders; otherwise the column would be created as STRING (as in Elton's tables).
FLOAT_METRICS = {
    "spend", "cpc", "cpm", "ctr", "conversion_rate", "cost_per_conversion", "cost_per_result", "result_rate",
    "cost_per_1000_reached", "frequency", "total_onsite_shopping_value", "cost_per_onsite_shopping",
    "onsite_shopping_roas", "complete_payment_roas", "cost_per_complete_payment", "total_complete_payment_rate",
    "cost", "net_cost", "cost_per_order", "gross_revenue", "roi", "cost_per_live_view", "cost_per_10_second_live_view",
    "average_video_play", "average_video_play_per_user",
}
ID_COLUMNS = {"account_id", "advertiser_id", "campaign_id", "adgroup_id", "ad_id", "store_id", "item_group_id",
              "item_id", "room_id"}

# GMV Max reports (gmv_max/report/get, one store per call). Attribute fields (campaign_name, product_name, ...) are
# requested as metrics; TikTok returns them at product / creative / livestream level only when the filter holds a
# single id and there is one id dimension, so those levels are read one campaign (and product) at a time:
# "per" = which parent the report is read under, its id stamped on each row.
_SALES = ["cost", "net_cost", "orders", "cost_per_order", "gross_revenue", "roi"]
_LIVE = ["live_views", "cost_per_live_view", "10_second_live_views", "cost_per_10_second_live_view", "live_follows"]
_CAMPAIGN_ATTRS = ["campaign_name", "operation_status", "schedule_type", "schedule_start_time", "schedule_end_time",
                   "bid_type", "target_roi_budget", "max_delivery_budget", "roas_bid"]
GMV_MAX_REPORTS = {
    "gmv_max_campaign_overview_report": {
        "dimensions": ["advertiser_id", "stat_time_day"], "metrics": _SALES, "keys": []},
    "gmv_max_product_campaign_level_report": {
        "dimensions": ["campaign_id", "stat_time_day"], "filtering": {"gmv_max_promotion_types": ["PRODUCT"]},
        "metrics": _CAMPAIGN_ATTRS + _SALES, "keys": ["campaign_id"]},
    "gmv_max_live_campaign_report": {
        "dimensions": ["campaign_id", "stat_time_day"], "filtering": {"gmv_max_promotion_types": ["LIVE"]},
        "metrics": _CAMPAIGN_ATTRS + ["tt_account_name", "tt_account_profile_image_url", "identity_id"] + _SALES + _LIVE,
        "keys": ["campaign_id"]},
    "gmv_max_product_product_level_report": {
        "per": "PRODUCT", "dimensions": ["item_group_id", "stat_time_day"],
        "metrics": ["product_name", "product_image_url", "product_status", "bid_type", "orders", "gross_revenue", "cost",
                    "cost_per_order", "roi"],
        "keys": ["campaign_id", "item_group_id"]},
    "gmv_max_product_creative_level_report": {
        "per": "PRODUCT_ITEM", "dimensions": ["item_id", "stat_time_day"],
        "metrics": ["creative_delivery_status", "title", "tt_account_name", "tt_account_profile_image_url",
                    "tt_account_authorization_type", "shop_content_type", "orders", "gross_revenue", "cost",
                    "cost_per_order", "roi", "product_impressions", "product_clicks", "product_click_rate",
                    "ad_click_rate", "ad_conversion_rate", "ad_video_view_rate_2s", "ad_video_view_rate_6s",
                    "ad_video_view_rate_p25", "ad_video_view_rate_p50", "ad_video_view_rate_p75",
                    "ad_video_view_rate_p100"],
        "keys": ["campaign_id", "item_group_id", "item_id"]},
    "gmv_max_live_livestream_report": {
        "per": "LIVE", "dimensions": ["room_id", "stat_time_day"],
        "metrics": ["live_name", "live_status", "live_launched_time", "live_duration"] + _SALES + _LIVE,
        "keys": ["campaign_id", "room_id"]},
}
LOOKUP_DAYS = 365  # span of a report without a time dimension (used to list campaigns / products)
# No history cap: TikTok serves product / creative data well past 30 days (checked back 4 months on a live store)
# and answers older windows with zeros rather than errors, so the whole window asked for is read.

BASIC_DEFAULT_DIMENSIONS = "ad_id, stat_time_day"
BASIC_DEFAULT_METRICS = ("spend,total_onsite_shopping_value,onsite_shopping,cost_per_onsite_shopping,impressions,"
                         "clicks,ctr,conversion_rate,cpc,cpm")


# ---------- app & errors ----------

@dataclass(frozen=True)
class App:
    """A TikTok for Business developer app (business-api.tiktok.com → My Apps): App ID + Secret. The data source may
    carry its own; empty fields fall back to the default app in backend/.env."""
    app_id: str
    secret: str

    @property
    def complete(self) -> bool:
        return bool(self.app_id and self.secret)


def app_for(cfg: dict | None, secrets: dict | None) -> App:
    cfg, secrets = cfg or {}, secrets or {}
    app_id = str(cfg.get("app_id") or "").strip()
    if app_id:
        return App(app_id, str(secrets.get("app_secret") or "").strip())
    return App(config.TIKTOK_ADS_APP_ID, config.TIKTOK_ADS_APP_SECRET)


class TikTokAdsError(RuntimeError):
    def __init__(self, message: str, code: int | None = None, status: int | None = None):
        super().__init__(message)
        self.code, self.status = code, status

    @property
    def throttled(self) -> bool:
        """Rate limit: GMV Max reports answer code 40000 "Request too frequent" (40000 is otherwise a bad request)."""
        return self.code == 40100 or self.status == 429 or (self.code == 40000 and "too frequent" in str(self).lower())

    @property
    def retryable(self) -> bool:
        return self.throttled or self.code in RETRY_CODES or self.status in (429, 500, 502, 503, 504) or (
            self.status is None and self.code is None)

    @property
    def token_invalid(self) -> bool:
        return self.code in TOKEN_CODES


class AdvertiserError(TikTokAdsError):
    """This advertiser can't be read with the token (not authorized / no permission): skipped, others go on."""


def _body(r: requests.Response, what: str) -> dict:
    try:
        body = r.json()
    except ValueError:
        raise TikTokAdsError(f"TikTok Ads {what}: HTTP {r.status_code}, not JSON", status=r.status_code)
    code = body.get("code")
    if r.status_code >= 400 or code not in (0, None):
        msg = f"TikTok Ads {what}: {body.get('message') or f'HTTP {r.status_code}'} (code {code})"
        # 40002 "no permission to access this ad": the token lost access to (part of) this advertiser
        denied = code in ADVERTISER_CODES or (code == 40002 and "no permission" in msg.lower())
        cls = AdvertiserError if denied else TikTokAdsError
        raise cls(msg, code, r.status_code if r.status_code >= 400 else None)
    return body.get("data") or {}


def get_token(app: App, auth_code: str) -> dict:
    """auth_code from the authorization redirect -> long-term access token + the authorized advertiser ids."""
    try:
        r = requests.post(f"{API}/oauth2/access_token/", json={"app_id": app.app_id, "secret": app.secret,
                                                                "auth_code": auth_code}, timeout=30)
    except requests.RequestException as e:
        raise TikTokAdsError(f"TikTok Ads login unreachable: {e}")
    return _body(r, "login")


# ---------- client ----------

class Client:
    def __init__(self, app: App, access_token: str, should_stop: Callable[[], bool] = lambda: False,
                 log: Callable[[str], None] = print):
        self.app, self.token, self.should_stop, self.log = app, access_token, should_stop, log

    def get(self, path: str, params: dict | None = None) -> dict:
        query = {k: (json.dumps(v) if isinstance(v, (list, dict)) else v) for k, v in (params or {}).items()}
        attempt = 0
        while True:
            if self.should_stop():
                raise Cancelled()
            try:
                r = requests.get(f"{API}/{path.strip('/')}/", params=query, headers={"Access-Token": self.token},
                                 timeout=120)
                return _body(r, path)
            except requests.RequestException as e:
                err = TikTokAdsError(f"TikTok Ads unreachable: {e}")
            except TikTokAdsError as e:
                err = e
            # throttling is waited out longer (up to ~15 min in all) than other transient errors (~2 min)
            tries, cap, base = (10, 180, 15) if err.throttled else (6, 60, 5)
            if not err.retryable or attempt >= tries - 1:
                raise err
            pause = min(cap, base * 2 ** attempt)
            self.log(f"{path}: {err}, retrying in {pause}s")
            self._sleep(pause)
            attempt += 1

    def paged(self, path: str, params: dict, key: str = "list") -> Iterator[dict]:
        page = 1
        while True:
            data = self.get(path, {**params, "page": page, "page_size": PAGE_SIZE})
            yield from data.get(key) or []
            total = (data.get("page_info") or {}).get("total_page") or 1
            if page >= total:
                return
            page += 1

    def advertisers(self) -> list[dict]:
        """Advertisers the token is authorized for: advertiser_id, advertiser_name."""
        data = self.get("oauth2/advertiser/get", {"app_id": self.app.app_id, "secret": self.app.secret})
        return [{"advertiser_id": str(a.get("advertiser_id")), "advertiser_name": a.get("advertiser_name") or ""}
                for a in data.get("list") or []]

    def advertiser_info(self, ids: list[str]) -> dict[str, dict]:
        out = {}
        for i in range(0, len(ids), 100):
            data = self.get("advertiser/info", {"advertiser_ids": ids[i:i + 100],
                                                "fields": ["advertiser_id", "name", "currency", "timezone", "status"]})
            for a in data.get("list") or []:
                out[str(a.get("advertiser_id"))] = a
        return out

    def stores(self, advertiser_id: str) -> list[dict]:
        """TikTok Shops the advertiser can run GMV Max for: store_id, store_name."""
        data = self.get("gmv_max/store/list", {"advertiser_id": advertiser_id})
        out: dict[str, dict] = {}
        for s in data.get("store_list") or []:
            # A store authorized through several Business Centers comes back once per BC: read it once.
            if s.get("store_id") and s.get("is_gmv_max_available") is not False:
                out.setdefault(str(s["store_id"]), s)
        return list(out.values())

    def _sleep(self, seconds: float):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self.should_stop():
                raise Cancelled()
            time.sleep(min(2, end - time.monotonic()))


# ---------- config ----------

def _split(text) -> list[str]:
    if isinstance(text, list):
        return [str(x).strip() for x in text if str(x).strip()]
    return [x.strip() for x in str(text or "").replace("\n", ",").split(",") if x.strip()]


def report_type(sc: dict) -> str:
    return (sc.get("report_type") or "BASIC").upper()


def basic_dimensions(sc: dict) -> list[str]:
    return _split(sc.get("dimensions") or BASIC_DEFAULT_DIMENSIONS)


def basic_metrics(sc: dict) -> list[str]:
    return _split(sc.get("metrics") or BASIC_DEFAULT_METRICS)


def data_level(sc: dict) -> str:
    return sc.get("data_level") or "AUCTION_AD"


def entities(sc: dict) -> list[str]:
    """Types of data of a connection (each loads into its own table)."""
    if report_type(sc) == "GMV_MAX":
        return [r for r in sc.get("gmv_max_reports") or [] if r in GMV_MAX_REPORTS]
    return ["general_report"] + (["ad_report"] if data_level(sc).endswith("_AD") else [])


def table(e: str, dc: dict) -> str:
    if e in GMV_MAX_REPORTS:
        return f"tiktok_ads_{e}"
    base = (dc.get("destination_table") or "").strip() or "tiktok_ads"
    return f"{base}_ad" if e == "ad_report" else base


def problems(sc: dict) -> list[str]:
    out = []
    if report_type(sc) == "GMV_MAX":
        if not entities(sc):
            out.append("Select at least one GMV Max report")
    elif report_type(sc) != "BASIC":
        out.append(f"Report type {report_type(sc)} is not supported yet: use Basic or GMV Max")
    else:
        dims = basic_dimensions(sc)
        if not any(d in dims for d in ("stat_time_day", "stat_time_hour")):
            out.append("Dimensions need stat_time_day (or stat_time_hour) to load day by day")
        if not basic_metrics(sc):
            out.append("Set at least one metric")
    return out


def key_columns(e: str, sc: dict) -> list[str]:
    if e == "ad_report":
        return ["ad_id"]
    if e in GMV_MAX_REPORTS:
        return ["account_id", "store_id", *GMV_MAX_REPORTS[e]["keys"], "stat_time_day"]
    return [("account_id" if d == "advertiser_id" else d) for d in basic_dimensions(sc)]


# ---------- values ----------

def _num(name: str, v):
    """Report values come as text; "-" means not available."""
    if v is None or v == "" or v == "-":
        return None
    if not isinstance(v, str):
        return v
    try:
        if name in INT_METRICS or name in ID_COLUMNS:
            # int() straight from the text: ids have 19 digits and would lose their last ones through float
            return int(v) if v.lstrip("-").isdigit() else int(float(v))
        return float(v)
    except ValueError:
        return v


def _ts(v):
    """TikTok times are "YYYY-MM-DD HH:MM:SS" (UTC for objects, the advertiser's day for stat_time_*)."""
    if not v or not isinstance(v, str):
        return v
    try:
        return datetime.strptime(v[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).isoformat()
    except ValueError:
        return v


def _col(name: str) -> str:
    """BigQuery column names can't start with a digit (Elton: metric_10_second_live_views)."""
    return f"metric_{name}" if name[:1].isdigit() else name


def flatten(row: dict) -> dict:
    out = {}
    for k, v in row.items():
        k = _col(k)
        if isinstance(v, (dict, list)):
            out[k] = json.dumps(v, ensure_ascii=False)
        elif k.endswith("_time") or k in ("stat_time_day", "stat_time_hour", "live_launched_time"):
            out[k] = _ts(v)
        else:
            out[k] = _num(k, v)
    return out


def column_type(name: str, value=None) -> str:
    if name.endswith("_time") or name in ("stat_time_day", "stat_time_hour", "_extracted_at", "live_launched_time"):
        return "TIMESTAMP"
    if isinstance(value, bool):
        return "BOOL"
    if isinstance(value, int):
        return "INT64"
    if isinstance(value, float):
        return "FLOAT64"
    if value is None:  # a column with no value in this run: go by its name
        if name in INT_METRICS:
            return "INT64"
        if name in FLOAT_METRICS:
            return "FLOAT64"
    return "STRING"


# ---------- extraction ----------

def _chunks(start: date, end: date, days: int) -> Iterator[tuple[date, date]]:
    while start <= end:
        stop = min(end, start + timedelta(days=days - 1))
        yield start, stop
        start = stop + timedelta(days=1)


def _report_rows(data: Iterator[dict]) -> Iterator[dict]:
    for r in data:
        yield {**(r.get("dimensions") or {}), **(r.get("metrics") or {})}


def basic_report(client: Client, advertiser_id: str, start: date, end: date, sc: dict) -> Iterator[dict]:
    dims, metrics = basic_dimensions(sc), basic_metrics(sc)
    days = HOUR_CHUNK if "stat_time_hour" in dims else DAY_CHUNK
    params = {"advertiser_id": advertiser_id, "report_type": "BASIC", "data_level": data_level(sc),
              "dimensions": dims, "metrics": [m for m in metrics if m not in dims]}
    if data_level(sc) == "AUCTION_AD":
        # By default the ad level leaves deleted ads out, so its spend falls short of the account's
        # (live check: 708,886 of 800,404 over 30 days). STATUS_ALL counts them too.
        params["filtering"] = [{"field_name": "ad_status", "filter_type": "IN", "filter_value": '["STATUS_ALL"]'}]
    for a, b in _chunks(start, end, days):
        yield from _report_rows(client.paged("report/integrated/get",
                                             {**params, "start_date": a.isoformat(), "end_date": b.isoformat()}))


def ads(client: Client, advertiser_id: str) -> Iterator[dict]:
    # Deleted ads too: the report keeps their spend, so their names belong in <table>_ad.
    yield from client.paged("ad/get", {"advertiser_id": advertiser_id, "filtering": {"primary_status": "STATUS_ALL"}})


def _gmv(client: Client, advertiser_id: str, store_id: str, dims: list[str], metrics: list[str], filtering: dict | None,
         start: date, end: date, days: int) -> Iterator[dict]:
    params = {"advertiser_id": advertiser_id, "store_ids": [str(store_id)], "dimensions": dims, "metrics": metrics}
    if filtering:
        params["filtering"] = filtering
    for a, b in _chunks(start, end, days):
        yield from _report_rows(client.paged("gmv_max/report/get",
                                             {**params, "start_date": a.isoformat(), "end_date": b.isoformat()}))


class GmvMax:
    """GMV Max reports of one advertiser; the campaigns and products found in the window are listed once and
    shared by the reports that are read per campaign / product."""

    def __init__(self, client: Client, advertiser_id: str, start: date, end: date):
        self.client, self.acc, self.start, self.end = client, advertiser_id, start, end
        self._campaigns: dict[tuple, list[dict]] = {}
        self._products: dict[tuple, list[str]] = {}
        self._noted: set[tuple] = set()

    def window(self, report: str) -> tuple[date, date]:
        return self.start, self.end

    def campaigns(self, store_id: str, kind: str, start: date) -> list[dict]:
        """Campaigns of a promotion type (PRODUCT / LIVE) with data since `start`: campaign_id, campaign_name."""
        k = (store_id, kind, start)
        if k not in self._campaigns:
            found = {}
            for r in _gmv(self.client, self.acc, store_id, ["campaign_id"], ["campaign_name", "cost"],
                          {"gmv_max_promotion_types": [kind]}, start, self.end, LOOKUP_DAYS):
                if r.get("campaign_id"):
                    found[str(r["campaign_id"])] = r.get("campaign_name")
            self._campaigns[k] = [{"campaign_id": c, "campaign_name": n} for c, n in found.items()]
        return self._campaigns[k]

    def products(self, store_id: str, campaign_id: str, start: date) -> list[str]:
        k = (store_id, campaign_id, start)
        if k not in self._products:
            ids = []
            for r in _gmv(self.client, self.acc, store_id, ["item_group_id"], ["cost"], {"campaign_ids": [campaign_id]},
                          start, self.end, LOOKUP_DAYS):
                if r.get("item_group_id") and str(r["item_group_id"]) not in ids:
                    ids.append(str(r["item_group_id"]))
            self._products[k] = ids
        return self._products[k]

    def report(self, store: dict, report: str) -> Iterator[dict]:
        spec, sid = GMV_MAX_REPORTS[report], str(store["store_id"])
        stamp = {"store_id": store["store_id"], "store_name": store.get("store_name")}
        per = spec.get("per")
        start, end = self.window(report)

        def rows(filtering, extra):
            for r in _gmv(self.client, self.acc, sid, spec["dimensions"], spec["metrics"], filtering,
                          start, end, DAY_CHUNK):
                r.pop("advertiser_id", None)
                yield {**stamp, **extra, **r}

        if not per:
            yield from rows(spec.get("filtering"), {})
            return
        kind = "LIVE" if per == "LIVE" else "PRODUCT"
        for c in self.campaigns(sid, kind, start):
            if per == "PRODUCT_ITEM":
                for g in self.products(sid, c["campaign_id"], start):
                    yield from rows({"campaign_ids": [c["campaign_id"]], "item_group_ids": [g]},
                                    {**c, "item_group_id": g})
            else:
                yield from rows({"campaign_ids": [c["campaign_id"]]}, c)


def extract(client: Client, advertiser: dict, e: str, start: date, end: date, sc: dict,
            stores: Callable[[], list[dict]], gmv: Callable[[], "GmvMax"] | None = None) -> Iterator[dict]:
    acc = advertiser["advertiser_id"]
    stamp = {"account_id": acc, "account_name": advertiser.get("advertiser_name")}
    if e == "general_report":
        rows = basic_report(client, acc, start, end, sc)
    elif e == "ad_report":
        rows = ads(client, acc)
    else:
        g = gmv() if gmv else GmvMax(client, acc, start, end)
        rows = (r for s in stores() for r in g.report(s, e))
    for r in rows:
        r.pop("advertiser_id", None)
        yield flatten({**stamp, **r})
