# Tiền TikTok quyết toán cho shop

## Mô tả

- Cho biết **mỗi đơn hàng shop thực nhận bao nhiêu tiền** sau khi TikTok trừ phí, hoa hồng, thuế, phí ship.
- Mỗi dòng là **một giao dịch quyết toán**: thường là 1 đơn hàng, nhưng cũng có thể là 1 khoản điều chỉnh (TikTok bồi hoàn, thu phí gói marketing…).
- Dòng chỉ xuất hiện **khi TikTok đã quyết toán**, thường 1–3 ngày sau khi giao thành công. Đơn chưa quyết toán thì chưa có ở đây.
- Phí là số âm.

## Quan hệ với các bảng khác

```
tiktok_affiliate ──(id_don_hang = order_id)──┐
  đơn do KOC mang về, hoa hồng               ▼
                tiktok_order ──(order_id)──► tiktok_income ──(statement)──► tiktok_withdraw
                  đơn khách đặt              tiền TikTok quyết toán         tiền vào/ra số dư shop
```

- **Income → Order:** `tiktok_income.id_don_hang_dieu_chinh` = `tiktok_order.order_id` (dòng có `loai_giao_dich_goc = 'ORDER'`). Gom income theo đơn trước rồi mới join, vì một đơn có thể có nhiều dòng income.
- **Income → Withdraw:** **không có mã chung.** Một dòng `Earnings` bên withdraw là tổng của **một kỳ quyết toán**. Nối bằng:
  - cùng `shop_id`;
  - `SUM(tong_so_tien_quyet_toan)` theo `statement_id` = `so_tien`;
  - `thoi_gian_quyet_toan_don_hang` = `thoi_gian_yeu_cau`.

  Cách này khớp được khoảng 97% số kỳ (xem SQL mẫu trong `tiktok_withdraw.md`).
- **Income → Affiliate:** `tiktok_income.id_don_hang_dieu_chinh` = `tiktok_affiliate.id_don_hang`.
  - Bên income có **số hoa hồng TikTok đã thật sự trừ** của shop (`hoa_hong_lien_ket`, `phi_hoa_hong_quang_cao_cua_hang`…).
  - Bên affiliate cho biết hoa hồng đó **của nhà sáng tạo nào, video/LIVE nào**.
  - Affiliate có nhiều dòng mỗi đơn (mỗi SKU 1 dòng), income cũng có thể nhiều dòng mỗi đơn. **Gom cả hai theo đơn trước** rồi mới join, để không nhân số tiền.

## Khóa

`ma_giao_dich`: mã giao dịch của TikTok. Mỗi dòng có một mã riêng, không trùng.

## Các cột

**Thông tin giao dịch**

| # | Cột | Ý nghĩa |
|---|---|---|
| 1 | `id_don_hang_dieu_chinh` | Mã đơn hàng. Với khoản điều chỉnh thì là mã điều chỉnh |
| 2 | `loai_giao_dich` | Đơn hàng, Khoản bồi hoàn của nền tảng, Phí gói lợi ích marketing… |
| 3 | `thoi_gian_tao_don_hang` | Ngày khách đặt đơn |
| 4 | `thoi_gian_quyet_toan_don_hang` | **Ngày TikTok cộng tiền vào số dư shop** |
| 5 | `don_vi_tien_te` | VND |

**Tổng tiền**

| # | Cột | Ý nghĩa |
|---|---|---|
| 6 | `tong_so_tien_quyet_toan` | **Tiền shop thực nhận** (= doanh thu + phí + điều chỉnh) |
| 7 | `tong_doanh_thu` | Doanh thu (sau giảm giá của shop, trừ phần hoàn) |
| 14 | `tong_phi` | Tổng các khoản phí, là số âm |
| 54 | `so_tien_dieu_chinh` | Khoản điều chỉnh (bồi hoàn, phạt, phí gói…) |

**Chi tiết doanh thu (8–13)**

| # | Cột | Ý nghĩa |
|---|---|---|
| 8 | `tong_phu_sau_giam_gia_cua_nguoi_ban` | Tiền hàng sau giảm giá của shop |
| 9 | `tong_phu_truoc_giam_gia` | Tiền hàng theo giá gốc |
| 10 | `giam_gia_cua_nguoi_ban` | Giảm giá shop tài trợ (âm) |
| 11 | `tong_phu_hoan_tien_sau_giam_gia_nguoi_ban` | Tiền hàng hoàn cho khách, sau giảm giá |
| 12 | `tong_phu_hoan_tien_truoc_giam_gia_nguoi_ban` | Tiền hàng hoàn cho khách, theo giá gốc |
| 13 | `khoan_hoan_tien_giam_gia_cua_nguoi_ban` | Phần giảm giá của shop được trả lại khi khách hoàn |

