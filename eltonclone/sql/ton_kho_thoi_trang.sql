-- TỒN KHO HIỆN TẠI HÀNG THỜI TRANG (kho Vietful) + SỨC BÁN 15 NGÀY, theo SKU.
-- Nguồn (Dataform t1):
--   dtm.t1_vietful_product_inventory  : tồn kho
--   dtm.t1_vietful_xuatkho_total      : phiếu xuất (lấy ngày shipped_date)
--   dtm.t1_vietful_xuat_kho_details   : dòng SKU của phiếu xuất (packedQty)
--   dtm.t1_vietful_product_total      : danh mục sản phẩm: mã SKU HIỆN TẠI (partner_sku), tên, màu, size
--   dtm.t1_bang_gia_san_pham          : brand, nhóm hàng (category_lv1)
-- Thời trang = kho của brand Chaching và LYB, BỎ những SKU bảng giá ghi là Mỹ Phẩm / TPCN.
--
-- ĐỔI MÃ SKU: khi shop đổi mã (partner_sku) của 1 sản phẩm, Vietful vẫn giữ cùng mã hàng kho (sku) nhưng bảng tồn
--   có thêm dòng mã mới, dòng mã cũ đứng yên với số tồn cũ → cộng theo partner_sku sẽ bị gấp đôi.
--   → Mỗi mã hàng kho (warehouse + brand + sku) chỉ lấy 1 dòng tồn MỚI NHẤT (cùng ngày thì ưu tiên dòng mã hiện tại),
--     và hiển thị mã SKU hiện tại lấy từ t1_vietful_product_total.
-- Tồn = available_qty ; xuất = packedQty theo ngày shipped_date (giống Dataform t2_vietful_ton_kho).
-- Sức bán 15 ngày = tổng SL xuất 15 ngày gần nhất (hôm qua lùi 15 ngày, không tính hôm nay).
WITH
params AS (
  SELECT CURRENT_DATE('Asia/Ho_Chi_Minh') AS today
),
prod AS (  -- danh mục sản phẩm: 1 dòng / mã hàng kho, có mã SKU hiện tại
  SELECT brand, sku,
         ANY_VALUE(partner_sku) AS partner_sku_hien_tai,
         ANY_VALUE(product_name) AS product_name, ANY_VALUE(color) AS color, ANY_VALUE(size) AS size
  FROM `crypto-arcade-453509-i8.dtm.t1_vietful_product_total`
  WHERE brand IN ('Chaching', 'LYB')
  GROUP BY 1, 2
),
inv_all AS (
  SELECT i.warehouse_code, i.brand, i.sku, i.partner_sku, i.available_qty, i.physical_qty, i.pending_out_qty,
         i.date_record, i.last_updated_date,
         COUNT(DISTINCT i.partner_sku) OVER (PARTITION BY i.warehouse_code, i.brand, i.sku) AS so_ma_sku_trong_ton
  FROM `crypto-arcade-453509-i8.dtm.t1_vietful_product_inventory` i
  WHERE i.condition_type_code = 'NEW' AND i.brand IN ('Chaching', 'LYB')
),
inv AS (   -- tồn hiện tại: 1 dòng mới nhất mỗi mã hàng kho
  SELECT a.*
  FROM inv_all a
  LEFT JOIN prod p ON p.brand = a.brand AND p.sku = a.sku
  QUALIFY ROW_NUMBER() OVER (PARTITION BY a.warehouse_code, a.brand, a.sku
                             ORDER BY a.date_record DESC,
                                      IF(a.partner_sku = p.partner_sku_hien_tai, 0, 1),
                                      a.last_updated_date DESC) = 1
),
xuat AS (  -- SL xuất 15 ngày theo mã hàng kho
  SELECT t.warehouse_code, t.brand, d.sku,
         SUM(d.packedQty) AS sl_xuat_15n,
         MAX(DATE(t.shipped_date, 'Asia/Ho_Chi_Minh')) AS ngay_xuat_gan_nhat
  FROM `crypto-arcade-453509-i8.dtm.t1_vietful_xuatkho_total` t
  JOIN `crypto-arcade-453509-i8.dtm.t1_vietful_xuat_kho_details` d ON d.or_id = t.or_id AND d.or_code = t.or_code
  CROSS JOIN params p
  WHERE t.brand IN ('Chaching', 'LYB')
    AND t.shipped_date IS NOT NULL
    AND DATE(t.shipped_date, 'Asia/Ho_Chi_Minh') BETWEEN DATE_SUB(p.today, INTERVAL 15 DAY) AND DATE_SUB(p.today, INTERVAL 1 DAY)
  GROUP BY 1, 2, 3
),
keys AS (
  SELECT warehouse_code, brand, sku FROM inv
  UNION DISTINCT
  SELECT warehouse_code, brand, sku FROM xuat
),
bg AS (    -- bảng giá: 1 dòng / mã SKU (bản mới nhất)
  SELECT TRIM(ma_sku) AS ma_sku, brand, category_lv1, san_pham
  FROM `crypto-arcade-453509-i8.dtm.t1_bang_gia_san_pham`
  QUALIFY ROW_NUMBER() OVER (PARTITION BY TRIM(ma_sku) ORDER BY start_date DESC NULLS LAST, end_date DESC NULLS FIRST) = 1
),
bg_sku AS (  -- bảng giá theo mã hàng kho: ưu tiên mã SKU hiện tại, không có thì lấy theo mã cũ (bảng giá nhiều nơi còn giữ mã cũ)
  SELECT c.brand, c.sku, bg.ma_sku, bg.brand AS bg_brand, bg.category_lv1, bg.san_pham
  FROM (
    SELECT DISTINCT brand, sku, partner_sku FROM inv_all
    UNION DISTINCT
    SELECT brand, sku, partner_sku_hien_tai FROM prod
  ) c
  JOIN bg ON bg.ma_sku = TRIM(c.partner_sku)
  LEFT JOIN prod p ON p.brand = c.brand AND p.sku = c.sku
  QUALIFY ROW_NUMBER() OVER (PARTITION BY c.brand, c.sku
                             ORDER BY IF(c.partner_sku = p.partner_sku_hien_tai, 0, 1),
                                      IF(bg.category_lv1 IS NULL, 1, 0), bg.ma_sku) = 1
),
base AS (
  SELECT
    k.warehouse_code, k.brand, k.sku,
    COALESCE(p.partner_sku_hien_tai, i.partner_sku)         AS sku_hien_tai,
    i.partner_sku                                           AS sku_dong_ton,
    i.so_ma_sku_trong_ton,
    p.product_name, p.color, p.size,
    i.available_qty, i.physical_qty, i.pending_out_qty, i.date_record,
    x.sl_xuat_15n, x.ngay_xuat_gan_nhat
  FROM keys k
  LEFT JOIN inv  i USING (warehouse_code, brand, sku)
  LEFT JOIN xuat x USING (warehouse_code, brand, sku)
  LEFT JOIN prod p ON p.brand = k.brand AND p.sku = k.sku
)
SELECT
  b.warehouse_code                                         AS kho,
  b.brand                                                  AS brand_kho,
  b.sku_hien_tai                                           AS sku,
  b.sku                                                    AS sku_vietful,
  COALESCE(b.product_name, bg.san_pham)                    AS ten_san_pham,
  b.color                                                  AS mau,
  b.size                                                   AS size,
  bg.bg_brand                                              AS brand_bang_gia,
  CASE WHEN bg.ma_sku IS NULL THEN '(chưa có trong bảng giá)'
       ELSE IFNULL(bg.category_lv1, '(bảng giá chưa ghi nhóm)') END AS nhom_hang,
  IFNULL(b.available_qty, 0)                               AS ton_kha_dung,
  IFNULL(b.physical_qty, 0)                                AS ton_thuc_te,
  IFNULL(b.pending_out_qty, 0)                             AS dang_cho_xuat,
  b.date_record                                            AS ngay_cap_nhat_ton,
  IFNULL(b.sl_xuat_15n, 0)                                 AS sl_xuat_15_ngay,
  ROUND(IFNULL(b.sl_xuat_15n, 0) / 15, 2)                  AS suc_ban_tb_ngay,
  ROUND(SAFE_DIVIDE(IFNULL(b.available_qty, 0), IFNULL(b.sl_xuat_15n, 0) / 15), 1) AS so_ngay_ton,
  b.ngay_xuat_gan_nhat,
  CASE
    WHEN IFNULL(b.available_qty, 0) <= 0 AND IFNULL(b.sl_xuat_15n, 0) > 0 THEN 'Hết hàng'
    WHEN IFNULL(b.sl_xuat_15n, 0) = 0                                    THEN 'Không bán 15 ngày'
    WHEN b.available_qty / (b.sl_xuat_15n / 15) <= 7                      THEN 'Sắp hết (≤7 ngày)'
    WHEN b.available_qty / (b.sl_xuat_15n / 15) <= 30                     THEN 'Bình thường (≤30 ngày)'
    ELSE 'Tồn nhiều (>30 ngày)'
  END                                                      AS trang_thai,
  -- tham khảo: mã SKU của dòng tồn đã lấy, và số mã SKU (cũ + mới) từng có trong bảng tồn của mã hàng này
  b.sku_dong_ton,
  IFNULL(b.so_ma_sku_trong_ton, 0)                         AS so_ma_sku_trong_ton
FROM base b
LEFT JOIN bg_sku bg ON bg.brand = b.brand AND bg.sku = b.sku
WHERE IFNULL(bg.category_lv1, '') NOT IN ('Mỹ Phẩm', 'TPCN')
  AND (IFNULL(b.available_qty, 0) <> 0 OR IFNULL(b.physical_qty, 0) <> 0 OR IFNULL(b.sl_xuat_15n, 0) <> 0)
ORDER BY b.brand, sl_xuat_15_ngay DESC, ton_kha_dung DESC, sku
