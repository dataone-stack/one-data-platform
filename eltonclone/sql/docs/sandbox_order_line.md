# Sản phẩm trong đơn Sandbox / Pushsale Max Eagle (order line)

## Mô tả

- Mỗi dòng là **một sản phẩm trong một đơn** Pushsale của Max Eagle.
- Cùng phạm vi với `sandbox_order`: chỉ đơn đã có mã đơn, đã bỏ đơn xóa và **không có đơn sàn**.
- Thông tin chung của đơn (khách, giao hàng, nhân sự đầy đủ, cờ hoa hồng…) nằm ở **`sandbox_order`**. Bảng này giữ thêm trạng thái đơn, ngày chốt, team, tài khoản marketer và sale để lọc nhanh.
- Dùng để xem bán được sản phẩm gì, doanh số theo SKU, theo brand.
- Tiền tính bằng **VND** (đơn USD đã quy đổi). Thời gian theo **giờ Việt Nam**.

## Quan hệ với các bảng khác

```
sandbox_order ──(ma_don)──► sandbox_order_line ──(sku = ma_sku)──► t1_bang_gia_san_pham
```

- **Order line → Order:** `sandbox_order_line.ma_don` = `sandbox_order.ma_don`. Mọi dòng đều có đơn tương ứng.
- **Order line → Bảng giá:** `sku` = `dtm.t1_bang_gia_san_pham.ma_sku`. Đã dùng để lấy `brand`, `san_pham_bang_gia`.

## Khóa

`ma_dong` = id dòng sản phẩm của Pushsale. Mỗi dòng có một khóa riêng.

## Các cột

| Cột | Ý nghĩa |
|---|---|
| `ma_don_hang`, `ma_don_so` | Mã đơn hiển thị, mã số đơn |
| `trang_thai_don` | Trạng thái đơn (giống `sandbox_order`) |
| `ngay_chot_don` | Lúc chốt đơn |
| `team`, `marketer_tai_khoan`, `sale_tai_khoan` | Team, tài khoản marketer, tài khoản sale |
| `stt_san_pham` | Thứ tự sản phẩm trong đơn |
| `sku` | Mã SKU |
| `ten_san_pham` | Tên sản phẩm trên Pushsale |
| `san_pham_bang_gia` | Tên sản phẩm theo bảng giá |
| `so_luong`, `khoi_luong` | Số lượng, khối lượng (gram) |
| `don_gia` | Đơn giá |
| `thanh_tien` | Số lượng × đơn giá |
| `loai_giam_gia`, `muc_giam_gia` | Giảm theo `%` hay `Số tiền`, và mức giảm |
| `giam_gia_san_pham` | Tiền giảm giá của riêng sản phẩm này |
| `giam_gia_don_phan_bo` | Phần giảm giá trên cả đơn chia cho dòng này (theo tỷ lệ thành tiền) |
| **`doanh_so`** | **Tiền hàng sau mọi giảm giá** = `thanh_tien` − `giam_gia_san_pham` − `giam_gia_don_phan_bo` |
| `la_hang_tang` | `1` = hàng tặng (giá 0) |
| `tien_te_goc` | `VND` / `USD` |
| `brand` | Brand của sản phẩm theo bảng giá |
| `ma_don` | Nối sang `sandbox_order` |
| `ma_dong` | Khóa của dòng |

## Lưu ý khi dùng

- `SUM(doanh_so)` các dòng = `sandbox_order.doanh_so` của đơn (lệch vài đồng do làm tròn). Vì đã chia giảm giá trên đơn về từng dòng, **doanh số theo brand/SKU cộng lại đúng bằng doanh số đơn**.
- Muốn tính doanh số sale theo sản phẩm thì nối `sandbox_order` để lọc `tinh_doanh_so_sale = 1` (hoặc `doanh_so_thuc_nhan > 0`).
- Đơn hủy/hoàn vẫn có dòng sản phẩm. Lọc theo `trang_thai_don` hoặc theo cờ bên `sandbox_order`.
