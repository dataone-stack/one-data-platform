# Đơn hàng affiliate TikTok Shop (đơn do nhà sáng tạo mang về)

## Mô tả

- Cho biết **đơn nào do nhà sáng tạo (KOC/KOL affiliate) bán giúp**, bán qua video, LIVE hay giỏ hàng, và **shop phải trả hoa hồng bao nhiêu**.
- Mỗi dòng là **một SKU trong một đơn affiliate**. Đơn có 2 SKU thì có 2 dòng.
- Chỉ có đơn có nhà sáng tạo tham gia. Đơn khách tự mua trong shop thì không có ở đây, mà xem ở `tiktok_order`.
- Dữ liệu từ 01/01/2025 đến nay, 15 shop.

## Quan hệ với các bảng khác

```
tiktok_affiliate ──(id_don_hang = order_id)──► tiktok_order ──(order_id)──► tiktok_income
  đơn do KOC mang về, hoa hồng                   toàn bộ đơn                   tiền TikTok quyết toán
```

- **Affiliate → Order:** `tiktok_affiliate.id_don_hang` = `tiktok_order.order_id`. Theo SKU thì nối thêm `id_sku` = `sku_id`.
  - Mọi đơn affiliate đều là đơn của shop, nhưng không phải đơn nào cũng là đơn affiliate.
- **Affiliate → Income:** `tiktok_affiliate.id_don_hang` = `tiktok_income.id_don_hang_dieu_chinh`.
  - Hoa hồng TikTok **thật sự trừ** của shop nằm ở các cột hoa hồng bên income (`hoa_hong_lien_ket`, `phi_hoa_hong_quang_cao_cua_hang`…).
  - Bảng affiliate cho biết hoa hồng đó **của nhà sáng tạo nào, nội dung nào**.
- **Affiliate → bảng giá:** `sku_nguoi_ban` = `dtm.t1_bang_gia_san_pham.ma_sku`, để lấy thông tin sản phẩm.
- Cả 3 bảng đều có `shop_id` để lọc theo shop.

## Khóa

`ma_dong` = `id_don_hang|id_sku|số thứ tự`. Mỗi dòng có một khóa riêng, không trùng.

- Dòng cũ không có `id_sku` thì dùng `p` + `id_san_pham` thay cho SKU.
- Bảng nguồn có dòng trùng y hệt nhau. SQL đã bỏ các dòng trùng này trước.
- Cùng đơn và cùng SKU nhưng khác số liệu thì vẫn giữ cả, đánh số thứ tự 1, 2…. Có 2.075 dòng như vậy.

## Các cột

✅ có đủ · ⚠️ có nhưng chưa đầy đủ · ❌ chưa có (luôn là `-` hoặc 0)

**Đơn hàng và sản phẩm**

| Cột | Ý nghĩa | |
|---|---|---|
| `id_don_hang` | Mã đơn hàng TikTok | ✅ |
| `id_san_pham` | Mã sản phẩm TikTok | ✅ |
| `ten_san_pham` | Tên sản phẩm | ✅ |
| `id_sku` | Mã SKU TikTok | ⚠️ dữ liệu cũ (trước 03/2026) trống |
| `ten_sku` | Tên phân loại | ❌ luôn `-` |
| `sku_nguoi_ban` | Mã SKU shop tự đặt | ⚠️ dữ liệu cũ trống |
| `gia` | Giá 1 sản phẩm | ✅ |
| `payment_amount` | Tiền khách trả cho SKU này | ⚠️ dữ liệu cũ trống |
| `don_vi_tien_te` | Luôn VND | ✅ |
| `so_luong` | Số lượng | ✅ |
| `da_tra_hang_hoan_tien` | 1 = khách đã trả hàng hoặc được hoàn tiền, 0 = không | ✅ |
| `phuong_thuc_thanh_toan` | COD, MoMo, thẻ, số dư TikTok… | ✅ |
| `trang_thai_don_hang` | Trạng thái hoa hồng của đơn: `SETTLED` (đã quyết toán), `To-SETTLE` (chờ quyết toán), `COMPLETED`, `PROCESSING`, `AWAITING PAYMENT`, `CANCELLED`, `INELIGIBLE` (không đủ điều kiện nhận hoa hồng) | ⚠️ dữ liệu cũ trống |

**Nhà sáng tạo và nội dung**

| Cột | Ý nghĩa | |
|---|---|---|
| `ten_nguoi_dung` | Tên tài khoản nhà sáng tạo mang về đơn | ✅ |
| `loai_noi_dung` | Bán qua: `VIDEO`, `LIVE`, `SHOWCASE` (giỏ hàng của nhà sáng tạo), `LINKSHARE` (chia sẻ link), `SHOP`, `UNKNOWN` | ✅ |
| `id_noi_dung` | Mã video hoặc phiên LIVE | ✅ |
| `bai_xoay_vong` | Bài đăng xoay vòng | ❌ luôn `-` |
| `commission_model` | Mô hình hoa hồng | ❌ luôn `-` |

