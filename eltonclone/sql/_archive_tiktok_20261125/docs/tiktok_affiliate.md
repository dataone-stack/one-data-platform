# TikTok affiliate – Đơn hàng liên kết theo dòng sản phẩm (`tiktok_affiliate_order_line_elton_dtm.sql`)

Đơn hàng có từ affiliate (nhà sáng tạo / KOC bán hàng qua video, LIVE, showcase…) của các shop TikTok. Mỗi dòng là 1 sản phẩm (SKU) trong 1 đơn. Lấy toàn bộ lịch sử từ 01/2025.

## Tổng quan

| Mục | Nội dung |
|---|---|
| Nguồn | `dtm.t2_tiktok_affilliate_order_line_toa` |
| Mức chi tiết | 1 dòng = 1 SKU trong 1 đơn affiliate. Dữ liệu cũ không có SKU nên là 1 dòng = 1 sản phẩm, có thể nhiều dòng cùng sản phẩm |
| Khóa chính | **`ma_dong`** (xem bên dưới), duy nhất và không NULL |
| Bỏ trùng | Bỏ các dòng trùng y hệt ở mọi cột (khoảng 26.6k dòng, gần như toàn bộ ở dữ liệu cũ). Bỏ đi thì tổng doanh thu không đổi |
| Tiền tệ | VND (toàn bộ) |
| Thời gian | Giờ VN. Kiểu TIMESTAMP nên mang nhãn UTC, nhưng giá trị đã là giờ VN: **không cộng thêm 7 tiếng** |
| Tên cột | Chữ thường, không dấu, nối bằng `_`, để đẩy sang Postgres được |

### Hai giai đoạn dữ liệu

| Giai đoạn | Số dòng gốc | Đặc điểm |
|---|---:|---|
| 01/2025 → 03/2026 (dữ liệu cũ) | ~277k | **Không có** `id_sku`, `sku_nguoi_ban`, `trang_thai_don_hang` (NULL) |
| 12/2025 → nay (dữ liệu mới) | ~91k | Đủ cột |

Không có đơn nào nằm ở cả hai giai đoạn.

## Khóa chính `ma_dong`

`ma_dong` = `id_don_hang` | `id_sku` | số thứ tự. Với dữ liệu cũ, phần `id_sku` được thay bằng `p` + `id_san_pham`.

- Dữ liệu mới: `id_don_hang` + `id_sku` đã duy nhất, nên số thứ tự luôn là `1`. Ví dụ: `5771234567890|1729876543210|1`.
- Dữ liệu cũ: cùng đơn và cùng sản phẩm có thể có nhiều biến thể (khác số lượng hoặc hoa hồng), đánh số `1`, `2`, `3`… Ví dụ: `5771234567890|p1729000000001|2`.
- Kết quả kiểm tra: 341,783 dòng, 341,783 khóa khác nhau.

## Danh sách cột

