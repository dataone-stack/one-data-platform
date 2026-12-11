# Đơn hàng Foxia (danh sách đơn)

## Mô tả

- Các đơn tạo trên CRM **Foxia** (công ty A5 · CT TNHH Nghiên cứu Công nghệ Nano). Chủ yếu là UME và cà phê Mâm Xôi / Chanh tây, thêm một ít Chaching, LYB, Dr Diva. Có dữ liệu từ 10/2026.
- Mỗi dòng là **một đơn**. Sản phẩm trong đơn nằm ở bảng **`foxia_order_line`**.
- **Không có đơn sàn.** Foxia kéo về khoảng 13.900 đơn TikTok Shop / Shopee (hãng vận chuyển "... - SÀN", không có SĐT, không có địa chỉ). Các đơn này trùng với `tiktok_order` / `shopee_order` nên đã bị bỏ, giống `pancake_order` và `sandbox_order`.
- Có đơn ở **mọi giai đoạn** (Lưu nháp, QL xác nhận đăng đơn, Đang vận chuyển, Hoàn thành, Hủy…). Dùng cột `giai_doan` hoặc các cờ để lọc.
- Kèm **phiếu xuất kho Vietful** và **đối soát SuperShip** của đơn.
- Thời gian theo **giờ Việt Nam**.

## Quan hệ với các bảng khác

```
foxia_order ──(ma_don)──► foxia_order_line ──(sku = ma_sku)──► t1_bang_gia_san_pham
  1 dòng / đơn              1 dòng / sản phẩm                    brand
      │
      └──(or_code)──► t1_vietful_xuatkho_total ──(ma_van_don = tracking_code)──► shipping_reconciliation_detail
                        phiếu xuất kho Vietful                                     đối soát SuperShip
```

- **Order → Order line:** `foxia_order.ma_don` = `foxia_order_line.ma_don`.
- **Order → Vietful:** `or_code` = `dtm.t1_vietful_xuatkho_total.or_code` (lấy từ `foxia_order_shipments.name`). Gần như mọi đơn đã xác nhận đều có phiếu.
- **Order → SuperShip:** `ma_van_don` = phần sau dấu chấm của `shipping_reconciliation_detail.ma_don_van_chuyen`.
- **Pancake:** không trùng đơn. Chỉ có 3 đơn bị hủy bên Pancake rồi tạo lại bên Foxia, và đã được bỏ ở `pancake_order`. Tính đơn bán trực tiếp thì **cộng cả Pancake, Sandbox và Foxia**.

## Khóa

