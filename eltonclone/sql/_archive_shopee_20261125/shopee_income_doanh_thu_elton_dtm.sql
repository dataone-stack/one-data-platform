-- Shopee income, same columns as the "Doanh thu" sheet of the Seller Centre income export
-- (Tài chính > Doanh thu > Xuất báo cáo), from Elton's tables in dataset dtm:
--   t1_shopee_shop_wallet_total       the order's payout to the Shopee wallet (ESCROW_VERIFIED_ADD / _MINUS):
--                                     "Tổng tiền đã thanh toán" and "Ngày hoàn thành thanh toán"
--   t1_shopee_shop_fee_total          the order's escrow detail: fees, shipping, vouchers, taxes, items
--   t1_shopee_shop_order_detail_total the order: order date, buyer payment method, carrier (optional join)
-- One "Order" row per paid-out order plus one "Sku" row per item, like the export (Sku rows carry only the item's
-- own amounts, so sum the Order rows for totals).
-- Checked against an export (ChaChing, 2026-11-01..07, 112 orders): every mapped column matches on every order.
-- Refunds settled later (ADJUSTMENT_FOR_RR_AFTER_ESCROW_VERIFIED) are not here: the export lists them in its
-- "Adjustment" sheet. Amounts keep the export's signs (fees negative). Columns Shopee's API does not return are NULL.
WITH escrow AS (
  SELECT
    shop_id,
    order_id,
    SUM(amount)                                                        AS tong_tien_da_thanh_toan,
    MIN(create_time)                                                   AS paid_at,
    STRING_AGG(DISTINCT NULLIF(refund_sn, ''), ', ')                   AS ma_yeu_cau_hoan_tien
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
    (SELECT SUM(SAFE_CAST(JSON_VALUE(x, '$.discounted_price') AS FLOAT64)) FROM UNNEST(JSON_QUERY_ARRAY(f.items)) x) AS items_price,
    (SELECT SUM(SAFE_CAST(JSON_VALUE(x, '$.shopee_discount') AS FLOAT64)) FROM UNNEST(JSON_QUERY_ARRAY(f.items)) x) AS items_shopee_discount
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
orders AS (
  SELECT
    f.company,
    f.brand,
    f.shop,
    f.shop_id,
    'Order'                                                            AS don_hang_san_pham,
    e.order_id                                                         AS ma_don_hang,
    f.tax_code                                                         AS ma_so_thue,
    e.ma_yeu_cau_hoan_tien,
    CAST(NULL AS STRING)                                               AS ma_san_pham,
    CAST(NULL AS STRING)                                               AS ten_san_pham,
    DATE(o.create_time, 'Asia/Ho_Chi_Minh')                            AS ngay_dat_hang,
    DATE(e.paid_at, 'Asia/Ho_Chi_Minh')                                AS ngay_hoan_thanh_thanh_toan,
    e.paid_at,
    'Số dư TK Shopee'                                                  AS phuong_thuc_thanh_toan,   -- payout to the wallet
    -- Chi tiết doanh thu
    e.tong_tien_da_thanh_toan,
    f.items_price                                                      AS gia_san_pham,
    -- not in the API: what is left of the payout once every other component is taken off
    e.tong_tien_da_thanh_toan - IFNULL(f.items_price, 0) - IFNULL(f.items_shopee_discount, 0)
      - (IFNULL(f.buyer_paid_shipping_fee, 0) - IFNULL(f.actual_shipping_fee, 0) + IFNULL(f.shopee_shipping_rebate, 0)
         - IFNULL(f.reverse_shipping_fee, 0) + IFNULL(f.rsf_seller_protection_fee_claim_amount, 0)
         - IFNULL(f.final_return_to_seller_shipping_fee, 0) - IFNULL(f.voucher_from_seller, 0)
         - IFNULL(f.commission_fee, 0) - IFNULL(f.service_fee, 0) - IFNULL(f.seller_transaction_fee, 0)
         - IFNULL(f.order_ams_commission_fee, 0) - IFNULL(f.shipping_seller_protection_fee_amount, 0)
         - IFNULL(f.withholding_vat_tax, 0) - IFNULL(f.withholding_pit_tax, 0))
                                                                       AS so_tien_hoan_lai,
    f.buyer_paid_shipping_fee                                          AS phi_van_chuyen_nguoi_mua_tra,
    -f.actual_shipping_fee                                             AS phi_van_chuyen_thuc_te,
    f.shopee_shipping_rebate                                           AS phi_van_chuyen_duoc_tro_gia_tu_shopee,
    -f.reverse_shipping_fee                                            AS phi_van_chuyen_tra_hang_don_tra_hang_hoan_tien,
    f.rsf_seller_protection_fee_claim_amount                           AS phi_van_chuyen_duoc_hoan_boi_piship,
    -f.final_return_to_seller_shipping_fee                             AS phi_van_chuyen_tra_hang_don_giao_khong_thanh_cong,
    f.items_shopee_discount                                            AS san_pham_duoc_tro_gia_tu_shopee,
    -f.voucher_from_seller                                             AS ma_uu_dai_do_nguoi_ban_chiu,
    -f.commission_fee                                                  AS phi_co_dinh,
    -f.service_fee                                                     AS phi_dich_vu,
    -f.seller_transaction_fee                                          AS phi_xu_ly_giao_dich,
    -f.order_ams_commission_fee                                        AS phi_hoa_hong_tiep_thi_lien_ket,
    -f.shipping_seller_protection_fee_amount                           AS phi_dich_vu_piship,
    -f.withholding_vat_tax                                             AS thue_gtgt,
    -f.withholding_pit_tax                                             AS thue_tncn,
    -- Thông tin người mua / tham chiếu
    f.buyer_user_name                                                  AS nguoi_mua,
    CASE o.payment_method                                              -- the API's English names, as the export shows them
      WHEN 'Cash on Delivery' THEN 'Thanh toán khi nhận hàng'
      WHEN 'Credit / Debit Card' THEN 'Thẻ Tín dụng/Ghi nợ'
      WHEN 'Pay via QR' THEN 'Thanh toán QR'
      WHEN 'ShopeePay' THEN 'Ví ShopeePay'
      WHEN 'ShopeePay Linked Bank Account' THEN 'TK Ngân hàng liên kết ShopeePay'
      ELSE o.payment_method                                            -- Apple Pay, SPayLater, ... are the same
    END                                                                AS phuong_thuc_thanh_toan_cua_nguoi_mua,
    f.instalment_plan                                                  AS installment_plan,
    f.seller_shipping_discount                                         AS phi_van_chuyen_nguoi_ban_ho_tro,
    o.checkout_shipping_carrier                                        AS don_vi_van_chuyen,
    o.shipping_carrier                                                 AS courier_name,
    ARRAY_TO_STRING(f.seller_voucher_code, ', ')                       AS ma_voucher,
    lp.den_bu_don_mat_hang,
    f.items
  FROM escrow e
  JOIN fee f ON f.shop_id = e.shop_id AND f.order_id = e.order_id
  LEFT JOIN ord o ON o.shop_id = e.shop_id AND o.order_id = e.order_id
  LEFT JOIN lost_parcel lp ON lp.shop_id = e.shop_id AND lp.order_id = e.order_id
),
all_rows AS (
  SELECT * EXCEPT (items), 0 AS line
  FROM orders
  UNION ALL
  -- one Sku row per item, with the item's own amounts only
  SELECT
    company, brand, shop, shop_id,
    'Sku', ma_don_hang, ma_so_thue, ma_yeu_cau_hoan_tien,
    JSON_VALUE(x, '$.item_id'),
    JSON_VALUE(x, '$.item_name'),
    ngay_dat_hang, ngay_hoan_thanh_thanh_toan, paid_at, phuong_thuc_thanh_toan,
    NULL,
    SAFE_CAST(JSON_VALUE(x, '$.discounted_price') AS FLOAT64),
    NULL, NULL, NULL, NULL, NULL, NULL, NULL,
    SAFE_CAST(JSON_VALUE(x, '$.shopee_discount') AS FLOAT64),
    -SAFE_CAST(JSON_VALUE(x, '$.discount_from_voucher_seller') AS FLOAT64),
    NULL, NULL, NULL, NULL, NULL, NULL, NULL,
    NULL, phuong_thuc_thanh_toan_cua_nguoi_mua, installment_plan, NULL, don_vi_van_chuyen, courier_name, ma_voucher, NULL,
    pos + 1
  FROM orders, UNNEST(JSON_QUERY_ARRAY(items)) x WITH OFFSET pos
)
SELECT
  company,
  brand,
  shop,
  shop_id,
  -- Thông tin đơn hàng
  ROW_NUMBER() OVER (PARTITION BY shop_id ORDER BY paid_at, ma_don_hang, line) AS ma_giao_dich,  -- Mã giao dịch (row number, as in the export)
  don_hang_san_pham,                       -- Đơn hàng / Sản phẩm
  ma_don_hang,                             -- Mã đơn hàng
  ma_so_thue,                              -- Mã Số Thuế
  ma_yeu_cau_hoan_tien,                    -- Mã yêu cầu hoàn tiền
  ma_san_pham,                             -- Mã sản phẩm
  ten_san_pham,                            -- Tên sản phẩm
  ngay_dat_hang,                           -- Ngày đặt hàng
  ngay_hoan_thanh_thanh_toan,              -- Ngày hoàn thành thanh toán
  phuong_thuc_thanh_toan,                  -- Phương thức thanh toán
  CAST(NULL AS STRING) AS phan_loai,       -- Phân Loại (not in the API)
  CAST(NULL AS STRING) AS san_pham_ban_chay, -- Sản Phẩm Bán Chạy (not in the API)
  -- Chi tiết doanh thu
  tong_tien_da_thanh_toan,                 -- Tổng tiền đã thanh toán
  gia_san_pham,                            -- Giá sản phẩm
  so_tien_hoan_lai,                        -- Số tiền hoàn lại
  phi_van_chuyen_nguoi_mua_tra,            -- Phí vận chuyển Người mua trả
  phi_van_chuyen_thuc_te,                  -- Phí vận chuyển thực tế
  phi_van_chuyen_duoc_tro_gia_tu_shopee,   -- Phí vận chuyển được trợ giá từ Shopee
  phi_van_chuyen_tra_hang_don_tra_hang_hoan_tien,    -- Phí vận chuyển trả hàng (đơn Trả hàng/hoàn tiền)
  phi_van_chuyen_duoc_hoan_boi_piship,     -- Phí vận chuyển được hoàn bởi PiShip
  phi_van_chuyen_tra_hang_don_giao_khong_thanh_cong, -- Phí vận chuyển trả hàng (đơn giao không thành công)
  san_pham_duoc_tro_gia_tu_shopee,         -- Sản phẩm được trợ giá từ Shopee
  ma_uu_dai_do_nguoi_ban_chiu,             -- Mã ưu đãi do Người Bán chịu
  CAST(NULL AS FLOAT64) AS ma_uu_dai_dong_tai_tro_do_nguoi_ban_chiu, -- Mã ưu đãi Đồng Tài Trợ do Người Bán chịu (not in the API)
  CAST(NULL AS FLOAT64) AS ma_hoan_xu_do_nguoi_ban_chiu,             -- Mã hoàn xu do Người Bán chịu (not in the API)
  CAST(NULL AS FLOAT64) AS ma_hoan_xu_dong_tai_tro_do_nguoi_ban_chiu, -- Mã hoàn xu Đồng Tài Trợ do Người Bán chịu (not in the API)
  phi_co_dinh,                             -- Phí cố định
  phi_dich_vu,                             -- Phí Dịch Vụ
  phi_xu_ly_giao_dich,                     -- Phí xử lý giao dịch
  phi_hoa_hong_tiep_thi_lien_ket,          -- Phí hoa hồng Tiếp thị liên kết
  phi_dich_vu_piship,                      -- Phí dịch vụ PiShip
  CAST(NULL AS FLOAT64) AS phi_dvht_nap_tien_tu_dong,  -- Phí DVHT Nạp Tiền Tự Động (not in the API)
  thue_gtgt,                               -- Thuế GTGT
  thue_tncn,                               -- Thuế TNCN
  CAST(NULL AS FLOAT64) AS phi_lap_dat_nguoi_mua_tra,  -- Phí lắp đặt người mua trả (not in the API)
  CAST(NULL AS FLOAT64) AS phi_lap_dat_thuc_te,        -- Phí lắp đặt thực tế (not in the API)
  CAST(NULL AS FLOAT64) AS trade_in_bonus_by_seller,   -- Trade-in Bonus by Seller (not in the API)
  -- Thông tin người mua
  nguoi_mua,                               -- Người Mua
  CAST(NULL AS FLOAT64) AS amount_paid_by_buyer,       -- Amount Paid By Buyer (not in these tables)
  CAST(NULL AS FLOAT64) AS transaction_fee_rate,       -- Transaction Fee Rate (%) (not in these tables)
  phuong_thuc_thanh_toan_cua_nguoi_mua,    -- Phương thức thanh toán của Người mua
  CAST(NULL AS STRING) AS buyer_payment_method_details_1, -- Buyer Payment Method Details_1 (not in the API)
  installment_plan,                        -- Installment Plan (if applicable)
  -- Thông tin tham chiếu
  phi_van_chuyen_nguoi_ban_ho_tro,         -- Phí vận chuyển - Người bán hỗ trợ
  don_vi_van_chuyen,                       -- Đơn vị vận chuyển
  courier_name,                            -- Courier Name
  ma_voucher,                              -- Mã voucher
  den_bu_don_mat_hang,                     -- Đền bù đơn mất hàng
  -- Chi tiết số tiền hoàn (breakdown of a refund: not in the API)
  CAST(NULL AS FLOAT64) AS hoan_gia_san_pham_sau_khuyen_mai,        -- Giá sản phẩm (sau khuyến mãi)
  CAST(NULL AS FLOAT64) AS hoan_shopee_xu,                          -- Shopee xu
  CAST(NULL AS FLOAT64) AS hoan_shopee_voucher,                     -- Shopee voucher
  CAST(NULL AS FLOAT64) AS hoan_ngan_hang_khuyen_mai_the_tin_dung,  -- Ngân hàng khuyến mãi thanh toán trên Thẻ Tín Dụng
  CAST(NULL AS FLOAT64) AS hoan_shopee_khuyen_mai_the_tin_dung      -- Shopee khuyến mãi thanh toán trên Thẻ Tín Dụng
FROM all_rows
