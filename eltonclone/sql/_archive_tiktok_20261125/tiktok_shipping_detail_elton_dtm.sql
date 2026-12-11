-- TikTok shipping detail (Supership layout) from Elton's combined tables in dataset dtm.
-- Elton names differ from the platform's: order_id (not id), order_status, shop, statement_create_time, statement_status.
-- Elton's order table has no is_cod: COD is taken from payment_method_name (check its values: see the last query).
WITH tx AS (
  SELECT
    t.*,
    SAFE_CAST(JSON_VALUE(t.shipping_cost_breakdown, '$.actual_shipping_fee_amount') AS FLOAT64) AS ship_actual,
    SAFE_CAST(JSON_VALUE(t.shipping_cost_breakdown, '$.return_shipping_fee_amount') AS FLOAT64) AS ship_return,
    SAFE_CAST(JSON_VALUE(t.shipping_cost_breakdown, '$.shipping_insurance_fee_amount') AS FLOAT64) AS ship_insurance,
    SAFE_CAST(JSON_VALUE(t.shipping_cost_breakdown, '$.supplementary_component.platform_shipping_fee_discount_amount') AS FLOAT64) AS ship_platform_discount,
    SAFE_CAST(JSON_VALUE(t.shipping_cost_breakdown, '$.supplementary_component.customer_shipping_fee') AS FLOAT64) AS ship_customer_paid,
    SAFE_CAST(JSON_VALUE(t.revenue_breakdown, '$.cod_service_fee_amount') AS FLOAT64) AS rev_cod_fee,
    SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.platform_commission_amount') AS FLOAT64) AS fee_commission,
    SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.transaction_fee_amount') AS FLOAT64) AS fee_transaction,
    SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.affiliate_commission_amount') AS FLOAT64) AS fee_affiliate,
    SAFE_CAST(JSON_VALUE(t.fee_tax_breakdown, '$.fee.insurance_fee') AS FLOAT64) AS fee_insurance
  FROM `dtm.t1_tiktok_brand_statement_transaction_order_tot` t
),
o AS (
  SELECT
    *,
    REGEXP_CONTAINS(UPPER(IFNULL(payment_method_name, '')), r'COD|CASH ON DELIVERY|KHI NHẬN HÀNG') AS is_cod
  FROM `dtm.t1_tiktok_order_tot`
  WHERE TRUE
  QUALIFY ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY create_time DESC) = 1   -- guard against duplicate orders
),
addr AS (
  SELECT
    o.order_id,
    MAX(IF(JSON_VALUE(d, '$.address_level') = 'L1', JSON_VALUE(d, '$.address_name'), NULL)) AS tinh_thanh_pho,
    MAX(IF(JSON_VALUE(d, '$.address_level') = 'L2', JSON_VALUE(d, '$.address_name'), NULL)) AS quan_huyen,
    MAX(IF(JSON_VALUE(d, '$.address_level') = 'L3', JSON_VALUE(d, '$.address_name'), NULL)) AS phuong_xa
  FROM o, UNNEST(JSON_QUERY_ARRAY(o.recipient_address, '$.district_info')) d
  GROUP BY o.order_id
)
SELECT
  tx.company,
  tx.brand,
  tx.shop                                                 AS name_shop,
  tx.shop_id,
  CAST(tx.statement_id AS STRING)                         AS ma_doi_soat,
  CAST(tx.id AS STRING)                                   AS ma_giao_dich,           -- KEY
  tx.type              .                                   AS loai_giao_dich,          -- ORDER / PLATFORM_REIMBURSEMENT ...
  CAST(tx.order_id AS STRING)                             AS ma_don_khach_hang,
  o.tracking_number                                       AS ma_don_van_chuyen,
  o.shipping_provider                                     AS don_vi_van_chuyen,
  JSON_VALUE(o.recipient_address, '$.name')               AS nguoi_nhan,
  JSON_VALUE(o.recipient_address, '$.phone_number')       AS so_dien_thoai,           -- masked by TikTok
  IF(o.is_cod, SAFE_CAST(JSON_VALUE(o.payment, '$.total_amount') AS FLOAT64), 0)     AS tien_thu_khach,
  SAFE_CAST(JSON_VALUE(o.payment, '$.sub_total') AS FLOAT64)                          AS tri_gia,
  IF(o.is_cod, 0, SAFE_CAST(JSON_VALUE(o.payment, '$.total_amount') AS FLOAT64))     AS tra_truoc,
  tx.revenue_amount                                       AS doanh_thu,
  -(IFNULL(tx.ship_insurance, 0) + IFNULL(tx.fee_insurance, 0))                        AS phi_bao_hiem,
  -tx.ship_actual                                         AS phi_giao_hang,
  -tx.ship_return                                         AS phi_tra_hang,
  -tx.rev_cod_fee                                         AS phi_thu_ho,
  -tx.fee_commission                                      AS phi_hoa_hong_san,
  -tx.fee_transaction                                     AS phi_giao_dich,
  -tx.fee_affiliate                                       AS phi_affiliate,
  -tx.fee_tax_amount                                      AS tong_phi_san_thue,
  -tx.shipping_cost_amount                                AS tong_phi_van_chuyen,
  -(tx.fee_tax_amount + tx.shipping_cost_amount)          AS tong_phi,
  tx.ship_platform_discount                               AS khuyen_mai,
  tx.adjustment_amount                                    AS dieu_chinh,
  tx.settlement_amount                                    AS thuc_nhan,
  o.order_status                                          AS trang_thai_don,
  tx.statement_status                                     AS trang_thai_doi_soat,
  o.create_time                                           AS thoi_gian_tao,
  o.collection_time                                       AS lay_hang_luc,
  o.delivery_time                                         AS giao_luc,
  tx.statement_create_time                                AS hoan_thanh_luc,
  o.delivery_option_name                                  AS goi_cuoc,
  IF(IFNULL(tx.ship_customer_paid, 0) != 0, 'Người Nhận', 'Người Gửi') AS tra_phi,
  CAST(NULL AS FLOAT64)                                   AS khoi_luong,
  JSON_VALUE(o.recipient_address, '$.full_address')       AS dia_chi,
  addr.phuong_xa,
  addr.quan_huyen,
  addr.tinh_thanh_pho,
  o.buyer_message                                         AS ghi_chu
FROM tx
LEFT JOIN o ON o.order_id = tx.order_id
LEFT JOIN addr ON addr.order_id = tx.order_id
