from . import facebook, shopee, tiktok_ads, tiktok_shop

# datasource_type.code_name -> provider module (authorize_url, exchange_code, configured)
PROVIDERS = {"facebook_ads": facebook, "tiktok_shop": tiktok_shop, "tiktok_ads": tiktok_ads, "shopee": shopee}
