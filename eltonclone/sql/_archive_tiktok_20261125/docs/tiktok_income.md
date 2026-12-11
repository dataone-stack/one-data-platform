# TikTok Shop income – Chi tiết đơn hàng (`tiktok_income_detail_elton_dtm.sql`)

Bảng thu nhập TikTok Shop, cùng cột với sheet **"Chi tiết đơn hàng"** trong file xuất thu nhập của Seller Center (Finance › Income › Export), thêm 4 cột ở đầu.

## Tổng quan

| Mục | Nội dung |
|---|---|
| Nguồn | `dtm.t1_tiktok_brand_statement_transaction_order_tot`: giao dịch quyết toán (statement transaction) của mọi shop TikTok |
| Mức chi tiết | 1 dòng = 1 giao dịch trong 1 kỳ quyết toán (statement). Giao dịch có thể là đơn hàng, hoàn tiền hoặc điều chỉnh, nên **một đơn có thể xuất hiện nhiều dòng** |
| Khóa chính | **`ma_giao_dich`** (`id` của giao dịch), duy nhất và không NULL |
| Dấu số tiền | Giữ dấu như TikTok: phí và thuế là **số âm**, tiền nhận là số dương |
| Thời gian | **Giờ VN**, giống file xuất. Kiểu TIMESTAMP nên mang nhãn UTC, nhưng giá trị đã là giờ VN: **không cộng thêm 7 tiếng** |
| Đã đối chiếu | File xuất Chaching.brand 01–07/11/2026: tiền quyết toán, doanh thu và mọi khoản phí khác 0 đều khớp |
| Tên cột | Chữ thường, không dấu, nối bằng `_`, tối đa 63 ký tự, để công cụ reverse ETL của Elton đẩy sang Postgres được. Tên tiếng Việt gốc nằm trong comment của SQL |
| Cột NULL | Cột 31, 32, 50, 65, 66: API không trả về |

Nguồn của các cột lấy từ JSON: `rev.*` là `revenue_breakdown`, `fee.*` là `fee_tax_breakdown.fee`, `tax.*` là `fee_tax_breakdown.tax`, `ship.*` là `shipping_cost_breakdown`, `sup.*` là `supplementary_component`. Các cột này được `IFNULL(..., 0)`, nên không có giá trị thì ra 0.

## Danh sách cột

### Cột thêm (không có trong file xuất)
| Cột | Kiểu | Ý nghĩa | Nguồn |
|---|---|---|---|
| `ma_giao_dich` | STRING | **KHÓA CHÍNH**: ID giao dịch quyết toán | `id` |
| `shop_id` | STRING | ID shop TikTok | `shop_id` |
| `shop` | STRING | Tên shop | `shop` |
| `statement_id` | STRING | ID kỳ quyết toán (statement) chứa giao dịch | `statement_id` |

