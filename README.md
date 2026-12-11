# ONE Data Platform – Tài liệu bàn giao

Nền tảng dữ liệu nội bộ của ONE Group, tự xây để thay thế dần Elton Data. Nền tảng lấy dữ liệu từ các nguồn bán hàng (TikTok Shop, Shopee, Pancake, Vietful, Facebook Ads, TikTok Ads…), nạp vào **BigQuery**, rồi dùng SQL để làm bảng báo cáo cho kinh doanh và kế toán.

Bản bàn giao ngày 04/12/2026.

---

## 1. Trong gói có gì

```
ONE_Data_Platform/
├─ README.md                ← file này
├─ exports/                 file Excel đã xuất cho kinh doanh
├─ elton_clone_spec/        đặc tả chụp lại từ Elton (connection, data source, API, ảnh màn hình) – để tham chiếu
└─ eltonclone/              mã nguồn
   ├─ backend/              API FastAPI + worker chạy job + các connector lấy dữ liệu
   ├─ frontend/             giao diện web Next.js + Ant Design
   ├─ airflow/              Airflow (chạy trong WSL) để bấm chạy và xem lịch sử các connection
   ├─ sql/                  SQL báo cáo trên BigQuery + tài liệu từng bảng (sql/docs)
   └─ tools/                script dựng danh mục loại connector
```

**Gói này có đầy đủ cấu hình và dữ liệu đang chạy** (bàn giao nội bộ):

| Thứ | Là gì |
|---|---|
| `eltonclone/backend/.env`, `eltonclone/airflow/.env`, `eltonclone/frontend/.env.local` | Cấu hình thật: app secret (TikTok, Shopee, Facebook…), `FERNET_KEY`, `JWT_SECRET`, tài khoản dịch vụ Airflow |
| `eltonclone/backend/eltonclone.db` | DB của app: người dùng, data source (token đã mã hóa, kể cả key service account BigQuery), connection, lịch, lịch sử chạy |
| `exports/` | Các file Excel đã xuất cho kinh doanh (đơn hàng, tồn kho) |
| `.venv313`, `node_modules` | Môi trường đã cài trên máy cũ. Sang máy khác nên cài lại (venv Windows gắn đường dẫn Python của máy cũ) |

> `eltonclone.db` và `backend/.env` phải **đi cùng nhau**: token trong DB được mã hóa bằng `FERNET_KEY` trong `.env`. Đổi `FERNET_KEY` thì mọi token không giải mã được, phải authorize lại từng nguồn.
> Gói chứa secret thật, nên lưu ở chỗ chỉ người phụ trách truy cập được.

---

## 2. Kiến trúc

```
 Nguồn (TikTok Shop, Shopee, Pancake POS/Chat, Vietful, Facebook Ads, TikTok Ads, Postgres)
        │  API / OAuth
        ▼
 backend/app/runner/*  ← worker (python -m app.worker) lấy job từ hàng đợi, chạy theo lịch hoặc khi bấm Run
        │  nạp thẳng (không staging, không GCS)
        ▼
 BigQuery project  crypto-arcade-453509-i8
   ├─ <shop>_tiktok_shop_dwh, <shop>_shopee_dwh, …     bảng thô theo từng shop/tài khoản
   ├─ dtm.t1_* / t2_* / t3_*                          làm sạch, gộp shop  (Dataform repo dataform_one)
   └─ dtm.temp_data_*                                 bảng báo cáo (SQL trong eltonclone/sql, hiện chạy trên Elton)
        │
        ▼
 Báo cáo (Power BI / Looker), bot n8n gửi báo cáo hằng ngày, reverse ETL sang Postgres
```

