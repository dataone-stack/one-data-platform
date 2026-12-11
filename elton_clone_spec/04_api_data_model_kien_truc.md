# 04 — API, Data model & Kiến trúc để tự build

## 1. API Elton quan sát được (base `https://be.eltondata.com/api/v1`)

Auth: `POST /user/login {username, password}` → `{data:{access_token, access_token_expire_at, user{id,email,roles[]}}}`; các request sau gửi `Authorization: Bearer <token>`.
Response chuẩn: `{ "data": ..., "message": "Success", "success": true, "pagination": {page, page_size, total, total_pages} }`.
Roles quan sát: `Data Practitioner`, `Tenant Admin`.

### Đọc (đã thấy FE gọi)
| Method | Path | Dùng ở |
|---|---|---|
| GET | `/user/me` | mọi trang |
| GET | `/tenant/airflow/health` | mọi trang (403 với user thường) |
| GET | `/tenant/schedule_frequency_options` | form connection |
| GET | `/tenant/settings` | `{allow_user_create_tags, require_transformation_approval_on_create/edit}` |
| GET | `/tenant/users` | chọn Owner |
| GET | `/tenant/tags?page&page_size` | chọn Tags |
| GET | `/tenant/usage?feature_name=data_pipeline` | quota |
| POST | `/tenant/usage/estimation` `{feature_name, current_info:<pipeline>}` | ước tính usage khi tạo/sửa |
| GET | `/datasource/type[?is_destination=0|1&include_used_type_only=1]` | catalog loại |
| GET | `/datasource?is_destination=0|1&page&page_size&order_by=changed_on&order_direction=ascend|descend` | list |
| GET | `/datasource?is_destination=…&return_as_filter=1[&exclude_types=lark]` | dropdown rút gọn `{id,name,datasource_type_code_name,datasource_image_source,project}` |
| GET | `/datasource/stats?is_destination=…` | đếm chip trạng thái |
| GET | `/datasource/{id}?is_destination=…` | chi tiết |
| GET | `/datasource/{id}/google/gcs/buckets?return_as_filter=true` | list bucket GCP |
| GET | `/datasource/{id}/google/bigquery/datasets?return_as_filter=true` | list dataset BQ |
| GET | `/pipeline?page&limit[&datasource_id|destination_id][&status]` | list connection + stats + filter |
| GET | `/pipeline/{id}` , `/pipeline/{id}?tab=configuration` | chi tiết / cấu hình |
| GET | `/pipeline/{id}/run-logs` | lịch sử chạy |
| GET | `/pipeline/{id}/run-logs/latest` | DAG graph lần chạy gần nhất |
| POST | `/helpers/error/solution` | gợi ý sửa lỗi |

### Ghi (chưa gọi — cần tự thiết kế, gợi ý REST tương ứng)
`POST /datasource`, `PUT /datasource/{id}`, `DELETE /datasource/{id}`, `POST /datasource/test-connection`, `GET /datasource/{id}/oauth/authorize-url`, `GET /oauth/callback/{type}`, `POST /datasource/{id}/disable|enable`, `POST /datasource/{id}/scan-metadata`;
`POST /pipeline`, `PUT /pipeline/{id}`, `DELETE /pipeline/{id}`, `POST /pipeline/{id}/run`, `POST /pipeline/{id}/reload {mode: partial|full, start_date, end_date}`, `POST /pipeline/{id}/terminate`, `POST /pipeline/{id}/toggle`, `POST /pipeline/{id}/duplicate`.

---

## 2. Data model đề xuất (PostgreSQL metadata DB)

