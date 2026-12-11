-- Shopee shipping detail (Supership layout, same columns as tiktok_shipping_detail_elton_dtm.sql) from Elton's
-- tables in dataset dtm:
--   t1_shopee_shop_wallet_total       one row per wallet transaction tied to an order (the payout = ESCROW_VERIFIED_ADD /
--                                     _MINUS, later refunds ADJUSTMENT_FOR_RR_AFTER_ESCROW_VERIFIED, lost parcel, ...)
--   t1_shopee_shop_fee_total          the order's escrow detail: fees, shipping, vouchers, taxes, items
--   t1_shopee_shop_order_detail_total the order: status, create time, payment method, carrier
-- Key: ma_giao_dich. The wallet table has no transaction id, so it is built from
-- shop_id | order_id | transaction_type | create_time (unix seconds) | amount, which is unique.
-- Sign convention as Supership: fees are positive, thuc_nhan is what the shop actually receives (= wallet amount).
-- The fee breakdown sits only on the payout row (ESCROW_VERIFIED_*); other rows carry their amount in dieu_chinh.
-- On a payout row: thuc_nhan = doanh_thu - tong_phi + dieu_chinh, where dieu_chinh is what is left over (refunds).
-- Not in Shopee's API / these tables: tracking number, recipient name/phone/address, pickup and delivery time,
-- weight, buyer note, COD fee: NULL.
-- ma_doi_soat: Shopee has no reconciliation session, so the session is the bank withdrawal (withdrawal_id) that paid
-- the money out, matched first-in-first-out. Money that has come into the wallet up to a transaction =
-- the wallet balance right after it + everything withdrawn before it (cancelled withdrawals excluded); the
-- transaction belongs to the first withdrawal whose running total reaches that amount. Using Shopee's own
-- balance keeps this right even where the wallet history has gaps. NULL = still in the wallet, not withdrawn yet.
WITH wallet AS (
  SELECT * FROM `dtm.t1_shopee_shop_wallet_total`
),
cancelled AS (
  SELECT DISTINCT shop_id, withdrawal_id FROM wallet WHERE transaction_type = 'WITHDRAWAL_CANCELLED'
),
wd AS (   -- withdrawals that went through, with the running total paid out
  SELECT
    w.shop_id,
    w.withdrawal_id,
    w.create_time AS wd_time,
    SUM(-w.amount) OVER (PARTITION BY w.shop_id ORDER BY w.create_time, w.withdrawal_id) AS cum_out
  FROM wallet w
  LEFT JOIN cancelled c ON c.shop_id = w.shop_id AND c.withdrawal_id = w.withdrawal_id
  WHERE w.transaction_type = 'WITHDRAWAL_CREATED' AND c.withdrawal_id IS NULL
),
flow AS (  -- order transactions with the total money that has come in up to them
  SELECT t.*, t.current_balance + IFNULL(d.cum_out, 0) AS cum_in
  FROM wallet t
  LEFT JOIN wd d ON d.shop_id = t.shop_id AND d.wd_time < t.create_time
  WHERE t.order_id IS NOT NULL AND t.order_id != ''
  QUALIFY ROW_NUMBER() OVER (PARTITION BY t.shop_id, t.order_id, t.transaction_type, t.create_time,
                                          CAST(ROUND(t.amount) AS INT64)
                             ORDER BY d.wd_time DESC) = 1
),
w AS (
  SELECT f.* EXCEPT (cum_in), CAST(d.withdrawal_id AS STRING) AS ma_doi_soat
  FROM flow f
  LEFT JOIN wd d ON d.shop_id = f.shop_id AND d.cum_out >= f.cum_in - 1
  WHERE f.order_id IS NOT NULL AND f.order_id != ''
  QUALIFY ROW_NUMBER() OVER (PARTITION BY f.shop_id, f.order_id, f.transaction_type, f.create_time,
                                          CAST(ROUND(f.amount) AS INT64)
                             ORDER BY d.cum_out) = 1
),
fee AS (
  SELECT
    f.*,
    (SELECT SUM(SAFE_CAST(JSON_VALUE(x, '$.discounted_price') AS FLOAT64)) FROM UNNEST(JSON_QUERY_ARRAY(f.items)) x) AS items_price,
    (SELECT SUM(SAFE_CAST(JSON_VALUE(x, '$.shopee_discount') AS FLOAT64)) FROM UNNEST(JSON_QUERY_ARRAY(f.items)) x) AS items_shopee_discount
  FROM `dtm.t1_shopee_shop_fee_total` f
  WHERE TRUE
  QUALIFY ROW_NUMBER() OVER (PARTITION BY f.shop_id, f.order_id) = 1   -- the table has duplicate orders
),
o AS (
  SELECT *, payment_method = 'Cash on Delivery' AS is_cod
  FROM `dtm.t1_shopee_shop_order_detail_total`
  WHERE TRUE
  QUALIFY ROW_NUMBER() OVER (PARTITION BY shop_id, order_id ORDER BY create_time DESC) = 1
),
x AS (
  SELECT
    w.*,
    w.transaction_type IN ('ESCROW_VERIFIED_ADD', 'ESCROW_VERIFIED_MINUS') AS is_payout,
    f.items_price, f.items_shopee_discount, f.voucher_from_seller, f.buyer_paid_shipping_fee, f.actual_shipping_fee,
    f.shopee_shipping_rebate, f.reverse_shipping_fee, f.final_return_to_seller_shipping_fee,
    f.rsf_seller_protection_fee_claim_amount, f.commission_fee, f.service_fee, f.seller_transaction_fee,
    f.order_ams_commission_fee, f.shipping_seller_protection_fee_amount, f.withholding_vat_tax, f.withholding_pit_tax
  FROM w
  LEFT JOIN fee f ON f.shop_id = w.shop_id AND f.order_id = w.order_id
),
calc AS (
  SELECT
    x.*,
    IF(is_payout, IFNULL(items_price, 0) + IFNULL(items_shopee_discount, 0) - IFNULL(voucher_from_seller, 0), NULL) AS doanh_thu,
    IF(is_payout, IFNULL(commission_fee, 0) + IFNULL(service_fee, 0) + IFNULL(seller_transaction_fee, 0)
                  + IFNULL(order_ams_commission_fee, 0) + IFNULL(withholding_vat_tax, 0) + IFNULL(withholding_pit_tax, 0),
       NULL) AS tong_phi_san_thue,
    IF(is_payout, IFNULL(actual_shipping_fee, 0) + IFNULL(reverse_shipping_fee, 0) + IFNULL(final_return_to_seller_shipping_fee, 0)
                  - IFNULL(buyer_paid_shipping_fee, 0) - IFNULL(shopee_shipping_rebate, 0)
                  - IFNULL(rsf_seller_protection_fee_claim_amount, 0),
       NULL) AS tong_phi_van_chuyen,
    IF(is_payout, IFNULL(shipping_seller_protection_fee_amount, 0), NULL) AS phi_piship
  FROM x
)
SELECT
  c.company,
  c.brand,
  c.shop                                                  AS name_shop,
  c.shop_id,
  c.ma_doi_soat,                                          -- withdrawal_id that paid it out (see the header)
  CONCAT(c.shop_id, '|', c.order_id, '|', c.transaction_type, '|',
         CAST(UNIX_SECONDS(c.create_time) AS STRING), '|', FORMAT('%.0f', c.amount)) AS ma_giao_dich,   -- KEY
  c.transaction_type                                      AS loai_giao_dich,          -- ESCROW_VERIFIED_ADD / ADJUSTMENT_...
  c.order_id                                              AS ma_don_khach_hang,
  CAST(NULL AS STRING)                                    AS ma_don_van_chuyen,       -- tracking number not in these tables
  o.shipping_carrier                                      AS don_vi_van_chuyen,
  CAST(NULL AS STRING)                                    AS nguoi_nhan,              -- not in these tables
  CAST(NULL AS STRING)                                    AS so_dien_thoai,           -- not in these tables
  IF(c.is_payout, IF(o.is_cod, o.total_amount, 0), NULL)  AS tien_thu_khach,
  IF(c.is_payout, c.items_price, NULL)                    AS tri_gia,
  IF(c.is_payout, IF(o.is_cod, 0, o.total_amount), NULL)  AS tra_truoc,
  c.doanh_thu,
  c.phi_piship                                            AS phi_bao_hiem,            -- Phí dịch vụ PiShip
  IF(c.is_payout, c.actual_shipping_fee, NULL)            AS phi_giao_hang,
  IF(c.is_payout, IFNULL(c.reverse_shipping_fee, 0) + IFNULL(c.final_return_to_seller_shipping_fee, 0), NULL) AS phi_tra_hang,
  CAST(NULL AS FLOAT64)                                   AS phi_thu_ho,              -- Shopee charges no COD fee
  IF(c.is_payout, c.commission_fee, NULL)                 AS phi_hoa_hong_san,        -- Phí cố định
  IF(c.is_payout, c.seller_transaction_fee, NULL)         AS phi_giao_dich,           -- Phí xử lý giao dịch
  IF(c.is_payout, c.order_ams_commission_fee, NULL)       AS phi_affiliate,           -- Phí hoa hồng Tiếp thị liên kết
  c.tong_phi_san_thue,                                    -- + Phí dịch vụ, Thuế GTGT, Thuế TNCN
  c.tong_phi_van_chuyen,                                  -- net: thực tế + trả hàng - người mua trả - trợ giá Shopee - PiShip hoàn
  c.tong_phi_san_thue + c.tong_phi_van_chuyen + c.phi_piship AS tong_phi,
  IF(c.is_payout, c.shopee_shipping_rebate, NULL)         AS khuyen_mai,              -- trợ giá vận chuyển từ Shopee
  IF(c.is_payout,
     c.amount - (c.doanh_thu - (c.tong_phi_san_thue + c.tong_phi_van_chuyen + c.phi_piship)),
     c.amount)                                            AS dieu_chinh,
  c.amount                                                AS thuc_nhan,
  o.order_status                                          AS trang_thai_don,
  c.status                                                AS trang_thai_doi_soat,
  o.create_time                                           AS thoi_gian_tao,
  CAST(NULL AS TIMESTAMP)                                 AS lay_hang_luc,            -- not in these tables
  CAST(NULL AS TIMESTAMP)                                 AS giao_luc,                -- not in these tables
  c.create_time                                           AS hoan_thanh_luc,          -- time the money hit the wallet
  o.checkout_shipping_carrier                             AS goi_cuoc,
  IF(c.is_payout, IF(IFNULL(c.buyer_paid_shipping_fee, 0) != 0, 'Người Nhận', 'Người Gửi'), NULL) AS tra_phi,
  CAST(NULL AS FLOAT64)                                   AS khoi_luong,
  CAST(NULL AS STRING)                                    AS dia_chi,
  CAST(NULL AS STRING)                                    AS phuong_xa,
  CAST(NULL AS STRING)                                    AS quan_huyen,
  CAST(NULL AS STRING)                                    AS tinh_thanh_pho,
  CAST(NULL AS STRING)                                    AS ghi_chu
FROM calc c
LEFT JOIN o ON o.shop_id = c.shop_id AND o.order_id = c.order_id
