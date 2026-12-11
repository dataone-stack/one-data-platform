-- TikTok Shop ORDER – giống file "Tất cả đơn hàng-....xlsx" (sheet OrderSKUList) xuất từ Seller Center › Đơn hàng.
-- 1 dòng = 1 SKU trong 1 đơn (API trả mỗi đơn vị sản phẩm là 1 line item, nên gom theo order_id + sku_id).
-- Nguồn (Dataform definitions/t1/):
--   dtm.t1_tiktok_order_tot      gộp bảng *_order của Elton  = API /order/202309/orders/search
--   dtm.t1_tiktok_order_return   gộp bảng *_return của Elton = API /return_refund/202309/returns/search
--   dtm.t2_tiktok_affilliate_order_line_toa (Creator Handle, Order Channel)
-- Cột 1–56: đúng thứ tự file sàn (tên cột không dấu để reverse ETL sang Postgres được); sau đó là cột thêm.
-- Thời gian: TIMESTAMP mang giờ VN như file sàn (nhãn UTC, không cộng 7h).
-- Cột ghi THIẾU: nguồn hiện tại không có, xem danh sách cần bổ sung ở cuối câu trả lời / docs.
WITH o AS (
  SELECT o.*, SAFE.PARSE_JSON(o.payment) AS pay, SAFE.PARSE_JSON(o.recipient_address) AS ra
  FROM `dtm.t1_tiktok_order_tot` o
),
li AS (   -- line item (mỗi đơn vị) → gom theo SKU
  SELECT
    o.order_id,
    JSON_VALUE(l, '$.sku_id') AS sku_id,
    ANY_VALUE(JSON_VALUE(l, '$.sku_type'))            AS sku_type,
    ANY_VALUE(JSON_VALUE(l, '$.seller_sku'))          AS seller_sku,
    ANY_VALUE(JSON_VALUE(l, '$.product_name'))        AS product_name,
    ANY_VALUE(JSON_VALUE(l, '$.sku_name'))            AS sku_name,
    COUNT(*)                                          AS qty,
    COUNTIF(JSON_VALUE(l, '$.display_status') = 'CANCELLED') AS qty_cancelled,
    MAX(SAFE_CAST(JSON_VALUE(l, '$.original_price') AS FLOAT64))   AS unit_original_price,
    SUM(SAFE_CAST(JSON_VALUE(l, '$.original_price') AS FLOAT64))   AS subtotal_before,
    SUM(SAFE_CAST(JSON_VALUE(l, '$.platform_discount') AS FLOAT64)) AS platform_discount,
    SUM(SAFE_CAST(JSON_VALUE(l, '$.seller_discount') AS FLOAT64))   AS seller_discount,
    SUM(SAFE_CAST(JSON_VALUE(l, '$.sale_price') AS FLOAT64))        AS sale_price,
    SUM(IF(JSON_VALUE(l, '$.display_status') = 'CANCELLED', SAFE_CAST(JSON_VALUE(l, '$.sale_price') AS FLOAT64), 0)) AS cancelled_amount,
    ANY_VALUE(JSON_VALUE(l, '$.cancel_reason'))       AS cancel_reason,
    ANY_VALUE(JSON_VALUE(l, '$.package_id'))          AS package_id,
    ANY_VALUE(JSON_VALUE(l, '$.room_id'))             AS room_id
  FROM o, UNNEST(o.line_items) l
  GROUP BY 1, 2
),
li2 AS (  -- giảm giá nền tảng của SKU KHÔNG gồm giảm giá của cổng thanh toán (payment_platform_discount),
          -- chia phần đó theo tỷ lệ giảm giá nền tảng giữa các SKU trong đơn (như file sàn)
  SELECT
    li.*,
    li.platform_discount
      - IFNULL(LAX_FLOAT64(o.pay.payment_platform_discount), 0)
        * IFNULL(SAFE_DIVIDE(li.platform_discount, SUM(li.platform_discount) OVER (PARTITION BY li.order_id)), 0) AS platform_discount_sku
  FROM li JOIN o USING (order_id)
),
ret AS (  -- trả hàng/hoàn tiền đã xong hoặc đang xử lý (bỏ yêu cầu đã hủy/bị từ chối), theo SKU
  SELECT
    r.order_id,
    JSON_VALUE(rl, '$.sku_id') AS sku_id,
    COUNT(*) AS qty_returned,
    SUM(SAFE_CAST(JSON_VALUE(rl, '$.refund_amount.refund_total') AS FLOAT64)) AS refund_total
  FROM `dtm.t1_tiktok_order_return` r, UNNEST(r.return_line_items) rl
  WHERE r.return_status NOT IN ('RETURN_OR_REFUND_REQUEST_CANCEL', 'REJECT_RECEIVE_PACKAGE', 'RETURN_OR_REFUND_REQUEST_REJECT')
  GROUP BY 1, 2
),
aff AS (  -- đơn affiliate: nhà sáng tạo + loại nội dung
  SELECT
    CAST(id_don_hang AS STRING) AS order_id,
    ANY_VALUE(ten_nguoi_dung) AS creator_handle,
    ANY_VALUE(loai_noi_dung)  AS content_type
  FROM `dtm.t2_tiktok_affilliate_order_line_toa`
  GROUP BY 1
),
addr AS (
  SELECT
    o.order_id,
    MAX(IF(JSON_VALUE(d, '$.address_level') = 'L0', JSON_VALUE(d, '$.address_name'), NULL)) AS l0,
    MAX(IF(JSON_VALUE(d, '$.address_level') = 'L1', JSON_VALUE(d, '$.address_name'), NULL)) AS l1,
    MAX(IF(JSON_VALUE(d, '$.address_level') = 'L2', JSON_VALUE(d, '$.address_name'), NULL)) AS l2,
    MAX(IF(JSON_VALUE(d, '$.address_level') = 'L3', JSON_VALUE(d, '$.address_name'), NULL)) AS l3
  FROM o, UNNEST(JSON_QUERY_ARRAY(o.ra, '$.district_info')) d
  GROUP BY 1
)
SELECT
  CAST(o.order_id AS STRING)                                                      AS order_id,                        -- 1 Order ID
  CASE o.order_status
    WHEN 'UNPAID'              THEN 'Chưa thanh toán'
    WHEN 'ON_HOLD'             THEN 'Cần gửi'
    WHEN 'AWAITING_SHIPMENT'   THEN 'Cần gửi'
    WHEN 'AWAITING_COLLECTION' THEN 'Cần gửi'
    WHEN 'PARTIALLY_SHIPPING'  THEN 'Đã vận chuyển'
    WHEN 'IN_TRANSIT'          THEN 'Đã vận chuyển'
    WHEN 'DELIVERED'           THEN 'Đã vận chuyển'
    WHEN 'COMPLETED'           THEN 'Đã hoàn tất'
    WHEN 'CANCELLED'           THEN 'Đã hủy'
    ELSE o.order_status
  END                                                                             AS order_status,                    -- 2 Order Status
  CASE o.order_status
    WHEN 'UNPAID'              THEN 'Chưa thanh toán'
    WHEN 'ON_HOLD'             THEN 'Đang chờ xử lý'
    WHEN 'AWAITING_SHIPMENT'   THEN 'Chờ vận chuyển'
    WHEN 'AWAITING_COLLECTION' THEN 'Chờ lấy hàng'
    WHEN 'PARTIALLY_SHIPPING'  THEN 'Vận chuyển một phần'
    WHEN 'IN_TRANSIT'          THEN 'Đang vận chuyển'
    WHEN 'DELIVERED'           THEN 'Đã giao'
    WHEN 'COMPLETED'           THEN 'Đã hoàn tất'
    WHEN 'CANCELLED'           THEN 'Đã hủy'
    ELSE o.order_status
  END                                                                             AS order_substatus,                 -- 3 Order Substatus
  CASE
    WHEN o.order_status = 'CANCELLED' OR li.qty_cancelled > 0 THEN 'Cancel'
    WHEN ret.qty_returned > 0 THEN 'Return/Refund'
  END                                                                             AS cancelation_return_type,         -- 4 Cancelation/Return Type
  CASE li.sku_type WHEN 'PRE_ORDER' THEN 'Pre-order' ELSE 'Normal' END            AS normal_or_pre_order,             -- 5 Normal or Pre-order
  li.sku_id                                                                       AS sku_id,                          -- 6 SKU ID
  li.seller_sku                                                                   AS seller_sku,                      -- 7 Seller SKU
  li.product_name                                                                 AS product_name,                    -- 8 Product Name
  li.sku_name                                                                     AS variation,                       -- 9 Variation
  li.qty                                                                          AS quantity,                        -- 10 Quantity
  CASE
    WHEN o.order_status = 'CANCELLED' THEN li.qty
    WHEN li.qty_cancelled > 0 THEN li.qty_cancelled
    ELSE IFNULL(LEAST(ret.qty_returned, li.qty), 0)
  END                                                                             AS sku_quantity_of_return,          -- 11 Sku Quantity of return
  li.unit_original_price                                                          AS sku_unit_original_price,         -- 12 SKU Unit Original Price
  li.subtotal_before                                                              AS sku_subtotal_before_discount,    -- 13 SKU Subtotal Before Discount
  li.platform_discount_sku                                                        AS sku_platform_discount,           -- 14 SKU Platform Discount
  li.seller_discount                                                              AS sku_seller_discount,             -- 15 SKU Seller Discount
  li.subtotal_before - li.platform_discount_sku - li.seller_discount              AS sku_subtotal_after_discount,     -- 16 SKU Subtotal After Discount
  LAX_FLOAT64(o.pay.shipping_fee)                                                 AS shipping_fee_after_discount,     -- 17 Shipping Fee After Discount
  LAX_FLOAT64(o.pay.original_shipping_fee)                                        AS original_shipping_fee,           -- 18 Original Shipping Fee
  LAX_FLOAT64(o.pay.shipping_fee_seller_discount)                                 AS shipping_fee_seller_discount,    -- 19 Shipping Fee Seller Discount
  LAX_FLOAT64(o.pay.shipping_fee_platform_discount)                               AS shipping_fee_platform_discount,  -- 20 Shipping Fee Platform Discount
  LAX_FLOAT64(o.pay.payment_platform_discount)                                    AS payment_platform_discount,       -- 21 Payment platform discount
  LAX_FLOAT64(o.pay.tax)                                                          AS taxes,                           -- 22 Taxes
  LAX_FLOAT64(o.pay.total_amount)                                                 AS order_amount,                    -- 23 Order Amount
  CASE
    WHEN o.order_status = 'CANCELLED' OR li.qty_cancelled > 0
      THEN li.subtotal_before - li.platform_discount_sku - li.seller_discount   -- đơn hủy: tiền hàng của SKU sau giảm giá
    WHEN ret.qty_returned > 0 THEN ret.refund_total                             -- trả hàng: refund_total của yêu cầu hoàn
  END                                                                             AS order_refund_amount,             -- 24 Order Refund Amount
  TIMESTAMP(DATETIME(o.create_time, 'Asia/Ho_Chi_Minh'))                          AS created_time,                    -- 25 Created Time
  TIMESTAMP(DATETIME(o.paid_time, 'Asia/Ho_Chi_Minh'))                            AS paid_time,                       -- 26 Paid Time
  TIMESTAMP(DATETIME(o.rts_time, 'Asia/Ho_Chi_Minh'))                             AS rts_time,                        -- 27 RTS Time
  TIMESTAMP(DATETIME(o.collection_time, 'Asia/Ho_Chi_Minh'))                      AS shipped_time,                    -- 28 Shipped Time
  TIMESTAMP(DATETIME(o.delivery_time, 'Asia/Ho_Chi_Minh'))                        AS delivered_time,                  -- 29 Delivered Time
  TIMESTAMP(DATETIME(o.cancel_time, 'Asia/Ho_Chi_Minh'))                          AS cancelled_time,                  -- 30 Cancelled Time
  IF(o.order_status = 'CANCELLED' OR li.qty_cancelled > 0,
     CASE o.cancellation_initiator WHEN 'BUYER' THEN 'User' WHEN 'SYSTEM' THEN 'System'
                                   WHEN 'SELLER' THEN 'Seller' ELSE o.cancellation_initiator END,
     NULL)                                                                        AS cancel_by,                       -- 31 Cancel By (chỉ đơn/SKU bị hủy)
  IF(o.order_status = 'CANCELLED' OR li.qty_cancelled > 0, li.cancel_reason, NULL) AS cancel_reason,               -- 32 Cancel Reason
  CASE o.fulfillment_type WHEN 'FULFILLMENT_BY_SELLER' THEN 'Fulfillment by seller'
                          WHEN 'FULFILLMENT_BY_TIKTOK' THEN 'Fulfillment by TikTok'
                          ELSE o.fulfillment_type END                             AS fulfillment_type,                -- 33 Fulfillment Type
  CAST(NULL AS STRING)                                                            AS warehouse_name,                  -- 34 Warehouse Name (THIẾU: chỉ có warehouse_id)
  o.tracking_number                                                               AS tracking_id,                     -- 35 Tracking ID
  CASE o.delivery_option_name
    WHEN 'Standard shipping'  THEN 'Vận chuyển tiêu chuẩn'
    WHEN 'Next-day delivery'  THEN 'Vận chuyển tiêu chuẩn'   -- file sàn ghi Next-day là "Vận chuyển tiêu chuẩn" (đã đối chiếu)
    WHEN 'Same-day delivery'  THEN 'Giao hàng trong ngày'    -- chưa đối chiếu được (file mẫu không có)
    ELSE o.delivery_option_name
  END                                                                             AS delivery_option,                 -- 36 Delivery Option
  IF(o.order_status = 'CANCELLED' AND o.collection_time IS NULL, NULL, o.shipping_provider)
                                                                                  AS shipping_provider_name,          -- 37 Shipping Provider Name (đơn hủy trước khi giao cho ĐVVC: trống như file sàn)
  NULLIF(o.buyer_message, '')                                                     AS buyer_message,                   -- 38 Buyer Message
  CAST(NULL AS STRING)                                                            AS buyer_username,                  -- 39 Buyer Username (THIẾU)
  JSON_VALUE(o.ra, '$.name')                                                      AS recipient,                       -- 40 Recipient
  JSON_VALUE(o.ra, '$.phone_number')                                              AS phone,                           -- 41 Phone # (API trả số đã che)
  COALESCE(addr.l0, IF(JSON_VALUE(o.ra, '$.region_code') = 'VN', 'Việt Nam', JSON_VALUE(o.ra, '$.region_code'))) AS country, -- 42 Country
  addr.l1                                                                         AS province,                        -- 43 Province
  addr.l2                                                                         AS district,                        -- 44 District
  addr.l3                                                                         AS commune,                         -- 45 Commune
  JSON_VALUE(o.ra, '$.address_detail')                                            AS detail_address,                  -- 46 Detail Address
  NULLIF(JSON_VALUE(o.ra, '$.address_line2'), '')                                 AS additional_address_information,  -- 47 Additional address information
  REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(IFNULL(o.payment_method_name, ''),
    'TikTok Pay Balance', 'Số dư TikTok Pay'),
    'Cash on delivery', 'Thanh toán khi giao hàng'),
    'Credit/debit card', 'Thẻ tín dụng/thẻ ghi nợ'),
    'Domestic ATM card', 'Thẻ ATM nội địa'),
    'MoMo', 'Ví điện tử MoMo'),
    'Momo', 'Ví điện tử MoMo'),
    'Ví điện tử Ví điện tử', 'Ví điện tử')                                        AS payment_method,                  -- 48 Payment Method
  CAST(NULL AS FLOAT64)                                                           AS weight_kg,                       -- 49 Weight(kg) (THIẾU)
  CAST(NULL AS STRING)                                                            AS product_category,                -- 50 Product Category (THIẾU)
  li.package_id                                                                   AS package_id,                      -- 51 Package ID
  NULLIF(o.seller_note, '')                                                       AS seller_note,                     -- 52 Seller Note
  CAST(NULL AS STRING)                                                            AS checked_status,                  -- 53 Checked Status (THIẾU)
  CAST(NULL AS STRING)                                                            AS checked_marked_by,               -- 54 Checked Marked by (THIẾU)
  CASE
    WHEN li.room_id IS NOT NULL OR aff.content_type = 'LIVE' THEN 'LIVE'
    WHEN aff.content_type = 'VIDEO' THEN 'Videos'
    ELSE 'Product cards'
  END                                                                             AS order_channel,                   -- 55 Order Channel (suy ra, xem ghi chú)
  aff.creator_handle                                                              AS creator_handle,                  -- 56 Creator Handle
  -- ---- cột thêm (không có trong file sàn) ----
  bg.brand                                                                        AS brand,       -- brand của SKU theo dtm.t1_bang_gia_san_pham (NULL nếu SKU chưa có trong bảng giá)
  o.shop,
  o.shop_id,
  o.order_status                                                                  AS order_status_goc,                -- mã trạng thái API
  CONCAT(CAST(o.order_id AS STRING), '|', li.sku_id)                              AS ma_dong                          -- KHÓA
FROM o
JOIN li2 li ON li.order_id = o.order_id
LEFT JOIN ret  ON ret.order_id = o.order_id AND ret.sku_id = li.sku_id
LEFT JOIN aff  ON aff.order_id = CAST(o.order_id AS STRING)
LEFT JOIN addr ON addr.order_id = o.order_id
LEFT JOIN `dtm.t1_bang_gia_san_pham` bg   -- cùng cách nối như Dataform t2_tiktok_order_line_tot (ma_sku duy nhất)
  ON bg.ma_sku = IF(li.seller_sku = 'Nano-017', UPPER(li.seller_sku), li.seller_sku)
