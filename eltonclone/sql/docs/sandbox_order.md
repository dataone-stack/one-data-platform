# Đơn hàng Sandbox / Pushsale Max Eagle (danh sách đơn)

## Mô tả

- Các đơn của Max Eagle trên CRM **Pushsale** (dữ liệu `sandbox_maxeagle_dwh`): đơn từ Facebook (gần như toàn bộ), một ít Zalo và Web, gồm cả đơn chăm sóc khách cũ.
- **Không có đơn sàn** (TikTok Shop, Shopee, Lazada), giống `pancake_order`. Đã bỏ đơn kéo từ sàn (`ECOMMERCE`, `FROM_API_TIKTOK`, `FROM_API_SHOPEE`) và đơn có nguồn là shop hoặc khách của sàn.
- Mỗi dòng là **một đơn**. Sản phẩm trong đơn nằm ở bảng **`sandbox_order_line`**.
- **Chỉ có đơn đã có mã đơn.** Data/lead chưa thành đơn không có ở đây. Đã bỏ đơn bị xóa (`is_delete`) và đơn trong sheet "Đơn xóa".
- Có sẵn các cột để **xem doanh số và tính hoa hồng**: marketer, sale, quản lý, leader (kèm mã nhân viên), ngày chốt, ngày giao thành công, ngày thanh toán, hoàn hàng.
- Tiền tính bằng **VND**. Đơn bán bằng USD đã được quy đổi.
- Thời gian theo **giờ Việt Nam**.

## Quan hệ với các bảng khác

```
sandbox_order ──(ma_don)──► sandbox_order_line ──(sku = ma_sku)──► t1_bang_gia_san_pham
  1 dòng / đơn                1 dòng / sản phẩm                     brand
      │
      ├──(marketer_ma_nv / sale_ma_nv)──► danh sách nhân sự (t1_marketer_facebook_total, t1_sales_facebook_total)
      └──(ma_don = order_number)──────► pushsale_deliveries_sandbox (lịch sử giao hàng)
```

- **Order → Order line:** `sandbox_order.ma_don` = `sandbox_order_line.ma_don`.
- **Nhân sự:** marketer lấy theo tài khoản marketing và **ngày chốt đơn**. Sale lấy theo tài khoản sale và **ngày sale nhận data**. Cả hai đều theo khoảng thời gian nhân viên dùng tài khoản đó, giống cách Dataform đang làm.
- **Pancake / Foxia:** hệ thống khác, không trùng đơn. Đơn sàn xem ở `tiktok_order`, `shopee_order`.

## Khóa

`ma_don` = mã số đơn Pushsale (`order_number`). Mỗi đơn có một khóa riêng. `ma_don_hang` (mã đơn hiển thị) cũng không trùng.

## Các cột

**Đơn và trạng thái**

| Cột | Ý nghĩa |
|---|---|
| `stt` | Số thứ tự, đơn mới nhất là 1 |
| `ma_don_hang` | Mã đơn hiển thị trên Pushsale |
| `ma_don_so` | Mã số đơn Pushsale |
| `ma_van_don` | Mã vận đơn |
| `trang_thai_don` | Chờ vận đơn, Đã đăng, Đang giao hàng, Đã giao hàng, Đã thanh toán, Không giao được, Đang hoàn, Đã hoàn, Hủy vận đơn… |
| `trang_thai_don_vi_van_chuyen` | Trạng thái mới nhất bên hãng vận chuyển |
| `ket_qua_chot` | `Chốt đơn` hoặc `Chờ chốt đơn` |
| `ket_qua_tac_nghiep` | Kết quả tác nghiệp của telesale |

**Khách hàng và nguồn**

| Cột | Ý nghĩa |
|---|---|
| `khach_hang`, `so_dien_thoai`, `dia_chi`, `phuong_xa`, `quan_huyen`, `tinh`, `quoc_gia` | Thông tin người nhận |
| `loai_khach_hang` | `Khách mới` / `Khách cũ` (khách cũ = đơn tạo từ chăm sóc khách cũ) |
| `nguon_don` | Nguồn trên Pushsale |
| `kenh` | Facebook, Zalo, Web… |
| `nguon_doanh_thu` | `Sandbox` hoặc `Pushsale` |
| `ly_do_tao` | Lý do tạo đơn gốc của Pushsale (SALE, TAKECARE, FROM_LANDING…) |

**Tiền (VND)**

| Cột | Ý nghĩa |
|---|---|
| `so_dong_san_pham`, `tong_so_luong`, `so_dong_hang_tang` | Số dòng sản phẩm, tổng số lượng, số dòng hàng tặng |
| `tong_tien_hang` | Σ số lượng × đơn giá |
| `giam_gia_san_pham` | Giảm giá trên từng sản phẩm |
| `giam_gia_don` | Giảm giá trên cả đơn + khuyến mãi |
| `giam_gia` | Tổng giảm giá |
| **`doanh_so`** | **Tiền hàng sau giảm giá** (không gồm phí ship). Dùng để tính doanh số |
| `phi_vc_thu_khach` | Phí ship thu của khách |
| `tong_tien_don` | Khách phải trả = `doanh_so` + `phi_vc_thu_khach` |
| `tra_truoc` | Tiền khách đặt cọc / chuyển khoản trước |
| `cod` | Tiền thu hộ = `tong_tien_don` − `tra_truoc` |
| `phi_vc_thuc_te` | Phí vận chuyển thực tế công ty trả |
| `tien_te_goc` | `VND` hoặc `USD` (đơn gốc tính bằng USD, đã quy đổi theo tỷ giá) |

