-- Shopee INCOME – giống sheet "Doanh thu" của file Doanh thu xuất từ Seller Centre
-- (Tài chính › Doanh thu › Đã thanh toán › Xuất, ví dụ Income.đã phát hành.vn.20261101_20261105.xlsx).
-- Nguồn (Dataform definitions/t1/):
--   dtm.t1_shopee_shop_wallet_total       tiền đơn về ví (ESCROW_VERIFIED_ADD/_MINUS): "Tổng tiền đã thanh toán", ngày thanh toán
--   dtm.t1_shopee_shop_fee_total          chi tiết escrow của đơn: phí, vận chuyển, voucher, thuế, sản phẩm
--   dtm.t1_shopee_shop_order_detail_total đơn hàng: ngày đặt, phương thức thanh toán, ĐVVC, tổng tiền khách trả
-- Mỗi đơn đã về ví có 1 dòng "Order" + 1 dòng "Sku" cho mỗi sản phẩm, như file sàn.
--   Dòng Sku: tiền/phí của đơn được chia cho SKU theo tỷ lệ giá sản phẩm; phí vận chuyển chia theo số lượng (như file sàn).
--   → Cộng tổng thì chỉ cộng dòng Order (don_hang_san_pham = 'Order').
-- Cột 1–53 đúng thứ tự file sàn; sau đó là cột thêm (shop, khóa). Số tiền giữ dấu như file sàn (phí âm).
-- Đã đối chiếu: UME Beauty VN 01–05/11/2026 (68 dòng) và ChaChing 01–07/11/2026.
-- Tiền hoàn sau khi đã thanh toán (ADJUSTMENT_FOR_RR_AFTER_ESCROW_VERIFIED) không nằm ở đây (file sàn để ở sheet riêng).
-- Cột ghi THIẾU: API Shopee không trả.
WITH escrow AS (
  SELECT
    shop_id,
    order_id,
    SUM(amount)                                        AS tong_tien_da_thanh_toan,
    MIN(create_time)                                   AS paid_at,
    STRING_AGG(DISTINCT NULLIF(refund_sn, ''), ', ')   AS ma_yeu_cau_hoan_tien
  FROM `dtm.t1_shopee_shop_wallet_total`
  WHERE transaction_type IN ('ESCROW_VERIFIED_ADD', 'ESCROW_VERIFIED_MINUS')
  GROUP BY shop_id, order_id
),
lost_parcel AS (
  SELECT shop_id, order_id, SUM(amount) AS den_bu_don_mat_hang
  FROM `dtm.t1_shopee_shop_wallet_total`
  WHERE transaction_type = 'LOST_PARCEL_SELLER_ADD'
  GROUP BY shop_id, order_id
),
fee AS (
  SELECT
    f.*,
    (SELECT SUM(SAFE_CAST(JSON_VALUE(x, '$.discounted_price') AS FLOAT64)) FROM UNNEST(JSON_QUERY_ARRAY(f.items)) x)   AS items_price,
    (SELECT SUM(SAFE_CAST(JSON_VALUE(x, '$.shopee_discount') AS FLOAT64)) FROM UNNEST(JSON_QUERY_ARRAY(f.items)) x)    AS items_shopee_discount,
    (SELECT SUM(SAFE_CAST(JSON_VALUE(x, '$.quantity_purchased') AS FLOAT64)) FROM UNNEST(JSON_QUERY_ARRAY(f.items)) x) AS items_qty
  FROM `dtm.t1_shopee_shop_fee_total` f
  WHERE TRUE
  QUALIFY ROW_NUMBER() OVER (PARTITION BY f.shop_id, f.order_id) = 1
),
ord AS (
  SELECT *
  FROM `dtm.t1_shopee_shop_order_detail_total`
  WHERE TRUE
  QUALIFY ROW_NUMBER() OVER (PARTITION BY shop_id, order_id ORDER BY create_time DESC) = 1
),
orders AS (   -- 1 dòng Order mỗi đơn
  SELECT
    f.company, f.brand, f.shop, f.shop_id,
    e.order_id                                          AS ma_don_hang,
    f.tax_code                                          AS ma_so_thue,
    e.ma_yeu_cau_hoan_tien,
    DATE(o.create_time, 'Asia/Ho_Chi_Minh')             AS ngay_dat_hang,
    DATE(e.paid_at, 'Asia/Ho_Chi_Minh')                 AS ngay_hoan_thanh_thanh_toan,
    e.paid_at,
    e.tong_tien_da_thanh_toan,
    IFNULL(f.items_price, 0)                            AS gia_san_pham,
    IFNULL(f.seller_return_refund, 0)                   AS so_tien_hoan_lai,
    IFNULL(f.buyer_paid_shipping_fee, 0)                AS phi_van_chuyen_nguoi_mua_tra,
    0 - IFNULL(f.actual_shipping_fee, 0)                AS phi_van_chuyen_thuc_te,
    IFNULL(f.shopee_shipping_rebate, 0)                 AS phi_van_chuyen_duoc_tro_gia_tu_shopee,
    0 - IFNULL(f.reverse_shipping_fee, 0)               AS phi_van_chuyen_tra_hang_don_tra_hang_hoan_tien,
    IFNULL(f.rsf_seller_protection_fee_claim_amount, 0) AS phi_van_chuyen_duoc_hoan_boi_piship,
    0 - IFNULL(f.final_return_to_seller_shipping_fee, 0) AS phi_van_chuyen_tra_hang_don_giao_khong_thanh_cong,
    IFNULL(f.items_shopee_discount, 0)                  AS san_pham_duoc_tro_gia_tu_shopee,
    0 - IFNULL(f.voucher_from_seller, 0)                AS ma_uu_dai_do_nguoi_ban_chiu,
    0 - IFNULL(f.commission_fee, 0)                     AS phi_co_dinh,
    0 - IFNULL(f.service_fee, 0)                        AS phi_dich_vu,
    0 - IFNULL(f.seller_transaction_fee, 0)             AS phi_xu_ly_giao_dich,
    0 - IFNULL(f.order_ams_commission_fee, 0)           AS phi_hoa_hong_tiep_thi_lien_ket,
    0 - IFNULL(f.shipping_seller_protection_fee_amount, 0) AS phi_dich_vu_piship,
    0 - IFNULL(f.withholding_vat_tax, 0)                AS thue_gtgt,
    0 - IFNULL(f.withholding_pit_tax, 0)                AS thue_tncn,
    f.buyer_user_name                                   AS nguoi_mua,
    o.total_amount                                      AS amount_paid_by_buyer,
    CASE o.payment_method                               -- tên tiếng Anh của API → như file sàn
      WHEN 'Cash on Delivery'              THEN 'Thanh toán khi nhận hàng'
      WHEN 'Credit / Debit Card'           THEN 'Thẻ Tín dụng/Ghi nợ'
      WHEN 'Pay via QR'                    THEN 'Thanh toán QR'
      WHEN 'ShopeePay'                     THEN 'Ví ShopeePay'
      WHEN 'ShopeePay Linked Bank Account' THEN 'TK Ngân hàng liên kết ShopeePay'
      ELSE o.payment_method                             -- Apple Pay, SPayLater… giữ nguyên
    END                                                 AS phuong_thuc_thanh_toan_cua_nguoi_mua,
    NULLIF(f.instalment_plan, 'N/A')                    AS installment_plan,
    f.seller_shipping_discount                          AS phi_van_chuyen_nguoi_ban_ho_tro,
    o.checkout_shipping_carrier                         AS don_vi_van_chuyen,
    o.shipping_carrier                                  AS courier_name,
    ARRAY_TO_STRING(f.seller_voucher_code, ', ')        AS ma_voucher,
    IFNULL(lp.den_bu_don_mat_hang, 0)                   AS den_bu_don_mat_hang,
    0 - IFNULL(f.seller_coin_cash_back, 0)              AS ma_hoan_xu_do_nguoi_ban_chiu,
    0 - IFNULL(f.ads_escrow_top_up_fee_or_technical_support_fee, 0) AS phi_dvht_nap_tien_tu_dong,
    IFNULL(f.trade_in_bonus_seller, 0)                  AS trade_in_bonus_by_seller,
    IFNULL(f.prorated_coins_value_offset_return_items, 0)                 AS hoan_shopee_xu,
    IFNULL(f.prorated_shopee_voucher_offset_return_items, 0)              AS hoan_shopee_voucher,
    IFNULL(f.prorated_payment_channel_promo_bank_offset_return_items, 0)  AS hoan_ngan_hang_khuyen_mai_the_tin_dung,
    IFNULL(f.prorated_payment_channel_promo_shopee_offset_return_items, 0) AS hoan_shopee_khuyen_mai_the_tin_dung,
    f.items,
    f.items_qty
  FROM escrow e
  JOIN fee f ON f.shop_id = e.shop_id AND f.order_id = e.order_id
  LEFT JOIN ord o ON o.shop_id = e.shop_id AND o.order_id = e.order_id
  LEFT JOIN lost_parcel lp ON lp.shop_id = e.shop_id AND lp.order_id = e.order_id
),
all_rows AS (
  SELECT
    o.* EXCEPT (items, items_qty),
    'Order' AS don_hang_san_pham, 0 AS line,
    CAST(NULL AS STRING) AS ma_san_pham, CAST(NULL AS STRING) AS ten_san_pham
  FROM orders o
  UNION ALL
  -- 1 dòng Sku mỗi sản phẩm: tiền/phí chia theo tỷ lệ giá (w), phí vận chuyển chia theo số lượng (q)
  SELECT
    s.company, s.brand, s.shop, s.shop_id, s.ma_don_hang, s.ma_so_thue, s.ma_yeu_cau_hoan_tien,
    s.ngay_dat_hang, s.ngay_hoan_thanh_thanh_toan, s.paid_at,
    ROUND(s.tong_tien_da_thanh_toan * s.w)              AS tong_tien_da_thanh_toan,
    s.item_price                                        AS gia_san_pham,
    ROUND(s.so_tien_hoan_lai * s.w)                     AS so_tien_hoan_lai,
    ROUND(s.phi_van_chuyen_nguoi_mua_tra * s.q)         AS phi_van_chuyen_nguoi_mua_tra,
    ROUND(s.phi_van_chuyen_thuc_te * s.q)               AS phi_van_chuyen_thuc_te,
    ROUND(s.phi_van_chuyen_duoc_tro_gia_tu_shopee * s.q) AS phi_van_chuyen_duoc_tro_gia_tu_shopee,
    ROUND(s.phi_van_chuyen_tra_hang_don_tra_hang_hoan_tien * s.q) AS phi_van_chuyen_tra_hang_don_tra_hang_hoan_tien,
    ROUND(s.phi_van_chuyen_duoc_hoan_boi_piship * s.q)  AS phi_van_chuyen_duoc_hoan_boi_piship,
    ROUND(s.phi_van_chuyen_tra_hang_don_giao_khong_thanh_cong * s.q) AS phi_van_chuyen_tra_hang_don_giao_khong_thanh_cong,
    s.item_shopee_discount                              AS san_pham_duoc_tro_gia_tu_shopee,
    s.item_seller_voucher                               AS ma_uu_dai_do_nguoi_ban_chiu,
    ROUND(s.phi_co_dinh * s.w)                          AS phi_co_dinh,
    ROUND(s.phi_dich_vu * s.w)                          AS phi_dich_vu,
    ROUND(s.phi_xu_ly_giao_dich * s.w)                  AS phi_xu_ly_giao_dich,
    ROUND(s.phi_hoa_hong_tiep_thi_lien_ket * s.w)       AS phi_hoa_hong_tiep_thi_lien_ket,
    CAST(NULL AS FLOAT64)                               AS phi_dich_vu_piship,          -- file sàn để trống ở dòng Sku
    ROUND(s.thue_gtgt * s.w)                            AS thue_gtgt,
    ROUND(s.thue_tncn * s.w)                            AS thue_tncn,
    CAST(NULL AS STRING)                                AS nguoi_mua,                   -- file sàn để trống ở dòng Sku
    CAST(NULL AS FLOAT64)                               AS amount_paid_by_buyer,
    s.phuong_thuc_thanh_toan_cua_nguoi_mua, s.installment_plan,
    CAST(NULL AS FLOAT64)                               AS phi_van_chuyen_nguoi_ban_ho_tro, -- file sàn để trống ở dòng Sku
    s.don_vi_van_chuyen, s.courier_name, s.ma_voucher,
    CAST(NULL AS FLOAT64)                               AS den_bu_don_mat_hang,
    ROUND(s.ma_hoan_xu_do_nguoi_ban_chiu * s.w)         AS ma_hoan_xu_do_nguoi_ban_chiu,
    ROUND(s.phi_dvht_nap_tien_tu_dong * s.w)            AS phi_dvht_nap_tien_tu_dong,
    ROUND(s.trade_in_bonus_by_seller * s.w)             AS trade_in_bonus_by_seller,
    CAST(NULL AS FLOAT64), CAST(NULL AS FLOAT64), CAST(NULL AS FLOAT64), CAST(NULL AS FLOAT64),  -- chi tiết hoàn: chỉ dòng Order
    'Sku', s.pos + 1, s.item_id, s.item_name
  FROM (
    SELECT
      o.*,
      pos,
      JSON_VALUE(x, '$.item_id')   AS item_id,
      JSON_VALUE(x, '$.item_name') AS item_name,
      SAFE_CAST(JSON_VALUE(x, '$.discounted_price') AS FLOAT64)              AS item_price,
      IFNULL(SAFE_CAST(JSON_VALUE(x, '$.shopee_discount') AS FLOAT64), 0)    AS item_shopee_discount,
      0 - IFNULL(SAFE_CAST(JSON_VALUE(x, '$.discount_from_voucher_seller') AS FLOAT64), 0) AS item_seller_voucher,
      IFNULL(SAFE_DIVIDE(SAFE_CAST(JSON_VALUE(x, '$.discounted_price') AS FLOAT64), NULLIF(o.gia_san_pham, 0)), 0) AS w,
      IFNULL(SAFE_DIVIDE(SAFE_CAST(JSON_VALUE(x, '$.quantity_purchased') AS FLOAT64), NULLIF(o.items_qty, 0)), 0) AS q
    FROM orders o, UNNEST(JSON_QUERY_ARRAY(o.items)) x WITH OFFSET pos
  ) s
)
SELECT
  -- Thông tin đơn hàng
  ROW_NUMBER() OVER (PARTITION BY shop_id ORDER BY paid_at, ma_don_hang, line) AS ma_giao_dich,  -- 1 Mã giao dịch (số thứ tự như file sàn; KHÔNG ổn định, không dùng làm khóa)
  don_hang_san_pham,                                    -- 2 Đơn hàng / Sản phẩm
  ma_don_hang,                                          -- 3 Mã đơn hàng
  ma_so_thue,                                           -- 4 Mã Số Thuế (THIẾU với nhiều shop: API trả rỗng, file sàn ghi MST của shop)
  ma_yeu_cau_hoan_tien,                                 -- 5 Mã yêu cầu hoàn tiền
  ma_san_pham,                                          -- 6 Mã sản phẩm
  ten_san_pham,                                         -- 7 Tên sản phẩm
  ngay_dat_hang,                                        -- 8 Ngày đặt hàng
  ngay_hoan_thanh_thanh_toan,                           -- 9 Ngày hoàn thành thanh toán
  'Số dư TK Shopee' AS phuong_thuc_thanh_toan,          -- 10 Phương thức thanh toán (tiền về ví)
  'Đơn thường' AS phan_loai,                            -- 11 Phân Loại (API không có; file sàn luôn "Đơn thường")
  'NO' AS san_pham_ban_chay,                            -- 12 Sản Phẩm Bán Chạy (API không có; file sàn luôn "NO")
  -- Chi tiết doanh thu
  tong_tien_da_thanh_toan,                              -- 13 Tổng tiền đã thanh toán
  gia_san_pham,                                         -- 14 Giá sản phẩm
  so_tien_hoan_lai,                                     -- 15 Số tiền hoàn lại
  phi_van_chuyen_nguoi_mua_tra,                         -- 16 Phí vận chuyển Người mua trả
  phi_van_chuyen_thuc_te,                               -- 17 Phí vận chuyển thực tế
  phi_van_chuyen_duoc_tro_gia_tu_shopee,                -- 18 Phí vận chuyển được trợ giá từ Shopee
  phi_van_chuyen_tra_hang_don_tra_hang_hoan_tien,       -- 19 Phí vận chuyển trả hàng (đơn Trả hàng/hoàn tiền)
  phi_van_chuyen_duoc_hoan_boi_piship,                  -- 20 Phí vận chuyển được hoàn bởi PiShip
  phi_van_chuyen_tra_hang_don_giao_khong_thanh_cong,    -- 21 Phí vận chuyển trả hàng (đơn giao không thành công)
  san_pham_duoc_tro_gia_tu_shopee,                      -- 22 Sản phẩm được trợ giá từ Shopee
  ma_uu_dai_do_nguoi_ban_chiu,                          -- 23 Mã ưu đãi do Người Bán chịu
  CAST(NULL AS FLOAT64) AS ma_uu_dai_dong_tai_tro_do_nguoi_ban_chiu,   -- 24 Mã ưu đãi Đồng Tài Trợ do Người Bán chịu (THIẾU)
  ma_hoan_xu_do_nguoi_ban_chiu,                         -- 25 Mã hoàn xu do Người Bán chịu
  CAST(NULL AS FLOAT64) AS ma_hoan_xu_dong_tai_tro_do_nguoi_ban_chiu,  -- 26 Mã hoàn xu Đồng Tài Trợ do Người Bán chịu (THIẾU)
  phi_co_dinh,                                          -- 27 Phí cố định
  phi_dich_vu,                                          -- 28 Phí Dịch Vụ
  phi_xu_ly_giao_dich,                                  -- 29 Phí xử lý giao dịch
  phi_hoa_hong_tiep_thi_lien_ket,                       -- 30 Phí hoa hồng Tiếp thị liên kết
  phi_dich_vu_piship,                                   -- 31 Phí dịch vụ PiShip
  phi_dvht_nap_tien_tu_dong,                            -- 32 Phí DVHT Nạp Tiền Tự Động (từ doanh thu đơn hàng)
  thue_gtgt,                                            -- 33 Thuế GTGT
  thue_tncn,                                            -- 34 Thuế TNCN
  CAST(NULL AS FLOAT64) AS phi_lap_dat_nguoi_mua_tra,   -- 35 Phí lắp đặt người mua trả (THIẾU)
  CAST(NULL AS FLOAT64) AS phi_lap_dat_thuc_te,         -- 36 Phí lắp đặt thực tế (THIẾU)
  trade_in_bonus_by_seller,                             -- 37 Trade-in Bonus by Seller
  -- Thông tin người mua
  nguoi_mua,                                            -- 38 Người Mua
  amount_paid_by_buyer,                                 -- 39 Amount Paid By Buyer (chỉ dòng Order)
  CAST(NULL AS FLOAT64) AS transaction_fee_rate,        -- 40 Transaction Fee Rate (%) (THIẾU)
  phuong_thuc_thanh_toan_cua_nguoi_mua,                 -- 41 Phương thức thanh toán của Người mua
  CAST(NULL AS STRING) AS buyer_payment_method_details_1, -- 42 Buyer Payment Method Details_1 (THIẾU: API chỉ có tên phương thức, đã ở cột 41)
  installment_plan,                                     -- 43 Installment Plan (if applicable)
  -- Thông tin tham chiếu
  phi_van_chuyen_nguoi_ban_ho_tro,                      -- 44 Phí vận chuyển - Người bán hỗ trợ
  don_vi_van_chuyen,                                    -- 45 Đơn vị vận chuyển
  courier_name,                                         -- 46 Courier Name
  ma_voucher,                                           -- 47 Mã voucher
  den_bu_don_mat_hang,                                  -- 48 Đền bù đơn mất hàng
  -- Chi tiết số tiền hoàn (chỉ dòng Order; từ các cột prorated_*_offset_return_items của escrow)
  IF(don_hang_san_pham = 'Order', so_tien_hoan_lai, NULL) AS hoan_gia_san_pham_sau_khuyen_mai,  -- 49 Giá sản phẩm (sau khuyến mãi)
  hoan_shopee_xu,                                       -- 50 Shopee xu
  hoan_shopee_voucher,                                  -- 51 Shopee voucher
  hoan_ngan_hang_khuyen_mai_the_tin_dung,               -- 52 Ngân hàng khuyến mãi thanh toán trên Thẻ Tín Dụng
  hoan_shopee_khuyen_mai_the_tin_dung,                  -- 53 Shopee khuyến mãi thanh toán trên Thẻ Tín Dụng
  -- ---- cột thêm (không có trong file sàn) ----
  company,
  brand,
  shop,
  shop_id,
  CONCAT(shop_id, '|', ma_don_hang, '|', CAST(line AS STRING)) AS ma_dong   -- KHÓA: line 0 = dòng Order, 1..n = dòng Sku thứ n
FROM all_rows