```sql
tenant(id, code, name, settings jsonb, created_at)
app_user(id, tenant_id, email, full_name, password_hash, roles text[], is_active, config jsonb)

datasource_type(                -- catalog connector, seed từ data/datasource_types.csv
  id, code_name, name, category, image_source,
  can_be_source bool, can_be_destination bool,
  auth_kind  -- 'oauth' | 'key' | 'db' | 'service_account'
  can_hash_columns, can_list_columns, ignore_destination_table_name_config,
  destination_required_advanced_config, is_hidden_ui, is_active,
  form_schema jsonb             -- ĐỊNH NGHĨA FORM ĐỘNG (xem mục 3)
)

datasource(                      -- dùng chung cho source & destination
  id, tenant_id, datasource_type_id, is_destination bool,
  name, description, is_active, is_deleted, is_authorized,
  host, port, database, username, password_enc, secret_enc,   -- mã hoá (Fernet/KMS)
  project, default_region, default_config jsonb, extra_config_enc jsonb,  -- token OAuth (mã hoá)
  token_expires_at, refresh_token_expires_at, last_scan_metadata jsonb,
  created_by, created_on, changed_on
)

pipeline(                        -- = Connection
  id, tenant_id, name, description, owner_id,
  source_datasource_id, destination_datasource_id,
  dag_id unique,                 -- '{tenant}-{source_type}-{uuid}'
  is_active, status,             -- initial|ready|running|success|failed|skipped|terminated|disabled
  schedule_time,                 -- on_demand|@hourly|cron|custom
  custom_schedule, cron_resolved, max_retry_attempts,
  load_strategy,                 -- merge|overwrite
  key_fields, max_fields, table_name,
  config_mode,                   -- basic|advanced
  source_config jsonb, destination_config jsonb,
  last_run, next_run, created_by, created_at, changed_by, changed_at
)
pipeline_tag(pipeline_id, tag_id);  tag(id, tenant_id, name, color)

pipeline_run(                    -- = run log
  id, pipeline_id, dag_run_id, run_type,   -- scheduled|manual|reload
  status, start_time, end_time, duration, error_message, extra_data jsonb
)
pipeline_task_run(id, pipeline_run_id, task_id, label, status, attempted_number, error_message, start_time, end_time)

error_kb(id, source_type, destination_type, error_pattern, summary_vi, detail_vi)   -- "Gợi ý khắc phục"
```

Nhập dữ liệu hiện có: `data/raw_json/pipelines_detail.json`, `datasources_detail.json`, `destinations_detail.json` map 1-1 vào bảng trên (trừ token đã che → phải **authorize lại** ở hệ thống mới).

---

## 3. Form động (quan trọng để làm "y chang" mà không code 94 form tay)

Elton viết form cứng trong FE. Khi tự làm, nên lưu **JSON schema form** trong `datasource_type.form_schema` và render bằng 1 component chung (Ant Design Form / react-jsonschema-form). Ví dụ:

```json
{
  "datasource_form": [
    {"key":"host","label":"Host","type":"text","required":true,"placeholder":"127.0.0.1"},
    {"key":"port","label":"Port","type":"text","required":true,"placeholder":"5432"},
    {"key":"username","label":"User","type":"text","required":true},
    {"key":"password","label":"Password","type":"password","required":true,"secret":true},
    {"key":"database","label":"Database","type":"text","required":true},
    {"group":"Advanced settings","collapsed":true,"fields":[
      {"key":"private_ip","label":"Private IP","type":"switch"},
      {"key":"ensure_utc","label":"Ensure UTC","type":"switch"},
      {"key":"secret_key","label":"Secret key","type":"text"}]}
  ],
  "source_config_form": [
    {"key":"data_to_extract","label":"Select 1 or many type of data","type":"multiselect","required":true,
     "options":[{"value":"order_detail","label":"Order"},{"value":"payment_escrow_detail","label":"Payment Escrow (Order must be selected)"}]},
    {"section":"First load","fields":[{"key":"first_load_start_date","label":"Load data since","type":"date"}]},
    {"section":"Incremental load","fields":[{"key":"backload_time_to_scan","label":"Time range to scan","type":"select",
      "options":[{"value":86400,"label":"Last 1 day"},{"value":259200,"label":"Last 3 days"},{"value":604800,"label":"Last 7 days"},{"value":2592000,"label":"Last 30 days"}]}]}
  ],
  "oauth": {"provider":"shopee","note":"You'll authorize this data source with Shopee after you create it."}
}
```
Toàn bộ field cho 94 loại nguồn đã có trong `02_data_sources.md` mục 6 và `screenshots/data_sources/create_forms/`.