**Phí vận chuyển (17–26)**

| # | Cột | Ý nghĩa |
|---|---|---|
| 17 | `phi_van_chuyen_cua_nguoi_ban` | Phí ship shop thực trả (= các cột 18–26 cộng lại) |
| 18 | `phi_van_chuyen_thuc_te` | Phí ship thực tế |
| 19 | `chiet_khau_phi_van_chuyen_cua_nen_tang` | TikTok giảm phí ship cho shop |
| 20 | `chi_phi_van_chuyen_cua_khach_hang` | Phí ship khách trả |
| 21 | `phi_van_chuyen_tra_hang_thuc_te` | Phí ship khi hàng bị trả về |
| 22 | `phi_van_chuyen_cua_khach_hang_duoc_hoan_lai` | Phí ship hoàn lại cho khách |
| 23 | `hoan_tien_chuong_trinh_dam_bao` | Bồi hoàn từ chương trình đảm bảo phí ship |
| 24 | `tro_cap_giao_hang_khong_thanh_cong` | TikTok trợ cấp cho đơn giao thất bại |
| 25 | `tro_gia_van_chuyen` | Trợ giá ship từ chiến dịch |
| 26 | `phi_van_hanh_logistic` | Phí kho vận |

**Phí sàn và hoa hồng (15–16, 27–53)**: mỗi cột là một loại phí, tên cột nói rõ là phí gì.

| Nhóm | Cột |
|---|---|
| Phí sàn | `phi_giao_dich` (15), `phi_hoa_hong_cua_tiktok_shop` (16), `phi_xu_ly_don_hang` (41) |
| Hoa hồng KOC (affiliate) | 27–36: `hoa_hong_lien_ket`, hoa hồng trước thuế, thuế TNCN đã khấu trừ, hoa hồng quảng cáo cửa hàng, hoa hồng đối tác, tiền cọc và hoàn hoa hồng |
| Phí dịch vụ chương trình | 37–43, 46–48: SFP, hoàn tiền thưởng, Ưu đãi LIVE, Voucher Xtra, EAMS, Flash Sale, PayLater, nguồn lực chiến dịch, SFR |
| Thuế | `thue_gtgt_do_tiktok_shop_khau_tru` (44), `thue_tncn_do_tiktok_shop_khau_tru` (45) |
| Quảng cáo, gói dịch vụ | 49–53: Voucher GMV Max, thuế voucher GMV Max, gói dịch vụ được quản lý, phí quảng cáo GMV Max |

**Thông tin tham khảo (55–66)**

| # | Cột | Ý nghĩa |
|---|---|---|
| 55 | `id_don_hang_lien_quan` | Đơn hàng liên quan tới khoản điều chỉnh, nếu có |
| 56 | `khach_thanh_toan` | Tiền khách trả |
| 57 | `tien_hoan_cua_khach` | Tiền hoàn cho khách |
| 58–59 | `giam_gia_voucher_dong_chi_tra_cua_nguoi_ban`, `hoan_tien_giam_gia_voucher_dong_chi_tra_nguoi_ban` | Phần shop chịu trong voucher đồng tài trợ, và phần được hoàn |
| 60–63 | `giam_gia_cua_nen_tang`, `hoan_tien_giam_gia_cua_nen_tang`, `giam_gia_voucher_dong_chi_tra_cua_nen_tang`, `hoan_tien_giam_gia_voucher_dong_chi_tra_nen_tang` | Giảm giá do TikTok tài trợ. Shop không mất tiền phần này |
| 64 | `giam_phi_van_chuyen_cua_nguoi_ban` | Phần phí ship shop giảm cho khách |
| 65–66 | `trong_luong_kien_hang_uoc_tinh`, `trong_luong_kien_hang_duoc_tinh_phi` | Trọng lượng kiện hàng (gram). ❌ **Chưa có**: nguồn không trả |

### Cột thêm

| Cột | Ý nghĩa |
|---|---|
| `shop`, `shop_id` | Tên shop, mã shop. Không có cột `company`, `brand`: brand theo shop không đúng brand sản phẩm, nên đã bỏ |
| `statement_id` | **Kỳ quyết toán**: TikTok gom các giao dịch của shop, thường mỗi ngày 1 kỳ |
| `loai_giao_dich_goc` | Loại giao dịch gốc của API (ORDER, PLATFORM_REIMBURSEMENT…) |
| `ma_giao_dich` | Khóa của dòng |

## Lưu ý khi dùng

- **Tiền về thực tế** là `SUM(tong_so_tien_quyet_toan)`.
- Muốn lọc theo tháng thì dùng **ngày quyết toán** (cột 4), không dùng ngày tạo đơn (cột 3).
- Đơn hủy vẫn có thể có dòng income: doanh thu bằng 0 nhưng bị trừ phí ship trả hàng.
