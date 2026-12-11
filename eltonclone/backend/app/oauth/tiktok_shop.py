"""TikTok Shop seller authorization through a TikTok Shop app (Partner Center: App Key, App Secret, Service ID).

An in-house (seller) app can be authorized by its own shop only, so each data source may set its own app; without
one the default app in backend/.env is used. The seller opens the authorization link, approves, and TikTok sends
the browser to the Redirect URL set on the app (it must be {API_PUBLIC_URL}/api/v1/oauth/callback/tiktok_shop)
with a one-time code, exchanged here for tokens.
"""
from datetime import datetime, timezone
from urllib.parse import urlencode

from .. import config
from ..runner import tiktok_shop as tts
from ..security import decrypt_secrets


def app(ds=None) -> tts.App:
    return tts.app_for(ds.config if ds else None, decrypt_secrets(ds.secrets_enc) if ds else None)


def configured(ds=None) -> bool:
    return app(ds).complete


def authorize_url(state: str, redirect_uri: str, ds=None) -> str:
    # The redirect URL is the one registered on the app, TikTok does not take it from the link.
    return f"{config.TIKTOK_SHOP_AUTHORIZE_URL}?{urlencode({'service_id': app(ds).service_id, 'state': state})}"


def _at(unix) -> datetime | None:
    return datetime.fromtimestamp(int(unix), timezone.utc) if unix else None


def token_result(t: dict, shops: list[dict] | None = None) -> dict:
    """Stored token set: tokens as secrets, the authorization (refresh token) expiry as the data source's expiry."""
    cfg = {"tiktok_access_token_expires_at": (_at(t.get("access_token_expire_in")) or datetime.now(timezone.utc)).isoformat()}
    if t.get("seller_name") or t.get("open_id"):
        cfg.update(tiktok_seller_name=t.get("seller_name", ""), tiktok_open_id=t.get("open_id", ""))
    if shops is not None:
        cfg["tiktok_shops"] = [{k: s.get(k) for k in ("id", "name", "region", "code", "seller_type")} for s in shops]
    return {"secrets": {"access_token": t["access_token"], "refresh_token": t.get("refresh_token", "")},
            "config": cfg, "expires_at": _at(t.get("refresh_token_expire_in"))}


def exchange_code(code: str, redirect_uri: str, ds=None) -> dict:
    a = app(ds)
    t = tts.get_token(a, code)
    return token_result(t, tts.Client(a, t["access_token"]).shops())
