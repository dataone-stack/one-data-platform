-- PANCAKE ORDER LINE – SẢN PHẨM CỦA ĐƠN: 1 dòng = 1 sản phẩm trong 1 đơn tạo trên Pancake POS
-- (bỏ đơn sàn TikTok / Shopee / Lazada). Thông tin đơn: xem pancake_order.sql (nối bằng ma_don).
-- Cột giống phần sản phẩm của file "orders.xlsx" xuất từ pos.pancake.vn › Đơn hàng › Xuất file.
-- Nguồn:
--   dtm.t1_pancake_pos_order_total   đơn Pancake, mảng items
--   dtm.t1_bang_gia_san_pham         brand của sản phẩm: ma_sku = mã mẫu mã (display_id), không khớp thì barcode.
--                                    Không có trong bảng giá → brand NULL.
-- Khóa: ma_dong = '<shop_id>|<mã đơn>|<stt_san_pham>'. Nối đơn: ma_don = '<shop_id>|<mã đơn>'.
-- Tiền: giam_gia_san_pham là giảm giá của riêng sản phẩm; giảm giá trên cả đơn (nếu có) chỉ nằm ở pancake_order.
-- Bỏ đơn trùng Foxia (one_crawler_dwh.foxia_orders): đơn Pancake có cùng SĐT người nhận và cùng ngày tạo (giờ VN)
--   với một đơn Foxia → đơn đã chuyển sang tạo bên Foxia, chỉ tính bên Foxia.
-- Thời gian: TIMESTAMP mang giờ Việt Nam (nhãn UTC, không cộng 7h).
WITH fx AS (   -- đơn Foxia (CRM riêng): SĐT chuẩn hóa + ngày tạo giờ VN, để loại đơn Pancake trùng
  SELECT DISTINCT
    REGEXP_REPLACE(REGEXP_REPLACE(sodienthoai, r'\D', ''), r'^84(\d{9})$', r'0\1') AS sdt,
    DATE(ngaytao, 'Asia/Ho_Chi_Minh')                                                AS ngay
  FROM `crypto-arcade-453509-i8.one_crawler_dwh.foxia_orders`
  WHERE sodienthoai IS NOT NULL
),
o AS (
  SELECT *
  FROM `crypto-arcade-453509-i8.dtm.t1_pancake_pos_order_total` p
  WHERE IFNULL(order_sources_name, '') NOT IN ('Tiktok', 'Shopee', 'Lazada')   -- bỏ đơn sàn
    AND JSON_VALUE(shipping_address, '$.marketplace_address') IS NULL
    -- bỏ đơn trùng Foxia: cùng SĐT người nhận + cùng ngày tạo (đơn lên Pancake rồi hủy, tạo lại bên Foxia)
    AND NOT EXISTS (
      SELECT 1 FROM fx
      WHERE fx.sdt  = REGEXP_REPLACE(REGEXP_REPLACE(JSON_VALUE(p.shipping_address, '$.phone_number'), r'\D', ''), r'^84(\d{9})$', r'0\1')
        AND fx.ngay = DATE(p.inserted_at, 'Asia/Ho_Chi_Minh'))
  QUALIFY ROW_NUMBER() OVER (PARTITION BY shop_id, id ORDER BY updated_at DESC) = 1
),
it AS (   -- sản phẩm của đơn
  SELECT
    o.shop_id, o.id, o.status_name, o.inserted_at,
    pos + 1                                                                    AS stt_san_pham,
    JSON_QUERY(SAFE.PARSE_JSON(x), '$.variation_info')                         AS vi,
    SAFE_CAST(JSON_VALUE(x, '$.quantity') AS INT64)                            AS so_luong,
    SAFE_CAST(JSON_VALUE(x, '$.total_discount') AS FLOAT64)                    AS giam_gia_sp,
    SAFE_CAST(JSON_VALUE(x, '$.return_quantity') AS INT64)                     AS so_luong_tra,
    SAFE_CAST(JSON_VALUE(x, '$.is_bonus_product') AS BOOL)                     AS la_hang_tang,
    JSON_VALUE(x, '$.assigning_seller.name')                                   AS nhan_vien_xu_ly
  FROM o, UNNEST(o.items) x WITH OFFSET pos
),
bg AS (   -- bảng giá: 1 dòng / mã SKU (bản mới nhất)
  SELECT UPPER(TRIM(ma_sku)) AS sku_key, brand
  FROM `crypto-arcade-453509-i8.dtm.t1_bang_gia_san_pham`
  WHERE ma_sku IS NOT NULL AND TRIM(ma_sku) <> ''
  QUALIFY ROW_NUMBER() OVER (PARTITION BY UPPER(TRIM(ma_sku)) ORDER BY start_date DESC NULLS LAST, end_date DESC NULLS FIRST) = 1
),
it2 AS (
  SELECT
    it.*,
    COALESCE(SAFE_CAST(JSON_VALUE(it.vi, '$.retail_price_original') AS FLOAT64),
             SAFE_CAST(JSON_VALUE(it.vi, '$.retail_price') AS FLOAT64))       AS don_gia,   -- giá gốc, không có thì giá bán
    -- Tên như file: "<tên> / <thuộc tính>: <giá trị>[ - <giá trị>] / ..." (thuộc tính trùng tên gộp bằng " - ")
    CONCAT(
      JSON_VALUE(it.vi, '$.name'),
      IFNULL((
        SELECT CONCAT(' / ', STRING_AGG(CONCAT(ten, ': ', gia_tri), ' / ' ORDER BY vt))
        FROM (
          SELECT JSON_VALUE(f, '$.name') AS ten,
                 STRING_AGG(JSON_VALUE(f, '$.value'), ' - ' ORDER BY i) AS gia_tri,
                 MIN(i) AS vt
          FROM UNNEST(JSON_QUERY_ARRAY(it.vi, '$.fields')) f WITH OFFSET i
          GROUP BY 1
        )
      ), '')
    )                                                                          AS san_pham
  FROM it
)
SELECT
  -- ===== Đơn =====
  i.id                                                                         AS ma_don_hang,
  CASE i.status_name
    WHEN 'new'            THEN 'Mới'
    WHEN 'wait_submit'    THEN 'Chờ xác nhận'
    WHEN 'submitted'      THEN 'Đã xác nhận'
    WHEN 'pending'        THEN 'Chờ hàng'
    WHEN 'packing'        THEN 'Đang đóng hàng'
    WHEN 'waitting'       THEN 'Chờ chuyển hàng'
    WHEN 'shipped'        THEN 'Đã gửi hàng'
    WHEN 'delivered'      THEN 'Đã nhận'
    WHEN 'received_money' THEN 'Đã thu tiền'
    WHEN 'returning'      THEN 'Đang hoàn'
    WHEN 'part_returned'  THEN 'Hoàn một phần'
    WHEN 'returned'       THEN 'Đã hoàn'
    WHEN 'canceled'       THEN 'Đã hủy'
    WHEN 'removed'        THEN 'Đã xóa'
    ELSE i.status_name END                                                     AS trang_thai,   -- trạng thái đơn (để lọc nhanh)
  TIMESTAMP(DATETIME(i.inserted_at, 'Asia/Ho_Chi_Minh'))                       AS thoi_gian_tao, -- lúc tạo đơn (để lọc nhanh)
  -- ===== Cột giống file Pancake (phần sản phẩm) =====
  i.stt_san_pham,
  i.san_pham,
  JSON_VALUE(i.vi, '$.product_display_id')                                     AS ma_san_pham,
  JSON_VALUE(i.vi, '$.display_id')                                             AS ma_mau_ma,
  i.so_luong,
  SAFE_CAST(JSON_VALUE(i.vi, '$.weight') AS FLOAT64)                           AS khoi_luong,
  i.don_gia,
  i.nhan_vien_xu_ly                                                            AS nhan_vien_xu_ly_san_pham,
  -- ===== Cột thêm =====
  IFNULL(i.so_luong, 0) * IFNULL(i.don_gia, 0)                                 AS thanh_tien,               -- đơn giá × số lượng
  IFNULL(i.giam_gia_sp, 0)                                                     AS giam_gia_san_pham,
  IFNULL(i.so_luong, 0) * IFNULL(i.don_gia, 0) - IFNULL(i.giam_gia_sp, 0)      AS thanh_tien_sau_giam,
  IFNULL(i.so_luong_tra, 0)                                                    AS so_luong_tra,
  IF(i.la_hang_tang, 1, 0)                                                     AS la_hang_tang,             -- 1 = hàng tặng
  JSON_VALUE(i.vi, '$.barcode')                                                AS barcode,
  COALESCE(b1.brand, b2.brand)                                                 AS brand,                    -- brand sản phẩm theo bảng giá
  i.shop_id,
  CONCAT(CAST(i.shop_id AS STRING), '|', i.id)                                 AS ma_don,                   -- nối pancake_order
  CONCAT(CAST(i.shop_id AS STRING), '|', i.id, '|', CAST(i.stt_san_pham AS STRING)) AS ma_dong              -- KHÓA
FROM it2 i
LEFT JOIN bg b1 ON b1.sku_key = UPPER(TRIM(JSON_VALUE(i.vi, '$.display_id')))
LEFT JOIN bg b2 ON b2.sku_key = UPPER(TRIM(JSON_VALUE(i.vi, '$.barcode')))
ORDER BY thoi_gian_tao DESC, ma_don, stt_san_pham
