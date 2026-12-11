-- TikTok Shop INCOME – giống sheet "Chi tiết đơn hàng" của file xuất Seller Center
-- (Tài chính › Thu nhập › Xuất, ví dụ income_20261125145834(UTC+7).xlsx).
-- Nguồn: dtm.t1_tiktok_brand_statement_transaction_order_tot (Dataform definitions/t1/, gộp bảng
--   *_statement_transaction_order của Elton = API /finance/202309/statements/{id}/statement_transactions).
-- 1 dòng = 1 giao dịch quyết toán (đơn hàng hoặc điều chỉnh) trong 1 statement.
-- Cột 1–66: đúng thứ tự và ý nghĩa cột file sàn (tên tiếng Việt ở comment). Tên cột viết thường không dấu để
--   reverse ETL của Elton sang Postgres tạo bảng được (không nhận tên có dấu/khoảng trắng, tối đa 63 ký tự).
-- Sau cột 66: các cột thêm để phân biệt shop và làm khóa (file sàn chỉ có 1 shop nên không cần).
-- Số tiền giữ dấu như file sàn: phí là số âm. Ngày theo giờ VN (UTC+7) như file sàn.
-- Cột API không trả: NULL (ghi "API không có").
WITH t AS (
  SELECT
    t.*,
    SAFE.PARSE_JSON(t.revenue_breakdown)       AS rv,
    SAFE.PARSE_JSON(t.fee_tax_breakdown)       AS ft,
    SAFE.PARSE_JSON(t.shipping_cost_breakdown) AS sc,
    SAFE.PARSE_JSON(t.supplementary_component) AS sp
  FROM `dtm.t1_tiktok_brand_statement_transaction_order_tot` t
)
SELECT
  CAST(COALESCE(t.order_id, t.adjustment_id, t.id) AS STRING)                    AS id_don_hang_dieu_chinh,                     -- 1 ID đơn hàng/điều chỉnh
  CASE t.type
    WHEN 'ORDER'                          THEN 'Đơn hàng'
    WHEN 'PLATFORM_REIMBURSEMENT'         THEN 'Khoản bồi hoàn của nền tảng'
    WHEN 'LOGISTICS_REIMBURSEMENT'        THEN 'Bồi hoàn phí vận chuyển'
    WHEN 'GMV_PAYMENT_FOR_TIKTOK_ADS'     THEN 'GMV thanh toán cho Quảng cáo TikTok'
    WHEN 'MARKETING_BENEFITS_PACKAGE_FEE' THEN 'Phí gói lợi ích marketing'
    WHEN 'MARKETING_BENEFIT_PACKAGE_FEE'  THEN 'Phí gói lợi ích marketing bổ sung'
    WHEN 'DEDUCTIONS_INCURRED_BY_SELLER'  THEN 'Các khoản giảm trừ do người bán chịu'
    WHEN 'PLATFORM_COMMISSION_ADJUSTMENT' THEN 'Điều chỉnh hoa hồng của nền tảng'
    ELSE t.type
  END                                                                            AS loai_giao_dich,                             -- 2 Loại giao dịch
  DATE(t.order_create_time, 'Asia/Ho_Chi_Minh')                                  AS thoi_gian_tao_don_hang,                     -- 3 Thời gian tạo đơn hàng
  DATE(t.statement_create_time, 'Asia/Ho_Chi_Minh')                              AS thoi_gian_quyet_toan_don_hang,              -- 4 Thời gian quyết toán đơn hàng
  t.statement_currency                                                           AS don_vi_tien_te,                             -- 5 Đơn vị tiền tệ
  t.settlement_amount                                                            AS tong_so_tien_quyet_toan,                    -- 6 Tổng số tiền quyết toán
  t.revenue_amount                                                               AS tong_doanh_thu,                             -- 7 Tổng doanh thu
  IFNULL(LAX_FLOAT64(rv.subtotal_before_discount_amount), 0)
    + IFNULL(LAX_FLOAT64(rv.seller_discount_amount), 0)                          AS tong_phu_sau_giam_gia_cua_nguoi_ban,        -- 8 Tổng phụ sau giảm giá của người bán
  IFNULL(LAX_FLOAT64(rv.subtotal_before_discount_amount), 0)                     AS tong_phu_truoc_giam_gia,                    -- 9 Tổng phụ trước giảm giá
  IFNULL(LAX_FLOAT64(rv.seller_discount_amount), 0)                              AS giam_gia_cua_nguoi_ban,                     -- 10 Giảm giá của người bán
  IFNULL(LAX_FLOAT64(rv.refund_subtotal_before_discount_amount), 0)
    + IFNULL(LAX_FLOAT64(rv.seller_discount_refund_amount), 0)                   AS tong_phu_hoan_tien_sau_giam_gia_nguoi_ban,  -- 11 Tổng phụ của khoản hoàn tiền sau giảm giá của người bán
  IFNULL(LAX_FLOAT64(rv.refund_subtotal_before_discount_amount), 0)              AS tong_phu_hoan_tien_truoc_giam_gia_nguoi_ban, -- 12 Tổng phụ hoàn tiền trước giảm giá của người bán
  IFNULL(LAX_FLOAT64(rv.seller_discount_refund_amount), 0)                       AS khoan_hoan_tien_giam_gia_cua_nguoi_ban,     -- 13 Khoản hoàn tiền giảm giá của người bán
  IFNULL(t.fee_tax_amount, 0) + IFNULL(t.shipping_cost_amount, 0)                AS tong_phi,                                   -- 14 Tổng phí
  IFNULL(LAX_FLOAT64(ft.fee.transaction_fee_amount), 0)                          AS phi_giao_dich,                              -- 15 Phí giao dịch
  IFNULL(LAX_FLOAT64(ft.fee.platform_commission_amount), 0)                      AS phi_hoa_hong_cua_tiktok_shop,               -- 16 Phí hoa hồng của TikTok Shop
  IFNULL(t.shipping_cost_amount, 0)                                              AS phi_van_chuyen_cua_nguoi_ban,               -- 17 Phí vận chuyển của người bán
  IFNULL(LAX_FLOAT64(sc.actual_shipping_fee_amount), 0)                          AS phi_van_chuyen_thuc_te,                     -- 18 Phí vận chuyển thực tế
  IFNULL(LAX_FLOAT64(sc.shipping_fee_discount_amount), 0)                        AS chiet_khau_phi_van_chuyen_cua_nen_tang,     -- 19 Chiết khấu phí vận chuyển của nền tảng
  IFNULL(LAX_FLOAT64(sc.supplementary_component.customer_shipping_fee), 0)       AS chi_phi_van_chuyen_cua_khach_hang,          -- 20 Chi phí vận chuyển của khách hàng (không dùng customer_paid_shipping_fee_amount: lệch ở đơn hoàn phí ship)
  IFNULL(LAX_FLOAT64(sc.return_shipping_fee_amount), 0)                          AS phi_van_chuyen_tra_hang_thuc_te,            -- 21 Phí vận chuyển trả hàng thực tế
  IFNULL(LAX_FLOAT64(sc.supplementary_component.refunded_customer_shipping_fee_amount), 0)
                                                                                 AS phi_van_chuyen_cua_khach_hang_duoc_hoan_lai, -- 22 Phí vận chuyển của khách hàng được hoàn lại
  IFNULL(LAX_FLOAT64(sc.shipping_fee_guarantee_reimbursement), 0)                AS hoan_tien_chuong_trinh_dam_bao,             -- 23 Hoàn tiền chương trình đảm bảo
  IFNULL(LAX_FLOAT64(sc.failed_delivery_subsidy_amount), 0)                      AS tro_cap_giao_hang_khong_thanh_cong,         -- 24 Trợ cấp giao hàng không thành công
  IFNULL(LAX_FLOAT64(sc.supplementary_component.shipping_fee_subsidy_amount), 0) AS tro_gia_van_chuyen,                         -- 25 Trợ giá vận chuyển
  IFNULL(LAX_FLOAT64(sc.logistics_service_fee), 0)                               AS phi_van_hanh_logistic,                      -- 26 Phí vận hành logistic
  IFNULL(LAX_FLOAT64(ft.fee.affiliate_commission_amount), 0)                     AS hoa_hong_lien_ket,                          -- 27 Hoa hồng liên kết
  IFNULL(LAX_FLOAT64(ft.fee.affiliate_commission_amount_before_pit), 0)          AS hoa_hong_lien_ket_truoc_thue_tncn,          -- 28 Hoa hồng liên kết trước thuế TNCN
  IFNULL(LAX_FLOAT64(ft.fee.affiliate_commission_amount), 0)
    - IFNULL(LAX_FLOAT64(ft.fee.affiliate_commission_amount_before_pit), 0)      AS thue_tncn_da_khau_tru,                      -- 29 Thuế TNCN đã khấu trừ
  IFNULL(LAX_FLOAT64(ft.fee.affiliate_ads_commission_amount), 0)                 AS hoa_hong_lien_ket_quang_cao_cua_hang,       -- 30 Hoa hồng liên kết Quảng cáo cửa hàng
  IFNULL(LAX_FLOAT64(ft.fee.affiliate_ads_commission_amount), 0)                 AS hoa_hong_qc_cua_hang_lien_ket_truoc_thue_tncn, -- 31 Hoa hồng của QC cửa hàng liên kết trước thuế TNCN (API không tách thuế: = cột 30)
  0.0                                                                            AS thue_tncn_khau_tru_hoa_hong_qc_cua_hang_lien_ket, -- 32 Thuế TNCN khấu trừ vào hoa hồng QC cửa hàng liên kết (API không có)
  IFNULL(LAX_FLOAT64(ft.fee.affiliate_partner_commission_amount), 0)             AS hoa_hong_cua_doi_tac_lien_ket,              -- 33 Hoa hồng của đối tác liên kết
  IFNULL(LAX_FLOAT64(ft.fee.affiliate_commission_deposit), 0)                    AS tien_coc_hoa_hong_lien_ket,                 -- 34 Tiền cọc hoa hồng liên kết
  IFNULL(LAX_FLOAT64(ft.fee.affiliate_commission_release), 0)                    AS hoan_hoa_hong_lien_ket,                     -- 35 Hoàn hoa hồng liên kết
  IFNULL(LAX_FLOAT64(ft.fee.tap_shop_ads_commission), 0)                         AS hoa_hong_quang_cao_cua_hang_cua_doi_tac_lien_ket, -- 36 Hoa hồng quảng cáo cửa hàng của Đối tác liên kết
  IFNULL(LAX_FLOAT64(ft.fee.sfp_service_fee_amount), 0)                          AS phi_dich_vu_sfp,                            -- 37 Phí dịch vụ SFP
  IFNULL(LAX_FLOAT64(ft.fee.bonus_cashback_service_fee_amount), 0)               AS phi_dich_vu_hoan_tien_thuong,               -- 38 Phí dịch vụ hoàn tiền thưởng
  IFNULL(LAX_FLOAT64(ft.fee.live_specials_fee_amount), 0)                        AS phi_dich_vu_uu_dai_dac_biet_tren_live,      -- 39 Phí dịch vụ Ưu đãi đặc biệt trên LIVE
  IFNULL(LAX_FLOAT64(ft.fee.voucher_xtra_service_fee_amount), 0)                 AS phi_dich_vu_voucher_xtra,                   -- 40 Phí dịch vụ Voucher Xtra
  IFNULL(LAX_FLOAT64(ft.fee.vn_fix_infrastructure_fee), 0)                       AS phi_xu_ly_don_hang,                         -- 41 Phí xử lý đơn hàng
  IFNULL(LAX_FLOAT64(ft.fee.external_affiliate_marketing_fee_amount), 0)         AS phi_dich_vu_chuong_trinh_eams,              -- 42 Phí dịch vụ Chương trình EAMS
  IFNULL(LAX_FLOAT64(ft.fee.flash_sales_service_fee_amount), 0)                  AS phi_dich_vu_flash_sale,                     -- 43 Phí dịch vụ Flash Sale
  IFNULL(LAX_FLOAT64(ft.tax.vat_amount), 0)                                      AS thue_gtgt_do_tiktok_shop_khau_tru,          -- 44 Thuế GTGT do TikTok Shop khấu trừ
  IFNULL(LAX_FLOAT64(ft.tax.pit_amount), 0)                                      AS thue_tncn_do_tiktok_shop_khau_tru,          -- 45 Thuế TNCN do TikTok Shop khấu trừ
  IFNULL(LAX_FLOAT64(ft.fee.seller_paylater_handling_fee_amount), 0)             AS phi_chuong_trinh_tiktok_paylater,           -- 46 Phí chương trình TikTok PayLater
  IFNULL(LAX_FLOAT64(ft.fee.campaign_period_fee_cfp_amount), 0)
    + IFNULL(LAX_FLOAT64(ft.fee.campaign_period_fee_sp_amount), 0)               AS phi_nguon_luc_chien_dich,                   -- 47 Phí nguồn lực chiến dịch
  IFNULL(LAX_FLOAT64(ft.fee.shipping_fee_guarantee_service_fee), 0)              AS phi_dich_vu_sfr,                            -- 48 Phí dịch vụ SFR
  IFNULL(LAX_FLOAT64(ft.fee.gmv_max_coupon_fee), 0)                              AS voucher_gmv_max,                            -- 49 Voucher GMV Max
  0.0                                                                            AS thue_ban_hang_cua_voucher_gmv_max,          -- 50 Thuế bán hàng của voucher GMV Max (API không có)
  IFNULL(LAX_FLOAT64(ft.fee.platform_semi_managed_commission_fee_tax), 0)        AS goi_dich_vu_duoc_quan_ly_thue_ban_hang,     -- 51 Gói dịch vụ được quản lý (thuế bán hàng)
  IFNULL(LAX_FLOAT64(ft.fee.platform_semi_managed_commission_fee), 0)            AS goi_dich_vu_duoc_quan_ly_phi_moi_don_hang,  -- 52 Gói dịch vụ được quản lý (phí mỗi đơn hàng)
  IFNULL(LAX_FLOAT64(ft.fee.gmv_max_ad_fee_amount), 0)                           AS phi_quang_cao_gmv_max,                      -- 53 Phí quảng cáo GMV Max
  IFNULL(t.adjustment_amount, 0)                                                 AS so_tien_dieu_chinh,                         -- 54 Số tiền điều chỉnh
  CAST(COALESCE(t.adjustment_order_id, t.order_id) AS STRING)                    AS id_don_hang_lien_quan,                      -- 55 ID đơn hàng liên quan
  IFNULL(LAX_FLOAT64(sp.customer_payment_amount), 0)                             AS khach_thanh_toan,                           -- 56 Khách thanh toán
  IFNULL(LAX_FLOAT64(sp.customer_refund_amount), 0)                              AS tien_hoan_cua_khach,                        -- 57 Tiền hoàn của khách
  IFNULL(LAX_FLOAT64(sp.seller_cofunded_discount_amount), 0)                     AS giam_gia_voucher_dong_chi_tra_cua_nguoi_ban, -- 58 Giảm giá voucher đồng chi trả của người bán
  IFNULL(LAX_FLOAT64(sp.seller_cofunded_discount_refund_amount), 0)              AS hoan_tien_giam_gia_voucher_dong_chi_tra_nguoi_ban, -- 59 Hoàn tiền giảm giá voucher đồng chi trả của người bán
  IFNULL(LAX_FLOAT64(sp.platform_discount_amount), 0)                            AS giam_gia_cua_nen_tang,                      -- 60 Giảm giá của nền tảng
  IFNULL(LAX_FLOAT64(sp.platform_discount_refund_amount), 0)                     AS hoan_tien_giam_gia_cua_nen_tang,            -- 61 Hoàn tiền giảm giá của nền tảng
  IFNULL(LAX_FLOAT64(sp.platform_cofunded_discount_amount), 0)                   AS giam_gia_voucher_dong_chi_tra_cua_nen_tang, -- 62 Giảm giá voucher đồng chi trả của nền tảng
  IFNULL(LAX_FLOAT64(sp.platform_cofunded_discount_refund_amount), 0)            AS hoan_tien_giam_gia_voucher_dong_chi_tra_nen_tang, -- 63 Hoàn tiền giảm giá voucher đồng chi trả của nền tảng
  IFNULL(LAX_FLOAT64(sc.supplementary_component.seller_shipping_fee_discount_amount), 0)
                                                                                 AS giam_phi_van_chuyen_cua_nguoi_ban,          -- 64 Giảm phí vận chuyển của người bán
  CAST(NULL AS FLOAT64)                                                          AS trong_luong_kien_hang_uoc_tinh,             -- 65 Trọng lượng kiện hàng ước tính, gram (THIẾU: statement transaction không có; cần API package)
  CAST(NULL AS FLOAT64)                                                          AS trong_luong_kien_hang_duoc_tinh_phi,        -- 66 Trọng lượng kiện hàng được tính phí, gram (THIẾU: như trên)
  -- ---- cột thêm (không có trong file sàn) ----
  t.company,
  t.brand,
  t.shop,
  t.shop_id,
  CAST(t.statement_id AS STRING)                                                 AS statement_id,                               -- kỳ quyết toán
  t.type                                                                         AS loai_giao_dich_goc,                         -- mã loại giao dịch của API
  CAST(t.id AS STRING)                                                           AS ma_giao_dich                                -- KHÓA: duy nhất mỗi dòng
FROM t
