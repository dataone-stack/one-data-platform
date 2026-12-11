# Sản phẩm trong đơn Foxia (order line)

## Mô tả

- Mỗi dòng là **một sản phẩm trong một đơn** Foxia.
- Cùng phạm vi với `foxia_order`: **không có đơn sàn**.
- Dòng **"Chiết khấu"** (giá âm) của Foxia không phải sản phẩm, nên không có dòng riêng. Số tiền này được **chia vào các dòng sản phẩm** theo tỷ lệ tiền (`chiet_khau_don_phan_bo`).
- Thông tin chung của đơn (khách, giao hàng, đối soát, cờ hoa hồng…) nằm ở **`foxia_order`**. Bảng này giữ thêm giai đoạn, ngày tạo, ngày xác nhận, team, marketer, sale để lọc nhanh.
- Thời gian theo **giờ Việt Nam**.

## Quan hệ với các bảng khác

```
foxia_order ──(ma_don)──► foxia_order_line ──(sku = ma_sku)──► t1_bang_gia_san_pham
```

- **Order line → Order:** `foxia_order_line.ma_don` = `foxia_order.ma_don`. Mọi dòng đều có đơn tương ứng.
- **Order line → Bảng giá:** `sku` (mã trong `[...]` ở đầu tên sản phẩm Foxia) = `dtm.t1_bang_gia_san_pham.ma_sku`.

## Khóa

`ma_dong` = id dòng Foxia. Mỗi dòng có một khóa riêng.

## Các cột

| Cột | Ý nghĩa |
|---|---|
| `ma_don_hang` | Mã đơn Foxia (S#####) |
| `giai_doan` | Giai đoạn của đơn |
| `thoi_gian_tao`, `ngay_xac_nhan` | Lúc tạo, lúc xác nhận đơn |
| `team`, `marketer`, `sale` | Nhân sự của đơn |
| `stt_san_pham` | Thứ tự sản phẩm trong đơn |
| `sku` | Mã SKU (ví dụ `BE-CBO-0229`, `DV-CRM-0019`). Một số đơn dùng mã sản phẩm sàn dạng số |
| `ten_san_pham` | Tên sản phẩm trên Foxia (đã bỏ phần `[mã]`) |
| `san_pham_bang_gia` | Tên sản phẩm theo bảng giá |
| `so_luong`, `don_gia` | Số lượng, đơn giá |
| `thanh_tien` | Số lượng × đơn giá |
| `phan_tram_giam` | % giảm giá của dòng |
| `giam_gia_san_pham` | Tiền giảm của riêng dòng này |
| `chiet_khau_don_phan_bo` | Phần chiết khấu trên đơn chia cho dòng này |
| **`doanh_so`** | **Tiền hàng sau mọi giảm giá** |
| `la_hang_tang` | `1` = hàng tặng (giá 0) |
| `la_khuyen_mai`, `chuong_trinh_khuyen_mai` | Dòng do chương trình khuyến mãi tạo ra |
| `brand` | Brand của sản phẩm theo bảng giá |
| `ma_don` | Nối sang `foxia_order` |
| `ma_dong` | Khóa của dòng |

## Lưu ý khi dùng

- `SUM(thanh_tien)` các dòng = `foxia_order.tong_tien_hang`. `SUM(doanh_so)` các dòng = `foxia_order.doanh_so` (trừ 1 đơn Lưu nháp S03433).
- Muốn tính doanh số theo sản phẩm hoặc brand cho sale thì nối `foxia_order` để lọc `tinh_doanh_so_sale = 1` hoặc `doanh_so_thuc_nhan > 0`.
- Bảng giá đang ghi `BE-CBO-0237` là Mâm Xôi, trong khi tên trên Foxia là Chanh Tây. Nên sửa bảng giá.