**Thời gian (giờ VN)**

| Cột | Ý nghĩa |
|---|---|
| `thoi_gian_tao` | Lúc data/đơn được tạo |
| `ngay_sale_nhan_data` | Lúc sale nhận data |
| `ngay_chot_don` | Lúc chốt đơn |
| `ngay_dang_don` | Lúc đăng đơn sang vận chuyển |
| `ngay_lay_hang` | Lúc hãng vận chuyển lấy hàng |
| `ngay_giao_thanh_cong` | Lúc giao thành công |
| `ngay_thanh_toan` | Lúc đơn chuyển "Đã thanh toán" (tiền COD về) |
| `ngay_hoan` | Lúc hoàn hàng xong |
| `thoi_gian_cap_nhat` | Lần cập nhật đơn gần nhất |

**Vận chuyển, ghi chú**

| Cột | Ý nghĩa |
|---|---|
| `kho`, `don_vi_van_chuyen` | Kho xuất, hãng và dịch vụ vận chuyển |
| `ghi_chu_giao_hang`, `ghi_chu_ke_toan` | Ghi chú |

**Nhân sự (để tính hoa hồng)**

| Cột | Ý nghĩa |
|---|---|
| `team` | Team trên Pushsale |
| `marketer_tai_khoan`, `marketer`, `marketer_ma_nv` | Tài khoản, tên, mã nhân viên marketer. Đơn không có marketer thì về "Admin Đơn Vị" và quản lý của team |
| `marketer_ma_leader`, `marketer_leader` | Leader của marketer |
| `ma_quan_ly`, `quan_ly` | Quản lý |
| `sale_tai_khoan`, `sale`, `sale_ma_nv` | Tài khoản, tên, mã nhân viên sale |
| `sale_ma_leader`, `sale_leader` | Leader của sale |

**Cờ tính doanh số / hoa hồng** (1 = có, 0 = không)

| Cột | Ý nghĩa |
|---|---|
| `tinh_doanh_so_sale` | Đơn đã chốt. Đây là đơn được tính doanh số sale (giống Dataform) |
| `da_giao_thanh_cong` | Đã giao thành công (hoặc đã thanh toán) |
| `da_thanh_toan` | Đã thanh toán (tiền về) |
| `hoan_hang` | Đơn đang hoàn hoặc đã hoàn |
| `doanh_so_thuc_nhan` | `doanh_so` nếu đơn đã giao thành công và không bị hoàn, ngược lại = 0 |

### Cột khác

| Cột | Ý nghĩa |
|---|---|
| `brand` | Các brand sản phẩm trong đơn (theo bảng giá), cách nhau `, ` |
| `ma_don` | Khóa của đơn |

## Lưu ý khi dùng

- **Doanh số chốt** = `SUM(doanh_so)` với `tinh_doanh_so_sale = 1`, theo `ngay_chot_don`. Số đơn theo tháng khớp 100% với bảng Dataform `t2_sandbox_sale_toa` (bảng đó cũng bỏ đơn sàn; bảng này bỏ thêm khoảng 120 đơn có nguồn là shop TikTok/Shopee).
- **Doanh số thực nhận / tính hoa hồng sau giao** = `SUM(doanh_so_thuc_nhan)`, lọc theo `ngay_giao_thanh_cong` hoặc `ngay_thanh_toan` tùy chính sách.
- **Khác với Dataform** (bảng này đúng hơn):
  - Khoảng 560 đơn năm 2025 bên Dataform bị **nhân đôi dòng sản phẩm** (doanh số gấp đôi, dư khoảng 268 triệu), vì bảng giá có SKU trùng dòng.
  - Đơn USD: Dataform quy đổi theo công thức riêng (trừ phí, tỷ giá 25.000), và không quy đổi giảm giá. Bảng này quy đổi toàn bộ theo tỷ giá USD trong `t1_pushsale_currency_rates`.
  - Lệch ±2đ mỗi đơn do làm tròn khi chia giảm giá.
- `total_price` của Pushsale **cộng cả giá trị hàng tặng**, nên không dùng. `tong_tien_hang` tính lại từ dòng sản phẩm.
- Khoảng 10% đơn **không có `sale_ma_nv`** vì tài khoản sale chưa có trong danh sách nhân sự. Vẫn có `sale_tai_khoan` để tra.
- Có 1.729 đơn không có dòng sản phẩm. Các đơn này lấy tiền theo tổng của Pushsale.
- **Dữ liệu nguồn chỉ đến 05/11/2026.** Bảng `pushsale_orders_sandbox` không cập nhật thêm từ ngày đó, cần kiểm tra crawler.
