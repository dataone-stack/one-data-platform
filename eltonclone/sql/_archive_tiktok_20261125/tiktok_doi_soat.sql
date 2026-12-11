-- TikTok Shop reconciliation in the same layout as Supership's 2 tables, built from the connector's tables
-- `order` and `statement_transaction_order` (dataset tiktok_shop_test_dwh, all shops together).
-- Sign convention as Supership: fees are positive, thuc_nhan is what the shop actually receives.
-- TikTok masks the recipient phone; it has no parcel weight nor carrier-only fees (fuel, waiting, address change).


-- 1) Shipping detail: one row per order in each statement (like Supership "shipping detail")
CREATE OR REPLACE VIEW `crypto-arcade-453509-i8.tiktok_shop_test_dwh.v_tiktok_shipping_detail` AS
WITH tx AS (
  SELECT
    t.*,
    SAFE_CAST(JSON_VALUE(t.shipping_cost_breakdown, '$.actual_shipping_fee_amount') AS FLOAT64) AS ship_actual,
    SAFE_CAST(JSON_VALUE(t.shipping_cost_breakdown, '$.return_shipping_fee_amount') AS FLOAT64) AS ship_return,
    SAFE_CAST(JSON_VALUE(t.shipping_cost_breakdown, '$.shipping_insurance_fee_amount') AS FLOAT64) AS ship_insurance,
    SAFE_CAST(JSON_VALUE(t.shipping_cost_breakdown, '$.supplementary_component.platform_shipping_fee_discount_amount') AS FLOAT64) AS ship_platform_discount,
    SAFE_CAST(JSON_VALUE(t.shipping_cost_breakdown, '$.supplementary_component.customer_shipping_fee') AS FLOAT64) AS ship_customer_paid,
    SAFE_CAST(JSON_VALUE(t.revenue_breakdown, '$.subtotal_before_discount_amount') AS FLOAT64) AS rev_subtotal,
    SAFE_CAST(JSON_VALUE(t.revenue_breakdown, '$.seller_discount_amount') AS FLOAT64) AS rev_seller_discount,
    SAFE_CAST(JSON_VALUE(t.revenue_breakdown, '$.cod_service_fee_amount') AS FLOAT64) AS rev_cod_fee,
    SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.platform_commission_amount') AS FLOAT64) AS fee_commission,
    SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.transaction_fee_amount') AS FLOAT64) AS fee_transaction,
    SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.affiliate_commission_amount') AS FLOAT64) AS fee_affiliate,
    SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.insurance_fee') AS FLOAT64) AS fee_insurance
  FROM `crypto-arcade-453509-i8.tiktok_shop_test_dwh.statement_transaction_order` t
),
addr AS (
  SELECT
    o.id,
    MAX(IF(JSON_VALUE(d, '$.address_level') = 'L1', JSON_VALUE(d, '$.address_name'), NULL)) AS tinh_thanh_pho,
    MAX(IF(JSON_VALUE(d, '$.address_level') = 'L2', JSON_VALUE(d, '$.address_name'), NULL)) AS quan_huyen,
    MAX(IF(JSON_VALUE(d, '$.address_level') = 'L3', JSON_VALUE(d, '$.address_name'), NULL)) AS phuong_xa
  FROM `crypto-arcade-453509-i8.tiktok_shop_test_dwh.order` o,
    UNNEST(JSON_QUERY_ARRAY(o.recipient_address, '$.district_info')) d
  GROUP BY o.id
)
SELECT
  tx.name_shop,
  tx.statement_id                                         AS ma_doi_soat,
  tx.id                                                   AS ma_giao_dich,
  tx.type                                                 AS loai_giao_dich,          -- ORDER / PLATFORM_REIMBURSEMENT ...
  tx.order_id                                             AS ma_don_khach_hang,
  o.tracking_number                                       AS ma_don_van_chuyen,
  o.shipping_provider                                     AS don_vi_van_chuyen,
  JSON_VALUE(o.recipient_address, '$.name')               AS nguoi_nhan,
  JSON_VALUE(o.recipient_address, '$.phone_number')       AS so_dien_thoai,           -- masked by TikTok
  IF(o.is_cod, SAFE_CAST(JSON_VALUE(o.payment, '$.total_amount') AS FLOAT64), 0)     AS tien_thu_khach,
  SAFE_CAST(JSON_VALUE(o.payment, '$.sub_total') AS FLOAT64)                          AS tri_gia,
  IF(o.is_cod, 0, SAFE_CAST(JSON_VALUE(o.payment, '$.total_amount') AS FLOAT64))     AS tra_truoc,
  tx.revenue_amount                                       AS doanh_thu,               -- TikTok revenue of the order
  -(IFNULL(tx.ship_insurance, 0) + IFNULL(tx.fee_insurance, 0))                        AS phi_bao_hiem,
  -tx.ship_actual                                         AS phi_giao_hang,
  -tx.ship_return                                         AS phi_tra_hang,
  -tx.rev_cod_fee                                         AS phi_thu_ho,
  -tx.fee_commission                                      AS phi_hoa_hong_san,
  -tx.fee_transaction                                     AS phi_giao_dich,
  -tx.fee_affiliate                                       AS phi_affiliate,
  -tx.fee_tax_amount                                      AS tong_phi_san_thue,       -- all platform fees + taxes
  -tx.shipping_cost_amount                                AS tong_phi_van_chuyen,     -- net shipping cost
  -(tx.fee_tax_amount + tx.shipping_cost_amount)          AS tong_phi,
  tx.ship_platform_discount                               AS khuyen_mai,              -- TikTok shipping discount
  tx.adjustment_amount                                    AS dieu_chinh,
  tx.settlement_amount                                    AS thuc_nhan,
  o.status                                                AS trang_thai_don,
  tx.statement_payment_status                             AS trang_thai_doi_soat,
  o.create_time                                           AS thoi_gian_tao,
  o.collection_time                                       AS lay_hang_luc,
  o.delivery_time                                         AS giao_luc,
  tx.statement_time                                       AS hoan_thanh_luc,          -- reconciled at
  o.delivery_option_name                                  AS goi_cuoc,
  IF(IFNULL(tx.ship_customer_paid, 0) != 0, 'Người Nhận', 'Người Gửi') AS tra_phi,
  CAST(NULL AS FLOAT64)                                   AS khoi_luong,              -- not provided by TikTok orders
  JSON_VALUE(o.recipient_address, '$.full_address')       AS dia_chi,
  addr.phuong_xa,
  addr.quan_huyen,
  addr.tinh_thanh_pho,
  o.buyer_message                                         AS ghi_chu
