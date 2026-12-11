-- SANDBOX ORDER LINE – SẢN PHẨM CỦA ĐƠN: 1 dòng = 1 sản phẩm trong 1 đơn Pushsale Max Eagle (không có đơn sàn).
-- Thông tin đơn (khách, nhân sự, giao hàng…): xem sandbox_order.sql (nối bằng ma_don).
-- Nguồn:
--   dtm.t1_sandbox_order_detail_total   sản phẩm của đơn
--   dtm.t1_sandbox_order_total          đơn (phạm vi giống sandbox_order: đã có mã đơn, bỏ đơn xóa)
--   dtm.t1_sandbox_don_xoa_total        danh sách đơn xóa
--   dtm.t1_bang_gia_san_pham            tên sản phẩm chuẩn, brand (ma_sku = item_code)
--   dtm.t1_pushsale_currency_rates      tỷ giá USD cho đơn tính bằng USD
-- Khóa: ma_dong = id dòng Pushsale (duy nhất). Nối đơn: ma_don = order_number.
-- Tiền: giam_gia_don_phan_bo = giảm giá trên cả đơn chia cho các dòng theo tỷ lệ thành tiền
--   → Σ doanh_so các dòng = sandbox_order.doanh_so.
-- Thời gian: TIMESTAMP mang giờ Việt Nam (nhãn UTC, không cộng 7h).
WITH o AS (
  SELECT *
  FROM `crypto-arcade-453509-i8.dtm.t1_sandbox_order_total` t
  WHERE IFNULL(order_code, '') <> ''
    AND IFNULL(is_delete, FALSE) = FALSE
    -- bỏ đơn sàn: đơn kéo từ sàn + đơn có nguồn là shop/khách sàn (Tiktok, Shopee, Lazada)
    AND IFNULL(reason_to_create, '') NOT IN ('FROM_API_SHOPEE', 'FROM_API_TIKTOK', 'ECOMMERCE')
    AND NOT REGEXP_CONTAINS(LOWER(IFNULL(source_name, '')), r'shopee|tiktok|lazada')
    AND NOT EXISTS (   -- nguồn được map vào kênh sàn
      SELECT 1 FROM `crypto-arcade-453509-i8.dtm.t1_pushsale_source_name` s
      WHERE TRIM(s.source_name) = TRIM(t.source_name) AND TRIM(s.marketing_user_name) = TRIM(t.marketing_user_name)
        AND LOWER(s.channel) IN ('tiktok', 'shopee', 'lazada'))
    AND order_code NOT IN (SELECT order_code FROM `crypto-arcade-453509-i8.dtm.t1_sandbox_don_xoa_total` WHERE order_code IS NOT NULL)
),
usd AS (
  SELECT rate FROM `crypto-arcade-453509-i8.dtm.t1_pushsale_currency_rates`
  WHERE currency_code = 'USD'
  QUALIFY ROW_NUMBER() OVER (ORDER BY from_date DESC, created_at DESC) = 1
),
bg AS (   -- bảng giá: 1 dòng / mã SKU (bản mới nhất)
  SELECT UPPER(TRIM(ma_sku)) AS sku_key, brand, san_pham
  FROM `crypto-arcade-453509-i8.dtm.t1_bang_gia_san_pham`
  WHERE ma_sku IS NOT NULL AND TRIM(ma_sku) <> ''
  QUALIFY ROW_NUMBER() OVER (PARTITION BY UPPER(TRIM(ma_sku)) ORDER BY start_date DESC NULLS LAST, end_date DESC NULLS FIRST) = 1
),
d AS (
  SELECT
    d.*,
    o.order_code, o.order_status_id, o.order_confirm_date, o.marketing_user_name, o.sale_user_name, o.team,
    IFNULL(o.total_discount_order, 0) + IFNULL(o.total_discount_promotion, 0)  AS giam_gia_don_tong,   -- giảm trên đơn + khuyến mãi
    IF(o.total_amount > 0 AND o.total_amount < 1000 AND o.total_price < 1000, (SELECT rate FROM usd), 1) AS ty_gia,
    IFNULL(d.quantity, 0) * IFNULL(d.price, 0)                                 AS tt,
    CASE d.discount_type
      WHEN 1 THEN ROUND(IFNULL(d.quantity, 0) * IFNULL(d.price, 0) * IFNULL(d.discount_value, 0) / 100, 0)
      WHEN 2 THEN IFNULL(d.discount_value, 0)
      ELSE 0 END                                                               AS gg
  FROM `crypto-arcade-453509-i8.dtm.t1_sandbox_order_detail_total` d
  JOIN o ON o.order_number = d.order_number
),
d2 AS (
  SELECT
    d.*,
    ROW_NUMBER() OVER (PARTITION BY d.order_number ORDER BY d.id)             AS stt_san_pham,
    -- giảm giá trên đơn chia theo tỷ lệ thành tiền; đơn toàn hàng 0đ thì chia đều
    d.giam_gia_don_tong * COALESCE(
      SAFE_DIVIDE(d.tt, SUM(d.tt) OVER (PARTITION BY d.order_number)),
      1 / COUNT(*) OVER (PARTITION BY d.order_number))                         AS gg_don
  FROM d
)
SELECT
  -- ===== Đơn =====
  d.order_code                                                                 AS ma_don_hang,
  d.order_number                                                               AS ma_don_so,
  CASE d.order_status_id
    WHEN -1 THEN 'Hệ thống CRM đã xóa' WHEN 0 THEN 'Chờ chốt đơn' WHEN 1 THEN 'Chờ vận đơn' WHEN 2 THEN 'Giao ngay'
    WHEN 3 THEN 'Hoãn giao hàng' WHEN 4 THEN 'Hủy vận đơn' WHEN 5 THEN 'Hủy đăng đơn' WHEN 20 THEN 'Đã đăng'
    WHEN 21 THEN 'Đã lấy hàng' WHEN 22 THEN 'Không lấy được hàng' WHEN 23 THEN 'Đang lấy hàng' WHEN 30 THEN 'Đang giao hàng'
    WHEN 31 THEN 'Đã giao hàng' WHEN 32 THEN 'Đã thanh toán' WHEN 33 THEN 'Không giao được' WHEN 34 THEN 'Yêu cầu giao lại'
    WHEN 35 THEN 'Giao hàng 1 phần' WHEN 40 THEN 'Đang hoàn' WHEN 41 THEN 'Đã hoàn' WHEN 50 THEN 'Bồi hoàn' WHEN 99 THEN 'Đã xóa'
    ELSE 'Trạng thái khác' END                                                 AS trang_thai_don,
  TIMESTAMP(DATETIME(d.order_confirm_date, 'Asia/Ho_Chi_Minh'))                AS ngay_chot_don,
  d.team,
  d.marketing_user_name                                                        AS marketer_tai_khoan,
  d.sale_user_name                                                             AS sale_tai_khoan,
  -- ===== Sản phẩm =====
  d.stt_san_pham,
  TRIM(d.item_code)                                                            AS sku,
  d.item_name                                                                  AS ten_san_pham,
  bg.san_pham                                                                  AS san_pham_bang_gia,
  d.quantity                                                                   AS so_luong,
  d.weight_gram                                                                AS khoi_luong,
  ROUND(IFNULL(d.price, 0) * d.ty_gia)                                         AS don_gia,
  ROUND(d.tt * d.ty_gia)                                                       AS thanh_tien,            -- số lượng × đơn giá
  CASE d.discount_type WHEN 1 THEN '%' WHEN 2 THEN 'Số tiền' ELSE NULL END     AS loai_giam_gia,
  d.discount_value                                                             AS muc_giam_gia,          -- % hoặc số tiền (theo loại)
  ROUND(d.gg * d.ty_gia)                                                       AS giam_gia_san_pham,
  ROUND(d.gg_don * d.ty_gia)                                                   AS giam_gia_don_phan_bo,
  ROUND((d.tt - d.gg - d.gg_don) * d.ty_gia)                                   AS doanh_so,              -- tiền hàng sau mọi giảm giá
  IF(IFNULL(d.price, 0) = 0, 1, 0)                                             AS la_hang_tang,          -- 1 = hàng tặng (giá 0)
  IF(d.ty_gia = 1, 'VND', 'USD')                                               AS tien_te_goc,
  bg.brand,
  d.order_number                                                               AS ma_don,                -- nối sandbox_order
  CAST(d.id AS STRING)                                                         AS ma_dong                -- KHÓA
FROM d2 d
LEFT JOIN bg ON bg.sku_key = UPPER(TRIM(d.item_code))
ORDER BY ngay_chot_don DESC, ma_don, stt_san_pham