**Hoa hồng và thuế** (tỷ lệ tính theo %, ví dụ `10` = 10%)

| Cột | Ý nghĩa | |
|---|---|---|
| `ty_le_hoa_hong_tieu_chuan` | Tỷ lệ hoa hồng cho nhà sáng tạo | ✅ |
| `co_so_hoa_hong_uoc_tinh` | Số tiền dùng để tính hoa hồng (ước tính) | ✅ |
| `thanh_toan_hoa_hong_tieu_chuan_uoc_tinh` | **Hoa hồng ước tính** phải trả nhà sáng tạo | ✅ |
| `co_so_hoa_hong_thuc_te` | Số tiền dùng để tính hoa hồng (thực tế) | ✅ |
| `thanh_toan_hoa_hong_thuc_te` | Hoa hồng thực tế | ❌ SQL đang để cứng **0** (xem Lưu ý) |
| `ty_le_hoa_hong_quang_cao_cua_hang` | Tỷ lệ hoa hồng quảng cáo cửa hàng (Shop Ads) | ✅ |
| `thanh_toan_hoa_hong_quang_cao_cua_hang_uoc_tinh` | Hoa hồng quảng cáo cửa hàng, ước tính | ✅ |
| `thanh_toan_hoa_hong_quang_cao_cua_hang_thuc_te` | Hoa hồng quảng cáo cửa hàng, thực tế | ✅ |
| `thuong_dong_chi_tra_cho_nha_sang_tao_uoc_tinh` | Thưởng đồng chi trả cho nhà sáng tạo, ước tính | ✅ |
| `thuong_dong_chi_tra_cho_nha_sang_tao_thuc_te` | Thưởng đồng chi trả cho nhà sáng tạo, thực tế | ✅ |
| `ty_le_khau_tru_thue_tncn` | Tỷ lệ thuế TNCN khấu trừ của nhà sáng tạo | ✅ |
| `thue_tncn_uoc_tinh` | Thuế TNCN ước tính | ✅ |
| `thue_tncn_thuc_te` | Thuế TNCN thực tế | ✅ |

**Thời gian** (giờ Việt Nam)

| Cột | Ý nghĩa | |
|---|---|---|
| `thoi_gian_da_tao` | Lúc khách đặt đơn | ✅ |
| `thoi_gian_thanh_toan` | Lúc khách thanh toán | ⚠️ trống ở khoảng 61.700 dòng |
| `thoi_gian_san_sang_van_chuyen` | Lúc shop sẵn sàng giao | ❌ luôn `-` |

### Cột thêm

| Cột | Ý nghĩa |
|---|---|
| `brand` | Brand **của sản phẩm** theo bảng giá (`t1_bang_gia_san_pham.ma_sku` = SKU người bán). Dòng cũ không có `sku_nguoi_ban` thì lấy SKU từ đơn TikTok. Không có trong bảng giá → trống (~6% dòng, phần lớn đơn Chaching cũ) |
| `shop`, `shop_id` | Tên shop, mã shop TikTok |
| `ma_dong` | Khóa của dòng |

## Lưu ý khi dùng

- **Đếm số đơn** thì dùng `COUNT(DISTINCT id_don_hang)`, không đếm số dòng.
- **Dữ liệu có 2 giai đoạn**, không trùng đơn nào giữa hai giai đoạn:
  - **Cũ** (01/01/2025 → 25/03/2026, 231.098 đơn): chỉ có sản phẩm, nhà sáng tạo, nội dung, hoa hồng. **Không có** SKU, trạng thái đơn, `payment_amount`.
  - **Mới** (từ 01/12/2025, 86.248 đơn): đủ các cột.
  - Vì vậy doanh thu theo `payment_amount` chỉ đúng cho giai đoạn mới. Giai đoạn cũ thì tạm dùng `co_so_hoa_hong_uoc_tinh`.
- **`thanh_toan_hoa_hong_thuc_te` luôn bằng 0** vì SQL để cứng. Bảng nguồn có cột `hoa_hong_thuc_te` với số thật (khoảng 1,68 tỷ trên 92.370 dòng). Muốn xem hoa hồng thực tế thì sửa SQL lấy cột đó.
- Đơn `INELIGIBLE`, `CANCELLED` hoặc `da_tra_hang_hoan_tien = 1` thường **không phải trả hoa hồng**. Tính chi phí KOC thì nên bỏ các đơn này, hoặc dùng các cột "thực tế".
- Cột "ước tính" là số lúc đặt đơn. Cột "thực tế" chỉ có khi đơn đã quyết toán (`SETTLED`).
