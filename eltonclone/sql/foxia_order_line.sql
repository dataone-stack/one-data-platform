-- FOXIA ORDER LINE – SẢN PHẨM CỦA ĐƠN: 1 dòng = 1 sản phẩm trong 1 đơn Foxia (không có đơn sàn).
-- Thông tin đơn (khách, giao hàng, đối soát, cờ hoa hồng…): xem foxia_order.sql (nối bằng ma_don).
-- Nguồn:
--   one_crawler_dwh.foxia_order_lines   dòng sản phẩm
--   one_crawler_dwh.foxia_orders        đơn (phạm vi giống foxia_order: bỏ đơn sàn)
--   dtm.t1_bang_gia_san_pham            brand (ma_sku = mã trong [...] ở đầu tên sản phẩm)
-- Dòng "Chiết khấu" (giá âm) của Foxia KHÔNG là sản phẩm → không có dòng riêng, được chia vào các dòng
--   sản phẩm theo tỷ lệ tiền (chiet_khau_don_phan_bo) → Σ doanh_so các dòng = foxia_order.doanh_so.
-- Khóa: ma_dong = id dòng Foxia. Nối đơn: ma_don = id đơn Foxia.
-- Thời gian: TIMESTAMP mang giờ Việt Nam (nhãn UTC, không cộng 7h).
WITH o AS (
  SELECT *
  FROM `crypto-arcade-453509-i8.one_crawler_dwh.foxia_orders`
  WHERE IFNULL(carrier_id_name, '') NOT LIKE '%- SÀN'      -- bỏ đơn sàn
    AND IFNULL(sodienthoai, '') <> ''
  QUALIFY ROW_NUMBER() OVER (PARTITION BY id ORDER BY synced_at DESC) = 1
),
bg AS (
  SELECT UPPER(TRIM(ma_sku)) AS sku_key, brand, san_pham
  FROM `crypto-arcade-453509-i8.dtm.t1_bang_gia_san_pham`
  WHERE ma_sku IS NOT NULL AND TRIM(ma_sku) <> ''
  QUALIFY ROW_NUMBER() OVER (PARTITION BY UPPER(TRIM(ma_sku)) ORDER BY start_date DESC NULLS LAST, end_date DESC NULLS FIRST) = 1
),
l AS (
  SELECT
    l.*,
    o.name AS ma_don_hang, o.giaidoan_id_name, o.ngaytao, o.ngayxacnhan, o.team_id_name, o.nhanvienmarketing_id_name, o.user_id_name,
    l.product_id_name = 'Chiết khấu'                                           AS la_chiet_khau,
    IFNULL(l.product_uom_qty, 0) * IFNULL(l.price_unit, 0)                     AS tt
  FROM `crypto-arcade-453509-i8.one_crawler_dwh.foxia_order_lines` l
  JOIN o ON o.id = l.order_id
  QUALIFY ROW_NUMBER() OVER (PARTITION BY l.id ORDER BY l.synced_at DESC) = 1
),
ck AS (   -- tổng dòng "Chiết khấu" của đơn (số dương)
  SELECT order_id, -SUM(IFNULL(price_total, 0)) AS chiet_khau_don
  FROM l WHERE la_chiet_khau GROUP BY 1
),
p AS (
  SELECT
    l.*,
    ROW_NUMBER() OVER (PARTITION BY l.order_id ORDER BY l.id)                 AS stt_san_pham,
    IFNULL(ck.chiet_khau_don, 0) * COALESCE(
      SAFE_DIVIDE(IFNULL(l.price_total, 0), SUM(IFNULL(l.price_total, 0)) OVER (PARTITION BY l.order_id)),
      1 / COUNT(*) OVER (PARTITION BY l.order_id))                             AS ck_phan_bo
  FROM l
  LEFT JOIN ck ON ck.order_id = l.order_id
  WHERE NOT l.la_chiet_khau
)
SELECT
  -- ===== Đơn =====
  p.ma_don_hang,
  p.giaidoan_id_name                                                           AS giai_doan,
  TIMESTAMP(DATETIME(p.ngaytao, 'Asia/Ho_Chi_Minh'))                           AS thoi_gian_tao,
  TIMESTAMP(DATETIME(p.ngayxacnhan, 'Asia/Ho_Chi_Minh'))                       AS ngay_xac_nhan,
  p.team_id_name                                                               AS team,
  p.nhanvienmarketing_id_name                                                  AS marketer,
  p.user_id_name                                                               AS sale,
  -- ===== Sản phẩm =====
  p.stt_san_pham,
  REGEXP_EXTRACT(p.product_id_name, r'^\[([^\]]+)\]')                          AS sku,
  TRIM(REGEXP_REPLACE(p.product_id_name, r'^\[[^\]]+\]\s*', ''))               AS ten_san_pham,
  bg.san_pham                                                                  AS san_pham_bang_gia,
  p.product_uom_qty                                                            AS so_luong,
  p.price_unit                                                                 AS don_gia,
  p.tt                                                                         AS thanh_tien,            -- số lượng × đơn giá
  p.discount                                                                   AS phan_tram_giam,
  p.tt - IFNULL(p.price_total, 0)                                              AS giam_gia_san_pham,
  ROUND(p.ck_phan_bo)                                                          AS chiet_khau_don_phan_bo,
  ROUND(IFNULL(p.price_total, 0) - p.ck_phan_bo)                               AS doanh_so,              -- tiền hàng sau mọi giảm giá
  IF(IFNULL(p.price_unit, 0) = 0, 1, 0)                                        AS la_hang_tang,
  IF(p.reward_id IS NOT NULL, 1, 0)                                            AS la_khuyen_mai,         -- dòng do chương trình khuyến mãi
  p.reward_id_name                                                             AS chuong_trinh_khuyen_mai,
  bg.brand,
  CAST(p.order_id AS STRING)                                                   AS ma_don,                -- nối foxia_order
  CAST(p.id AS STRING)                                                         AS ma_dong                -- KHÓA
FROM p
LEFT JOIN bg ON bg.sku_key = UPPER(TRIM(REGEXP_EXTRACT(p.product_id_name, r'^\[([^\]]+)\]')))
ORDER BY thoi_gian_tao DESC, ma_don, stt_san_pham