### 66 cột theo file xuất
| # | Cột | Kiểu | Tên cột trong file xuất | Nguồn / cách tính |
|---|---|---|---|---|
| 1 | `id_don_hang_dieu_chinh` | STRING | ID đơn hàng / điều chỉnh | `order_id`, nếu không có thì `adjustment_id`, nếu không có thì `id` |
| 2 | `loai_giao_dich` | STRING | Loại giao dịch | `type` (`ORDER` → "Đơn hàng"; các loại khác giữ nguyên tên tiếng Anh) |
| 3 | `thoi_gian_tao_don_hang` | TIMESTAMP | Thời gian tạo đơn hàng (giờ VN) | `order_create_time` |
| 4 | `thoi_gian_quyet_toan_don_hang` | TIMESTAMP | Thời gian quyết toán đơn hàng (giờ VN) | `statement_create_time` |
| 5 | `don_vi_tien_te` | STRING | Đơn vị tiền tệ | `statement_currency` |
| 6 | `tong_so_tien_quyet_toan` | FLOAT | Tổng số tiền quyết toán: tiền shop thực nhận | `settlement_amount` |
| 7 | `tong_doanh_thu` | FLOAT | Tổng doanh thu | `revenue_amount` |
| 8 | `tong_phu_sau_giam_gia_cua_nguoi_ban` | FLOAT | Tổng phụ sau giảm giá của người bán | `rev.subtotal_before_discount_amount + rev.seller_discount_amount` |
| 9 | `tong_phu_truoc_giam_gia` | FLOAT | Tổng phụ trước giảm giá | `rev.subtotal_before_discount_amount` |
| 10 | `giam_gia_cua_nguoi_ban` | FLOAT | Giảm giá của người bán | `rev.seller_discount_amount` |
| 11 | `tong_phu_hoan_tien_sau_giam_gia_cua_nguoi_ban` | FLOAT | Tổng phụ của khoản hoàn tiền sau giảm giá của người bán | `rev.refund_subtotal_before_discount_amount + rev.seller_discount_refund_amount` |
| 12 | `tong_phu_hoan_tien_truoc_giam_gia_cua_nguoi_ban` | FLOAT | Tổng phụ hoàn tiền trước giảm giá của người bán | `rev.refund_subtotal_before_discount_amount` |
| 13 | `khoan_hoan_tien_giam_gia_cua_nguoi_ban` | FLOAT | Khoản hoàn tiền giảm giá của người bán | `rev.seller_discount_refund_amount` |
| 14 | `tong_phi` | FLOAT | Tổng phí (gồm thuế và vận chuyển) | `fee_tax_amount + shipping_cost_amount` |
| 15 | `phi_giao_dich` | FLOAT | Phí giao dịch | `fee.transaction_fee_amount` |
| 16 | `phi_hoa_hong_cua_tiktok_shop` | FLOAT | Phí hoa hồng của TikTok Shop | `fee.platform_commission_amount` |
| 17 | `phi_van_chuyen_cua_nguoi_ban` | FLOAT | Phí vận chuyển của người bán (tổng) | `shipping_cost_amount` |
| 18 | `phi_van_chuyen_thuc_te` | FLOAT | Phí vận chuyển thực tế | `ship.actual_shipping_fee_amount` |
| 19 | `chiet_khau_phi_van_chuyen_cua_nen_tang` | FLOAT | Chiết khấu phí vận chuyển của nền tảng | `ship.shipping_fee_discount_amount` |
| 20 | `chi_phi_van_chuyen_cua_khach_hang` | FLOAT | Chi phí vận chuyển của khách hàng | `ship.customer_paid_shipping_fee_amount` |
| 21 | `phi_van_chuyen_tra_hang_thuc_te` | FLOAT | Phí vận chuyển trả hàng thực tế | `ship.return_shipping_fee_amount` |
| 22 | `phi_van_chuyen_cua_khach_hang_duoc_hoan_lai` | FLOAT | Phí vận chuyển của khách hàng được hoàn lại | `ship.supplementary_component.refunded_customer_shipping_fee_amount` |
| 23 | `guarantee_program_reimbursement` | FLOAT | Guarantee program reimbursement | `ship.shipping_fee_guarantee_reimbursement` |
| 24 | `tro_cap_giao_hang_khong_thanh_cong` | FLOAT | Trợ cấp giao hàng không thành công | `ship.failed_delivery_subsidy_amount` |
| 25 | `tro_gia_van_chuyen` | FLOAT | Trợ giá vận chuyển | `ship.supplementary_component.shipping_fee_subsidy_amount` |
| 26 | `phi_van_hanh_logistic` | FLOAT | Phí vận hành logistic | `ship.logistics_service_fee` |
| 27 | `hoa_hong_lien_ket` | FLOAT | Hoa hồng liên kết (affiliate) | `fee.affiliate_commission_amount` |
| 28 | `hoa_hong_lien_ket_truoc_thue_tncn` | FLOAT | Hoa hồng liên kết trước thuế TNCN | `fee.affiliate_commission_amount_before_pit` |
| 29 | `thue_tncn_da_khau_tru` | FLOAT | Thuế TNCN đã khấu trừ | cột 27 − cột 28 |
| 30 | `hoa_hong_lien_ket_quang_cao_cua_hang` | FLOAT | Hoa hồng liên kết quảng cáo cửa hàng | `fee.affiliate_ads_commission_amount` |
| 31 | `hoa_hong_qc_cua_hang_lien_ket_truoc_thue_tncn` | FLOAT | Hoa hồng của quảng cáo cửa hàng liên kết trước thuế TNCN | NULL (API không có) |
| 32 | `thue_tncn_khau_tru_hoa_hong_qc_cua_hang_lien_ket` | FLOAT | Thuế TNCN đã khấu trừ vào hoa hồng quảng cáo cửa hàng liên kết | NULL (API không có) |
| 33 | `hoa_hong_cua_doi_tac_lien_ket` | FLOAT | Hoa hồng của đối tác liên kết | `fee.affiliate_partner_commission_amount` |
| 34 | `tien_coc_hoa_hong_lien_ket` | FLOAT | Tiền cọc hoa hồng liên kết | `fee.affiliate_commission_deposit` |
| 35 | `hoan_hoa_hong_lien_ket` | FLOAT | Hoàn hoa hồng liên kết | `fee.affiliate_commission_release` |
| 36 | `hoa_hong_quang_cao_cua_hang_cua_doi_tac_lien_ket` | FLOAT | Hoa hồng quảng cáo cửa hàng của đối tác liên kết (TAP) | `fee.tap_shop_ads_commission` |
| 37 | `phi_dich_vu_sfp` | FLOAT | Phí dịch vụ SFP | `fee.sfp_service_fee_amount` |
| 38 | `phi_dich_vu_hoan_tien_thuong` | FLOAT | Phí dịch vụ hoàn tiền thưởng | `fee.bonus_cashback_service_fee_amount` |
| 39 | `phi_dich_vu_uu_dai_dac_biet_tren_live` | FLOAT | Phí dịch vụ Ưu đãi đặc biệt trên LIVE | `fee.live_specials_fee_amount` |
| 40 | `phi_dich_vu_voucher_xtra` | FLOAT | Phí dịch vụ Voucher Xtra | `fee.voucher_xtra_service_fee_amount` |
| 41 | `phi_xu_ly_don_hang` | FLOAT | Phí xử lý đơn hàng | `fee.vn_fix_infrastructure_fee` |
| 42 | `phi_dich_vu_chuong_trinh_eams` | FLOAT | Phí dịch vụ chương trình EAMS | `fee.external_affiliate_marketing_fee_amount` |
| 43 | `phi_dich_vu_flash_sale` | FLOAT | Phí dịch vụ Flash Sale | `fee.flash_sales_service_fee_amount` |
| 44 | `thue_gtgt_do_tiktok_shop_khau_tru` | FLOAT | Thuế GTGT do TikTok Shop khấu trừ | `tax.vat_amount` |
| 45 | `thue_tncn_do_tiktok_shop_khau_tru` | FLOAT | Thuế TNCN do TikTok Shop khấu trừ | `tax.pit_amount` |
| 46 | `phi_chuong_trinh_tiktok_paylater` | FLOAT | Phí chương trình TikTok PayLater | `fee.seller_paylater_handling_fee_amount` |
| 47 | `phi_nguon_luc_chien_dich` | FLOAT | Phí nguồn lực chiến dịch (chưa đối chiếu được, vì file mẫu toàn 0) | `fee.campaign_period_fee_cfp_amount + fee.campaign_period_fee_sp_amount` |
| 48 | `sfr_service_fee` | FLOAT | SFR service fee | `fee.shipping_fee_guarantee_service_fee` |
| 49 | `voucher_gmv_max` | FLOAT | Voucher GMV Max | `fee.gmv_max_coupon_fee` |
| 50 | `thue_ban_hang_cua_voucher_gmv_max` | FLOAT | Thuế bán hàng của voucher GMV Max | NULL (API không có) |
| 51 | `goi_dich_vu_duoc_quan_ly_thue_ban_hang` | FLOAT | Gói dịch vụ được quản lý – thuế bán hàng | `fee.platform_semi_managed_commission_fee_tax` |
| 52 | `goi_dich_vu_duoc_quan_ly_phi_moi_don_hang` | FLOAT | Gói dịch vụ được quản lý – phí mỗi đơn hàng | `fee.platform_semi_managed_commission_fee` |
| 53 | `phi_quang_cao_gmv_max` | FLOAT | Phí quảng cáo GMV Max | `fee.gmv_max_ad_fee_amount` |
| 54 | `so_tien_dieu_chinh` | FLOAT | Số tiền điều chỉnh | `adjustment_amount` |
| 55 | `id_don_hang_lien_quan` | STRING | ID đơn hàng liên quan | `adjustment_order_id`, nếu không có thì `order_id` |
| 56 | `khach_thanh_toan` | FLOAT | Khách thanh toán | `sup.customer_payment_amount` |
| 57 | `tien_hoan_cua_khach` | FLOAT | Tiền hoàn của khách | `sup.customer_refund_amount` |
| 58 | `giam_gia_voucher_dong_chi_tra_cua_nguoi_ban` | FLOAT | Giảm giá voucher đồng chi trả của người bán | `sup.seller_cofunded_discount_amount` |
| 59 | `hoan_tien_giam_gia_voucher_dong_chi_tra_cua_nguoi_ban` | FLOAT | Hoàn tiền giảm giá voucher đồng chi trả của người bán | `sup.seller_cofunded_discount_refund_amount` |
| 60 | `giam_gia_cua_nen_tang` | FLOAT | Giảm giá của nền tảng | `sup.platform_discount_amount` |
| 61 | `hoan_tien_giam_gia_cua_nen_tang` | FLOAT | Hoàn tiền giảm giá của nền tảng | `sup.platform_discount_refund_amount` |
| 62 | `giam_gia_voucher_dong_chi_tra_cua_nen_tang` | FLOAT | Giảm giá voucher đồng chi trả của nền tảng | `sup.platform_cofunded_discount_amount` |
| 63 | `hoan_tien_giam_gia_voucher_dong_chi_tra_cua_nen_tang` | FLOAT | Hoàn tiền giảm giá voucher đồng chi trả của nền tảng | `sup.platform_cofunded_discount_refund_amount` |
| 64 | `giam_phi_van_chuyen_cua_nguoi_ban` | FLOAT | Giảm phí vận chuyển của người bán | `ship.supplementary_component.seller_shipping_fee_discount_amount` |
| 65 | `trong_luong_kien_hang_uoc_tinh` | FLOAT | Trọng lượng kiện hàng ước tính | NULL (API không có) |
| 66 | `trong_luong_kien_hang_duoc_tinh_phi` | FLOAT | Trọng lượng kiện hàng được tính phí | NULL (API không có) |

## Lưu ý khi dùng

- `tong_so_tien_quyet_toan` = `tong_doanh_thu` + `tong_phi` + `so_tien_dieu_chinh`. Phí mang dấu âm nên công thức là cộng.
- Muốn đếm đơn hoặc tính doanh thu theo đơn, nhóm theo `id_don_hang_dieu_chinh`, **không đếm số dòng**, vì một đơn có thể có nhiều giao dịch (thanh toán, hoàn tiền…).
- Bảng `tiktok_shipping_detail_elton_dtm.sql` cũng dùng `ma_giao_dich = id`, nên hai bảng join được với nhau qua cột này.
