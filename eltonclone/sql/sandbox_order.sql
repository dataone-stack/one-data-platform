-- SANDBOX ORDER – DANH SÁCH ĐƠN: 1 dòng = 1 đơn Pushsale của Max Eagle (sandbox_maxeagle_dwh).
-- Sản phẩm của đơn: xem sandbox_order_line.sql (nối bằng ma_don).
-- Nguồn:
--   dtm.t1_sandbox_order_total          đơn Pushsale (= sandbox_maxeagle_dwh.pushsale_orders_sandbox, đã sửa vài sale_user_name)
--   dtm.t1_sandbox_order_detail_total   sản phẩm của đơn
--   dtm.t1_sandbox_deliveries_total     lịch sử trạng thái giao hàng
--   dtm.t1_sandbox_don_xoa_total        danh sách đơn xóa (google sheet me_don_xoa)
--   dtm.t1_marketer_facebook_total      marketer → mã NV, quản lý, leader (theo khoảng thời gian dùng tài khoản)
--   dtm.t1_sales_facebook_total         sale → mã NV, quản lý, leader (theo khoảng thời gian)
--   dtm.t1_pushsale_source_name         nguồn → kênh
--   dtm.t1_pushsale_currency_rates      tỷ giá USD cho đơn tính bằng USD
--   dtm.t1_bang_gia_san_pham            brand của sản phẩm (ma_sku = item_code)
-- Phạm vi: chỉ đơn đã có mã đơn (order_code). Bỏ data/lead chưa thành đơn, đơn is_delete, đơn trong sheet đơn xóa
--   và ĐƠN SÀN (TikTok / Shopee / Lazada) – giống pancake_order.
-- Khóa: ma_don = order_number (mã số Pushsale, duy nhất).
-- Tiền: total_price của Pushsale cộng cả giá trị hàng tặng → KHÔNG dùng. Tiền hàng tính lại từ dòng sản phẩm:
--   tong_tien_hang = Σ số lượng × đơn giá ; giam_gia = giảm giá từng sản phẩm + giảm giá trên đơn
--   (giảm giá trên đơn = total_discount_order + total_discount_promotion)
--   doanh_so = tong_tien_hang − giam_gia ; tong_tien_don = doanh_so + phí VC thu khách (= total_amount Pushsale)
--   Đơn tính bằng USD (tổng tiền < 1.000) được quy ra VND theo tỷ giá USD.
-- Nhân sự: map như Dataform t2_sandbox_order_lines_toa (marketer theo ngày chốt, sale theo ngày nhận data).
-- Thời gian: TIMESTAMP mang giờ Việt Nam (nhãn UTC, không cộng 7h) – không dùng DATETIME/BOOL vì reverse ETL
--   BigQuery → Postgres của Elton không map được.
WITH o AS (
  SELECT *
  FROM `crypto-arcade-453509-i8.dtm.t1_sandbox_order_total` t
  WHERE IFNULL(order_code, '') <> ''                     -- đã thành đơn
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
usd AS (   -- tỷ giá USD mới nhất
  SELECT rate FROM `crypto-arcade-453509-i8.dtm.t1_pushsale_currency_rates`
  WHERE currency_code = 'USD'
  QUALIFY ROW_NUMBER() OVER (ORDER BY from_date DESC, created_at DESC) = 1
),
bg AS (   -- bảng giá: 1 dòng / mã SKU (bản mới nhất)
  SELECT UPPER(TRIM(ma_sku)) AS sku_key, brand
  FROM `crypto-arcade-453509-i8.dtm.t1_bang_gia_san_pham`
  WHERE ma_sku IS NOT NULL AND TRIM(ma_sku) <> ''
  QUALIFY ROW_NUMBER() OVER (PARTITION BY UPPER(TRIM(ma_sku)) ORDER BY start_date DESC NULLS LAST, end_date DESC NULLS FIRST) = 1
),
sp AS (   -- tổng hợp sản phẩm theo đơn (tiền gốc, chưa quy đổi)
  SELECT
    d.order_number,
    COUNT(*)                                                                   AS so_dong_san_pham,
    SUM(IFNULL(d.quantity, 0))                                                 AS tong_so_luong,
    SUM(IFNULL(d.quantity, 0) * IFNULL(d.price, 0))                            AS tien_hang,
    SUM(CASE d.discount_type
          WHEN 1 THEN ROUND(IFNULL(d.quantity, 0) * IFNULL(d.price, 0) * IFNULL(d.discount_value, 0) / 100, 0)
          WHEN 2 THEN IFNULL(d.discount_value, 0)
          ELSE 0 END)                                                          AS giam_gia_sp,
    COUNTIF(IFNULL(d.price, 0) = 0)                                            AS so_dong_hang_tang,
    STRING_AGG(DISTINCT bg.brand, ', ' ORDER BY bg.brand)                      AS brand
  FROM `crypto-arcade-453509-i8.dtm.t1_sandbox_order_detail_total` d
  LEFT JOIN bg ON bg.sku_key = UPPER(TRIM(d.item_code))
  WHERE d.order_number IN (SELECT order_number FROM o)
  GROUP BY 1
),
gh AS (   -- giao hàng: trạng thái mới nhất + mốc thời gian
  SELECT
    order_number,
    ARRAY_AGG(STRUCT(SAFE_CAST(id_trang_thai_giao_hang AS INT64) AS ma, ten_trang_thai_giao_hang_doi_tac AS ten_dt, ngay_cap_nhat)
              ORDER BY ngay_cap_nhat DESC, id DESC LIMIT 1)[OFFSET(0)]        AS moi_nhat,
    MIN(IF(id_trang_thai_giao_hang = '20', ngay_cap_nhat, NULL))               AS ngay_dang,
    MIN(IF(id_trang_thai_giao_hang = '21', ngay_cap_nhat, NULL))               AS ngay_lay_hang,
    MIN(IF(id_trang_thai_giao_hang = '31', ngay_cap_nhat, NULL))               AS ngay_giao,
    MIN(IF(id_trang_thai_giao_hang = '32', ngay_cap_nhat, NULL))               AS ngay_thanh_toan,
    MIN(IF(id_trang_thai_giao_hang = '41', ngay_cap_nhat, NULL))               AS ngay_hoan
  FROM `crypto-arcade-453509-i8.dtm.t1_sandbox_deliveries_total`
  WHERE order_number IN (SELECT order_number FROM o)
  GROUP BY 1
),
mar AS (SELECT * FROM `crypto-arcade-453509-i8.dtm.t1_marketer_facebook_total`),
mar2 AS (   -- đơn không có marketer → quản lý của team
  SELECT DISTINCT team_account, manager, ma_quan_ly, start_date, end_date
  FROM `crypto-arcade-453509-i8.dtm.t1_marketer_facebook_total`
  WHERE company = 'Max Eagle' AND team_account IS NOT NULL
),
src AS (
  SELECT TRIM(source_name) AS source_name, TRIM(marketing_user_name) AS marketing_user_name, ANY_VALUE(channel) AS channel
  FROM `crypto-arcade-453509-i8.dtm.t1_pushsale_source_name`
  GROUP BY 1, 2
),
x AS (
  SELECT
    o.*,
    sp.so_dong_san_pham, sp.tong_so_luong, sp.so_dong_hang_tang, sp.brand,
    -- Đơn tính USD: tổng tiền < 1.000 → nhân tỷ giá
    IF(o.total_amount > 0 AND o.total_amount < 1000 AND o.total_price < 1000, (SELECT rate FROM usd), 1) AS ty_gia,
    IFNULL(sp.tien_hang, o.total_price)                                        AS tien_hang_goc,
    IFNULL(sp.giam_gia_sp, o.total_discount_product)                           AS giam_gia_sp_goc,
    IFNULL(o.total_discount_order, 0) + IFNULL(o.total_discount_promotion, 0)  AS giam_gia_don_goc,   -- giảm trên đơn + khuyến mãi
    gh.moi_nhat, gh.ngay_dang, gh.ngay_lay_hang, gh.ngay_giao, gh.ngay_thanh_toan, gh.ngay_hoan,
    -- marketer: theo tài khoản + ngày chốt đơn
    mar.marketing_name AS mar_ten, mar.ma_nhan_vien AS mar_ma_nv, mar.marketer_name AS mar_tk,
    COALESCE(mar.ma_quan_ly, mar2.ma_quan_ly)                                  AS mar_ma_quan_ly,
    COALESCE(mar.manager, mar2.manager)                                        AS mar_quan_ly,
    mar.ma_leader AS mar_ma_leader, mar.leader AS mar_leader,
    -- sale: theo tài khoản + ngày nhận data
    sl.sale_name, sl.ma_nhan_vien AS sale_ma_nv, sl.ma_quan_ly AS sale_ma_quan_ly, sl.manager AS sale_quan_ly,
    sl.ma_leader AS sale_ma_leader, sl.leader_name AS sale_leader,
    src.channel
  FROM o
  LEFT JOIN sp ON sp.order_number = o.order_number
  LEFT JOIN gh ON gh.order_number = o.order_number
  LEFT JOIN mar
    ON TRIM(o.marketing_user_name) = TRIM(mar.marketer_name)
   AND DATE(o.order_confirm_date, 'Asia/Ho_Chi_Minh') >= DATE(mar.start_date)
   AND (mar.end_date IS NULL OR DATE(o.order_confirm_date, 'Asia/Ho_Chi_Minh') <= DATE(mar.end_date))
  LEFT JOIN mar2
    ON mar.marketer_name IS NULL AND o.team = mar2.team_account
   AND DATE(o.create_time, 'Asia/Ho_Chi_Minh') >= DATE(mar2.start_date)
   AND (mar2.end_date IS NULL OR DATE(o.create_time, 'Asia/Ho_Chi_Minh') <= DATE(mar2.end_date))
  LEFT JOIN `crypto-arcade-453509-i8.dtm.t1_sales_facebook_total` sl
    ON TRIM(o.sale_user_name) = TRIM(sl.sale_user_name)
   AND DATE(IF(o.sale_user_name = 'camttmcs', o.time_order_submit, COALESCE(o.time_sale_receiving_data, o.time_order_submit)), 'Asia/Ho_Chi_Minh')
       BETWEEN DATE(sl.start_date) AND DATE(sl.end_date)
  LEFT JOIN src ON src.source_name = TRIM(o.source_name) AND src.marketing_user_name = TRIM(o.marketing_user_name)
  QUALIFY ROW_NUMBER() OVER (PARTITION BY o.order_number ORDER BY mar.start_date DESC, mar2.start_date DESC, sl.start_date DESC) = 1
)
SELECT
  -- ===== Đơn =====
  ROW_NUMBER() OVER (ORDER BY x.create_time DESC, x.order_number)              AS stt,
  x.order_code                                                                 AS ma_don_hang,
  x.order_number                                                               AS ma_don_so,
  x.tracking_no                                                                AS ma_van_don,
  CASE x.order_status_id
    WHEN -1 THEN 'Hệ thống CRM đã xóa' WHEN 0 THEN 'Chờ chốt đơn' WHEN 1 THEN 'Chờ vận đơn' WHEN 2 THEN 'Giao ngay'
    WHEN 3 THEN 'Hoãn giao hàng' WHEN 4 THEN 'Hủy vận đơn' WHEN 5 THEN 'Hủy đăng đơn' WHEN 20 THEN 'Đã đăng'
    WHEN 21 THEN 'Đã lấy hàng' WHEN 22 THEN 'Không lấy được hàng' WHEN 23 THEN 'Đang lấy hàng' WHEN 30 THEN 'Đang giao hàng'
    WHEN 31 THEN 'Đã giao hàng' WHEN 32 THEN 'Đã thanh toán' WHEN 33 THEN 'Không giao được' WHEN 34 THEN 'Yêu cầu giao lại'
    WHEN 35 THEN 'Giao hàng 1 phần' WHEN 40 THEN 'Đang hoàn' WHEN 41 THEN 'Đã hoàn' WHEN 50 THEN 'Bồi hoàn' WHEN 99 THEN 'Đã xóa'
    ELSE 'Trạng thái khác' END                                                 AS trang_thai_don,
  x.moi_nhat.ten_dt                                                            AS trang_thai_don_vi_van_chuyen,  -- trạng thái mới nhất bên hãng VC
  x.order_confirm_name                                                         AS ket_qua_chot,
  x.operation_result_name                                                      AS ket_qua_tac_nghiep,
  -- ===== Khách hàng =====
  x.customer_name                                                              AS khach_hang,
  x.customer_phone                                                             AS so_dien_thoai,
  x.delivery_address_full                                                      AS dia_chi,
  x.delivery_ward_name                                                         AS phuong_xa,
  x.delivery_district_name                                                     AS quan_huyen,
  x.delivery_province_name                                                     AS tinh,
  x.delivery_country_name                                                      AS quoc_gia,
  IF(x.reason_to_create IN ('FOR_TAKE_CARE', 'FROM_OLD', 'OLD_ORDER', 'TAKECARE'), 'Khách cũ', 'Khách mới') AS loai_khach_hang,
  -- ===== Nguồn =====
  x.source_name                                                                AS nguon_don,
  CASE WHEN LOWER(x.source_name) LIKE '%zalo%' THEN 'Zalo'
       WHEN LOWER(x.source_name) LIKE '%web%'  THEN 'Web'
       WHEN IFNULL(x.channel, '') = ''         THEN 'Facebook'
       ELSE x.channel END                                                      AS kenh,
  CASE WHEN x.reason_to_create IN ('FROM_API_SHOPEE', 'FROM_API_TIKTOK', 'ECOMMERCE') THEN 'Sàn TMDT liên kết'
       WHEN x.id_pushsale > 0 THEN 'Pushsale'
       ELSE 'Sandbox' END                                                      AS nguon_doanh_thu,
  x.reason_to_create                                                           AS ly_do_tao,
  -- ===== Sản phẩm & tiền (VND) =====
  IFNULL(x.so_dong_san_pham, 0)                                                AS so_dong_san_pham,
  IFNULL(x.tong_so_luong, 0)                                                   AS tong_so_luong,
  IFNULL(x.so_dong_hang_tang, 0)                                               AS so_dong_hang_tang,
  ROUND(x.tien_hang_goc * x.ty_gia)                                            AS tong_tien_hang,       -- Σ số lượng × đơn giá
  ROUND(x.giam_gia_sp_goc * x.ty_gia)                                          AS giam_gia_san_pham,
  ROUND(x.giam_gia_don_goc * x.ty_gia)                          AS giam_gia_don,
  ROUND((x.giam_gia_sp_goc + x.giam_gia_don_goc) * x.ty_gia)    AS giam_gia,
  ROUND((x.tien_hang_goc - x.giam_gia_sp_goc - x.giam_gia_don_goc) * x.ty_gia) AS doanh_so,   -- tiền hàng sau giảm giá
  ROUND(IFNULL(x.total_cod, 0) * x.ty_gia)                                     AS phi_vc_thu_khach,     -- Pushsale lưu ở total_cod
  ROUND((x.tien_hang_goc - x.giam_gia_sp_goc - x.giam_gia_don_goc + IFNULL(x.total_cod, 0)) * x.ty_gia) AS tong_tien_don,
  ROUND(IFNULL(x.total_deposit, 0) * x.ty_gia)                                 AS tra_truoc,
  ROUND((x.tien_hang_goc - x.giam_gia_sp_goc - x.giam_gia_don_goc + IFNULL(x.total_cod, 0)
         - IFNULL(x.total_deposit, 0)) * x.ty_gia)                             AS cod,                  -- tiền thu hộ
  ROUND(IFNULL(x.total_shipping_cost, 0) * x.ty_gia)                           AS phi_vc_thuc_te,
  IF(x.ty_gia = 1, 'VND', 'USD')                                               AS tien_te_goc,
  -- ===== Thời gian (giờ VN) =====
  TIMESTAMP(DATETIME(x.create_time, 'Asia/Ho_Chi_Minh'))                       AS thoi_gian_tao,
  TIMESTAMP(DATETIME(x.time_sale_receiving_data, 'Asia/Ho_Chi_Minh'))          AS ngay_sale_nhan_data,
  TIMESTAMP(DATETIME(x.order_confirm_date, 'Asia/Ho_Chi_Minh'))                AS ngay_chot_don,
  TIMESTAMP(DATETIME(x.time_order_submit, 'Asia/Ho_Chi_Minh'))                 AS ngay_dang_don,
  TIMESTAMP(DATETIME(x.ngay_lay_hang, 'Asia/Ho_Chi_Minh'))                     AS ngay_lay_hang,
  TIMESTAMP(DATETIME(x.ngay_giao, 'Asia/Ho_Chi_Minh'))                         AS ngay_giao_thanh_cong,
  TIMESTAMP(DATETIME(x.ngay_thanh_toan, 'Asia/Ho_Chi_Minh'))                   AS ngay_thanh_toan,      -- tiền về ví
  TIMESTAMP(DATETIME(x.ngay_hoan, 'Asia/Ho_Chi_Minh'))                         AS ngay_hoan,
  TIMESTAMP(DATETIME(x.update_time, 'Asia/Ho_Chi_Minh'))                       AS thoi_gian_cap_nhat,
  -- ===== Vận chuyển & ghi chú =====
  x.warehouse_name                                                             AS kho,
  CONCAT(IFNULL(x.shipping_carrier_name, ''), IF(x.shipping_transport_name IS NOT NULL, CONCAT(' (', x.shipping_transport_name, ')'), '')) AS don_vi_van_chuyen,
  x.delivery_note                                                              AS ghi_chu_giao_hang,
  x.note_accountant                                                            AS ghi_chu_ke_toan,
  -- ===== Nhân sự (để tính hoa hồng) =====
  x.team,
  x.marketing_user_name                                                        AS marketer_tai_khoan,
  COALESCE(x.mar_ten, NULLIF(x.marketing_display_name, ''), 'Admin Đơn Vị')    AS marketer,
  CASE WHEN IFNULL(x.marketing_user_name, '') = '' THEN x.mar_ma_quan_ly
       ELSE COALESCE(x.mar_ma_nv, x.mar_ma_quan_ly) END                        AS marketer_ma_nv,
  x.mar_ma_leader                                                              AS marketer_ma_leader,
  x.mar_leader                                                                 AS marketer_leader,
  COALESCE(x.mar_ma_quan_ly, x.sale_ma_quan_ly)                                AS ma_quan_ly,
  COALESCE(x.mar_quan_ly, x.sale_quan_ly)                                      AS quan_ly,
  x.sale_user_name                                                             AS sale_tai_khoan,
  COALESCE(x.sale_name, x.sale_display_name)                                   AS sale,
  x.sale_ma_nv,
  x.sale_ma_leader,
  x.sale_leader,
  -- ===== Cờ tính doanh số / hoa hồng (1 = có) =====
  IF(x.order_confirm_name = 'Chốt đơn'
     AND x.reason_to_create NOT IN ('FROM_API_SHOPEE', 'FROM_API_TIKTOK', 'ECOMMERCE'), 1, 0) AS tinh_doanh_so_sale,   -- đơn chốt, không phải đơn sàn
  IF(x.ngay_giao IS NOT NULL OR x.ngay_thanh_toan IS NOT NULL OR x.order_status_id IN (31, 32), 1, 0)  AS da_giao_thanh_cong,
  IF(x.order_status_id = 32 OR x.ngay_thanh_toan IS NOT NULL, 1, 0)           AS da_thanh_toan,
  IF(x.order_status_id IN (40, 41) OR x.ngay_hoan IS NOT NULL, 1, 0)           AS hoan_hang,
  -- doanh số thực nhận: đơn đã giao thành công và không bị hoàn
  IF((x.ngay_giao IS NOT NULL OR x.ngay_thanh_toan IS NOT NULL OR x.order_status_id IN (31, 32))
     AND NOT (x.order_status_id IN (40, 41) OR x.ngay_hoan IS NOT NULL),
     ROUND((x.tien_hang_goc - x.giam_gia_sp_goc - x.giam_gia_don_goc) * x.ty_gia), 0) AS doanh_so_thuc_nhan,
  x.brand,                                                                     -- các brand sản phẩm trong đơn (bảng giá)
  x.order_number                                                               AS ma_don          -- KHÓA
FROM x
ORDER BY stt
