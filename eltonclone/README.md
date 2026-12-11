# eltonclone — Data platform (Connections · Data Sources · Destinations)

Bản tự build thay thế Elton Data. Đặc tả gốc: [../elton_clone_spec/](../elton_clone_spec/README.md).

```
eltonclone/
├─ backend/    FastAPI + SQLAlchemy (API giống Elton: /api/v1/..., envelope {data, message, success})
├─ frontend/   Next.js 14 + Ant Design 5 + React Flow
└─ tools/      script sinh catalog 97 loại connector từ dữ liệu đã capture
```

## Chạy local

**Backend** (Python 3.11):
```bash
cd backend
python -m venv .venv && .venv/Scripts/pip install -r requirements.txt -r requirements-dev.txt
.venv/Scripts/python -m app.seed --email admin@local.dev --password admin123   # tạo bảng, seed 97 loại, tạo admin
.venv/Scripts/python -m uvicorn app.main:app --port 8000                          # API docs: http://localhost:8000/docs
.venv/Scripts/python -m pytest -q tests                                           # 12 tests
```
Mặc định dùng SQLite `backend/eltonclone.db`. Production: đặt `DATABASE_URL=postgresql+psycopg2://...`, `JWT_SECRET`, `FERNET_KEY` (xem `app/config.py`).

**Frontend** (Node 20):
```bash
cd frontend
npm install
cp .env.local.example .env.local      # NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1
npm run dev                           # http://localhost:3000  (login admin@local.dev / admin123)
```

## Đã có

| Module | Chức năng |
|---|---|
| Data Sources | List (chip All/Needs Authorization/Connections Failed/Not Used, search, lọc loại, sort, phân trang) · modal chọn loại (94 loại, logo local) · form tạo/sửa **động** theo schema từng loại (Advanced settings, secret che `**********`) · chi tiết · Enable/Disable · Delete (chặn nếu đang có connection) · Test connection (PostgreSQL, BigQuery) |
| Destinations | Như trên, 10 loại đích, "Default settings" cho BigQuery (dùng cho Basic mode) |
| Connections | List (8 chip trạng thái có đếm, lọc Source/Destination/Owner/Reference ID, ẩn/hiện cột, edit/duplicate trên dòng) · wizard 2 bước Source→Destination · form cấu hình theo loại nguồn (data_to_extract, first load, time range, field riêng TikTok Ads/FB Ads/Google Ads/Pancake/VietFul, DB: catalog/tables/extract mode/load strategy/key) · Basic/Advanced mode, BigQuery staging/DWH dataset · lịch preset + **Custom ngôn ngữ tự nhiên → cron** (parse được 100% lịch đang dùng ở Elton) · chi tiết 4 tab (Information, Steps = DAG React Flow, Run logs + View detail, Configuration read-only) · Run / Partial Reload (chọn khoảng ngày) / Full Reload / Duplicate / Terminate / Delete / Toggle |
| Bảo mật | JWT, mật khẩu PBKDF2, secret/token mã hoá Fernet, API không bao giờ trả secret |

## Chưa có (bước tiếp theo)

1. **Airflow DAG factory** (`airflow/dags/elton_factory.py`): đọc bảng `pipeline` → sinh 1 DAG/connection với task `start → extract_data → process_<entity>.load_data_<entity> → end`, ghi kết quả vào `pipeline_run`. Backend đã sẵn client Airflow REST (`app/airflow.py`, bật bằng `AIRFLOW_URL`). Hiện chưa có Airflow nên bấm Run chỉ tạo run log trạng thái "running".
2. **Connector extract** (Python): ưu tiên Shopee, TikTok Shop, Google Ads, Shopee Ads, TikTok Ads, Facebook Ads → BigQuery (chiếm ~85% connection hiện tại).
3. **OAuth**: cần đăng ký app đối tác riêng (Shopee Open Platform, TikTok Shop, Meta, Google Ads developer token, Lazada). Endpoint `/datasource/{id}/oauth/authorize-url` đang trả 501.
4. Lấy danh sách bucket/dataset/bảng/ad account thật từ nguồn (hiện nhập tay).
5. Import 320 connection / 240 source / 4 destination từ `elton_clone_spec/data/raw_json/` (sau khi có OAuth, token phải authorize lại).
