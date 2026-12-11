"""Shopee shop authorization through a Shopee Open Platform app (Partner ID + Partner Key).

The seller opens the authorization link (shop/auth_partner), logs in with the SHOP account and confirms; Shopee sends
the browser to the redirect URL with ?code=…&shop_id=…. Shopee has no `state` parameter, so the signed state rides
in the redirect URL's path: {API_PUBLIC_URL}/api/v1/oauth/callback/shopee/<state>.
"""
from datetime import datetime, timedelta, timezone

from ..runner import shopee as sp
from ..security import decrypt_secrets

WANTS_PARAMS = True  # exchange_code needs shop_id from the callback
STATE_IN_PATH = True
REFRESH_DAYS = 30  # a refresh token lasts 30 days; every refresh gives a new one


def app(ds=None) -> sp.App:
    return sp.app_for(ds.config if ds else None, decrypt_secrets(ds.secrets_enc) if ds else None)


def configured(ds=None) -> bool:
    return app(ds).complete


def authorize_url(state: str, redirect_uri: str, ds=None) -> str:
    return sp.authorize_url(app(ds), f"{redirect_uri}/{state}")


def token_result(t: dict, shop_id: str, shop: dict | None = None, auth_expires: datetime | None = None) -> dict:
    """Tokens as secrets; access token expiry in config; the data source expires when the refresh token (30 days
    after the last refresh) or the shop's authorization ends, whichever is first."""
    now = datetime.now(timezone.utc)
    cfg = {"shopee_shop_id": str(shop_id),
           "shopee_access_token_expires_at": (now + timedelta(seconds=int(t.get("expire_in") or 14400))).isoformat()}
    if shop:
        cfg.update(shopee_shop_name=shop.get("shop_name") or "", shopee_region=shop.get("region") or "")
        if shop.get("expire_time"):
            cfg["shopee_auth_expires_at"] = datetime.fromtimestamp(int(shop["expire_time"]), timezone.utc).isoformat()
    expires = now + timedelta(days=REFRESH_DAYS)
    if auth_expires is None and cfg.get("shopee_auth_expires_at"):
        auth_expires = datetime.fromisoformat(cfg["shopee_auth_expires_at"])
    if auth_expires:
        expires = min(expires, auth_expires)
    return {"secrets": {"access_token": t["access_token"], "refresh_token": t.get("refresh_token", "")},
            "config": cfg, "expires_at": expires}


def exchange_code(code: str, redirect_uri: str, ds=None, params: dict | None = None) -> dict:
    params = params or {}
    shop_id = params.get("shop_id")
    if not shop_id:
        if params.get("main_account_id"):
            raise sp.ShopeeError("Authorized with a main account: log in with the shop's own account instead")
        raise sp.ShopeeError("Shopee did not send a shop_id")
    a = app(ds)
    t = sp.get_token(a, code, shop_id)
    try:
        shop = sp.Client(a, shop_id, t["access_token"]).shop_info()
    except sp.ShopeeError:
        shop = None
    return token_result(t, shop_id, shop)