- **App (backend + frontend)**: quản lý Data Source (nguồn + token), Destination (BigQuery), Connection (nguồn → đích, bảng nào, lịch chạy), xem log từng lần chạy. API giống Elton: `/api/v1/...`, trả về `{data, message, success}`.
- **Worker**: chạy job song song (`WORKER_CONCURRENCY`, mặc định 8), tối đa 2 job cùng lúc trên một nguồn (`MAX_RUNS_PER_SOURCE`) để tránh bị giới hạn API, tự retry, có heartbeat. Scheduler chạy kèm worker.
- **Airflow** (tùy chọn): mỗi connection là một DAG không có lịch, để bấm chạy tay. `one_history_sync.py` chép lịch sử các lần chạy trong app sang Airflow. Lịch chạy thật vẫn đặt trong app.
- **Dataform** (repo GCP `dataform_one`, git `github.com/dataone-stack/dataform-one`, nhánh `main`): dựng các bảng `dtm.t1_*`, `t2_*`, `t3_*`. Lịch `15 7,11,15,19 * * *` (giờ VN). Không nằm trong gói này. `sql/dataform/` chỉ có vài file sửa đề xuất.

### Connector đã làm (`backend/app/runner/`)

| Connector | File | Ghi chú |
|---|---|---|
| TikTok Shop | `tiktok_shop.py`, `oauth/tiktok_shop.py` | Mỗi shop một app Partner Center (app riêng chỉ authorize được shop của mình). App key/secret/service id lưu theo data source. Đơn, trả hàng, statement/quyết toán, withdraw, affiliate… |
| Shopee | `shopee.py`, `oauth/shopee.py` | Partner ID/Key theo data source hoặc `.env`. Refresh token chỉ dùng được một lần (lưu lại sau mỗi lần refresh, sống 30 ngày). **Chưa chạy thử thật.** |
| Pancake POS | `pancake_pos.py` | Nhiều shop, cột `name_shop` |
| Pancake Chat | `pancake_chat.py` | User Access Token. Page token lấy từ GET /pages. **Không regenerate token** (sẽ làm hỏng token bên khác đang dùng) |
| Vietful (kho) | `vietful.py` | Nhiều tài khoản, `name_account`, `partner_id`. API `ext-api.vnfai.com` |
| Facebook Ads | `facebook_ads.py`, `oauth/facebook.py` | OAuth, token khoảng 2 tháng |
| TikTok Ads | `tiktok_ads.py`, `oauth/tiktok_ads.py` | BASIC + GMV Max. **Chưa chạy thử thật** (chưa có app TikTok for Business) |
| Postgres → BigQuery | `rdbms.py` | |
| Nạp BigQuery | `bigquery_load.py` | Xóa/merge theo `_account_id`, nên nhiều shop dùng chung một dataset an toàn |

---

## 3. Cài đặt và chạy (máy Windows)

Yêu cầu: Python 3.13, Node 20+ (đang dùng Node 24), quyền truy cập BigQuery project `crypto-arcade-453509-i8`.

### Backend

```bash
cd eltonclone/backend
python -m venv .venv313
.venv313/Scripts/pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env              # rồi điền giá trị (xem mục 4)

# Lần đầu, nếu KHÔNG có eltonclone.db bàn giao: tạo bảng, seed loại connector, tạo tài khoản admin
.venv313/Scripts/python -m app.seed --email <email-admin> --password <mật-khẩu-mạnh>

.venv313/Scripts/python -m uvicorn app.main:app --port 8000     # API, tài liệu ở http://localhost:8000/docs
.venv313/Scripts/python -m app.worker                            # worker + scheduler (cửa sổ riêng)
.venv313/Scripts/python -m pytest -q tests                       # test
```

Mặc định DB là SQLite `backend/eltonclone.db`. Production nên dùng Postgres: `DATABASE_URL=postgresql+psycopg2://...`.

### Frontend

```bash
cd eltonclone/frontend
npm install
cp .env.local.example .env.local      # NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1
npm run dev                           # http://localhost:3000
```

### Airflow (tùy chọn)

Xem `eltonclone/airflow/README.md`. Cần WSL Ubuntu 24.04. Cài bằng `setup_windows.ps1` (chạy với quyền admin), rồi `setup_wsl.sh`, rồi `start_airflow.sh`. Airflow chạy ở http://localhost:8080. Điền `airflow/.env` (tài khoản dịch vụ của app ONE).

