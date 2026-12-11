Danh sách đơn hàng Shopee

- Giống file **Order.all.\*.xlsx** xuất từ Seller Centre › Quản lý đơn hàng › Tất cả › Xuất.
- **1 dòng = 1 sản phẩm (item + phân loại) trong 1 đơn.** Đơn có 3 sản phẩm khác nhau thì có 3 dòng. Thông tin chung của đơn (trạng thái, phí ship, người mua…) lặp lại ở mỗi dòng, như file sàn.
- Có **mọi trạng thái đơn**: chờ thanh toán, chờ lấy hàng, đang giao, hoàn thành, hủy, trả hàng.
- Thời gian theo **giờ Việt Nam**.
- SQL: [`shopee_order.sql`](../shopee_order.sql). Nguồn Dataform t1: `t1_shopee_shop_order_detail_total` (đơn), `t1_shopee_shop_fee_total` (phí, voucher), `t1_shopee_shop_order_retrurn_total` (trả hàng).

## Khóa

`ma_dong` = `shop_id|ma_don_hang|item_id|model_id|vị trí`. Mỗi dòng có một khóa riêng, không trùng.

## Các cột

✅ giống file sàn · ⚠️ có nhưng khác một chút · ❌ chưa có (API Shopee không trả)

| # | Cột | Ý nghĩa | |
|---|---|---|---|
| 1 | `ma_don_hang` | Mã đơn hàng | ✅ |
| 2 | `ma_kien_hang` | Mã kiện hàng | ⚠️ API trả mã dạng `OFG…`, khác mã số trong file sàn |
| 3 | `ngay_dat_hang` | Thời gian đặt đơn | ✅ |
| 4 | `trang_thai_don_hang` | Chờ thanh toán / Chờ lấy hàng / Đang giao / Đã giao / Hoàn thành / Đã hủy / Đang hủy / Trả hàng/Hoàn tiền | ✅ |
| 5 | `san_pham_ban_chay` | Luôn `N` | ⚠️ API không có, để như file sàn |
| 6 | `ly_do_huy` | Ai hủy + lý do (chỉ đơn đã hủy), ví dụ "Hủy bởi người mua lí do là: Không muốn mua nữa" | ✅ |
| 7 | `nhan_xet_tu_nguoi_mua` | Lời nhắn của khách | ✅ |
| 8 | `ma_van_don` | Mã vận đơn | ❌ cần API tracking number |
| 9 | `don_vi_van_chuyen` | Đơn vị vận chuyển (SPX, GHN…) | ✅ |
| 10 | `phuong_thuc_giao_hang` | "Sắp xếp lấy hàng" | ⚠️ suy ra, chưa phân biệt được gửi tại bưu cục |
| 11 | `loai_don_hang` | Loại đơn | ❌ |
| 12 | `ngay_giao_hang_du_kien` | Hạn shop phải giao cho ĐVVC | ✅ |
| 13 | `ngay_gui_hang` | Ngày ĐVVC lấy hàng (giờ luôn 16:00 như file sàn) | ✅ |
| 14 | `thoi_gian_giao_hang` | Lúc ĐVVC lấy hàng xong | ✅ |
| 15 | `trang_thai_tra_hang_hoan_tien` | Đã yêu cầu / Đang xử lý / Đã chấp nhận / Đã đóng | ✅ |
| 16 | `sku_san_pham` | SKU sản phẩm (shop tự đặt) | ✅ |
| 17 | `ten_san_pham` | Tên sản phẩm | ✅ |
| 18 | `can_nang_san_pham` | Cân nặng × số lượng của dòng | ✅ |
| 19 | `tong_can_nang` | Tổng cân nặng cả đơn | ✅ |
| 20 | `sku_phan_loai_hang` | SKU phân loại (màu, size…) | ✅ |
| 21 | `ten_phan_loai_hang` | Tên phân loại | ✅ |
| 22 | `gia_goc` | Giá gốc 1 sản phẩm | ✅ |
| 23 | `nguoi_ban_tro_gia` | Shop giảm giá cho dòng này = (giá gốc − giá ưu đãi) × số lượng | ✅ |
| 24 | `duoc_shopee_tro_gia` | Shopee trợ giá | ⚠️ lệch ở một số đơn |
| 25 | `tong_so_tien_nguoi_ban_tro_gia` | Giống cột 23 | ✅ |
| 26 | `gia_uu_dai` | Giá bán sau giảm của 1 sản phẩm | ⚠️ lệch ở một số đơn |
| 27 | `so_luong` | Số lượng mua | ✅ |
| 28 | `so_luong_san_pham_hoan_tra` | Số lượng bị trả lại | ✅ |
| 29 | `tong_so_tien_nguoi_mua_thanh_toan_sp` | Tiền hàng của dòng = giá ưu đãi × số lượng | ✅ |
| 30 | `tong_gia_tri_don_hang` | Giá trị đơn = tiền khách trả − phí ship khách trả | ✅ |
| 31 | `ma_giam_gia_cua_shop` | Voucher của shop | ✅ |
| 32 | `hoan_xu` | Hoàn xu do shop chịu | ✅ |
| 33 | `ma_giam_gia_cua_shopee` | Voucher của Shopee (cả đơn) | ✅ |
| 34 | `chi_tieu_combo_khuyen_mai` | Luôn `N` | ⚠️ |
| 35–36 | `giam_gia_tu_combo_shopee`, `giam_gia_tu_combo_cua_shop` | Giảm giá combo (để 0) | ❌ |
| 37 | `shopee_xu_duoc_hoan` | Số xu khách dùng | ✅ |
| 38 | `so_tien_giam_the_ghi_no` | Giảm khi thanh toán bằng thẻ | ✅ |
| 39–40 | `trade_in_discount`, `trade_in_bonus` | Thu cũ đổi mới (để 0) | ❌ |
| 41 | `phi_van_chuyen_du_kien` | Phí ship dự kiến | ✅ |
| 42 | `trade_in_bonus_by_seller` | Thu cũ đổi mới do shop chịu | ✅ |
| 43 | `phi_van_chuyen_nguoi_mua_tra` | Phí ship khách trả | ✅ |
| 44 | `phi_van_chuyen_shopee_tai_tro_du_kien` | Phí ship Shopee tài trợ (dự kiến) | ✅ |
| 45 | `phi_van_chuyen_tra_hang` | Phí ship trả hàng | ✅ |
| 46 | `tong_so_tien_nguoi_mua_thanh_toan` | **Tổng tiền khách trả cho cả đơn** (đơn hủy = 0) | ✅ |
| 47 | `thoi_gian_hoan_thanh_don_hang` | Lúc đơn hoàn thành | ⚠️ lấy lần cập nhật cuối của đơn đã hoàn thành |
| 48 | `thoi_gian_don_hang_duoc_thanh_toan` | Lúc khách thanh toán | ⚠️ đúng với đơn trả trước; đơn COD file sàn dùng mốc khác |
| 49 | `phuong_thuc_thanh_toan` | COD, ví ShopeePay, thẻ, QR… | ✅ |
| 50 | `phi_co_dinh` | Phí cố định (hoa hồng sàn) | ✅ |
| 51 | `phi_dich_vu` | Phí dịch vụ | ✅ |
| 52 | `phi_xu_ly_giao_dich` | Phí thanh toán | ✅ |
| 53 | `tien_ky_quy` | Tiền ký quỹ (để 0) | ⚠️ |
| 54 | `nguoi_mua` | Tên tài khoản khách | ✅ |
| 55–60 | `ten_nguoi_nhan`, `so_dien_thoai`, `tinh_thanh_pho`, `tp_quan_huyen`, `quan`, `dia_chi_nhan_hang` | Người nhận, số điện thoại, địa chỉ | ⚠️ Shopee che bằng `****` khi đơn đã xong; chỉ có dữ liệu thật khi đơn còn đang xử lý |
| 61 | `quoc_gia` | Luôn `VN` | ✅ |
| 62 | `ghi_chu` | Ghi chú của shop | ✅ |

