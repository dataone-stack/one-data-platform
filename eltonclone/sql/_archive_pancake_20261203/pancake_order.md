# Đơn hàng Pancake POS

## Mô tả

- Các đơn **tạo trên Pancake POS**: đơn từ Facebook, Ladipage, Webcake, Zalo, website… của tất cả shop Pancake (Chaching, LYB, UME, An Cung…).
- **Không có đơn sàn.** Đơn TikTok Shop, Shopee, Lazada được đồng bộ về Pancake nhưng đã bị bỏ ra; muốn xem đơn sàn thì dùng `tiktok_order`, `shopee_order`.
- Mỗi dòng là **một sản phẩm trong một đơn**. Đơn có 3 sản phẩm thì có 3 dòng; thông tin chung của đơn (trạng thái, khách, địa chỉ…) lặp lại ở mỗi dòng.
- Có đơn ở **mọi trạng thái**: mới, đã gửi hàng, đã nhận, đang hoàn, đã hủy…
- Kèm thông tin **phiếu xuất kho Vietful** của đơn (mã phiếu, trạng thái kho, ngày xuất) và **brand** của từng sản phẩm theo bảng giá.
- Thời gian theo **giờ Việt Nam**.

## Quan hệ với các bảng khác

```
                 pancake_order ──(or_code)──► t1_vietful_xuatkho_total ──(tracking_code)──► shipping_reconciliation_detail
                   đơn tạo trên Pancake          phiếu xuất kho Vietful                       đối soát SuperShip (tiền thu khách, phí)
                        │
                        └──(ma_mau_ma = ma_sku)──► t1_bang_gia_san_pham
                                                     brand, nhóm hàng
```

- **Order → Vietful:** `pancake_order.or_code` = `dtm.t1_vietful_xuatkho_total.or_code`.
  - Mỗi đơn có **0 hoặc 1** phiếu. Đơn chưa đẩy sang kho (mới, chờ xác nhận, hủy sớm) thì chưa có phiếu: `co_phieu_vietful = 0`.
  - Đơn năm 2026 đã gửi đi đều có phiếu. Đơn 2024–2025 thiếu nhiều (nhất là Chaching 2025) vì lúc đó chưa xuất hết qua Vietful.
  - Sản phẩm từng dòng của phiếu: `dtm.t1_vietful_xuat_kho_details` (nối `or_code`).
- **Order → Đối soát SuperShip:** đi qua Vietful. `t1_vietful_xuatkho_total.tracking_code` = phần sau dấu chấm của `shipping_reconciliation_detail.ma_don_van_chuyen`.
  - Dùng để so **COD đơn** với **tiền SuperShip thực thu** (`tien_thu_khach`).
- **Order → Bảng giá:** `ma_mau_ma` = `dtm.t1_bang_gia_san_pham.ma_sku` (đã dùng để lấy cột `brand`).
- **Order và Foxia (`one_crawler_dwh.foxia_orders`):** **không trùng nhau**. Foxia là CRM riêng (chủ yếu UME từ 22/10/2026), đơn Foxia không đi qua Pancake.
  - Tính đơn bán trực tiếp (không qua sàn) thì phải **cộng cả hai bảng**.
- **Order và đơn sàn (`tiktok_order`, `shopee_order`):** không trùng, vì đơn sàn đã bị bỏ khỏi bảng này.

## Khóa

`ma_dong` = `shop_id|ma_don_hang|stt_san_pham`. Mỗi dòng có một khóa riêng, không trùng.

- **Một đơn = (`shop_id`, `ma_don_hang`).** Mã đơn Pancake là số thứ tự riêng của từng shop, hai shop có thể trùng mã → luôn lọc/nối kèm `shop_id`.

## Các cột

✅ có đủ · ⚠️ có nhưng chưa chính xác hẳn · ❌ chưa có (luôn trống)

