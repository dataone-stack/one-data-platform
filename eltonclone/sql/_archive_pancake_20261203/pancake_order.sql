-- PANCAKE ORDER – giống file "orders.xlsx" xuất từ pos.pancake.vn › Đơn hàng › Xuất file, CHỈ đơn tạo trên Pancake
-- (bỏ đơn sàn TikTok / Shopee / Lazada đồng bộ về Pancake).
-- 1 dòng = 1 sản phẩm trong 1 đơn. Thông tin đơn lặp lại ở mọi dòng; các cột TIỀN của đơn (giảm giá, trả trước,
-- phí VC, phụ thu, COD) chỉ ghi ở dòng sản phẩm đầu tiên (stt_san_pham = 1), dòng sau để NULL → SUM không bị nhân đôi.
-- Nguồn:
--   dtm.t1_pancake_pos_order_total   đơn Pancake (tất cả shop)
--   dtm.t1_vietful_xuatkho_total     phiếu xuất kho Vietful của đơn (kho, mã phiếu, trạng thái kho, ngày xuất)
--   dtm.t1_bang_gia_san_pham         brand của từng sản phẩm: ma_sku = mã mẫu mã (display_id), không khớp thì barcode.
--                                    Không có trong bảng giá → brand NULL.
-- Khóa đơn = (shop_id, ma_don_hang): mã đơn Pancake là số thứ tự riêng của từng shop, các shop có thể trùng mã.
-- Nối Vietful: partner_or_code = '<shop_id>_<mã đơn>' ; phiếu cũ (trước khi có dạng này) nối ref_code = mã đơn + cùng brand.
-- Đã đối chiếu với file Chaching (119 đơn POS): khớp 100% mã vận đơn, khách hàng, SĐT, người nhận, địa chỉ, phường/xã,
--   quận/huyện, tỉnh, nguồn đơn, sản phẩm, mã sản phẩm, mã mẫu mã, số lượng, khối lượng, đơn giá, giảm giá, trả trước,
--   phụ thu, COD, quốc gia; 118/119 đơn có phiếu Vietful (đơn còn lại đang "Mới").
-- Cột file không có trong nguồn (để NULL): Mã tùy chỉnh đơn hàng (đơn POS luôn trống), Chuyển khoản, Tiền khách đưa,
--   Quẹt thẻ, Đồng bộ snappy. Chuyển khoản trên Pancake là một phần của Trả trước (nguồn chỉ có tổng trả trước).
--   Kho hàng: lấy mã kho Vietful (file ghi tên kho Pancake, vd "ChaChing Total").
-- Thời gian: TIMESTAMP mang giờ Việt Nam (nhãn UTC, không cộng thêm 7h) – không dùng DATETIME/BOOL vì reverse ETL
--   BigQuery → Postgres của Elton không map được kiểu DATETIME.
WITH o AS (
  SELECT *
  FROM `crypto-arcade-453509-i8.dtm.t1_pancake_pos_order_total`
  WHERE IFNULL(order_sources_name, '') NOT IN ('Tiktok', 'Shopee', 'Lazada')   -- bỏ đơn sàn
    AND JSON_VALUE(shipping_address, '$.marketplace_address') IS NULL
  QUALIFY ROW_NUMBER() OVER (PARTITION BY shop_id, id ORDER BY updated_at DESC) = 1
),
vf AS (   -- phiếu xuất Vietful của đơn Pancake
  SELECT
    v.*,
    IF(REGEXP_CONTAINS(v.partner_or_code, r'^[0-9]+_[0-9]+$'), v.partner_or_code, NULL) AS khoa_shop_don
  FROM `crypto-arcade-453509-i8.dtm.t1_vietful_xuatkho_total` v
  WHERE v.sale_channel_code = 'PANCAKE'
),
o_vf AS (
  SELECT * FROM (
    SELECT o.shop_id, o.id, vf.or_code, vf.warehouse_code, vf.status, vf.created_date, vf.shipped_date
    FROM o JOIN vf ON vf.khoa_shop_don = CONCAT(CAST(o.shop_id AS STRING), '_', o.id)
    UNION ALL
    -- phiếu cũ: chỉ có ref_code = mã đơn, phân biệt shop bằng brand (brand Vietful của shop Pancake)
    SELECT o.shop_id, o.id, vf.or_code, vf.warehouse_code, vf.status, vf.created_date, vf.shipped_date
    FROM o JOIN vf
      ON vf.khoa_shop_don IS NULL AND vf.ref_code = o.id
     AND vf.brand = CASE o.brand WHEN 'Chaching Beauty' THEN 'Chaching'
                                 WHEN 'An Cung'         THEN 'UME'
                                 WHEN 'LYB Cosmetics'   THEN 'LYB'
                                 ELSE o.brand END
  )
  QUALIFY ROW_NUMBER() OVER (PARTITION BY shop_id, id ORDER BY created_date DESC) = 1
),
it AS (   -- sản phẩm của đơn
  SELECT
    o.shop_id, o.id,
    pos + 1                                                                    AS stt_san_pham,
    JSON_QUERY(SAFE.PARSE_JSON(x), '$.variation_info')                         AS vi,
    SAFE_CAST(JSON_VALUE(x, '$.quantity') AS INT64)                            AS so_luong,
    SAFE_CAST(JSON_VALUE(x, '$.total_discount') AS FLOAT64)                    AS giam_gia_sp,
    JSON_VALUE(x, '$.assigning_seller.name')                                   AS nhan_vien_xu_ly
  FROM o, UNNEST(o.items) x WITH OFFSET pos
),
it2 AS (
  SELECT
    it.*,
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
    )                                                                          AS san_pham,
    SUM(IFNULL(it.giam_gia_sp, 0)) OVER (PARTITION BY it.shop_id, it.id)       AS tong_giam_gia_sp,
    SUM(IFNULL(it.so_luong, 0) * IFNULL(COALESCE(SAFE_CAST(JSON_VALUE(it.vi, '$.retail_price_original') AS FLOAT64), SAFE_CAST(JSON_VALUE(it.vi, '$.retail_price') AS FLOAT64)), 0))
      OVER (PARTITION BY it.shop_id, it.id)                                    AS tong_tien_hang
  FROM it
),
bg AS (   -- bảng giá: 1 dòng / mã SKU (bản mới nhất)
  SELECT UPPER(TRIM(ma_sku)) AS sku_key, brand
  FROM `crypto-arcade-453509-i8.dtm.t1_bang_gia_san_pham`
  WHERE ma_sku IS NOT NULL AND TRIM(ma_sku) <> ''
  QUALIFY ROW_NUMBER() OVER (PARTITION BY UPPER(TRIM(ma_sku)) ORDER BY start_date DESC NULLS LAST, end_date DESC NULLS FIRST) = 1
)
SELECT
  -- ===== Cột giống file Pancake =====
  DENSE_RANK() OVER (ORDER BY o.inserted_at DESC, o.shop_id, o.id)            AS stt,
  o.id                                                                         AS ma_don_hang,
  JSON_VALUE(o.partner, '$.extend_code')                                       AS ma_van_don,
  CASE o.status_name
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
    ELSE o.status_name END                                                     AS trang_thai,
  JSON_VALUE(o.customer, '$.name')                                             AS khach_hang,
  JSON_VALUE(o.shipping_address, '$.phone_number')                             AS so_dien_thoai,
  JSON_VALUE(o.shipping_address, '$.full_name')                                AS nguoi_nhan,
  JSON_VALUE(o.shipping_address, '$.full_address')                             AS dia_chi,
  JSON_VALUE(o.shipping_address, '$.commune_name')                             AS phuong_xa,
  JSON_VALUE(o.shipping_address, '$.district_name')                            AS quan_huyen,
  JSON_VALUE(o.shipping_address, '$.province_name')                            AS tinh,
  IF(JSON_VALUE(o.page, '$.name') IS NOT NULL,
     CONCAT(o.order_sources_name, ' / ', JSON_VALUE(o.page, '$.name'), ' (', JSON_VALUE(o.page, '$.id'), ')'),
     o.order_sources_name)                                                     AS nguon_don,
  i.san_pham,
  JSON_VALUE(i.vi, '$.product_display_id')                                     AS ma_san_pham,
  JSON_VALUE(i.vi, '$.display_id')                                             AS ma_mau_ma,
  i.so_luong,
  SAFE_CAST(JSON_VALUE(i.vi, '$.weight') AS FLOAT64)                           AS khoi_luong,
  COALESCE(SAFE_CAST(JSON_VALUE(i.vi, '$.retail_price_original') AS FLOAT64),
           SAFE_CAST(JSON_VALUE(i.vi, '$.retail_price') AS FLOAT64))          AS don_gia,   -- giá gốc, không có thì giá bán
  -- Giảm giá đơn = giảm giá từng sản phẩm + giảm giá trên đơn
  IF(i.stt_san_pham = 1, i.tong_giam_gia_sp + IFNULL(o.total_discount, 0), NULL) AS giam_gia,
  o.note_print                                                                 AS ghi_chu_de_in,
  o.note                                                                       AS ghi_chu_noi_bo,
  v.warehouse_code                                                             AS kho_hang,
  CAST(NULL AS STRING)                                                         AS ma_tuy_chinh_don_hang,
  IF(i.stt_san_pham = 1, IFNULL(o.prepaid, 0), NULL)                           AS tra_truoc,
  CAST(NULL AS FLOAT64)                                                        AS chuyen_khoan,
  CAST(NULL AS FLOAT64)                                                        AS tien_khach_dua,
  CAST(NULL AS FLOAT64)                                                        AS quet_the,
  JSON_VALUE(o.shipping_address, '$.country_code')                             AS quoc_gia,
  CAST(NULL AS STRING)                                                         AS dong_bo_snappy,
  IF(i.stt_san_pham = 1, IFNULL(o.shipping_fee, 0), NULL)                      AS phi_vc_thu_cua_khach,
  IF(i.stt_san_pham = 1, IFNULL(o.surcharge, 0), NULL)                         AS phu_thu,
  -- COD = tiền hàng − giảm giá + phí VC + phụ thu − trả trước
  IF(i.stt_san_pham = 1,
     i.tong_tien_hang - (i.tong_giam_gia_sp + IFNULL(o.total_discount, 0))
       + IFNULL(o.shipping_fee, 0) + IFNULL(o.surcharge, 0) - IFNULL(o.prepaid, 0), NULL) AS cod,
  i.nhan_vien_xu_ly                                                            AS nhan_vien_xu_ly_san_pham,

  -- ===== Cột thêm =====
  i.stt_san_pham,
  TIMESTAMP(DATETIME(o.inserted_at, 'Asia/Ho_Chi_Minh'))                       AS thoi_gian_tao,
  TIMESTAMP(DATETIME(o.updated_at, 'Asia/Ho_Chi_Minh'))                        AS thoi_gian_cap_nhat,
  JSON_VALUE(o.partner, '$.partner_name')                                      AS don_vi_van_chuyen,
  JSON_VALUE(o.marketer, '$.name')                                             AS marketer,
  JSON_VALUE(o.assigning_seller, '$.name')                                     AS nhan_vien_ban,
  o.ad_id,
  v.or_code                                                                    AS or_code,      -- mã phiếu xuất Vietful (vd ORUME…)
  v.status                                                                     AS trang_thai_vietful,
  TIMESTAMP(DATETIME(v.created_date, 'Asia/Ho_Chi_Minh'))                      AS ngay_tao_phieu_vietful,
  TIMESTAMP(DATETIME(v.shipped_date, 'Asia/Ho_Chi_Minh'))                      AS ngay_xuat_kho_vietful,
  IF(v.or_code IS NOT NULL, 1, 0)                                              AS co_phieu_vietful,   -- 1 = có phiếu Vietful
  COALESCE(b1.brand, b2.brand)                                                 AS brand,        -- brand của sản phẩm theo bảng giá
  o.shop_id,
  CONCAT(CAST(o.shop_id AS STRING), '|', o.id, '|', CAST(i.stt_san_pham AS STRING)) AS ma_dong
FROM o
JOIN it2 i  ON i.shop_id = o.shop_id AND i.id = o.id
LEFT JOIN o_vf v ON v.shop_id = o.shop_id AND v.id = o.id
LEFT JOIN bg b1 ON b1.sku_key = UPPER(TRIM(JSON_VALUE(i.vi, '$.display_id')))
LEFT JOIN bg b2 ON b2.sku_key = UPPER(TRIM(JSON_VALUE(i.vi, '$.barcode')))
ORDER BY stt, i.stt_san_pham
