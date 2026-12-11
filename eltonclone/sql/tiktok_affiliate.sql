-- TikTok Shop AFFILIATE – đơn hàng do nhà sáng tạo (KOC/KOL affiliate) mang về, kèm hoa hồng.
-- Nguồn: dtm.t2_tiktok_affilliate_order_line_toa (Dataform).
-- 1 dòng = 1 SKU trong 1 đơn affiliate. Bảng nguồn có dòng trùng y hệt → bỏ trùng trước.
-- Thời gian: TIMESTAMP (reverse ETL BigQuery → Postgres của Elton không nhận kiểu DATETIME).
WITH src AS (
  SELECT t.*
  FROM `dtm.t2_tiktok_affilliate_order_line_toa` t
  QUALIFY ROW_NUMBER() OVER (PARTITION BY TO_JSON_STRING(t)) = 1
),
-- Brand theo SẢN PHẨM, lấy từ bảng giá (dtm.t1_bang_gia_san_pham.ma_sku = mã SKU người bán).
-- Dữ liệu affiliate cũ (trước 03/2026) không có sku_nguoi_ban / id_sku → lấy seller_sku từ đơn TikTok
-- (dtm.t1_tiktok_order_tot.line_items): theo mã đơn + id_sku, không có thì mã đơn + id_san_pham
-- (chỉ khi sản phẩm đó có đúng 1 seller_sku trong đơn). Không tìm được trong bảng giá → brand NULL.
li AS (
  SELECT CAST(o.order_id AS STRING)          AS oid,
         JSON_VALUE(x, '$.product_id')        AS pid,
         JSON_VALUE(x, '$.sku_id')            AS sid,
         TRIM(JSON_VALUE(x, '$.seller_sku'))  AS seller_sku
  FROM `dtm.t1_tiktok_order_tot` o, UNNEST(o.line_items) x
  WHERE CAST(o.order_id AS STRING) IN (SELECT DISTINCT CAST(id_don_hang AS STRING) FROM src)
    AND TRIM(IFNULL(JSON_VALUE(x, '$.seller_sku'), '')) <> ''
),
li_sku AS (   -- đơn + SKU → seller_sku
  SELECT oid, sid, ANY_VALUE(seller_sku) AS ssku FROM li GROUP BY 1, 2
),
li_sp AS (    -- đơn + sản phẩm → seller_sku (chỉ khi duy nhất)
  SELECT oid, pid, ANY_VALUE(li.seller_sku) AS ssku FROM li GROUP BY 1, 2 HAVING COUNT(DISTINCT li.seller_sku) = 1
),
bg AS (       -- bảng giá: 1 dòng / mã SKU (bản mới nhất)
  SELECT UPPER(TRIM(ma_sku)) AS sku_key, brand
  FROM `dtm.t1_bang_gia_san_pham`
  WHERE TRIM(IFNULL(ma_sku, '')) <> ''
  QUALIFY ROW_NUMBER() OVER (PARTITION BY UPPER(TRIM(ma_sku)) ORDER BY start_date DESC NULLS LAST, end_date DESC NULLS FIRST) = 1
)
SELECT
  CONCAT(CAST(s.id_don_hang AS STRING), '|',
         IFNULL(CAST(s.id_sku AS STRING), CONCAT('p', CAST(s.id_san_pham AS STRING))), '|',
         CAST(ROW_NUMBER() OVER (PARTITION BY s.id_don_hang, s.id_san_pham, s.id_sku
                                 ORDER BY TO_JSON_STRING(s)) AS STRING)) AS ma_dong,   -- KEY
  s.id_don_hang,
  s.id_san_pham,
  s.ten_san_pham,
  s.id_sku,
  '-' AS ten_sku,
  s.sku_nguoi_ban,
  s.gia,
  s.doanh_thu AS payment_amount,
  s.don_vi_tien_te,
  s.so_luong,
  s.tra_hang_hoan_tien AS da_tra_hang_hoan_tien,
  s.phuong_thuc_thanh_toan,
  s.trang_thai_don_hang,
  s.ten_nguoi_dung,
  s.loai_noi_dung,
  '-' AS bai_xoay_vong,
  s.id_noi_dung,
  '-' AS commission_model,
  s.ty_le_khau_tru_thue_tncn,
  s.thue_tncn_uoc_tinh,
  s.thue_tncn_thuc_te,
  s.ty_le_hoa_hong_tieu_chuan,
  s.co_so_hoa_hong_uoc_tinh,
  s.thanh_toan_hoa_hong_tieu_chuan_uoc_tinh,
  s.co_so_hoa_hong_thuc_te,
  0 AS thanh_toan_hoa_hong_thuc_te,
  s.ty_le_hoa_hong_quang_cao_cua_hang,
  s.thanh_toan_hoa_hong_quang_cao_cua_hang_uoc_tinh,
  s.thanh_toan_hoa_hong_quang_cao_cua_hang_thuc_te,
  s.thuong_dong_chi_tra_cho_nha_sang_tao_uoc_tinh,
  s.thuong_dong_chi_tra_cho_nha_sang_tao_thuc_te,
  -- TIMESTAMP, không để DATETIME: reverse ETL BigQuery → Postgres của Elton không nhận kiểu DATETIME.
  CAST(s.thoi_gian_da_tao AS TIMESTAMP) AS thoi_gian_da_tao,
  CAST(s.thoi_gian_thanh_toan AS TIMESTAMP) AS thoi_gian_thanh_toan,
  s.thoi_gian_san_sang_van_chuyen,
  bg.brand,   -- brand của sản phẩm theo bảng giá
  s.shop_id,
  s.shop
FROM src s
LEFT JOIN li_sku ls ON ls.oid = CAST(s.id_don_hang AS STRING) AND ls.sid = CAST(s.id_sku AS STRING)
LEFT JOIN li_sp  lp ON lp.oid = CAST(s.id_don_hang AS STRING) AND lp.pid = CAST(s.id_san_pham AS STRING)
LEFT JOIN bg        ON bg.sku_key = UPPER(COALESCE(NULLIF(TRIM(s.sku_nguoi_ban), ''), ls.ssku, lp.ssku))
