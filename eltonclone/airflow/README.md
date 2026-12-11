# Airflow cho ONE Data Platform

Giao diện Airflow (http://localhost:8080) để **chạy tay** các connection. Mỗi connection trong app ONE là một DAG
(tên DAG = tên connection, ví dụ `chaching_tiktok_shop_dwh`), có 1 task `run_connection`.

- Bấm **Trigger DAG** → Airflow nhờ app ONE xếp một run (giống nút Run trong app); worker của ONE chạy, log từng bước
  hiện trong log task Airflow. Run lỗi thì task Airflow đỏ.
- **Trigger DAG w/ config** để chọn `mode`: `manual` / `partial_reload` (điền `start_date`, `end_date` dạng YYYY-MM-DD) /
  `full_reload`.
- Dừng task Airflow (Mark failed / Clear khi đang chạy) → run trong ONE cũng bị dừng.
- DAG **không có lịch**: lịch chạy vẫn đặt trong app ONE. Connection mới tạo trong app sẽ hiện ở Airflow sau khoảng 1 phút.

## Lịch sử: run chạy từ app ONE cũng hiện ở Airflow

`one_history_sync.py` (do `start_airflow.sh` bật kèm) cứ 30 giây hỏi app ONE các run **vừa kết thúc** (bấm Run /
Partial / Full Reload trong app, hay chạy theo lịch của app) rồi tạo một DAG run `one_run_<số run>` trong DAG của
connection đó, ngày giờ = lúc run bắt đầu thật. Task chỉ **chép kết quả + log** của run đó (không chạy gì thêm, xong
trong vài giây): run thành công → xanh, lỗi / bị dừng → đỏ, bị bỏ qua (lần trước chưa xong) → hồng (skipped).

- Ghi sau khi run kết thúc, không theo dõi trực tiếp, vì Airflow standalone chỉ chạy 1 task một lúc.
- Thời lượng task trong Airflow là thời gian chép (vài giây); thời gian chạy thật nằm ở dòng đầu log task
  (`started … ended … took …s`).
- Run bấm Trigger từ Airflow thì đã có sẵn trong Airflow, không ghi lại lần nữa.
- Airflow tắt thì run vẫn chạy bình thường; bật lại sẽ tự ghi bù (vị trí đã ghi lưu ở
  `~/airflow-one/home/one_history_cursor.txt`). Ghi lại toàn bộ từ đầu: sửa file đó thành `2026-01-01T00:00:00+00:00`.

## Cài lần đầu

1. Mở PowerShell **Run as administrator** trong thư mục này, chạy `powershell -ExecutionPolicy Bypass -File setup_windows.ps1`
   (cài WSL + Ubuntu 24.04, bật mirrored networking). Khởi động lại máy nếu được hỏi, rồi mở **Ubuntu** từ Start menu
   một lần để tạo user Linux.
2. Trong Ubuntu:
   ```bash
   cd "/mnt/c/Users/data_maxeagle/Desktop/PROJECT ELTON/product/product/eltonclone/airflow"
   bash setup_wsl.sh
   ```

## Mỗi lần dùng

1. Bật app ONE trên Windows (API cổng 8000 + worker).
2. Trong Ubuntu: `bash start_airflow.sh` (giữ cửa sổ mở).
3. Mở http://localhost:8080, đăng nhập `admin`, mật khẩu trong file `~/airflow-one/home/standalone_admin_password.txt`
   (`cat ~/airflow-one/home/standalone_admin_password.txt`).

`.env` chứa tài khoản dịch vụ `airflow@local.dev` của app ONE: không gửi file này cho ai.