---

## 4. Biến cấu hình (`backend/.env`)

| Biến | Dùng cho |
|---|---|
| `DATABASE_URL` | DB của app (mặc định SQLite) |
| `JWT_SECRET` | Ký token đăng nhập. **Bắt buộc đổi** khi chạy thật |
| `FERNET_KEY` | Mã hóa secret/token trong DB. **Mất key này thì mất toàn bộ token** |
| `API_PUBLIC_URL`, `FRONTEND_URL`, `CORS_ORIGINS` | Địa chỉ API và giao diện (đổi khi deploy) |
| `TIKTOK_SHOP_APP_KEY/SECRET/SERVICE_ID` | App TikTok Shop mặc định (có thể đặt riêng trên từng data source) |
| `SHOPEE_PARTNER_ID/KEY` | App Shopee Open Platform |
| `FACEBOOK_APP_ID/SECRET`, `FACEBOOK_LOGIN_CONFIG_ID` | App Meta cho Facebook Ads |
| `TIKTOK_ADS_APP_ID/SECRET` | App TikTok for Business |
| `WORKER_CONCURRENCY`, `MAX_RUNS_PER_SOURCE`, `RETRY_DELAY_MINUTES`, `HEARTBEAT_TIMEOUT_SECONDS` | Tinh chỉnh worker |
| `AIRFLOW_URL/USER/PASSWORD` | Bật tích hợp Airflow (để trống = tắt) |

Redirect URL OAuth hiện là `http://localhost:8000/api/v1/oauth/callback/<loại>` (`tiktok_shop`, `tiktok_ads`, `facebook_ads`, `shopee`). Khi deploy phải đổi sang domain https và cập nhật trong từng app đối tác.

---

## 5. SQL báo cáo (`eltonclone/sql`)

Mỗi file là một câu SELECT chạy trên BigQuery. Hiện được dán vào Elton để tạo bảng `dtm.temp_data_*`, hoặc dán vào Dataform. Tài liệu từng bảng (cột, khóa, quan hệ, lưu ý) ở **`sql/docs/<tên>.md`**.

| File | Bảng | Mỗi dòng là |
|---|---|---|
| `tiktok_order.sql` | Đơn TikTok Shop | 1 SKU trong 1 đơn |
| `tiktok_income.sql` | Quyết toán TikTok (income) | 1 giao dịch quyết toán |
| `tiktok_withdraw.sql` | Rút tiền / Earnings TikTok | 1 giao dịch ví |
| `tiktok_income_withdraw.sql` | Khớp income với cục "Quyết toán đơn hàng" bên withdraw | 1 dòng income + withdraw khớp |
| `tiktok_affiliate.sql` | Đơn affiliate (KOC/KOL) + hoa hồng | 1 SKU trong 1 đơn affiliate |
| `shopee_order.sql`, `shopee_income.sql`, `shopee_withdraw.sql` | Tương tự cho Shopee | |
| `pancake_order.sql` / `pancake_order_line.sql` | Đơn Pancake POS (không gồm đơn sàn) | 1 đơn / 1 sản phẩm |
| `sandbox_order.sql` / `sandbox_order_line.sql` | Đơn Pushsale Max Eagle (không gồm đơn sàn), có cột tính hoa hồng | 1 đơn / 1 sản phẩm |
| `foxia_order.sql` / `foxia_order_line.sql` | Đơn CRM Foxia (không gồm đơn sàn), có Vietful + SuperShip | 1 đơn / 1 sản phẩm |
| `ton_kho_thoi_trang.sql` | Tồn kho thời trang | |
| `n8n_bot_*.sql`, `n8n/*.json` | Bot n8n báo cáo ngày, quảng cáo theo kênh | |
| `_archive_*` | Bản cũ trước khi sửa, giữ để đối chiếu | |

