-- TikTok Shop income detail, same columns as the "Chi tiết đơn hàng" sheet of the Seller Center income export
-- (Finance > Income > Export), one row per order / adjustment of each statement, from Elton's combined table
-- dtm.t1_tiktok_brand_statement_transaction_order_tot.
-- Mapping checked against an export (Chaching.brand, 2026-11-01..07): settlement, revenue and every non-zero fee match.
-- Column names are lowercase ASCII snake_case (the Vietnamese export header is in the comment after each column):
-- Elton's BigQuery -> Postgres reverse ETL creates the table without quoting names, and Postgres caps names at 63 chars.
-- The export's 66 columns in the export's order, after 4 extra columns at the front: ma_giao_dich (KEY, unique),
-- shop_id, shop, statement_id. Columns the API does not return are NULL
-- (columns 31, 32, 50, 65, 66 below). Amounts keep TikTok's signs (fees negative). Times in UTC+7 like the export.
SELECT
  CAST(t.id AS STRING) AS ma_giao_dich,                 -- KEY (duy nhất)
  t.shop_id,
  t.shop,
  CAST(t.statement_id AS STRING) AS statement_id,
  -- 1.
  CAST(COALESCE(t.order_id, t.adjustment_id, t.id) AS STRING) AS id_don_hang_dieu_chinh,  -- ID đơn hàng - điều chỉnh
  -- 2.
  CASE t.type WHEN 'ORDER' THEN 'Đơn hàng' ELSE t.type END AS loai_giao_dich,  -- Loại giao dịch
  -- 3.
  -- TIMESTAMP (giờ VN), không dùng DATETIME: reverse ETL BigQuery → Postgres của Elton không nhận kiểu DATETIME.
  TIMESTAMP(DATETIME(t.order_create_time, 'Asia/Ho_Chi_Minh')) AS thoi_gian_tao_don_hang,  -- Thời gian tạo đơn hàng
  -- 4.
  TIMESTAMP(DATETIME(t.statement_create_time, 'Asia/Ho_Chi_Minh')) AS thoi_gian_quyet_toan_don_hang,  -- Thời gian quyết toán đơn hàng
  -- 5.
  t.statement_currency AS don_vi_tien_te,  -- Đơn vị tiền tệ
  -- 6.
  t.settlement_amount AS tong_so_tien_quyet_toan,  -- Tổng số tiền quyết toán
  -- 7.
  t.revenue_amount AS tong_doanh_thu,  -- Tổng doanh thu
  -- 8.
  IFNULL(SAFE_CAST(JSON_VALUE(t.revenue_breakdown, '$.subtotal_before_discount_amount') AS FLOAT64), 0) + IFNULL(SAFE_CAST(JSON_VALUE(t.revenue_breakdown, '$.seller_discount_amount') AS FLOAT64), 0) AS tong_phu_sau_giam_gia_cua_nguoi_ban,  -- Tổng phụ sau giảm giá của người bán
  -- 9.
  IFNULL(SAFE_CAST(JSON_VALUE(t.revenue_breakdown, '$.subtotal_before_discount_amount') AS FLOAT64), 0) AS tong_phu_truoc_giam_gia,  -- Tổng phụ trước giảm giá
  -- 10.
  IFNULL(SAFE_CAST(JSON_VALUE(t.revenue_breakdown, '$.seller_discount_amount') AS FLOAT64), 0) AS giam_gia_cua_nguoi_ban,  -- Giảm giá của người bán
  -- 11.
  IFNULL(SAFE_CAST(JSON_VALUE(t.revenue_breakdown, '$.refund_subtotal_before_discount_amount') AS FLOAT64), 0) + IFNULL(SAFE_CAST(JSON_VALUE(t.revenue_breakdown, '$.seller_discount_refund_amount') AS FLOAT64), 0) AS tong_phu_hoan_tien_sau_giam_gia_cua_nguoi_ban,  -- Tổng phụ của khoản hoàn tiền sau giảm giá của người bán
  -- 12.
  IFNULL(SAFE_CAST(JSON_VALUE(t.revenue_breakdown, '$.refund_subtotal_before_discount_amount') AS FLOAT64), 0) AS tong_phu_hoan_tien_truoc_giam_gia_cua_nguoi_ban,  -- Tổng phụ hoàn tiền trước giảm giá của người bán
  -- 13.
  IFNULL(SAFE_CAST(JSON_VALUE(t.revenue_breakdown, '$.seller_discount_refund_amount') AS FLOAT64), 0) AS khoan_hoan_tien_giam_gia_cua_nguoi_ban,  -- Khoản hoàn tiền giảm giá của người bán
  -- 14.
  IFNULL(t.fee_tax_amount, 0) + IFNULL(t.shipping_cost_amount, 0) AS tong_phi,  -- Tổng phí
  -- 15.
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.transaction_fee_amount') AS FLOAT64), 0) AS phi_giao_dich,  -- Phí giao dịch
  -- 16.
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.platform_commission_amount') AS FLOAT64), 0) AS phi_hoa_hong_cua_tiktok_shop,  -- Phí hoa hồng của TikTok Shop
  -- 17.
  t.shipping_cost_amount AS phi_van_chuyen_cua_nguoi_ban,  -- Phí vận chuyển của người bán
  -- 18.
  IFNULL(SAFE_CAST(JSON_VALUE(t.shipping_cost_breakdown, '$.actual_shipping_fee_amount') AS FLOAT64), 0) AS phi_van_chuyen_thuc_te,  -- Phí vận chuyển thực tế
  -- 19.
  IFNULL(SAFE_CAST(JSON_VALUE(t.shipping_cost_breakdown, '$.shipping_fee_discount_amount') AS FLOAT64), 0) AS chiet_khau_phi_van_chuyen_cua_nen_tang,  -- Chiết khấu phí vận chuyển của nền tảng
  -- 20.
  IFNULL(SAFE_CAST(JSON_VALUE(t.shipping_cost_breakdown, '$.customer_paid_shipping_fee_amount') AS FLOAT64), 0) AS chi_phi_van_chuyen_cua_khach_hang,  -- Chi phí vận chuyển của khách hàng
  -- 21.
  IFNULL(SAFE_CAST(JSON_VALUE(t.shipping_cost_breakdown, '$.return_shipping_fee_amount') AS FLOAT64), 0) AS phi_van_chuyen_tra_hang_thuc_te,  -- Phí vận chuyển trả hàng thực tế
  -- 22.
  IFNULL(SAFE_CAST(JSON_VALUE(t.shipping_cost_breakdown, '$.supplementary_component.refunded_customer_shipping_fee_amount') AS FLOAT64), 0) AS phi_van_chuyen_cua_khach_hang_duoc_hoan_lai,  -- Phí vận chuyển của khách hàng được hoàn lại
  -- 23.
  IFNULL(SAFE_CAST(JSON_VALUE(t.shipping_cost_breakdown, '$.shipping_fee_guarantee_reimbursement') AS FLOAT64), 0) AS guarantee_program_reimbursement,  -- Guarantee program reimbursement
  -- 24.
  IFNULL(SAFE_CAST(JSON_VALUE(t.shipping_cost_breakdown, '$.failed_delivery_subsidy_amount') AS FLOAT64), 0) AS tro_cap_giao_hang_khong_thanh_cong,  -- Trợ cấp giao hàng không thành công
  -- 25.
  IFNULL(SAFE_CAST(JSON_VALUE(t.shipping_cost_breakdown, '$.supplementary_component.shipping_fee_subsidy_amount') AS FLOAT64), 0) AS tro_gia_van_chuyen,  -- Trợ giá vận chuyển
  -- 26.
  IFNULL(SAFE_CAST(JSON_VALUE(t.shipping_cost_breakdown, '$.logistics_service_fee') AS FLOAT64), 0) AS phi_van_hanh_logistic,  -- Phí vận hành logistic
  -- 27.
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.affiliate_commission_amount') AS FLOAT64), 0) AS hoa_hong_lien_ket,  -- Hoa hồng liên kết
  -- 28.
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.affiliate_commission_amount_before_pit') AS FLOAT64), 0) AS hoa_hong_lien_ket_truoc_thue_tncn,  -- Hoa hồng liên kết trước thuế TNCN - thuế thu nhập cá nhân
  -- 29.
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.affiliate_commission_amount') AS FLOAT64), 0) - IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.affiliate_commission_amount_before_pit') AS FLOAT64), 0) AS thue_tncn_da_khau_tru,  -- Thuế TNCN đã khấu trừ
  -- 30.
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.affiliate_ads_commission_amount') AS FLOAT64), 0) AS hoa_hong_lien_ket_quang_cao_cua_hang,  -- Hoa hồng liên kết Quảng cáo cửa hàng
  -- 31. (API không có, NULL)
  CAST(NULL AS FLOAT64) AS hoa_hong_qc_cua_hang_lien_ket_truoc_thue_tncn,  -- Hoa hồng của Quảng cáo cửa hàng liên kết trước thuế TNCN
  -- 32. (API không có, NULL)
  CAST(NULL AS FLOAT64) AS thue_tncn_khau_tru_hoa_hong_qc_cua_hang_lien_ket,  -- Thuế thu nhập cá nhân đã được khấu trừ vào khoản hoa hồng của Quảng cáo cửa hàng liên kết
  -- 33.
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.affiliate_partner_commission_amount') AS FLOAT64), 0) AS hoa_hong_cua_doi_tac_lien_ket,  -- Hoa hồng của đối tác liên kết
  -- 34.
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.affiliate_commission_deposit') AS FLOAT64), 0) AS tien_coc_hoa_hong_lien_ket,  -- Tiền cọc hoa hồng liên kết
  -- 35.
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.affiliate_commission_release') AS FLOAT64), 0) AS hoan_hoa_hong_lien_ket,  -- Hoàn hoa hồng liên kết
  -- 36.
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.tap_shop_ads_commission') AS FLOAT64), 0) AS hoa_hong_quang_cao_cua_hang_cua_doi_tac_lien_ket,  -- Hoa hồng quảng cáo cửa hàng của Đối tác liên kết
  -- 37.
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.sfp_service_fee_amount') AS FLOAT64), 0) AS phi_dich_vu_sfp,  -- Phí dịch vụ SFP
  -- 38.
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.bonus_cashback_service_fee_amount') AS FLOAT64), 0) AS phi_dich_vu_hoan_tien_thuong,  -- Phí dịch vụ hoàn tiền thưởng
  -- 39.
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.live_specials_fee_amount') AS FLOAT64), 0) AS phi_dich_vu_uu_dai_dac_biet_tren_live,  -- Phí dịch vụ Ưu đãi đặc biệt trên LIVE
  -- 40.
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.voucher_xtra_service_fee_amount') AS FLOAT64), 0) AS phi_dich_vu_voucher_xtra,  -- Phí dịch vụ Voucher Xtra
  -- 41.
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.vn_fix_infrastructure_fee') AS FLOAT64), 0) AS phi_xu_ly_don_hang,  -- Phí xử lý đơn hàng
  -- 42.
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.external_affiliate_marketing_fee_amount') AS FLOAT64), 0) AS phi_dich_vu_chuong_trinh_eams,  -- Phí dịch vụ Chương trình EAMS
  -- 43.
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.flash_sales_service_fee_amount') AS FLOAT64), 0) AS phi_dich_vu_flash_sale,  -- Phí dịch vụ Flash Sale
  -- 44.
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.tax.vat_amount') AS FLOAT64), 0) AS thue_gtgt_do_tiktok_shop_khau_tru,  -- Thuế GTGT do TikTok Shop khấu trừ
  -- 45.
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.tax.pit_amount') AS FLOAT64), 0) AS thue_tncn_do_tiktok_shop_khau_tru,  -- Thuế TNCN do TikTok Shop khấu trừ
  -- 46.
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.seller_paylater_handling_fee_amount') AS FLOAT64), 0) AS phi_chuong_trinh_tiktok_paylater,  -- Phí chương trình TikTok PayLater
  -- 47. (chưa đối chiếu được, file mẫu toàn 0)
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.campaign_period_fee_cfp_amount') AS FLOAT64), 0) + IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.campaign_period_fee_sp_amount') AS FLOAT64), 0) AS phi_nguon_luc_chien_dich,  -- Phí nguồn lực chiến dịch
  -- 48.
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.shipping_fee_guarantee_service_fee') AS FLOAT64), 0) AS sfr_service_fee,  -- SFR service fee
  -- 49.
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.gmv_max_coupon_fee') AS FLOAT64), 0) AS voucher_gmv_max,  -- Voucher GMV Max
  -- 50. (API không có, NULL)
  CAST(NULL AS FLOAT64) AS thue_ban_hang_cua_voucher_gmv_max,  -- Thuế bán hàng của voucher GMV Max
  -- 51.
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.platform_semi_managed_commission_fee_tax') AS FLOAT64), 0) AS goi_dich_vu_duoc_quan_ly_thue_ban_hang,  -- Gói dịch vụ được quản lý - thuế bán hàng
  -- 52.
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.platform_semi_managed_commission_fee') AS FLOAT64), 0) AS goi_dich_vu_duoc_quan_ly_phi_moi_don_hang,  -- Gói dịch vụ được quản lý - phí mỗi đơn hàng
  -- 53.
  IFNULL(SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.gmv_max_ad_fee_amount') AS FLOAT64), 0) AS phi_quang_cao_gmv_max,  -- Phí quảng cáo GMV Max
  -- 54.
  t.adjustment_amount AS so_tien_dieu_chinh,  -- Số tiền điều chỉnh
  -- 55.
  CAST(COALESCE(t.adjustment_order_id, t.order_id) AS STRING) AS id_don_hang_lien_quan,  -- ID đơn hàng liên quan
  -- 56.
  IFNULL(SAFE_CAST(JSON_VALUE(t.supplementary_component, '$.customer_payment_amount') AS FLOAT64), 0) AS khach_thanh_toan,  -- Khách thanh toán
  -- 57.
  IFNULL(SAFE_CAST(JSON_VALUE(t.supplementary_component, '$.customer_refund_amount') AS FLOAT64), 0) AS tien_hoan_cua_khach,  -- Tiền hoàn của khách
  -- 58.
  IFNULL(SAFE_CAST(JSON_VALUE(t.supplementary_component, '$.seller_cofunded_discount_amount') AS FLOAT64), 0) AS giam_gia_voucher_dong_chi_tra_cua_nguoi_ban,  -- Giảm giá voucher đồng chi trả của người bán
  -- 59.
  IFNULL(SAFE_CAST(JSON_VALUE(t.supplementary_component, '$.seller_cofunded_discount_refund_amount') AS FLOAT64), 0) AS hoan_tien_giam_gia_voucher_dong_chi_tra_cua_nguoi_ban,  -- Hoàn tiền giảm giá voucher đồng chi trả của người bán
  -- 60.
  IFNULL(SAFE_CAST(JSON_VALUE(t.supplementary_component, '$.platform_discount_amount') AS FLOAT64), 0) AS giam_gia_cua_nen_tang,  -- Giảm giá của nền tảng
  -- 61.
  IFNULL(SAFE_CAST(JSON_VALUE(t.supplementary_component, '$.platform_discount_refund_amount') AS FLOAT64), 0) AS hoan_tien_giam_gia_cua_nen_tang,  -- Hoàn tiền giảm giá của nền tảng
  -- 62.
  IFNULL(SAFE_CAST(JSON_VALUE(t.supplementary_component, '$.platform_cofunded_discount_amount') AS FLOAT64), 0) AS giam_gia_voucher_dong_chi_tra_cua_nen_tang,  -- Giảm giá voucher đồng chi trả của nền tảng
  -- 63.
  IFNULL(SAFE_CAST(JSON_VALUE(t.supplementary_component, '$.platform_cofunded_discount_refund_amount') AS FLOAT64), 0) AS hoan_tien_giam_gia_voucher_dong_chi_tra_cua_nen_tang,  -- Hoàn tiền giảm giá voucher đồng chi trả của nền tảng
  -- 64.
  IFNULL(SAFE_CAST(JSON_VALUE(t.shipping_cost_breakdown, '$.supplementary_component.seller_shipping_fee_discount_amount') AS FLOAT64), 0) AS giam_phi_van_chuyen_cua_nguoi_ban,  -- Giảm phí vận chuyển của người bán
  -- 65. (API không có, NULL)
  CAST(NULL AS FLOAT64) AS trong_luong_kien_hang_uoc_tinh,  -- Trọng lượng kiện hàng ước tính
  -- 66. (API không có, NULL)
  CAST(NULL AS FLOAT64) AS trong_luong_kien_hang_duoc_tinh_phi  -- Trọng lượng kiện hàng được tính phí
FROM `dtm.t1_tiktok_brand_statement_transaction_order_tot` t
