# 01 — CONNECTIONS (pipeline)

> Trong API, "Connection" = **`pipeline`**. Mỗi connection nối **1 Data Source → 1 Destination** và chạy thành **1 DAG Airflow**.
> Ảnh: `screenshots/connections/`

---

## 1. Màn danh sách — `/en/app/pipeline`

Ảnh: `01_list.png`

**Header:** tiêu đề "Connections" + nút **"+ Create connection"** (góc phải).

**Thanh lọc trạng thái (chip, có số đếm):**
`Failed (2)` · `Running` · `Success (169)` · `Skipped` · `Initial` · `Ready` · `Terminated (1)` · `Disabled`
→ số đếm lấy từ `pipeline_statuses_stats` trong response list:
`failed_pipelines, initial_pipelines, ready_pipelines, running_pipelines, skipped_pipelines, success_pipelines, terminated_pipelines`.

**Bộ lọc:**
- Ô "Search connections..." (tìm theo tên) + nút kính lúp
- Select **Source** (danh sách data source đang có connection — `data_sources_filter`)
- Select **Destination**
- Select **Owners** (`pipeline_owners`)
- Select **Tags**
- Ô "Search..." thứ 2 (tìm theo reference ID/dag_id)
- Nút **Columns** → popover "Visible columns": `Tags, Source, Destination, Status, Schedule` (bật/tắt cột)

**Bảng — cột:**

| Cột | Nội dung |
|---|---|
| Name | Link tới chi tiết. Hover hiện icon **Edit** (`/app/pipeline/{id}/edit`) và **Duplicate** (`/app/pipeline/{id}/duplicate`) |
| Tags | Tag màu |
| Source | Logo loại + tên data source (link `/app/datasource/{id}`) |
| Destination | Logo + tên destination (link `/app/destination/{id}`) |
| Status | Badge màu (Failed đỏ, Success xanh, ...) + "x hours ago" (last_run) — có sort |
| Schedule | Mô tả lịch ("every 4 hour from 6 to 22", "every day at 1:00") + "Next in 27 minutes" |

**Phân trang:** "1-20 of 320", page size 20/page (chọn được). API: `GET /pipeline?page=0&limit=20` (page bắt đầu từ 0).

**Trường mỗi dòng (API list):** `id, name, status, is_active, source_datasource{id,name,image,source_type_code_name,is_active}, destination_datasource{...}, schedule_time, custom_schedule, extra_config{custom_schedule, is_custom_schedule_valid, max_retry_attempts}, last_run, next_run, owner, owner_id, created_at, created_by_email, changed_at, changed_by_email, dag_id, tags, tenant_code, billable_pipelines_count`.

**Chỉ số usage:** `GET /tenant/usage?feature_name=data_pipeline` → `{feature_usage:1486, feature_limit:null, reach_limit, exceed_limit}` (giới hạn theo gói).

---

## 2. Màn chi tiết — `/en/app/pipeline/{id}`

**Phần trên cùng:**
- Breadcrumb `Connections / {name}`
- **Banner lỗi đỏ** (nếu lần chạy gần nhất fail): "Connection failed" + danh sách task lỗi, ví dụ `extract_data: Cannot refresh access token! It might be expired, please try re-authorizing.`
- **Box "Gợi ý khắc phục"** (xanh): gọi `POST /helpers/error/solution` với `{error_message, source_type, destination_type, source_type_description}` → trả `{is_found, kb_summary, kb_article_detail}` (knowledge base lỗi). Có link "Thông báo cho đội ngũ của chúng tôi về lỗi này".
- **Thanh hành động:** `▶ Run` · `Edit` · `Partial Reload` · `Full Reload` · `More ▾` (Duplicate / Terminate / Delete) · **Toggle bật/tắt** (is_active) ở góc phải.
- Góc phải tab: thời điểm hiện tại "Oct 30, 2026 • 09:33 (UTC+7)".

### Tab 1 — Information (`02_detail_tab_information.png`)
Bảng 2 cột: Connection (logo nguồn → logo đích, link), Status, **Reference ID** (= dag_id, có nút copy), Last run, Next run, Owner, Created by, Created on.

