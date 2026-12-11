# Sản phẩm trong đơn Pancake POS (order line)

## Mô tả

- Mỗi dòng là **một sản phẩm trong một đơn** tạo trên Pancake POS. Đơn có 3 sản phẩm thì có 3 dòng.
- Cùng phạm vi với `pancake_order`: **không có đơn sàn** (TikTok Shop, Shopee, Lazada), và **đã bỏ đơn trùng Foxia** (cùng SĐT, cùng ngày tạo).
- Thông tin chung của đơn (khách, địa chỉ, tiền ship, COD, Vietful…) nằm ở **`pancake_order`**. Bảng này chỉ giữ thêm `trang_thai` và `thoi_gian_tao` của đơn để lọc nhanh.
- Kèm **brand của từng sản phẩm** theo bảng giá.
- Dùng để: xem bán được sản phẩm gì, số lượng và doanh số theo SKU, theo brand.
- Thời gian theo **giờ Việt Nam**.

## Quan hệ với các bảng khác

```
pancake_order ──(ma_don)──► pancake_order_line ──(ma_mau_ma = ma_sku)──► t1_bang_gia_san_pham
  1 dòng / đơn                1 dòng / sản phẩm                           brand, nhóm hàng
```

- **Order line → Order:** `pancake_order_line.ma_don` = `pancake_order.ma_don`. Mọi dòng đều có đơn tương ứng.
- **Order line → Bảng giá:** `ma_mau_ma` = `dtm.t1_bang_gia_san_pham.ma_sku` (không khớp thì thử `barcode`). Đã dùng để lấy cột `brand`.
- **Order line → Vietful:** đi qua `pancake_order.or_code`. Sản phẩm của phiếu xuất ở `dtm.t1_vietful_xuat_kho_details` (`partnerSKU`) — một số đơn Pancake còn mã SKU cũ trong khi Vietful dùng mã mới.

## Khóa

`ma_dong` = `shop_id|ma_don_hang|stt_san_pham`. Mỗi dòng có một khóa riêng, không trùng.

## Các cột

✅ có đủ · ⚠️ có nhưng chưa chính xác hẳn · ❌ chưa có (luôn trống)

| # | Cột | Ý nghĩa | |
|---|---|---|---|
| 1 | `ma_don_hang` | Mã đơn Pancake | ✅ |
| 2 | `trang_thai` | Trạng thái của đơn (giống `pancake_order.trang_thai`) | ✅ |
| 3 | `thoi_gian_tao` | Lúc tạo đơn | ✅ |
| 4 | `stt_san_pham` | Thứ tự sản phẩm trong đơn (1, 2, 3…) | ✅ |
| 5 | `san_pham` | Tên sản phẩm kèm phân loại, ví dụ `Áo ... / Màu sắc: Đen / Size: L` | ✅ |
| 6 | `ma_san_pham` | Mã sản phẩm Pancake | ✅ |
| 7 | `ma_mau_ma` | Mã mẫu mã = mã SKU (ví dụ `CC-TOP-0035-DEN-L`) | ✅ |
| 8 | `so_luong` | Số lượng | ✅ |
| 9 | `khoi_luong` | Khối lượng 1 sản phẩm (gram) | ✅ |
| 10 | `don_gia` | Giá gốc 1 sản phẩm (hàng tặng = 0) | ✅ |
| 11 | `nhan_vien_xu_ly_san_pham` | Nhân viên xử lý sản phẩm | ✅ |

Đã đối chiếu với file `orders.xlsx` tải từ Pancake (232 dòng sản phẩm của 119 đơn POS Chaching): các cột trên khớp 100%.

### Cột thêm

| Cột | Ý nghĩa |
|---|---|
| `thanh_tien` | Đơn giá × số lượng |
| `giam_gia_san_pham` | Giảm giá của riêng sản phẩm này |
| `thanh_tien_sau_giam` | `thanh_tien` − `giam_gia_san_pham` |
| `so_luong_tra` | Số lượng khách trả lại |
| `la_hang_tang` | `1` = hàng tặng |
| `barcode` | Mã vạch |
| `brand` | Brand **của sản phẩm** theo bảng giá. Mã không có trong bảng giá → trống |
| `shop_id` | Mã shop Pancake |
| `ma_don` | Nối sang `pancake_order` |
| `ma_dong` | Khóa của dòng |

## Lưu ý khi dùng

- **Doanh số theo sản phẩm/brand** = `SUM(thanh_tien_sau_giam)`. Giảm giá trên cả đơn (nếu có, không gắn với sản phẩm nào) chỉ nằm ở `pancake_order.giam_gia`, chưa chia về từng dòng → tổng theo dòng có thể cao hơn tổng đơn một chút.
- `SUM(thanh_tien)` của các dòng = `pancake_order.tong_tien_hang` của đơn.
- **Đơn hủy/xóa vẫn có dòng sản phẩm** → khi tính doanh số nhớ lọc `trang_thai`.
- **Brand của sản phẩm có thể khác shop**: đơn shop Chaching vẫn có dòng Chaching Beauty, đơn LYB có dòng LYB Cosmetics… Khoảng 0,7% dòng năm 2026 không có brand vì mã không có trong bảng giá.
- **Mã SKU có thể là mã cũ** (ví dụ `CHA-032-M`) trong khi Vietful đã dùng mã mới (`CC-TOP-0009-CTR-M`).
