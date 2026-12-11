"""Connection tests per datasource type. Extraction itself lives in the Airflow connectors package."""
from . import gcp


def _postgres(v):
    import psycopg2
    conn = psycopg2.connect(host=v.get("host"), port=v.get("port") or 5432, user=v.get("username"),
                            password=v.get("password"), dbname=v.get("database"), connect_timeout=8)
    conn.close()


def _bigquery(v):
    result = gcp.check(v.get("json_credentials"), v.get("project"))
    if not result["success"]:
        raise ValueError("; ".join(f"{c['name']}: {c['message']}" for c in result["checks"] if c["required"] and not c["ok"]))
    return f"Connected to project {result['project']} as {result['service_account_email']}"


def _pancake_pos(v):
    from .runner import pancake_pos
    shop_id, api_key = str(v.get("shop_id") or "").strip(), str(v.get("api_key") or "").strip()
    if not shop_id or not api_key:
        raise ValueError("Enter the Shop ID and the API Key")
    s = pancake_pos.shop(shop_id, api_key)
    return f"Connected to shop {s.get('name') or shop_id} (ID {s.get('id', shop_id)})"


def _vietful(v):
    from .runner import vietful
    realm, client_id, secret = (str(v.get(k) or "").strip() for k in ("realm", "client_id", "client_secret"))
    if not realm or not client_id or not secret:
        raise ValueError("Enter the Realm, the Client ID and the Client Secret")
    client = vietful.Client(realm, client_id, secret)
    found = vietful.warehouses(client)
    codes = ", ".join(w.get("code") or "?" for w in found[:10])
    pid = client.partner_id()
    return (f"Connected to VietFul realm {realm}{f', partner id {pid}' if pid else ''}: "
            f"{len(found)} warehouse(s){f' ({codes})' if codes else ''}")


TESTERS = {"rdbms_postgres": _postgres, "google_bigquery": _bigquery, "pancake_pos": _pancake_pos, "vietful": _vietful}


def test_connection(code_name: str, values: dict) -> tuple[bool, str]:
    fn = TESTERS.get(code_name)
    if not fn:
        return False, f"Test connection for {code_name} is not supported yet"
    try:
        return True, fn(values) or "Connection successful"
    except Exception as e:
        return False, str(e)
