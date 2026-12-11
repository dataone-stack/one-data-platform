-- PANCAKE ORDER – DANH SÁCH ĐƠN: 1 dòng = 1 đơn tạo trên Pancake POS (bỏ đơn sàn TikTok / Shopee / Lazada).
-- Sản phẩm của đơn: xem pancake_order_line.sql (nối bằng ma_don).
-- Cột giống phần thông tin đơn của file "orders.xlsx" xuất từ pos.pancake.vn › Đơn hàng › Xuất file.
-- Nguồn:
--   dtm.t1_pancake_pos_order_total   đơn Pancake (tất cả shop)
--   dtm.t1_vietful_xuatkho_total     phiếu xuất kho Vietful của đơn (kho, mã phiếu, trạng thái kho, ngày xuất)
--   dtm.t1_bang_gia_san_pham         brand các sản phẩm trong đơn (ma_sku = mã mẫu mã, không khớp thì barcode)
-- Khóa: ma_don = '<shop_id>|<mã đơn>' (mã đơn Pancake là số thứ tự riêng của từng shop, các shop có thể trùng mã).
-- Nối Vietful: partner_or_code = '<shop_id>_<mã đơn>' ; phiếu cũ (trước khi có dạng này) nối ref_code = mã đơn + cùng brand.
-- Đã đối chiếu với file Chaching (119 đơn POS): khớp 100% mã vận đơn, khách, SĐT, người nhận, địa chỉ, nguồn đơn,
--   giảm giá, trả trước, phụ thu, COD, quốc gia.
-- Cột file không có trong nguồn (để NULL): Mã tùy chỉnh đơn hàng, Chuyển khoản (nằm trong Trả trước), Tiền khách đưa,
--   Quẹt thẻ, Đồng bộ snappy. Kho hàng = mã kho Vietful.
-- Bỏ đơn trùng Foxia (one_crawler_dwh.foxia_orders): đơn Pancake có cùng SĐT người nhận và cùng ngày tạo (giờ VN)
--   với một đơn Foxia → đơn đã chuyển sang tạo bên Foxia, chỉ tính bên Foxia.
-- Thời gian: TIMESTAMP mang giờ Việt Nam (nhãn UTC, không cộng 7h) – không dùng DATETIME/BOOL vì reverse ETL
--   BigQuery → Postgres của Elton không map được.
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
bg AS (   -- bảng giá: 1 dòng / mã SKU (bản mới nhất)
  SELECT UPPER(TRIM(ma_sku)) AS sku_key, brand
  FROM `crypto-arcade-453509-i8.dtm.t1_bang_gia_san_pham`
  WHERE ma_sku IS NOT NULL AND TRIM(ma_sku) <> ''
  QUALIFY ROW_NUMBER() OVER (PARTITION BY UPPER(TRIM(ma_sku)) ORDER BY start_date DESC NULLS LAST, end_date DESC NULLS FIRST) = 1
),
sp AS (   -- tổng hợp sản phẩm theo đơn
  SELECT
    o.shop_id, o.id,
    COUNT(*)                                                                   AS so_dong_san_pham,
    SUM(SAFE_CAST(JSON_VALUE(x, '$.quantity') AS INT64))                       AS tong_so_luong,
    SUM(IFNULL(SAFE_CAST(JSON_VALUE(x, '$.quantity') AS INT64), 0)
        * IFNULL(COALESCE(SAFE_CAST(JSON_VALUE(x, '$.variation_info.retail_price_original') AS FLOAT64),
                          SAFE_CAST(JSON_VALUE(x, '$.variation_info.retail_price') AS FLOAT64)), 0)) AS tong_tien_hang,
    SUM(IFNULL(SAFE_CAST(JSON_VALUE(x, '$.total_discount') AS FLOAT64), 0))    AS tong_giam_gia_sp,
    STRING_AGG(DISTINCT COALESCE(b1.brand, b2.brand), ', ' ORDER BY COALESCE(b1.brand, b2.brand)) AS brand
  FROM o, UNNEST(o.items) x
  LEFT JOIN bg b1 ON b1.sku_key = UPPER(TRIM(JSON_VALUE(x, '$.variation_info.display_id')))
  LEFT JOIN bg b2 ON b2.sku_key = UPPER(TRIM(JSON_VALUE(x, '$.variation_info.barcode')))
  GROUP BY 1, 2
)
SELECT
  -- ===== Cột giống file Pancake (phần đơn) =====
  ROW_NUMBER() OVER (ORDER BY o.inserted_at DESC, o.shop_id, o.id)            AS stt,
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
  IFNULL(sp.so_dong_san_pham, 0)                                               AS so_dong_san_pham,
  IFNULL(sp.tong_so_luong, 0)                                                  AS tong_so_luong,
  IFNULL(sp.tong_tien_hang, 0)                                                 AS tong_tien_hang,     -- Σ đơn giá × số lượng
  -- Giảm giá đơn = giảm giá từng sản phẩm + giảm giá trên đơn
  IFNULL(sp.tong_giam_gia_sp, 0) + IFNULL(o.total_discount, 0)                 AS giam_gia,
  o.note_print                                                                 AS ghi_chu_de_in,
  o.note                                                                       AS ghi_chu_noi_bo,
  v.warehouse_code                                                             AS kho_hang,
  CAST(NULL AS STRING)                                                         AS ma_tuy_chinh_don_hang,
  IFNULL(o.prepaid, 0)                                                         AS tra_truoc,
  CAST(NULL AS FLOAT64)                                                        AS chuyen_khoan,
  CAST(NULL AS FLOAT64)                                                        AS tien_khach_dua,
  CAST(NULL AS FLOAT64)                                                        AS quet_the,
  JSON_VALUE(o.shipping_address, '$.country_code')                             AS quoc_gia,
  CAST(NULL AS STRING)                                                         AS dong_bo_snappy,
  IFNULL(o.shipping_fee, 0)                                                    AS phi_vc_thu_cua_khach,
  IFNULL(o.surcharge, 0)                                                       AS phu_thu,
  -- COD = tiền hàng − giảm giá + phí VC + phụ thu − trả trước
  IFNULL(sp.tong_tien_hang, 0) - (IFNULL(sp.tong_giam_gia_sp, 0) + IFNULL(o.total_discount, 0))
    + IFNULL(o.shipping_fee, 0) + IFNULL(o.surcharge, 0) - IFNULL(o.prepaid, 0) AS cod,

  -- ===== Cột thêm =====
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
  sp.brand,                                                                    -- các brand sản phẩm trong đơn (theo bảng giá), cách nhau ", "
  o.shop_id,
  CONCAT(CAST(o.shop_id AS STRING), '|', o.id)                                 AS ma_don          -- KHÓA
FROM o
LEFT JOIN sp     ON sp.shop_id = o.shop_id AND sp.id = o.id
LEFT JOIN o_vf v ON v.shop_id = o.shop_id AND v.id = o.id
ORDER BY stt
