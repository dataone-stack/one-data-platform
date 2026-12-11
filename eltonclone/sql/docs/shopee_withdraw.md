# Tiền vào, ra ví Shopee của shop

## Mô tả

- Giống **sổ phụ của ví Số dư TK Shopee**: mỗi dòng là **một lần tiền vào hoặc ra ví**, gồm:
  - **Doanh Thu Đơn Hàng**: tiền đơn hàng Shopee trả về ví;
  - **Điều chỉnh**: Shopee cộng/trừ thêm (hoàn tiền trả hàng muộn, đền bù…);
  - **Cấn trừ Số dư TK Shopee**: tiền ví bị trừ để trả dịch vụ, ví dụ nạp quảng cáo;
  - **Rút Tiền**: shop rút tiền về ngân hàng;
  - **Giá trị hoàn được ghi nhận**: hoàn tiền từ đơn.
- Dùng để: xem tiền về ví, tiền đã rút về ngân hàng, số dư còn lại.
- Thời gian theo **giờ Việt Nam**.


## Quan hệ với các bảng khác

```
shopee_order ──(ma_don_hang)──► shopee_income ──(ma_don_hang)──► shopee_withdraw
  đơn khách đặt                 tiền Shopee trả về ví             tiền vào/ra Số dư TK Shopee
```

- **Withdraw → Income:** dòng **"Doanh Thu Đơn Hàng"** nối với income theo `shop_id` + `ma_don_hang` (dòng `don_hang_san_pham = 'Order'`). Tổng `so_tien` của các dòng này cho mỗi đơn = `tong_tien_da_thanh_toan` bên income.
- **Withdraw → Order:** các dòng có `ma_don_hang` khác `-` nối thẳng với `shopee_order.ma_don_hang`.
- **Dòng Rút Tiền** rút số dư tích lũy từ nhiều đơn, nên **không nối 1-1 với đơn hay income được**. Shopee không có kỳ quyết toán như TikTok.
- Bảng đối soát vận chuyển `data_shipping_reconcilation_shopee` có `ma_doi_soat` = `withdrawal_id` của lần rút đã nhận tiền đơn đó (trống nếu tiền còn nằm trong ví).

## Khóa

`ma_dong` = mã băm MD5 của shop, thời gian, loại giao dịch, mã đơn, số tiền và số dư sau giao dịch. API không trả mã giao dịch nên phải ghép như vậy. Mỗi dòng có một khóa riêng, không trùng.

## Các cột

✅ có đủ · ⚠️ có nhưng chưa chính xác hẳn

| # | Cột | Ý nghĩa | |
|---|---|---|---|
| 1 | `ngay` | Thời gian giao dịch | ✅ |
| 2 | `loai_giao_dich` | Doanh Thu Đơn Hàng / Điều chỉnh / Cấn trừ Số dư TK Shopee / Rút Tiền / Giá trị hoàn được ghi nhận | ✅ |
| 3 | `chi_tiet` | Mô tả giao dịch | ✅ |
| 4 | `ma_don_hang` | Mã đơn hàng; `-` nếu giao dịch không gắn đơn (rút tiền, nạp quảng cáo…) | ✅ |
| 5 | `dong_tien` | Tiền vào / Tiền ra | ✅ |
| 6 | `so_tien` | Số tiền: **tiền vào là số dương, tiền ra là số âm** | ✅ |
| 7 | `trang_thai` | Giao dịch thành công / Đang xử lý / Giao dịch thất bại | ✅ |
| 8 | `so_du_vi_sau_giao_dich` | Số dư ví ngay sau giao dịch | ✅ |

### Cột thêm

| Cột | Ý nghĩa |
|---|---|
| `shop`, `shop_id` | Tên shop, mã shop. Không có cột `company`, `brand`: brand theo shop không đúng brand sản phẩm, nên đã bỏ |
| `loai_giao_dich_goc` | Loại gốc của API, ví dụ ESCROW_VERIFIED_ADD, WITHDRAWAL_CREATED, ADJUSTMENT_FOR_RR_AFTER_ESCROW_VERIFIED |
| `withdrawal_id` | Mã lệnh rút tiền (dòng Rút Tiền) |
| `ma_yeu_cau_hoan_tien` | Mã yêu cầu trả hàng/hoàn tiền (nếu có) |
| `ma_dong` | Khóa của dòng |

## Lưu ý khi dùng

- **Mỗi lần rút tiền chỉ có 1 dòng.** API trả 2 dòng (tạo lệnh rút trừ tiền, rồi hoàn tất với số tiền 0); bảng chỉ giữ dòng tạo lệnh.
- **Tiền đã rút về ngân hàng** là `SUM(-so_tien)` với `loai_giao_dich = 'Rút Tiền' AND trang_thai = 'Giao dịch thành công'`.
- **Số dư hiện tại** của shop là `so_du_vi_sau_giao_dich` của **dòng mới nhất**. Đừng lấy tổng `so_tien`, vì dữ liệu mỗi shop chỉ có từ một mốc nào đó.
- Dòng **Cấn trừ Số dư TK Shopee** là chi phí trả bằng tiền ví (thường là quảng cáo), không phải tiền rút về.