| # | Cột | Ý nghĩa | |
|---|---|---|---|
| 1 | `stt` | Số thứ tự đơn, đơn mới nhất là 1 | ✅ |
| 2 | `ma_don_hang` | Mã đơn Pancake | ✅ |
| 3 | `ma_van_don` | Mã vận đơn của đơn vị vận chuyển | ✅ |
| 4 | `trang_thai` | Trạng thái đơn: Mới, Đã xác nhận, Đã gửi hàng, Đã nhận, Đang hoàn, Đã hoàn, Đã hủy, Đã xóa… | ✅ |
| 5 | `khach_hang` | Tên khách hàng | ✅ |
| 6 | `so_dien_thoai` | SĐT người nhận | ✅ |
| 7 | `nguoi_nhan` | Tên người nhận | ✅ |
| 8 | `dia_chi` | Địa chỉ đầy đủ | ✅ |
| 9 | `phuong_xa` | Phường/xã | ✅ |
| 10 | `quan_huyen` | Quận/huyện (địa chỉ mới sau sáp nhập thường để trống) | ✅ |
| 11 | `tinh` | Tỉnh/thành phố | ✅ |
| 12 | `nguon_don` | Nguồn và page, ví dụ `Facebook / CHA CHING (390121750858202)` | ✅ |
| 13 | `san_pham` | Tên sản phẩm kèm phân loại, ví dụ `Áo ... / Màu sắc: Đen / Size: L` | ✅ |
| 14 | `ma_san_pham` | Mã sản phẩm Pancake | ✅ |
| 15 | `ma_mau_ma` | Mã mẫu mã = mã SKU (ví dụ `CC-TOP-0035-DEN-L`) | ✅ |
| 16 | `so_luong` | Số lượng | ✅ |
| 17 | `khoi_luong` | Khối lượng 1 sản phẩm (gram) | ✅ |
| 18 | `don_gia` | Giá gốc 1 sản phẩm (hàng tặng = 0) | ✅ |
| 19 | `giam_gia` | **Giảm giá của cả đơn** (giảm từng sản phẩm + giảm trên đơn). Chỉ ở dòng đầu của đơn | ✅ |
| 20 | `ghi_chu_de_in` | Ghi chú in trên phiếu giao | ✅ |
| 21 | `ghi_chu_noi_bo` | Ghi chú nội bộ | ✅ |
| 22 | `kho_hang` | Mã kho Vietful (không phải tên kho Pancake như "ChaChing Total") | ⚠️ |
| 23 | `ma_tuy_chinh_don_hang` | Mã tùy chỉnh (đơn POS trên Pancake cũng để trống) | ❌ |
| 24 | `tra_truoc` | Tiền khách trả trước (đã gồm chuyển khoản). Chỉ ở dòng đầu | ✅ |
| 25 | `chuyen_khoan` | Tiền chuyển khoản — nguồn chỉ có tổng trả trước, xem `tra_truoc` | ❌ |
| 26 | `tien_khach_dua` | Tiền mặt khách đưa | ❌ |
| 27 | `quet_the` | Tiền quẹt thẻ | ❌ |
| 28 | `quoc_gia` | Mã quốc gia (`84`) | ✅ |
| 29 | `dong_bo_snappy` | Đồng bộ Snappy | ❌ |
| 30 | `phi_vc_thu_cua_khach` | Phí vận chuyển thu của khách. Chỉ ở dòng đầu | ✅ (lệch 1 đơn hủy) |
| 31 | `phu_thu` | Phụ thu. Chỉ ở dòng đầu | ✅ |
| 32 | `cod` | **Tiền thu hộ (COD)** = tiền hàng − giảm giá + phí VC + phụ thu − trả trước. Chỉ ở dòng đầu | ✅ |
| 33 | `nhan_vien_xu_ly_san_pham` | Nhân viên xử lý sản phẩm | ✅ |

Đã đối chiếu với file `orders.xlsx` tải từ Pancake (119 đơn POS của Chaching): các cột ✅ khớp 100%.

### Cột thêm

| Cột | Ý nghĩa |
|---|---|
| `stt_san_pham` | Thứ tự sản phẩm trong đơn (1, 2, 3…). Dòng `1` là dòng mang các cột tiền của đơn |
| `thoi_gian_tao` | Lúc tạo đơn |
| `thoi_gian_cap_nhat` | Lần cập nhật đơn gần nhất |
| `don_vi_van_chuyen` | Đơn vị vận chuyển (SuperShip, GHN…) |
| `marketer` | Marketer của đơn |
| `nhan_vien_ban` | Nhân viên bán (sale) |
| `ad_id` | Mã quảng cáo mang về đơn (nếu có) |
| `or_code` | Mã phiếu xuất Vietful, ví dụ `ORCHA…`, `ORUME…` |
| `trang_thai_vietful` | Trạng thái phiếu bên kho: Delivered, Returned, OnReturn, FailDelivery, Cancelled… |
| `ngay_tao_phieu_vietful` | Lúc tạo phiếu xuất |
| `ngay_xuat_kho_vietful` | Lúc hàng rời kho |
| `co_phieu_vietful` | `1` = đơn có phiếu Vietful, `0` = chưa có |
| `brand` | Brand **của sản phẩm** theo bảng giá (đơn của shop Chaching vẫn có thể có dòng Chaching Beauty). Mã không có trong bảng giá → trống |
| `shop_id` | Mã shop Pancake |
| `ma_dong` | Khóa của dòng |

## Lưu ý khi dùng

- **Đếm số đơn** thì dùng `COUNT(DISTINCT CONCAT(shop_id, '|', ma_don_hang))` hoặc đếm dòng `stt_san_pham = 1`, không đếm số dòng.
- **Cột tiền của đơn** (`giam_gia`, `tra_truoc`, `phi_vc_thu_cua_khach`, `phu_thu`, `cod`) chỉ có ở dòng `stt_san_pham = 1`, các dòng sau để trống → `SUM` trực tiếp là đúng, không bị nhân đôi.
- **Doanh số theo sản phẩm/brand** = `don_gia × so_luong` theo từng dòng. Giảm giá chỉ có ở mức đơn, chưa chia về từng sản phẩm.
- **Trạng thái giao/hoàn nên xem `trang_thai_vietful`**: kho là nơi nhận hàng hoàn thật. Có vài trăm đơn hai bên lệch nhau (ví dụ Pancake "Đã hủy" nhưng Vietful "Returned").
- **COD trên Pancake chưa chắc là tiền thực thu.** Muốn biết thực thu thì nối sang đối soát SuperShip (`tien_thu_khach`). Đơn trả hàng thì SuperShip thu 0 là đúng; có vài đơn giao thành công mà SuperShip thu 0, cần kiểm tra riêng.
- **Mã SKU có thể là mã cũ.** Một số đơn Pancake còn mã cũ (ví dụ `CHA-032-M`) trong khi Vietful đã dùng mã mới (`CC-TOP-0009-CTR-M`). Khoảng 0,7% dòng năm 2026 không tìm được brand vì mã không có trong bảng giá.
- **UME từ cuối 10/2026 bán chủ yếu qua Foxia**, nên số đơn UME trong bảng này rất ít — không phải mất dữ liệu.
- Bảng đọc khoảng 4,5 GB mỗi lần chạy; dùng hằng ngày nên lọc theo `thoi_gian_tao` hoặc `brand`.