FROM tx
LEFT JOIN `crypto-arcade-453509-i8.tiktok_shop_test_dwh.order` o ON o.id = tx.order_id
LEFT JOIN addr ON addr.id = tx.order_id;


-- 2) Reconciliation sessions: one row per statement (like Supership "đối soát")
CREATE OR REPLACE VIEW `crypto-arcade-453509-i8.tiktok_shop_test_dwh.v_tiktok_doi_soat` AS
SELECT
  name_shop,
  ma_doi_soat,
  ANY_VALUE(trang_thai_doi_soat)                          AS trang_thai,
  MIN(hoan_thanh_luc)                                     AS ngay_doi_soat,
  CAST(NULL AS TIMESTAMP)                                 AS ngay_chuyen_tien,        -- needs the payment table
  COUNT(DISTINCT ma_don_khach_hang)                       AS tong_don,
  COUNTIF(thuc_nhan >= 0)                                 AS thanh_cong,
  COUNTIF(thuc_nhan < 0)                                  AS can_tru,
  SUM(tien_thu_khach)                                     AS tien_thu_khach,
  SUM(doanh_thu)                                          AS doanh_thu,
  SUM(phi_giao_hang)                                      AS phi_giao_hang,
  SUM(phi_bao_hiem)                                       AS phi_bao_hiem,
  SUM(phi_thu_ho)                                         AS phi_thu_ho,
  SUM(tong_phi_san_thue)                                  AS phi_san_thue,
  SUM(tong_phi)                                           AS tong_phi,
  SUM(dieu_chinh)                                         AS dieu_chinh,
  SUM(thuc_nhan)                                          AS thuc_nhan
FROM `crypto-arcade-453509-i8.tiktok_shop_test_dwh.v_tiktok_shipping_detail`
GROUP BY name_shop, ma_doi_soat;
