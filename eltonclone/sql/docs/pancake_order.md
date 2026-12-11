# Đơn hàng Pancake POS (danh sách đơn)

## Mô tả

- Các đơn **tạo trên Pancake POS**: đơn từ Facebook, Ladipage, Webcake, Zalo, website… của tất cả shop Pancake (Chaching, LYB, UME, An Cung…).
- **Không có đơn sàn.** Đơn TikTok Shop, Shopee, Lazada đồng bộ về Pancake đã bị bỏ ra; muốn xem đơn sàn thì dùng `tiktok_order`, `shopee_order`.
- Mỗi dòng là **một đơn**. Sản phẩm trong đơn nằm ở bảng **`pancake_order_line`**.
- Có đơn ở **mọi trạng thái**: mới, đã gửi hàng, đã nhận, đang hoàn, đã hủy… Có cả đơn chưa có sản phẩm (đơn nháp "Mới"/"Đã hủy", `so_dong_san_pham = 0`).
- Kèm **phiếu xuất kho Vietful** của đơn (mã phiếu, trạng thái kho, ngày xuất).
- Thời gian theo **giờ Việt Nam**.

## Quan hệ với các bảng khác

```
pancake_order ──(ma_don)──► pancake_order_line ──(ma_mau_ma = ma_sku)──► t1_bang_gia_san_pham
  1 dòng / đơn                1 dòng / sản phẩm                           brand
      │
      └──(or_code)──► t1_vietful_xuatkho_total ──(tracking_code)──► shipping_reconciliation_detail
                        phiếu xuất kho Vietful                        đối soát SuperShip
```

- **Order → Order line:** `pancake_order.ma_don` = `pancake_order_line.ma_don`. Một đơn có 0, 1 hoặc nhiều dòng sản phẩm.
- **Order → Vietful:** `pancake_order.or_code` = `dtm.t1_vietful_xuatkho_total.or_code`.
  - Mỗi đơn có **0 hoặc 1** phiếu. Đơn chưa đẩy sang kho thì `co_phieu_vietful = 0`.
  - Đơn năm 2026 đã gửi đi đều có phiếu. Đơn 2024–2025 thiếu nhiều (nhất là Chaching 2025).
- **Order → Đối soát SuperShip:** đi qua Vietful. `t1_vietful_xuatkho_total.tracking_code` = phần sau dấu chấm của `shipping_reconciliation_detail.ma_don_van_chuyen`.
- **Order và Foxia (`one_crawler_dwh.foxia_orders`):** **đã bỏ đơn trùng**. Foxia là CRM riêng (chủ yếu UME từ 22/10/2026). Tính đơn bán trực tiếp thì phải **cộng cả hai bảng**.
  - Hai bên không có mã chung (mã phiếu Vietful bên Foxia nằm ở `foxia_order_shipments.name`, không trùng `or_code` nào của Pancake).
  - Đơn Pancake bị coi là trùng khi Foxia có đơn **cùng SĐT người nhận và cùng ngày tạo** (giờ VN). Khi đó đơn đã được hủy bên Pancake và tạo lại bên Foxia, nên chỉ tính bên Foxia.
  - Đến 03/12/2026 có 3 đơn bị loại (đều đã hủy bên Pancake). Khách cũ mua lại ở ngày khác vẫn được giữ.
- **Order và đơn sàn:** không trùng, vì đơn sàn đã bị bỏ khỏi bảng này.

## Khóa

`ma_don` = `shop_id|ma_don_hang`. Mỗi đơn có một khóa riêng, không trùng.

- Mã đơn Pancake là số thứ tự riêng của từng shop, hai shop có thể trùng mã → luôn lọc/nối kèm `shop_id` (hoặc dùng `ma_don`).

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
| 13 | `so_dong_san_pham` | Số dòng sản phẩm của đơn | ✅ |
| 14 | `tong_so_luong` | Tổng số lượng sản phẩm | ✅ |
| 15 | `tong_tien_hang` | Tổng tiền hàng = Σ đơn giá × số lượng | ✅ |
| 16 | `giam_gia` | Giảm giá của cả đơn (giảm từng sản phẩm + giảm trên đơn) | ✅ |
| 17 | `ghi_chu_de_in` | Ghi chú in trên phiếu giao | ✅ |
| 18 | `ghi_chu_noi_bo` | Ghi chú nội bộ | ✅ |
| 19 | `kho_hang` | Mã kho Vietful (không phải tên kho Pancake như "ChaChing Total") | ⚠️ |
| 20 | `ma_tuy_chinh_don_hang` | Mã tùy chỉnh (đơn POS trên Pancake cũng để trống) | ❌ |
| 21 | `tra_truoc` | Tiền khách trả trước (đã gồm chuyển khoản) | ✅ |
| 22 | `chuyen_khoan` | Tiền chuyển khoản — nguồn chỉ có tổng trả trước, xem `tra_truoc` | ❌ |
| 23 | `tien_khach_dua` | Tiền mặt khách đưa | ❌ |
| 24 | `quet_the` | Tiền quẹt thẻ | ❌ |
| 25 | `quoc_gia` | Mã quốc gia (`84`) | ✅ |
| 26 | `dong_bo_snappy` | Đồng bộ Snappy | ❌ |
| 27 | `phi_vc_thu_cua_khach` | Phí vận chuyển thu của khách | ✅ (lệch 1 đơn hủy) |
| 28 | `phu_thu` | Phụ thu | ✅ |
| 29 | `cod` | **Tiền thu hộ (COD)** = tiền hàng − giảm giá + phí VC + phụ thu − trả trước | ✅ |

Đã đối chiếu với file `orders.xlsx` tải từ Pancake (119 đơn POS của Chaching): các cột ✅ khớp 100%.

### Cột thêm

| Cột | Ý nghĩa |
|---|---|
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
| `brand` | Các brand **sản phẩm** trong đơn theo bảng giá, cách nhau `, ` (ví dụ `Chaching, Chaching Beauty`). Doanh số theo brand thì dùng `pancake_order_line` |
| `shop_id` | Mã shop Pancake |
| `ma_don` | Khóa của đơn |

## Lưu ý khi dùng

- **Đếm số đơn** = `COUNT(*)`. Muốn bỏ đơn nháp thì lọc `so_dong_san_pham > 0` hoặc bỏ trạng thái Mới/Đã hủy/Đã xóa.
- **Trạng thái giao/hoàn nên xem `trang_thai_vietful`**: kho là nơi nhận hàng hoàn thật. Có vài trăm đơn hai bên lệch nhau (ví dụ Pancake "Đã hủy" nhưng Vietful "Returned").
- **COD trên Pancake chưa chắc là tiền thực thu.** Muốn biết thực thu thì nối sang đối soát SuperShip (`tien_thu_khach`). Đơn trả hàng thì SuperShip thu 0 là đúng; có vài đơn giao thành công mà SuperShip thu 0, cần kiểm tra riêng.
- **UME từ cuối 10/2026 bán chủ yếu qua Foxia**, nên số đơn UME trong bảng này rất ít — không phải mất dữ liệu.
- Bảng đọc khoảng 4,5 GB mỗi lần chạy; dùng hằng ngày nên lọc theo `thoi_gian_tao` hoặc `shop_id`.
