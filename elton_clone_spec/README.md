# Elton Data — Bản sao đặc tả (Connections · Data Sources · Destinations)

> Thu thập ngày 30/10/2026 từ tài khoản `Tienmq@ntbeauty.com.vn` (tenant `onegroup`, tenant_id 81).
> Chỉ **đọc**: không bấm Save/Create/Delete/Run. Mọi token, password, secret đã được **che (`***MASKED***`)**.

## Cấu trúc thư mục

| File / thư mục | Nội dung |
|---|---|
| [01_connections.md](01_connections.md) | Màn Connections: danh sách, chi tiết 4 tab, wizard tạo, form cấu hình, schema `source_config` / `destination_config` theo từng loại, DAG Airflow |
| [02_data_sources.md](02_data_sources.md) | Màn Data Sources: danh sách, chi tiết, form tạo cho **đủ 94 loại nguồn**, OAuth, dữ liệu lưu |
| [03_destinations.md](03_destinations.md) | Màn Destinations: danh sách, chi tiết, form tạo cho **10 loại đích** |
| [04_api_data_model_kien_truc.md](04_api_data_model_kien_truc.md) | Danh sách API backend, data model (bảng DB đề xuất), kiến trúc & stack để tự build |
| `data/connections.csv` | **320 connections** đầy đủ cấu hình (mở bằng Excel) |
| `data/datasources.csv` | **240 data sources** |
| `data/destinations.csv` | **4 destinations** |
| `data/datasource_types.csv` | **94 loại nguồn + 10 loại đích** (catalog connector, logo, flag) |
| `data/api_endpoints_observed.txt` | Endpoint API quan sát được |
| `data/raw_json/` | JSON gốc từ API (đã che secret) — dùng để migrate sang hệ thống mới |
| `screenshots/` | Ảnh chụp từng màn hình + form tạo của từng loại connector |
| `screenshots/connections/wizard_forms/` | Form tạo connection cho 15 cặp Source→Destination đang dùng |

## Số liệu hiện tại của tenant

- **Connections:** 320 (171 đang bật, 148 disabled; trạng thái: 169 success, 2 failed, 1 terminated)
- **Data sources:** 240 — Google Ads (google_ad_manager) 75, Shopee 43, TikTok Shop 36, Shopee Ads 29, TikTok Ads 17, Lazada 7, Pancake POS 6, TikTok Account Insights 6, Pancake Chat 5, Facebook Ads 5, VietFul 3, Postgres 2, MSSQL 1, BigQuery 1, CareSoft 1, Zalo OA 1, Lazada Ads 2. 18 nguồn đang **chưa authorize** (token hết hạn).
- **Destinations:** 4 — 1 BigQuery (`crypto-arcade-453509-i8`, 302 connections), 3 PostgreSQL (`Posgrest Crawler`, `AI_data`, `postgre_pushsale`).
- **15 cặp Source → Destination đang chạy:**

| Source → Destination | Số connection |
|---|---|
| Shopee → BigQuery | 67 |
| TikTok Shop → BigQuery | 50 |
| Google Ads (google_ad_manager) → BigQuery | 48 |
| Shopee Ads → BigQuery | 44 |
| TikTok Ads → BigQuery | 30 |
| Facebook Ads → BigQuery | 29 |
| BigQuery → PostgreSQL | 13 |
| Pancake POS → BigQuery | 12 |
| PostgreSQL → BigQuery | 8 |
| VietFul → BigQuery | 6 |
| Pancake Chat → BigQuery | 4 |
| VietFul → PostgreSQL | 3 |
| Lazada → BigQuery | 2 |
| Lazada Ads → BigQuery | 2 |
| MSSQL → PostgreSQL | 2 |

➡ **Gợi ý thứ tự ưu tiên khi tự build:** làm trước 15 connector trên (đặc biệt Shopee, TikTok Shop, Google Ads, Shopee Ads, TikTok Ads, Facebook Ads → BigQuery). Đó là 100% nhu cầu hiện tại. 80 connector còn lại trong catalog chưa dùng.

## Stack Elton đang dùng (quan sát được)

- **Frontend:** Next.js (React) + **Ant Design v5** (`ant-*` classes) + **React Flow** (vẽ DAG tab Steps), i18n route `/en/...`, có bản tiếng Việt cho gợi ý lỗi.
- **Backend API:** `https://be.eltondata.com/api/v1/...`, REST + JWT Bearer token (`access_token`, hạn ~1 năm). Response dạng `{data, message, success, pagination}`. Date format kiểu `Thu, 23 Oct 2025 02:36:44 GMT` → nhiều khả năng **Python Flask**.
- **Orchestration:** **Apache Airflow**, mỗi connection = 1 DAG (`dag_id = {tenant}-{source_type}-{uuid}`), task `start → extract_data → process_<entity>.load_data_<entity> → end`.
- **Warehouse:** BigQuery (staging qua GCS bucket → staging dataset → MERGE vào DWH dataset), PostgreSQL.
- **Assets:** logo connector trên GCS `elton_data_website_public_file/datasource_logo/`.
- **Docs:** docs.eltondata.com (mở ở panel bên phải form qua nút "Show documentation").