| Cột | Kiểu | Ý nghĩa | Nguồn / ghi chú |
|---|---|---|---|
| `ma_dong` | STRING | **KHÓA CHÍNH** của dòng | xem trên |
| `id_don_hang` | STRING | ID đơn hàng TikTok | `id_don_hang` |
| `id_san_pham` | STRING | ID sản phẩm | `id_san_pham` |
| `ten_san_pham` | STRING | Tên sản phẩm | `ten_san_pham` |
| `id_sku` | STRING | ID SKU (biến thể) | NULL ở dữ liệu cũ |
| `ten_sku` | STRING | Tên SKU | luôn `'-'` (nguồn không có) |
| `sku_nguoi_ban` | STRING | Mã SKU người bán tự đặt | NULL ở dữ liệu cũ |
| `gia` | INTEGER | Đơn giá sản phẩm (VND) | `gia` |
| `payment_amount` | INTEGER | Doanh thu của dòng (VND) | lấy từ cột **`doanh_thu`** của bảng nguồn (không phải cột `payment_amount` gốc) |
| `don_vi_tien_te` | STRING | Đơn vị tiền tệ | luôn `VND` |
| `so_luong` | INTEGER | Số lượng | `so_luong` |
| `da_tra_hang_hoan_tien` | INTEGER | Đã trả hàng / hoàn tiền: `1` = có, `0` = không | `tra_hang_hoan_tien` |
| `phuong_thuc_thanh_toan` | STRING | Phương thức thanh toán của khách (Cash on delivery, MoMo, Credit/debit card, Zalopay, TikTok Shop Balance, VNPAY…) | `phuong_thuc_thanh_toan`; `'-'` nếu không rõ |
| `trang_thai_don_hang` | STRING | Trạng thái hoa hồng của đơn: `SETTLED`, `COMPLETED`, `To-SETTLE`, `PROCESSING`, `AWAITING PAYMENT`, `INELIGIBLE`, `CANCELLED` | NULL ở dữ liệu cũ |
| `ten_nguoi_dung` | STRING | Username nhà sáng tạo (affiliate) | `ten_nguoi_dung` |
| `loai_noi_dung` | STRING | Loại nội dung tạo ra đơn: `VIDEO`, `LIVE`, `SHOWCASE`, `LINKSHARE`, `SHOP`, `UNKNOWN`, `'-'` | `loai_noi_dung` |
| `bai_xoay_vong` | STRING | Bài xoay vòng | luôn `'-'` (nguồn không có) |
| `id_noi_dung` | STRING | ID video / LIVE tạo ra đơn | `id_noi_dung` |
| `commission_model` | STRING | Mô hình hoa hồng | luôn `'-'` (nguồn không có) |
| `ty_le_khau_tru_thue_tncn` | INTEGER | Tỷ lệ khấu trừ thuế TNCN (%) | hiện toàn bộ là 0 |
| `thue_tncn_uoc_tinh` | INTEGER | Thuế TNCN ước tính (VND) | |
| `thue_tncn_thuc_te` | INTEGER | Thuế TNCN thực tế (VND) | |
| `ty_le_hoa_hong_tieu_chuan` | INTEGER | Tỷ lệ hoa hồng tiêu chuẩn (**%**, ví dụ 10 = 10%) | 0–20 |
| `co_so_hoa_hong_uoc_tinh` | INTEGER | Cơ sở tính hoa hồng ước tính (VND) | |
| `thanh_toan_hoa_hong_tieu_chuan_uoc_tinh` | INTEGER | Hoa hồng tiêu chuẩn ước tính (VND) | |
| `co_so_hoa_hong_thuc_te` | INTEGER | Cơ sở tính hoa hồng thực tế (VND) | |
| `thanh_toan_hoa_hong_thuc_te` | INTEGER | Hoa hồng thực tế | luôn `0` (câu SQL đặt cố định). Bảng nguồn có cột `hoa_hong_thuc_te` nếu cần số thật |
| `ty_le_hoa_hong_quang_cao_cua_hang` | INTEGER | Tỷ lệ hoa hồng quảng cáo cửa hàng (**%**) | 0–20 |
| `thanh_toan_hoa_hong_quang_cao_cua_hang_uoc_tinh` | INTEGER | Hoa hồng quảng cáo cửa hàng ước tính (VND) | |
| `thanh_toan_hoa_hong_quang_cao_cua_hang_thuc_te` | INTEGER | Hoa hồng quảng cáo cửa hàng thực tế (VND) | |
| `thuong_dong_chi_tra_cho_nha_sang_tao_uoc_tinh` | INTEGER | Thưởng đồng chi trả cho nhà sáng tạo, ước tính (VND) | |
| `thuong_dong_chi_tra_cho_nha_sang_tao_thuc_te` | INTEGER | Thưởng đồng chi trả cho nhà sáng tạo, thực tế (VND) | |
| `thoi_gian_da_tao` | TIMESTAMP | Thời gian tạo đơn (giờ VN) | đổi từ DATETIME sang TIMESTAMP để đẩy sang Postgres được |
| `thoi_gian_thanh_toan` | TIMESTAMP | Thời gian khách thanh toán (giờ VN) | như trên |
| `thoi_gian_san_sang_van_chuyen` | STRING | Thời gian sẵn sàng vận chuyển | hiện toàn bộ là `'-'` (nguồn không có) |
| `brand` | STRING | Thương hiệu | `brand` |
| `shop_id` | STRING | ID shop TikTok | `shop_id` |
| `shop` | STRING | Tên shop (dạng mã, ví dụ `chaching_brand`) | `shop` |

## Lưu ý khi dùng

- Muốn đếm đơn affiliate thì dùng `COUNT(DISTINCT id_don_hang)`, **không đếm số dòng**, vì một đơn có thể có nhiều SKU.
- Doanh thu affiliate là `SUM(payment_amount)` (lấy từ `doanh_thu` của nguồn).
- Muốn giữ cả các dòng trùng y hệt thì trong SQL thay `FROM src s` bằng ``FROM `dtm.t2_tiktok_affilliate_order_line_toa` s``. Khóa `ma_dong` vẫn duy nhất.