### Tab 2 — Steps (`03_detail_tab_steps_dag.png`)
- "Last run [Failed] Oct 30, 06:01 · 7m 21s  View run logs"
- **Sơ đồ DAG (React Flow):** node `Start` → `extract_data` → nhiều node `process_<entity>.load_data_<entity>` song song → `End`. Node lỗi viền đỏ. Có zoom −/+ (50%), fit view, fullscreen.
- API: `GET /pipeline/{id}/run-logs/latest` → `{dag_id, dag_run_id, start_time, end_time, status, run_type, graph:{nodes[], edges[]}}`.
  - node: `{id, task_id, task_name, type: start|end|task|task_success|task_failed|task_running, position, data:{attempted_number, error_message, label, pipeline_run_log_id}}`
  - edge: `{id:"a->b", source, target, animated:true}`

### Tab 3 — Run logs (`04_detail_tab_runlogs.png`)
Bảng: `#` (run id) · Start time (UTC+7) · Duration · Run type (Scheduled/Manual) · Status · nút **View detail** (mở DAG của lần chạy đó).
API: `GET /pipeline/{id}/run-logs` → `run_logs[]: {id, dag_run_id, start_time, end_time, duration(giây), run_type: scheduled|manual, status, extra_data:{error_message}}`.

### Tab 4 — Configuration (`05_detail_tab_configuration.png`)
Form giống màn Edit nhưng **read-only** (xem mục 4).

**Hành động (cần build):**
| Nút | Ý nghĩa (suy luận) |
|---|---|
| Run | Trigger DAG run thủ công (run_type=manual) |
| Partial Reload | Chạy lại với khoảng backfill (chọn ngày) — load lại 1 phần |
| Full Reload | Xoá state, load lại toàn bộ từ `first_load_start_date` |
| Duplicate | Mở form tạo mới đã điền sẵn cấu hình (`/app/pipeline/{id}/duplicate`) |
| Terminate | Dừng DAG run đang chạy (status → terminated) |
| Delete | Xoá connection (+ xoá DAG) |
| Toggle | Pause/unpause DAG (status → disabled) |

---

## 3. Tạo connection — wizard

Ảnh: `08_create_step1_source.png`, `09_create_step2_destination.png`, `wizard_forms/*.png`

1. Bấm "Create connection" → URL `/en/app/pipeline/create`, mở **modal 2 bước**:
   - **Bước 1 — Source:** select "Select a source" (list `GET /datasource?return_as_filter=1`, có logo, tìm kiếm) → `Next`
   - **Bước 2 — Destination:** select destination (`GET /datasource?is_destination=1&return_as_filter=1`) → `Back` / `Next`
2. Sau đó hiện **form cấu hình đầy đủ** (giống Edit) + panel **tài liệu** bên phải (docs của loại nguồn, vd "Shopee và Shopee Ads").
3. Nút cuối: `Back` · `Save`.
4. Khi mở form, FE gọi thêm: `/tenant/settings`, `/tenant/users` (Owner), `/tenant/schedule_frequency_options`, `/tenant/tags`, `/datasource/type`, `POST /tenant/usage/estimation` (ước tính usage/billing), và với BigQuery: `/datasource/{dst_id}/google/gcs/buckets`, `/datasource/{dst_id}/google/bigquery/datasets` (lấy list bucket/dataset thật từ GCP để chọn).

---

## 4. Form cấu hình connection (Create / Edit / tab Configuration)

### 4.1 General info (chung mọi loại)
| Field UI | Bắt buộc | Kiểu | Lưu vào |
|---|---|---|---|
| Name | ✔ | text | `name` |
| Description | | textarea | `description` |
| Tags (?) | | multi-select (tạo tag mới nếu `allow_user_create_tags`) | `tags` |
| Owner | | select user ("Select a person in charge") | `owner_id` |
| Sync frequency | | select | `schedule_time` |
| Custom * (khi chọn Custom) | ✔ | text ngôn ngữ tự nhiên | `extra_config.custom_schedule` |
| Max retry attempts | | number (mặc định 1) | `extra_config.max_retry_attempts` |

