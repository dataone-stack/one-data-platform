"""Build backend/app/seed_data/datasource_types.json from the Elton form captures.

Each type gets a `form_schema` (list of fields) that the frontend renders generically.
"""
import json
import re
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE.parent / "backend" / "app" / "seed_data" / "datasource_types.json"

# Labels that map onto dedicated datasource columns instead of the generic config blob.
COLUMN_KEYS = {"host": "host", "port": "port", "user": "username", "username": "username",
               "password": "password", "database": "database", "project_id": "project"}
ADVANCED = {"private_ip", "ensure_utc", "secret_key", "read_preference", "replica_set_name", "extra_config_json_format"}
SKIP = {"type", "name", "description"}
SECRET_HINT = re.compile(r"(secret|password|token|key|credential|access code)", re.I)


def slug(label):
    return re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")


def to_field(f):
    raw = f["label"].strip()
    required = "*" in raw
    label = re.sub(r"\s*\*\s*", " ", raw).strip()
    label = re.sub(r"\s*\(single, or comma seperated\)", "", label)
    key = slug(label)
    if key in SKIP or not f["inputs"]:
        return None
    kinds = [i["type"] for i in f["inputs"]]
    lines = f["text"].split("\n")
    if "ant-select" in kinds:
        kind = "select"
    elif "button" in kinds:
        kind = "switch"
    elif "textarea" in kinds:
        kind = "textarea"
    elif "password" in kinds:
        kind = "password"
    else:
        kind = "text"
    field = {"key": COLUMN_KEYS.get(key, key), "label": label, "type": kind, "required": required}
    if kind in ("password", "textarea") and SECRET_HINT.search(label) or kind == "password":
        field["secret"] = True
    if kind == "select" and len(lines) > 1 and lines[1].strip():
        field["default"] = lines[1].strip()
        field["options"] = [lines[1].strip()]
    ph = next((i["ph"] for i in f["inputs"] if i.get("ph")), "")
    if ph:
        field["placeholder"] = ph
    if f.get("extra"):
        field["help"] = f["extra"]
    if key in ADVANCED:
        field["group"] = "advanced"
    return field


def build(forms, types, is_destination):
    out = {}
    by_name = {t["name"]: t for t in types}
    for name, cap in forms.items():
        t = by_name.get(name)
        if not t or "fields" not in cap:
            continue
        text = cap.get("text", "")
        oauth = re.search(r"You'll authorize this (?:data source|destination) with ([^.]+?) after", text)
        fields = [x for x in (to_field(f) for f in cap["fields"]) if x]
        out[t["id"]] = {
            "id": t["id"], "code_name": t["code_name"], "name": name,
            "category": t["datasource_type_category"], "image_source": t["image_source"],
            "can_hash_columns": t["can_hash_columns"], "can_list_columns": t["can_list_columns"],
            "ignore_destination_table_name_config": t["ignore_destination_table_name_config"],
            "auth_kind": "oauth" if oauth else ("db" if any(f["key"] == "host" for f in fields) else "key"),
            "oauth_provider": oauth.group(1) if oauth else None,
            "has_default_settings": "Default settings" in text,
            "can_test_connection": "Test connection" in text,
            "form_schema": fields,
            "is_destination": is_destination,
        }
    return out


src_types = json.load(open(HERE / "types_all.json", encoding="utf-8"))["data"]["datasource_types"]
dst_types = json.load(open(HERE / "types_dst.json", encoding="utf-8"))["data"]["datasource_types"]
src = build(json.load(open(HERE / "datasource_forms.json", encoding="utf-8")), src_types, False)
dst = build(json.load(open(HERE / "destination_forms.json", encoding="utf-8")), dst_types, True)

catalog = {}
for tid, t in src.items():
    catalog[tid] = {**t, "can_be_source": True, "can_be_destination": tid in dst,
                    "source_form": t.pop("form_schema"), "destination_form": dst.get(tid, {}).get("form_schema")}
for tid, t in dst.items():
    if tid not in catalog:
        catalog[tid] = {**t, "can_be_source": False, "can_be_destination": True,
                        "source_form": None, "destination_form": t.pop("form_schema")}
for t in catalog.values():
    t.pop("is_destination", None)
    t.pop("form_schema", None)

OUT.write_text(json.dumps(sorted(catalog.values(), key=lambda t: t["id"]), ensure_ascii=False, indent=1), encoding="utf-8")
print(f"{len(catalog)} types -> {OUT}")
