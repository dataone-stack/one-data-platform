"""TikTok Ads advertiser authorization through a TikTok for Business developer app (App ID + Secret).

The user opens the authorization link, picks the advertisers to share, and TikTok sends the browser to the
app's Advertiser redirect URL ({API_PUBLIC_URL}/api/v1/oauth/callback/tiktok_ads) with a one-time auth_code,
exchanged here for a long-term access token (it has no expiry; it stops working if the authorization is revoked).
"""
from urllib.parse import urlencode

from ..runner import tiktok_ads as tta
from ..security import decrypt_secrets


def app(ds=None) -> tta.App:
    return tta.app_for(ds.config if ds else None, decrypt_secrets(ds.secrets_enc) if ds else None)


def configured(ds=None) -> bool:
    return app(ds).complete


def authorize_url(state: str, redirect_uri: str, ds=None) -> str:
    return f"{tta.AUTHORIZE_URL}?{urlencode({'app_id': app(ds).app_id, 'state': state, 'redirect_uri': redirect_uri})}"


def advertisers_out(client: tta.Client) -> list[dict]:
    found = client.advertisers()
    return [{"id": a["advertiser_id"], "name": a["advertiser_name"]} for a in found]


def exchange_code(code: str, redirect_uri: str, ds=None) -> dict:
    a = app(ds)
    t = tta.get_token(a, code)
    if not t.get("access_token"):
        raise tta.TikTokAdsError("TikTok Ads returned no access token")
    found = advertisers_out(tta.Client(a, t["access_token"]))
    return {"secrets": {"access_token": t["access_token"]},
            "config": {"tiktok_ads_scope": t.get("scope") or [], "tiktok_ads_advertisers": found},
            "expires_at": None}