**Sync frequency options** (`GET /tenant/schedule_frequency_options`):

| Label | value (cron) |
|---|---|
| On Demand | `on_demand` |
| Every 1 hour | `@hourly` |
| Every 2 hours | `{minute_interval} 6-22/2 * * *` |
| Every 3 hours | `{minute_interval} 6-22/3 * * *` |
| Every 6 hours | `{minute_interval} 6-22/6 * * *` |
| Every 8 hours | `{minute_interval} 6-22/8 * * *` |
| Every 12 hours | `{minute_interval} 6-22/12 * * *` |
| Daily | `@daily` |
| Weekly | `@weekly` |
| Monthly | `@monthly` |
| Yearly | `@yearly` |
| Custom | `custom` |

`{minute_interval}` = phút ngẫu nhiên/được gán để rải tải. Giờ chạy chỉ trong 6h–22h.

**Custom schedule** — ngôn ngữ tự nhiên, có chip ví dụ: `every Monday`, `every day at 1:00`, `every day at hour 5, 17`, `every 30 minutes from 5 to 22`, `every 6 hours`, `every 2 hours at minutes 30`, `every hour from 11 to 15 at minutes 15`.
Các giá trị đang dùng thực tế: `every 4 hour from 6 to 22` (87), `every day at 1:00` (68), `every 2 hour` (24), `every day at 3:00` (22), `every 1 hours` (17), `every 2 hours at minutes 30` (16), `every day at 7:20`, `every day at 2:00, 7:15`, ...
→ Backend parse thành cron + cờ `is_custom_schedule_valid`. **Cần viết parser** (ví dụ regex → cron).

### 4.2 Source Config (thay đổi theo loại nguồn) — xem mục 5

Phần chung cho nguồn API:
- **Select 1 or many type of data** * — multi-select bảng cần lấy → `source_config.data_to_extract[]`
- **First load — Load data since** (date) → `source_config.first_load_start_date` (`first_load_end_date` do hệ thống ghi khi first load xong)
- **Incremental load — Time range to scan** (select: Last 1 day / Last 3 days / Last 7 days / Last 30 days …) → `source_config.backload_time_to_scan` (giây: 86400, 259200, 604800, 2592000; còn thấy 7776000=90 ngày, 10368000=120 ngày, 12960000=150 ngày)

Các key chung luôn có trong `source_config`: `backfill_date_interval:0, batch_size_unit:"default"|"size_mb", batch_size_value:0, custom_schema:null, export_format:"json", extract_mode:"full", hash_columns:null|{}, hash_columns_changed_at:null, webhook_events:[]`.

### 4.3 Configuration mode
Radio: **Basic mode** (dùng "Default settings" của destination, tự sinh tên dataset/bảng) / **Advanced mode** (tự nhập) → `pipeline_config_mode: basic|advanced`.

### 4.4 Destination config — BigQuery
Section **Google Cloud Storage Config**: Staging GCS Bucket (select từ GCP), Staging GCS Prefix.
Section **BigQuery Config**: info box "Please checkout best practices for dataset naming convention. Staging dataset and destination dataset must be different."; Staging dataset (select/nhập), Destination dataset, **Ignore Partition** (switch).

`destination_config` (BigQuery) đầy đủ:
```json
{
 "gcs_bucket": "onegroup_shopee_shop_staging_81_957", "gcs_prefix": null,
 "staging_dataset": "lybfashion_shopee_shop_staging", "staging_table": "shopee_cb6d520f",
 "destination_dataset": "lybfashion_shopee_shop_dwh", "destination_table": "shopee_cb6d520f",
 "auto_update_schema": true, "sanitize_table_name": true, "ignore_partition": false,
 "is_partitioned_table": false, "custom_staging_partition": false,
 "destination_table_partition_column_field": "", "destination_table_partition_column_type": "",
 "destination_table_require_partition_filter": false, "destination_table_cluster_columns": null,
 "destination_table_description": null, "destination_table_friendly_name": null, "destination_table_labels": null,
 "destination_table_merge_range": null, "destination_table_schema": null, "reference_schema": null,
 "staging_table_partition_columns": null, "staging_table_partition_format": null,
 "unix_timestamp_columns": null, "unix_timestamp_type": "seconds"
}
```
Quy ước tên bucket: `{tenant}_{source_type}_staging_{tenant_id}_{dest_id}`. Quy ước bảng: `{source_type}_{8 ký tự hash}`. Với nguồn API, mỗi entity trong `data_to_extract` thành 1 bảng riêng (vd `..._order_detail`).