**Quy ước chung của các SQL:**
- Mỗi bảng có cột khóa (`ma_don`, `ma_dong`) không trùng.
- Thời gian là `TIMESTAMP` mang **giờ Việt Nam** (nhãn UTC, không cộng 7h). Không dùng `DATETIME`/`BOOL`, vì reverse ETL BigQuery → Postgres của Elton không map được (lỗi `KeyError: 'DATETIME'`). Cờ dùng `INT` 0/1.
- Brand lấy từ `dtm.t1_bang_gia_san_pham` theo mã SKU, lấy bản giá mới nhất của mỗi SKU (bảng giá có SKU trùng dòng, không lọc sẽ nhân đôi doanh số).
- Đơn bán trực tiếp = **Pancake + Sandbox (Pushsale) + Foxia**. Ba nguồn không trùng nhau. Đơn sàn xem ở `tiktok_order` / `shopee_order`. Foxia và Pancake có kéo đơn sàn về, nhưng SQL đã bỏ ra.

**Nối giữa các hệ thống:**
- Pancake → Vietful: `partner_or_code = '<shop_id>_<mã đơn>'` (phiếu cũ: `ref_code` + brand).
- Foxia → Vietful: `foxia_order_shipments.name` = `or_code`.
- Vietful → SuperShip: `tracking_code` = phần sau dấu chấm của `shipping_reconciliation_detail.ma_don_van_chuyen`.
- TikTok income ↔ withdraw: không có mã chung. Khớp theo shop + tổng tiền một kỳ quyết toán = số tiền Earnings, lệch ngày ±1.

---

## 6. Việc đang dở / cần biết

1. **Lịch chạy bảng `temp_data_income_tiktok`** (Elton) đang ở 07:30, sớm hơn lúc dữ liệu quyết toán ngày hôm trước về. Có ngày bị thiếu một ngày. Nên dời sang sau lần chạy Dataform 15:15 hoặc 19:15, hoặc cho `tiktok_income_withdraw.sql` đọc thẳng bảng Dataform.
2. **Dữ liệu Pushsale (`sandbox_maxeagle_dwh`) dừng ở 05/11/2026.** Cần kiểm tra crawler.
3. **Bảng Dataform `t2_sandbox_sale_toa`** nhân đôi dòng sản phẩm ở khoảng 560 đơn năm 2025 (bảng giá trùng SKU). `sandbox_order.sql` đã tính đúng.
4. Foxia chưa có mã nhân viên cho marketer/sale, và không có nguồn/kênh trên đơn.
5. Bảng giá: `BE-CBO-0237` đang ghi là Mâm Xôi (thực tế là Chanh Tây). `Dr Diva` và `DR Diva` bị viết hai kiểu.
6. Connector **Shopee** và **TikTok Ads** đã viết xong nhưng chưa chạy thử với app thật.
7. Chưa deploy. App đang chạy trên máy cá nhân (localhost). Khi deploy cần: Postgres, domain https, đổi redirect URL OAuth, chạy worker như service.
8. Trên app (README cũ trong `eltonclone/README.md` có phần "Chưa có" đã lỗi thời): Airflow và các connector chính đã làm xong.

## 7. Nguyên tắc vận hành nên giữ

- **Không tự bấm chạy** connection, DAG, flow n8n hay Dataform khi chưa thống nhất với người phụ trách dữ liệu. Không tự bật lịch.
- Trước khi khởi động lại worker, kiểm tra không còn run nào đang chạy hoặc đang chờ (tắt ngang thì run bị fail).
- **Không ghi vào dataset BigQuery do hệ thống khác tạo** (ví dụ dataset `*_dwh` của Elton, `dtm` do Dataform quản lý). Chỉ đọc.
- Không regenerate token Pancake. Không bấm "Reset Secret" app TikTok (sẽ làm hỏng các kết nối đang dùng).
- Secret chỉ để trong `.env` hoặc trong DB (đã mã hóa). API không bao giờ trả secret về, giao diện hiện `**********`.