---

## 4. Kiến trúc đề xuất

```
 ┌───────────────┐   REST/JWT   ┌────────────────────┐   SQL    ┌──────────────┐
 │ Next.js + Antd │ ───────────► │ API (FastAPI/Flask)│ ───────► │ Postgres meta │
 │ React Flow     │              │  - CRUD, OAuth     │          └──────────────┘
 └───────────────┘              │  - DAG generator   │──REST──►┌──────────────────┐
                                └────────────────────┘          │ Apache Airflow    │
                                                                │  1 DAG / pipeline │
                                                                │  (dynamic DAG từ  │
                                                                │   bảng pipeline)  │
                                                                └───────┬──────────┘
                                         extract (Python connectors)    │
                         Shopee/TikTok/FB/Google Ads/... API ◄──────────┤
                                                                        ▼
                                                 GCS staging ─► BigQuery staging ─► MERGE ─► DWH
                                                                 (hoặc Postgres)
```

- **Dynamic DAG:** 1 file `dags/elton_factory.py` đọc bảng `pipeline` (is_active) → sinh DAG theo `dag_id`, schedule = `cron_resolved`, tasks theo `data_to_extract` (hoặc theo bảng với nguồn DB). Pause/unpause/trigger qua **Airflow REST API** (`/api/v1/dags/{dag_id}/dagRuns`, `PATCH /dags/{dag_id} {is_paused}`).
- **Run logs / DAG graph:** đọc từ Airflow API (`dagRuns`, `taskInstances`) hoặc callback `on_success/on_failure` ghi vào `pipeline_run`, `pipeline_task_run`.
- **Connector framework (Python):** mỗi loại = 1 class `BaseSource` với `authorize_url()`, `exchange_code()`, `refresh_token()`, `test_connection()`, `list_entities()`, `extract(entity, start, end) -> iterator[dict]`. Destination = `BaseDestination` với `load(entity, files, strategy, key_fields)`.
- **Token refresher:** DAG/cron riêng chạy mỗi giờ, refresh token sắp hết hạn, set `is_authorized=false` nếu lỗi.
- **Secret:** mã hoá password/token bằng Fernet (key trong env/Secret Manager); API không bao giờ trả secret (FE hiện `**********`).
- **Custom schedule parser:** chuyển `every 4 hour from 6 to 22` → `M 6-22/4 * * *`, `every day at 2:00, 7:15` → nhiều cron (Airflow Timetable hoặc `MultipleCronTriggerTimetable`).

## 5. Lộ trình build gợi ý

| Giai đoạn | Nội dung |
|---|---|
| 1 | Auth + tenant + bảng meta; CRUD Data Source/Destination (DB + BigQuery + form động); Test connection |
| 2 | Connection CRUD + wizard + form cấu hình; DAG factory Airflow; Run / Toggle / run logs / DAG graph (React Flow) |
| 3 | Connector ưu tiên: Shopee, Shopee Ads, TikTok Shop, TikTok Ads, Google Ads, Facebook Ads → BigQuery (chiếm ~85% connection hiện tại) |
| 4 | Pancake POS/Chat, VietFul, Lazada/Lazada Ads, Postgres/MSSQL → BQ, BigQuery → Postgres |
| 5 | Partial/Full reload, Duplicate, Terminate, error KB, usage, metadata scan |

⚠️ **Lưu ý pháp lý/kỹ thuật:** các nguồn OAuth (Shopee, TikTok Shop, Lazada, TikTok Ads, Facebook, Google Ads) cần **app đối tác riêng của bạn** (Shopee Open Platform partner_id, TikTok Shop app, Meta app, Google Ads developer token...). Hiện token trong Elton gắn với app của Elton, **không chuyển được** — khi chuyển sang hệ thống mới phải đăng ký app và authorize lại từng shop/tài khoản.