### 4.5 Destination config — PostgreSQL
```json
{
 "destination_catalog": "public", "destination_database": null, "destination_table": "data_order_shopee",
 "create_destination_table": true, "auto_update_schema": true, "destination_table_schema_strict": false,
 "need_backup_table": true, "reference_schema": null,
 "setup_data_life_cycle": false, "life_cycle_date_field": null, "life_cycle_interval": 1, "life_cycle_time_unit": "month"
}
```
(Data life cycle = tự xoá dữ liệu cũ hơn N tháng theo cột ngày.)

### 4.6 Load strategy / key
- `load_strategy`: `merge` (312, upsert theo key) | `overwrite` (8)
- `key_fields`: chuỗi cột khoá, vd `"ma_don_hang, ma_san_pham"`, `"campaign.id, segments.date, ad_group_ad.ad.id"`
- `max_fields`: cột incremental (watermark), thường để trống → auto
- `table_name`: với nguồn DB = danh sách bảng nguồn, phẩy ngăn cách (vd `"shipping_reconciliation,bank_transaction,..."`)

---

## 5. Source config theo từng loại nguồn (lấy từ 320 connection thật)

### Shopee (`shopee`) — 67 connections
`data_to_extract` options: `order_detail, payment_escrow_detail, payment_escrow_listing, payment_wallet_transaction, tracking_number, tracking_info, product, return, sbs_current_inventory`
UI label: Order · Payment Escrow (Order must be selected) · Payment Escrow Listing · Payment Wallet Transaction · Tracking Number · Product · Return · SBS Current Inventory.
Thêm field: **Tracking number ignore status** (text, xem Shopee docs `order_status`).
DAG còn sinh thêm `sbs_bound_whs_info`, `product_extra_info`.

### Shopee Ads (`shopee_ads`) — 44
`data_to_extract`: `cpc_ads_daily_performance, product_campaign_daily_performance, gms_campaign_daily_performance`

### TikTok Shop (`tiktok_shop`) — 50
`data_to_extract`: `order, statement_transaction_order, return_order, product, product_category, warehouse, withdrawal, unsettled_transaction, seller_affiliate_order, seller_affiliate_collaboration_creator, analytics_shop_performance, analytics_shop_product_performance, analytics_shop_video_performance, analytics_shop_live_performance`

### TikTok Ads (`tiktok_ads`) — 30
Không dùng `data_to_extract`. Field riêng:
- `account_ids[]` (chọn advertiser), `account_id_source: "dropdown"`, `ignore_invalid_accounts: bool`
- `tiktok_ads_service_type: "ads_reporting"`
- `report_type`: `BASIC` | `GMV_MAX`
- BASIC: `data_level` (`AUCTION_CAMPAIGN` | `AUCTION_AD`), `dimensions` ("ad_id, stat_time_day"), `metrics` ("spend,total_onsite_shopping_value,onsite_shopping,cost_per_onsite_shopping,impressions,clicks,ctr,...")
- GMV_MAX: `gmv_max_reports[]` (`gmv_max_campaign_overview_report, gmv_max_product_campaign_level_report, gmv_max_product_product_level_report, gmv_max_live_campaign_report`), `gmv_max_stores[]` ("{store_id}-{bc_id}-{store name}")
- DAG: `process_general_report`, `process_ad_report`