`ma_don` = id đơn Foxia. `ma_don_hang` (S#####) cũng không trùng.

## Các cột

**Đơn và trạng thái**

| Cột | Ý nghĩa |
|---|---|
| `stt` | Số thứ tự, đơn mới nhất là 1 |
| `ma_don_hang` | Mã đơn Foxia (S#####) |
| `giai_doan` | Lưu nháp, Gửi QL xác nhận, QL xác nhận đăng đơn, Đang vận chuyển, Hoàn thành, Đang hoàn, Hủy… |
| `phan_loai_giai_doan` | Nhóm giai đoạn của Foxia |
| `trang_thai_ke_toan` | Chưa thanh toán / Thanh toán một phần / Đã thanh toán |
| `trang_thai_hoan_tra` | Trạng thái hoàn trả (nếu có) |
| `co_hoi` | Cơ hội (lead) sinh ra đơn |

**Khách hàng**

| Cột | Ý nghĩa |
|---|---|
| `khach_hang`, `ma_khach_hang` | Khách hàng |
| `nguoi_nhan`, `so_dien_thoai`, `dia_chi`, `phuong_xa`, `quan_huyen`, `tinh` | Người nhận |

**Tiền**

| Cột | Ý nghĩa |
|---|---|
| `so_dong_san_pham`, `tong_so_luong`, `so_dong_hang_tang` | Số dòng sản phẩm, tổng số lượng, số dòng hàng tặng |
| `tong_tien_hang` | Σ số lượng × đơn giá |
| `giam_gia_san_pham` | Giảm giá trên từng sản phẩm |
| `chiet_khau_don` | Chiết khấu trên cả đơn (dòng "Chiết khấu" của Foxia) |
| `giam_gia` | Tổng giảm giá |
| **`doanh_so`** | **Tổng sau chiết khấu** = tiền hàng − giảm giá. Dùng để tính doanh số |
| `da_thu` | Tiền đã thu trước (chuyển khoản…) |
| `cod` | Tiền thu hộ |
| `cong_no_con_lai` | Công nợ còn lại |
| `phi_vc_thuc_te` | Phí vận chuyển thực tế (Foxia ghi nhận) |

**Kho, vận chuyển, đối soát**

| Cột | Ý nghĩa |
|---|---|
| `or_code` | Mã phiếu xuất Vietful (ORUME…, ORCHA…) |
| `ma_van_don` | Mã vận đơn |
| `kho` | Mã kho Vietful |
| `don_vi_van_chuyen` | Hãng vận chuyển |
| `trang_thai_phieu_giao` | Trạng thái phiếu giao bên Foxia (`vietful_Delivered`, `vietful_Shipped`…) |
| `trang_thai_vietful` | Trạng thái phiếu bên kho: Delivered, Returned, OnReturn, Cancelled… |
| `ma_doi_soat_supership`, `trang_thai_supership` | Mã kỳ đối soát, trạng thái bên SuperShip |
| `tien_thu_khach_supership` | **Tiền SuperShip thực thu của khách** |
| `phi_supership`, `thuc_nhan_supership` | Phí SuperShip, tiền thực nhận |

**Thời gian (giờ VN)**

| Cột | Ý nghĩa |
|---|---|
| `thoi_gian_tao` | Lúc tạo đơn |
| `ngay_xac_nhan` | Lúc xác nhận (chốt) đơn |
| `ngay_tao_phieu_vietful`, `ngay_xuat_kho` | Lúc tạo phiếu xuất, lúc hàng rời kho |
| `ngay_giao_thanh_cong` | Lúc giao thành công |
| `ngay_hoan` | Lúc hoàn trả |
| `ngay_doi_soat` | Ngày đối soát bên Foxia |
| `ngay_hoan_thanh_supership` | Lúc SuperShip hoàn thành đơn |
| `thoi_gian_cap_nhat` | Lần cập nhật đơn gần nhất |

**Nhân sự (để tính hoa hồng)**

| Cột | Ý nghĩa |
|---|---|
| `cong_ty` | Công ty con trên Foxia |
| `team` | Nhóm sale (Nhóm Sale 1, Nhóm Sale 2, CSKH & KTKH…) |
| `marketer` | Nhân viên marketing của đơn |
| `sale` | Nhân viên sale phụ trách đơn |

**Cờ tính doanh số / hoa hồng** (1 = có, 0 = không)

| Cột | Ý nghĩa |
|---|---|
| `tinh_doanh_so_sale` | Đơn đã xác nhận và không ở giai đoạn Hủy, Lưu nháp, Chờ xác nhận, Gửi QL xác nhận |
| `da_giao_thanh_cong` | Giai đoạn Hoàn thành, hoặc Vietful Delivered, hoặc phiếu giao đã hoàn thành |
| `da_thanh_toan` | Kế toán ghi "Đã thanh toán" hoặc SuperShip đã đối soát |
| `hoan_hang` | Đang hoàn hoặc đã hoàn (theo Foxia hoặc Vietful) |
| `doanh_so_thuc_nhan` | `doanh_so` nếu đơn đã giao thành công và không bị hoàn, ngược lại = 0 |
| `co_phieu_vietful` | Đơn có phiếu xuất Vietful |

### Cột khác

| Cột | Ý nghĩa |
|---|---|
| `brand` | Các brand sản phẩm trong đơn (theo bảng giá), cách nhau `, ` |
| `ma_don` | Khóa của đơn |

## Lưu ý khi dùng

- **Doanh số chốt** = `SUM(doanh_so)` với `tinh_doanh_so_sale = 1`, theo `ngay_xac_nhan`. **Doanh số thực nhận** = `SUM(doanh_so_thuc_nhan)`.
- Foxia **không có cột nguồn/kênh** trên đơn, và chưa có **mã nhân viên**. Nhân sự hiện là tên hiển thị trên Foxia.
- Có khoảng 150 đơn Foxia còn ghi "Đang vận chuyển" nhưng Vietful đã Returned/OnReturn. Cờ `hoan_hang` theo Vietful.
- **Đơn đổi hàng** (ví dụ S02875 / ORUME41KB4XT660) có `cod` > 0 nhưng SuperShip thu 0. Kiểm tra bằng `tien_thu_khach_supership`.
- 1 đơn Lưu nháp (S03433) có tổng tiền Foxia khác tổng dòng sản phẩm (Foxia chưa tính lại).
- `brand` trống ở khoảng 45 đơn, do mã sản phẩm không có trong bảng giá hoặc là mã sản phẩm sàn dạng số.
