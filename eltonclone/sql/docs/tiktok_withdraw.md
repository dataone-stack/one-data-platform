# Tiền vào, ra số dư TikTok của shop

## Mô tả

- Giống **sổ phụ của số dư shop trên TikTok**: mỗi dòng là **một lần tiền vào hoặc ra**, gồm 2 loại chính:
  - **Earnings**: TikTok cộng tiền của **một kỳ quyết toán** vào số dư (trên web ghi "Quyết toán đơn hàng");
  - **Withdrawal**: shop **rút tiền về ngân hàng**.
- Dùng để: xem tiền về số dư theo từng kỳ, tiền đã rút về ngân hàng.


## Quan hệ với các bảng khác

```
tiktok_affiliate ──(id_don_hang = order_id)──┐
  đơn do KOC mang về, hoa hồng               ▼
                tiktok_order ──(order_id)──► tiktok_income ──(statement)──► tiktok_withdraw
                  đơn khách đặt              tiền TikTok quyết toán         tiền vào/ra số dư shop
```

**Withdraw → Income:** không có mã chung. **Một dòng Earnings = một kỳ quyết toán (`statement_id`) bên income**, nên nối theo shop, số tiền và ngày. Cách này khớp được khoảng 97% số dòng:

```sql
WITH ky AS (   -- tổng tiền của mỗi kỳ quyết toán
  SELECT shop_id, statement_id,
         ROUND(SUM(tong_so_tien_quyet_toan)) AS tong,
         MIN(thoi_gian_quyet_toan_don_hang)  AS ngay
  FROM tiktok_income
  GROUP BY 1, 2
)
SELECT w.*, ky.statement_id
FROM tiktok_withdraw w
LEFT JOIN ky
  ON ky.shop_id = w.shop_id
 AND ky.tong    = ROUND(w.so_tien)
 AND ky.ngay    = w.thoi_gian_yeu_cau
WHERE w.loai_giao_dich = 'Earnings'
```

- Dòng **Withdrawal** rút số dư tích lũy của nhiều kỳ, nên **không nối 1-1 với income được**.
- **Withdraw và Order:** không nối trực tiếp. Phải đi Withdraw → Income (theo kỳ quyết toán) → Order (theo `order_id`).

## Khóa

`ma_dong` = `shop_id|id_tham_chieu`. Mỗi dòng có một khóa riêng, không trùng.

## Các cột

| # | Cột | Ý nghĩa | |
|---|---|---|---|
| 1 | `loai_giao_dich` | `Earnings` (tiền vào) / `Withdrawal` (rút ra) | ✅ |
| 2 | `id_tham_chieu` | Số tham chiếu trên Seller Center | ✅ |
| 3 | `thoi_gian_yeu_cau` | Ngày phát sinh | ✅ |
| 4 | `so_tien` | Số tiền: **Earnings là số dương, Withdrawal là số âm** | ✅ |
| 5 | `trang_thai` | Transferred (thành công) / Processing (đang xử lý) / Failed (thất bại) | ✅ |
| 6 | `thoi_gian_thanh_cong` | Ngày hoàn tất. API không có, nên lấy bằng ngày yêu cầu | ⚠️ |
| 7 | `tai_khoan_ngan_hang` | Tài khoản ngân hàng nhận tiền | ❌ chưa có |

### Cột thêm

| Cột | Ý nghĩa |
|---|---|
| `shop`, `shop_id` | Tên shop, mã shop. Không có cột `company`, `brand`: brand theo shop không đúng brand sản phẩm, nên đã bỏ |
| `loai_giao_dich_goc` | Loại gốc của API: SETTLE (= Earnings), WITHDRAW (= Withdrawal) |
| `so_tien_goc` | Số tiền API trả, luôn dương |
| `thoi_gian_tao` | Thời gian đầy đủ, có giờ phút (giờ VN) |
| `ma_dong` | Khóa của dòng |
| `bang_nguon` | Dòng này lấy từ bảng Elton nào |

## Lưu ý khi dùng

- **Tiền đã rút về ngân hàng** là `SUM(-so_tien)` với `loai_giao_dich = 'Withdrawal' AND trang_thai = 'Transferred'`.
- **Không dùng tổng `so_tien` làm số dư hiện tại.** Nhiều shop chỉ có dữ liệu từ một mốc nào đó. Ví dụ Chaching Brand chỉ có từ 26/11/2025.
