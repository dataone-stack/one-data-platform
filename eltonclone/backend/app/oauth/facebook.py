"""Facebook Login (OAuth 2) for Facebook Ads data sources, plus ad account listing."""
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import requests

from .. import config

SCOPES = ["ads_read", "business_management"]


# Either permission is enough to read ads data.
READ_PERMISSIONS = {"ads_read", "ads_management"}
INVALID_TOKEN_CODE = 190


class FacebookError(RuntimeError):
    def __init__(self, message: str, code: int | None = None):
        super().__init__(message)
        self.code = code

    @property
    def token_invalid(self) -> bool:
        return self.code == INVALID_TOKEN_CODE


def _graph(path: str) -> str:
    return f"https://graph.facebook.com/{config.FACEBOOK_GRAPH_VERSION}/{path.lstrip('/')}"


def _get(path: str, **params) -> dict:
    r = requests.get(_graph(path), params=params, timeout=30)
    body = r.json() if r.content else {}
    if r.status_code >= 400 or "error" in body:
        err = body.get("error", {})
        raise FacebookError(err.get("message") or f"Facebook API error {r.status_code}", err.get("code"))
    return body


def configured(ds=None) -> bool:
    return bool(config.FACEBOOK_APP_ID and config.FACEBOOK_APP_SECRET)


def authorize_url(state: str, redirect_uri: str, ds=None) -> str:
    params = {"client_id": config.FACEBOOK_APP_ID, "redirect_uri": redirect_uri, "state": state, "response_type": "code"}
    if config.FACEBOOK_LOGIN_CONFIG_ID:
        params["config_id"] = config.FACEBOOK_LOGIN_CONFIG_ID  # permissions come from the Login for Business configuration
    else:
        params["scope"] = ",".join(SCOPES)
    q = urlencode(params)
    return f"https://www.facebook.com/{config.FACEBOOK_GRAPH_VERSION}/dialog/oauth?{q}"


def exchange_code(code: str, redirect_uri: str, ds=None) -> dict:
    """code -> short-lived token -> long-lived (~60 day) token, plus who authorized it."""
    short = _get("oauth/access_token", client_id=config.FACEBOOK_APP_ID, client_secret=config.FACEBOOK_APP_SECRET,
                 redirect_uri=redirect_uri, code=code)
    long = _get("oauth/access_token", grant_type="fb_exchange_token", client_id=config.FACEBOOK_APP_ID,
                client_secret=config.FACEBOOK_APP_SECRET, fb_exchange_token=short["access_token"])
    result = inspect_token(long["access_token"], source="login")
    if result["expires_at"] is None and long.get("expires_in"):
        result["expires_at"] = datetime.now(timezone.utc) + timedelta(seconds=long["expires_in"])
    return result


def _ts(value) -> datetime | None:
    return datetime.fromtimestamp(value, timezone.utc) if value else None


def inspect_token(token: str, source: str) -> dict:
    """Validate a user / system user token: who it belongs to, its ads permission and real expiry.

    `source` is "login" (Authorize button) or "manual" (pasted, e.g. a never-expiring System User token).
    """
    me = _get("me", fields="id,name", access_token=token)
    granted = {p["permission"] for p in _get("me/permissions", access_token=token).get("data", [])
               if p.get("status") == "granted"}
    if not granted & READ_PERMISSIONS:
        raise FacebookError("This token has no ads_read permission. Grant ads_read (and business_management) and try again.")
    expires_at = data_access_expires_at = None
    if configured():  # debug_token needs the app token; expires_at 0 means the token never expires
        try:
            info = _get("debug_token", input_token=token,
                        access_token=f"{config.FACEBOOK_APP_ID}|{config.FACEBOOK_APP_SECRET}").get("data", {})
            expires_at, data_access_expires_at = _ts(info.get("expires_at")), _ts(info.get("data_access_expires_at"))
        except FacebookError:
            pass  # token issued by another app: still usable, expiry unknown
    return {
        "secrets": {"access_token": token},
        "config": {"facebook_user_id": me["id"], "facebook_user_name": me.get("name", ""),
                   "facebook_token_source": source, "facebook_permissions": sorted(granted),
                   "facebook_data_access_expires_at": data_access_expires_at.isoformat() if data_access_expires_at else None},
        "expires_at": expires_at,
    }


def ad_accounts(access_token: str) -> list[dict]:
    """All ad accounts the authorized user can read (follows paging)."""
    out, page = [], _get("me/adaccounts", fields="name,account_id,account_status,currency", limit=200, access_token=access_token)
    while True:
        out += page.get("data", [])
        nxt = page.get("paging", {}).get("next")
        if not nxt:
            return out
        r = requests.get(nxt, timeout=30)
        page = r.json()
        if "error" in page:
            raise FacebookError(page["error"].get("message", "Facebook API error"), page["error"].get("code"))