### Cột thêm (file sàn không có)

| Cột | Ý nghĩa |
|---|---|
| `brand` | Brand của **sản phẩm**, lấy từ bảng giá `dtm.t1_bang_gia_san_pham` theo SKU phân loại (trống thì dùng SKU sản phẩm). Trống nếu SKU chưa có trong bảng giá |
| `shop`, `shop_id` | Tên shop, mã shop Shopee |
| `trang_thai_goc` | Trạng thái gốc của API (COMPLETED, CANCELLED…) |
| `ma_dong` | Khóa của dòng |

## Lưu ý khi dùng

- **Đếm số đơn** thì dùng `COUNT(DISTINCT ma_don_hang)`, không đếm số dòng.
- **Tiền hàng** thì cộng cột 29 `tong_so_tien_nguoi_mua_thanh_toan_sp`.
- Các cột của **cả đơn** (19, 30–33, 41–46, 50–53) lặp lại trên mỗi dòng sản phẩm. Đừng `SUM` thẳng: lấy 1 dòng mỗi đơn rồi mới cộng.
- Đơn chưa quyết toán hoặc đã hủy thì các cột phí bằng 0 (giống file sàn).
- Trạng thái đơn là trạng thái **lần cuối Elton lấy về**. Đơn cũ có thể đã đổi trạng thái trên Seller Centre mà bảng chưa cập nhật.
- Phí trong bảng này là **dự kiến lúc đặt đơn**. Số tiền thật Shopee trả cho shop xem ở `shopee_income`.

## Quan hệ với các bảng khác

```
shopee_order ──(ma_don_hang)──► shopee_income ──(ma_don_hang)──► shopee_withdraw
  đơn khách đặt                 tiền Shopee trả về ví             tiền vào/ra Số dư TK Shopee
```

- **Order → Income:** `shopee_order.ma_don_hang` = `shopee_income.ma_don_hang`, lấy dòng `don_hang_san_pham = 'Order'` (1 dòng mỗi đơn).
  - Đơn chưa về ví (chưa giao xong, đã hủy) thì **chưa có** dòng income.
  - Join với dòng `Order` của income để không bị nhân số tiền.
- **Order → Withdraw:** `shopee_order.ma_don_hang` = `shopee_withdraw.ma_don_hang` (dòng "Doanh Thu Đơn Hàng" và các dòng điều chỉnh có gắn đơn).
- Cả 3 bảng đều có `shop_id` để lọc theo shop.
