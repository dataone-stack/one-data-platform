# 03 — DESTINATIONS

> Cùng bảng `datasource` với Data Source, `is_destination = 1`. API giống hệt, chỉ thêm `?is_destination=1`.
> Ảnh: `screenshots/destinations/`

---

## 1. Màn danh sách — `/en/app/destination`

Ảnh: `01_list.png`

- Header "Destinations" + **"+ Create destination"**
- Chip: `All` · `Connections Failed` · `Not Used` (không có "Needs Authorization")
- "Search by name or host..." + select "All types"
- **Bảng:** Name (dòng 2 hiển thị `host:port` kiểu mono, vd `95.217.58.161:54320`) · Type · Connections (số; có **chấm đỏ** nếu có connection fail) · Transformations (số hoặc "None") · Last updated
- API: `GET /datasource?is_destination=1&page=1&page_size=10&order_by=changed_on&order_direction=descend`

Dữ liệu hiện tại:

| id | Tên | Loại | Host / Project | Connections |
|---|---|---|---|---|
| 957 | Google BigQuery c7e5baab | BigQuery | project `crypto-arcade-453509-i8` | 302 (2 failed) |
| 2845 | AI_data | PostgreSQL | 65.109.61.218:5432 / db `ai_data` / user `data_writer` | 12 |
| 2871 | Posgrest Crawler | PostgreSQL | 95.217.58.161:54320 / db `one_crawler` / user `postgres` | 3 |
| 2719 | postgre_pushsale | PostgreSQL | 95.217.58.161:54320 | 3 |

---

## 2. Màn chi tiết — `/app/destination/{id}`

Ảnh: `02_detail_bigquery.png`

- Badge **Active**, **Authorized**
- Nút: `Edit` · `Disable` · **`Scan metadata`** · **`View metadata`** · **`Sync metadata`** · `Show documentation` · `Delete`
  (Metadata = quét danh sách dataset/bảng/cột ở warehouse đích, dùng cho Data Dictionary/Transformations.)
- **General information:** Type, Name, Description, Connections ("302 connections", "2 failed" đỏ), Last updated
- **Configuration:** JSON Credentials (`**********`), Project ID, collapse **Default settings**
- API: `GET /datasource/{id}?is_destination=1`, `GET /pipeline?page=0&limit=1&destination_id={id}` (+status=running/failed)

## 3. Edit — `/app/destination/{id}/edit`
Ảnh: `04_edit_bigquery.png`, `05_edit_postgres.png`. Nút `Test connection` · `Cancel` · `Save`.

---

## 4. Tạo destination

1. "Create destination" → modal chọn loại (`GET /datasource/type?is_destination=1`) — ảnh `03_create_choose_type.png`
2. Trang `/en/app/destination/create?sourceTypeId={id}` — ảnh `create_forms/*.png`

### 10 loại destination & form

| Loại | type id | Field cấu hình (* bắt buộc) | Ghi chú |
|---|---|---|---|
| **BigQuery** | 1 | JSON Credentials * (textarea, service account key), Project ID, **Default settings** (collapse) | Test connection. Docs tiếng Việt hướng dẫn tạo GCP project + service account |
| **PostgreSQL** | 2 | Host *, Port * (5432), User *, Password *, Database * ; Advanced settings: Private IP, Ensure UTC, Secret key | Test connection |
| **MySQL** | 3 | như PostgreSQL | |
| **Microsoft SQL Server** | 16 | như PostgreSQL | |
| **ClickHouse** | 78 | Host, Port, User, Password, Database | Test connection |
| **Redshift** | 72 | Access key ID, Secret access key; Default settings: S3 bucket name, S3 prefix path, Region, Redshift workgroup, Redshift IAM role ARN, Redshift database (select), Redshift database schema | |
| **S3** | 71 | Access key ID, Secret access key; Default settings: S3 bucket name, S3 prefix path, S3 Region, **Use Athena as query engine** (switch) | |
| **Google Sheets** | 12 | App type (Service account), JSON Credentials * | |
| **Lark Sheets** | 76 | App type (Elton app) — OAuth sau khi tạo | |
| **Lark Base** | 27 | App type (Elton app) — OAuth sau khi tạo | |

**Default settings** (Redshift/S3/BigQuery): *"These settings serve as the default configurations for establishing new connections in Basic mode, facilitating quicker creation. You have the flexibility to customize configurations for individual connections later using Advanced mode. If these default configurations are left unspecified in Basic mode, a system-generated name will be assigned automatically."* → lưu ở `datasource.default_config`.

---

## 5. Hành vi khi làm đích (cần build ở tầng load)

**BigQuery**
- Ghi file extract (JSON) lên **GCS staging bucket** → `bq load` vào **staging dataset** → **MERGE** (theo `key_fields`) hoặc **overwrite** vào **destination dataset**.
- `auto_update_schema`: tự thêm cột mới; `sanitize_table_name`: chuẩn hoá tên bảng; tuỳ chọn partition/cluster/labels/description.
- FE lấy list bucket & dataset thật: `GET /datasource/{id}/google/gcs/buckets?return_as_filter=true`, `GET /datasource/{id}/google/bigquery/datasets?return_as_filter=true`.

**PostgreSQL / MySQL / MSSQL**
- `create_destination_table` (tự tạo bảng), `auto_update_schema`, `destination_table_schema_strict`, `need_backup_table` (backup trước khi ghi đè), data life cycle (xoá dữ liệu cũ theo `life_cycle_date_field` / `interval` / `time_unit`).