### Facebook Ads (`facebook_ads`) — 29
`data_to_extract`: `ads_insights, ads, ad_creatives, ad_account`
Thêm: `facebook_ads_insights_level` (`ad`|`account`|campaign|adset), `facebook_ads_insights_breakdowns[]`, `custom_attribution_windows: true`, `facebook_ads_action_attribution_windows: ["default"]`, `delay_between_account: 1`, `ignore_invalid_accounts`.

### Google Ads (`google_ad_manager`, tên hiển thị "Google Ad Manager") — 48
Dạng **GAQL query**:
- `query`: `SELECT segments.date, ad_group_ad.ad.id, campaign.id, metrics.cost_micros, ... FROM ad_group_ad ...`
- `google_ad_date_param: "segments.date"`, `google_ad_manager_date_preset: LAST_7_DAYS | TODAY`
- `ignore_invalid_accounts`, `key_fields = "campaign.id, segments.date, ad_group_ad.ad.id"`
- DAG: `extract_data → load_data`

### Lazada (`lazada`) — 2: `orders` (→ bảng orders + order_items), `transaction`
### Lazada Ads (`lazada_ads`) — 2: `sponsored_solution_discovery_report_campaign, sponsored_solution_report_overview`
### Pancake POS (`pancake_pos`) — 12: `order, product, customer`
### Pancake Chat (`pancake`) — 4
`data_to_extract`: `conversation, message, page_post, page_customer, statistics_customer_engagement, statistics_user_engagement, statistics_user, statistics_new_customer`; thêm `pancake_page_ids[]` (chọn fanpage), `pancake_config_show_page_id: bool`.
### VietFul (`vietful`) — 9
`data_to_extract`: `outbound_request, inbound_request, product, product_inventory, product_inventory_by_expired`; thêm `product_inventory_granularity: day|latest`.

### Database nguồn (PostgreSQL / MSSQL / MySQL / Oracle)
`source_config`: `catalog` (schema, vd `public`, `rpt`), `includes_columns`, `excludes_columns`, `additional_where_clause` (vd `sdt_kh IS NOT NULL and ...`), `key_field_mode: auto|manual`, `max_field_mode: auto`, `max_field_type: datetime`, `rdbms_sort_fields`, `batch_size_unit: default|size_mb`, `batch_size_value` (vd 5120).
Bảng chọn lưu ở `table_name` (nhiều bảng, phẩy). DAG: `check_connection → {table}.check_table_state → {table}.extract_data → {table}.load_data_{table}` cho từng bảng.

### BigQuery nguồn (`google_bigquery`) — 13 (BigQuery → Postgres)
`bigquery_source_mode`: `query` (viết SQL) | `direct` (chọn bảng); `bigquery_source_dataset` ("dtm"), `bigquery_source_table`, `bigquery_source_sql` (SQL đầy đủ). DAG: `transfer_data`.

---

## 6. DAG Airflow — cấu trúc chuẩn

```
start ──► extract_data ──┬─► process_<entity1>.load_data_<entity1> ──┐
                         ├─► process_<entity2>.load_data_<entity2> ──┼─► end
                         └─► ...                                      ┘
```
- `extract_data`: gọi API nguồn (dùng token của data source, tự refresh token), ghi file JSON lên GCS staging.
- `load_data_<entity>`: load file → bảng staging BigQuery → MERGE vào bảng DWH theo key.
- DB nguồn: `check_connection` + mỗi bảng 3 task (`check_table_state`, `extract_data`, `load_data_<table>`).
- Retry: `max_retry_attempts`; `attempted_number` ghi trên từng task.
- Trạng thái run: `success, failed, running, terminated, skipped, initial, ready`.

## 7. Trạng thái connection
`initial` (mới tạo, chưa chạy) · `ready` · `running` · `success` · `failed` · `skipped` · `terminated` · `disabled` (is_active=false).

---

## 8. Form cấu hình chi tiết từng cặp Source → Destination

Xem `screenshots/connections/wizard_forms/` và [01b_connection_forms_by_pair.md](01b_connection_forms_by_pair.md) (text + các option dropdown của từng form).
