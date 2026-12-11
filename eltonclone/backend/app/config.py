import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_env_file(path: Path):
    """Minimal .env loader (KEY=VALUE per line); real environment variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file(BASE_DIR / ".env")

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'eltonclone.db'}")
JWT_SECRET = os.getenv("JWT_SECRET", "dev-only-change-me")
JWT_TTL_DAYS = int(os.getenv("JWT_TTL_DAYS", "365"))
# Fernet key (urlsafe base64, 32 bytes) used to encrypt passwords / tokens at rest.
FERNET_KEY = os.getenv("FERNET_KEY", "")

AIRFLOW_URL = os.getenv("AIRFLOW_URL", "")  # e.g. http://localhost:8080/api/v1 ; empty = Airflow integration off
AIRFLOW_USER = os.getenv("AIRFLOW_USER", "airflow")
AIRFLOW_PASSWORD = os.getenv("AIRFLOW_PASSWORD", "airflow")

CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
TIMEZONE = os.getenv("APP_TIMEZONE", "Asia/Ho_Chi_Minh")

# VietFul API and its Keycloak login (staging: https://ext.stg.vnfai.com, https://auth.stg.vnfai.com).
# ext.vnfai.com is the web portal, not the API.
VIETFUL_API_BASE = os.getenv("VIETFUL_API_BASE", "https://ext-api.vnfai.com")
VIETFUL_AUTH_BASE = os.getenv("VIETFUL_AUTH_BASE", "https://auth.vnfai.com")

# TikTok Shop app (partner.tiktokshop.com → App & Service), used for "Authorize" on TikTok Shop data sources.
# Its Redirect URL must be {API_PUBLIC_URL}/api/v1/oauth/callback/tiktok_shop.
TIKTOK_SHOP_APP_KEY = os.getenv("TIKTOK_SHOP_APP_KEY", "")
TIKTOK_SHOP_APP_SECRET = os.getenv("TIKTOK_SHOP_APP_SECRET", "")
TIKTOK_SHOP_SERVICE_ID = os.getenv("TIKTOK_SHOP_SERVICE_ID", "")
TIKTOK_SHOP_AUTHORIZE_URL = os.getenv("TIKTOK_SHOP_AUTHORIZE_URL", "https://services.tiktokshop.com/open/authorize")

# TikTok for Business developer app (business-api.tiktok.com → My Apps), used for "Authorize" on TikTok Ads data
# sources (a data source may set its own App ID / Secret). Its Advertiser redirect URL must be
# {API_PUBLIC_URL}/api/v1/oauth/callback/tiktok_ads.
TIKTOK_ADS_APP_ID = os.getenv("TIKTOK_ADS_APP_ID", "")
TIKTOK_ADS_APP_SECRET = os.getenv("TIKTOK_ADS_APP_SECRET", "")

# Shopee Open Platform app (open.shopee.com → Console → App List: Partner ID / Partner Key, live), used for
# "Authorize" on Shopee data sources (a data source may set its own). The app's redirect URL domain must allow
# {API_PUBLIC_URL}; the callback is {API_PUBLIC_URL}/api/v1/oauth/callback/shopee/<state>.
SHOPEE_PARTNER_ID = os.getenv("SHOPEE_PARTNER_ID", "")
SHOPEE_PARTNER_KEY = os.getenv("SHOPEE_PARTNER_KEY", "")
SHOPEE_API_URL = os.getenv("SHOPEE_API_URL", "https://partner.shopeemobile.com")

# Public URLs used to build OAuth redirect URIs and send the browser back to the UI.
API_PUBLIC_URL = os.getenv("API_PUBLIC_URL", "http://localhost:8000")
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")

# Meta app (developers.facebook.com) used for "Authorize" on Facebook Ads data sources.
FACEBOOK_APP_ID = os.getenv("FACEBOOK_APP_ID", "")
FACEBOOK_APP_SECRET = os.getenv("FACEBOOK_APP_SECRET", "")
FACEBOOK_GRAPH_VERSION = os.getenv("FACEBOOK_GRAPH_VERSION", "v21.0")
# Business-type apps using "Facebook Login for Business" pass a configuration id instead of scopes.
FACEBOOK_LOGIN_CONFIG_ID = os.getenv("FACEBOOK_LOGIN_CONFIG_ID", "")

# Scheduler / worker (python -m app.worker). Runs queue in the database; the API only enqueues them.
WORKER_CONCURRENCY = int(os.getenv("WORKER_CONCURRENCY", "8"))  # runs executing at once per worker process
MAX_RUNS_PER_SOURCE = int(os.getenv("MAX_RUNS_PER_SOURCE", "2"))  # same token / API key: avoid the source's rate limit
RETRY_DELAY_MINUTES = int(os.getenv("RETRY_DELAY_MINUTES", "5"))  # wait before retry n is n * this
HEARTBEAT_TIMEOUT_SECONDS = int(os.getenv("HEARTBEAT_TIMEOUT_SECONDS", "180"))  # a run silent this long lost its worker
