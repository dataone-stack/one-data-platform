-- FOXIA ORDER – DANH SÁCH ĐƠN: 1 dòng = 1 đơn trên CRM Foxia (one_crawler_dwh), KHÔNG có đơn sàn.
-- Sản phẩm của đơn: xem foxia_order_line.sql (nối bằng ma_don).
-- Nguồn:
--   one_crawler_dwh.foxia_orders              đơn Foxia
--   one_crawler_dwh.foxia_order_lines         dòng sản phẩm (dòng "Chiết khấu" giá âm = giảm giá trên đơn)
--   one_crawler_dwh.foxia_order_shipments     phiếu giao (name = mã phiếu xuất Vietful)
--   dtm.t1_vietful_xuatkho_total              phiếu xuất kho Vietful (kho, mã vận đơn, trạng thái kho, ngày xuất/giao)
--   one_crawler_dwh.shipping_reconciliation_detail   đối soát SuperShip (tiền thực thu, phí)
--   dtm.t1_bang_gia_san_pham                  brand sản phẩm (ma_sku = mã trong [...] ở đầu tên sản phẩm)
-- Phạm vi: bỏ ĐƠN SÀN mà Foxia kéo về (hãng vận chuyển "... - SÀN", không có SĐT) – giống pancake_order, sandbox_order.
--   Giữ mọi giai đoạn (Lưu nháp, Hủy… vẫn có, lọc bằng cột giai_doan / cờ).
-- Khóa: ma_don = id đơn Foxia. ma_don_hang (S#####) cũng không trùng.
-- Tiền: doanh_so = tổng sau chiết khấu của Foxia = Σ dòng sản phẩm (đã trừ giảm giá từng dòng và dòng "Chiết khấu").
--   da_thu = tiền đã thu trước ; cod = tiền còn thu hộ.
-- Thời gian: TIMESTAMP mang giờ Việt Nam (nhãn UTC, không cộng 7h) – không dùng DATETIME/BOOL vì reverse ETL
--   BigQuery → Postgres của Elton không map được.
WITH o AS (
  SELECT *
  FROM `crypto-arcade-453509-i8.one_crawler_dwh.foxia_orders`
  WHERE IFNULL(carrier_id_name, '') NOT LIKE '%- SÀN'      -- bỏ đơn sàn
    AND IFNULL(sodienthoai, '') <> ''
  QUALIFY ROW_NUMBER() OVER (PARTITION BY id ORDER BY synced_at DESC) = 1
),
bg AS (   -- bảng giá: 1 dòng / mã SKU (bản mới nhất)
  SELECT UPPER(TRIM(ma_sku)) AS sku_key, brand
  FROM `crypto-arcade-453509-i8.dtm.t1_bang_gia_san_pham`
  WHERE ma_sku IS NOT NULL AND TRIM(ma_sku) <> ''
  QUALIFY ROW_NUMBER() OVER (PARTITION BY UPPER(TRIM(ma_sku)) ORDER BY start_date DESC NULLS LAST, end_date DESC NULLS FIRST) = 1
),
l AS (
  SELECT *, product_id_name = 'Chiết khấu' AS la_chiet_khau
  FROM `crypto-arcade-453509-i8.one_crawler_dwh.foxia_order_lines`
  WHERE order_id IN (SELECT id FROM o)
  QUALIFY ROW_NUMBER() OVER (PARTITION BY id ORDER BY synced_at DESC) = 1
),
sp AS (   -- tổng hợp sản phẩm theo đơn
  SELECT
    l.order_id,
    COUNTIF(NOT l.la_chiet_khau)                                               AS so_dong_san_pham,
    SUM(IF(l.la_chiet_khau, 0, IFNULL(l.product_uom_qty, 0)))                  AS tong_so_luong,
    SUM(IF(l.la_chiet_khau, 0, IFNULL(l.product_uom_qty, 0) * IFNULL(l.price_unit, 0))) AS tong_tien_hang,
    SUM(IF(l.la_chiet_khau, 0, IFNULL(l.product_uom_qty, 0) * IFNULL(l.price_unit, 0) - IFNULL(l.price_total, 0))) AS giam_gia_san_pham,
    -SUM(IF(l.la_chiet_khau, IFNULL(l.price_total, 0), 0))                     AS chiet_khau_don,
    COUNTIF(NOT l.la_chiet_khau AND IFNULL(l.price_unit, 0) = 0)               AS so_dong_hang_tang,
    STRING_AGG(DISTINCT bg.brand, ', ' ORDER BY bg.brand)                      AS brand
  FROM l
  LEFT JOIN bg ON bg.sku_key = UPPER(TRIM(REGEXP_EXTRACT(l.product_id_name, r'^\[([^\]]+)\]')))
  GROUP BY 1
),
sh AS (   -- phiếu giao mới nhất của đơn
  SELECT *
  FROM `crypto-arcade-453509-i8.one_crawler_dwh.foxia_order_shipments`
  WHERE donhang_id IN (SELECT id FROM o)
  QUALIFY ROW_NUMBER() OVER (PARTITION BY donhang_id ORDER BY id DESC, synced_at DESC) = 1
),
vf AS (
  SELECT or_code, warehouse_code, status, tracking_code, created_date, shipped_date, actual_delivery_time, tpl_name
  FROM `crypto-arcade-453509-i8.dtm.t1_vietful_xuatkho_total`
  WHERE or_code IN (SELECT name FROM sh)
  QUALIFY ROW_NUMBER() OVER (PARTITION BY or_code ORDER BY created_date DESC) = 1
),
ss AS (   -- đối soát SuperShip (mã vận đơn = phần sau dấu chấm)
  SELECT SPLIT(ma_don_van_chuyen, '.')[SAFE_OFFSET(1)] AS tracking_code,
         ma_doi_soat, tien_thu_khach, tong_phi, thuc_nhan, trang_thai, hoan_thanh_luc
  FROM `crypto-arcade-453509-i8.one_crawler_dwh.shipping_reconciliation_detail`
  WHERE SPLIT(ma_don_van_chuyen, '.')[SAFE_OFFSET(1)] IN (SELECT tracking_code FROM vf)
  QUALIFY ROW_NUMBER() OVER (PARTITION BY SPLIT(ma_don_van_chuyen, '.')[SAFE_OFFSET(1)] ORDER BY created_at DESC, id DESC) = 1
),
x AS (
  SELECT
    o.*,
    sp.so_dong_san_pham, sp.tong_so_luong, sp.tong_tien_hang, sp.giam_gia_san_pham, sp.chiet_khau_don, sp.so_dong_hang_tang, sp.brand,
    sh.name AS or_code, sh.trangthai AS trang_thai_phieu, sh.ngayhoanthanhdon, sh.ngayhoantradon,
    vf.warehouse_code, vf.status AS vf_status, vf.tracking_code, vf.created_date AS vf_tao, vf.shipped_date, vf.actual_delivery_time, vf.tpl_name,
    ss.ma_doi_soat, ss.tien_thu_khach AS ss_thu, ss.tong_phi AS ss_phi, ss.thuc_nhan AS ss_thuc_nhan, ss.trang_thai AS ss_trang_thai, ss.hoan_thanh_luc AS ss_hoan_thanh,
    -- cờ trạng thái
    (o.giaidoan_id_name = 'Hoàn thành' OR vf.status = 'Delivered' OR sh.ngayhoanthanhdon IS NOT NULL)          AS giao_ok,
    (o.giaidoan_id_name IN ('Đang hoàn', 'Hoàn trả') OR vf.status IN ('Returned', 'OnReturn')
       OR sh.ngayhoantradon IS NOT NULL OR IFNULL(o.trangthaihoantra, '') <> '')                              AS hoan
  FROM o
  LEFT JOIN sp ON sp.order_id = o.id
  LEFT JOIN sh ON sh.donhang_id = o.id
  LEFT JOIN vf ON vf.or_code = sh.name
  LEFT JOIN ss ON ss.tracking_code = vf.tracking_code
)
SELECT
  -- ===== Đơn =====
  ROW_NUMBER() OVER (ORDER BY x.ngaytao DESC, x.id DESC)                        AS stt,
  x.name                                                                       AS ma_don_hang,
  x.giaidoan_id_name                                                           AS giai_doan,             -- Lưu nháp, QL xác nhận đăng đơn, Đang vận chuyển, Hoàn thành, Hủy…
  x.phanloaigiaidoan                                                           AS phan_loai_giai_doan,
  CASE x.trangthaiketoan WHEN 'chuathanhtoan' THEN 'Chưa thanh toán' WHEN 'thanhtoanmotphan' THEN 'Thanh toán một phần'
       WHEN 'dathanhtoan' THEN 'Đã thanh toán' ELSE x.trangthaiketoan END      AS trang_thai_ke_toan,
  x.trangthaihoantra                                                           AS trang_thai_hoan_tra,
  x.cohoi_id_name                                                              AS co_hoi,
  -- ===== Khách hàng =====
  x.khachhang_id_name                                                          AS khach_hang,
  x.makhachhang                                                                AS ma_khach_hang,
  x.tennguoinhan                                                               AS nguoi_nhan,
  x.sodienthoai                                                                AS so_dien_thoai,
  x.diachi                                                                     AS dia_chi,
  x.xaphuong_id_name                                                           AS phuong_xa,
  x.quanhuyen_id_name                                                          AS quan_huyen,
  x.tinhtp_id_name                                                             AS tinh,
  -- ===== Sản phẩm & tiền =====
  IFNULL(x.so_dong_san_pham, 0)                                                AS so_dong_san_pham,
  IFNULL(x.tong_so_luong, 0)                                                   AS tong_so_luong,
  IFNULL(x.so_dong_hang_tang, 0)                                               AS so_dong_hang_tang,
  IFNULL(x.tong_tien_hang, 0)                                                  AS tong_tien_hang,        -- Σ số lượng × đơn giá
  IFNULL(x.giam_gia_san_pham, 0)                                               AS giam_gia_san_pham,
  IFNULL(x.chiet_khau_don, 0)                                                  AS chiet_khau_don,        -- dòng "Chiết khấu"
  IFNULL(x.giam_gia_san_pham, 0) + IFNULL(x.chiet_khau_don, 0)                 AS giam_gia,
  IFNULL(x.tongsauchietkhaubosung, x.amount_total)                             AS doanh_so,              -- tổng sau chiết khấu
  IFNULL(x.tongtiendathu, 0)                                                   AS da_thu,                -- tiền đã thu trước (chuyển khoản…)
  IFNULL(x.tiencod, 0)                                                         AS cod,                   -- tiền thu hộ
  IFNULL(x.tongcongnoconlai, 0)                                                AS cong_no_con_lai,
  x.phivanchuyenthucte                                                         AS phi_vc_thuc_te,
  -- ===== Kho Vietful & vận chuyển =====
  x.or_code,                                                                   -- mã phiếu xuất Vietful (ORUME…)
  x.tracking_code                                                              AS ma_van_don,
  x.warehouse_code                                                             AS kho,
  x.carrier_id_name                                                            AS don_vi_van_chuyen,
  x.trang_thai_phieu                                                           AS trang_thai_phieu_giao, -- trạng thái phiếu bên Foxia
  x.vf_status                                                                  AS trang_thai_vietful,
  -- ===== Đối soát SuperShip =====
  x.ma_doi_soat                                                                AS ma_doi_soat_supership,
  x.ss_trang_thai                                                              AS trang_thai_supership,
  x.ss_thu                                                                     AS tien_thu_khach_supership, -- tiền SuperShip thực thu của khách
  x.ss_phi                                                                     AS phi_supership,
  x.ss_thuc_nhan                                                               AS thuc_nhan_supership,
  -- ===== Thời gian (giờ VN) =====
  TIMESTAMP(DATETIME(x.ngaytao, 'Asia/Ho_Chi_Minh'))                           AS thoi_gian_tao,
  TIMESTAMP(DATETIME(x.ngayxacnhan, 'Asia/Ho_Chi_Minh'))                       AS ngay_xac_nhan,         -- ngày chốt/xác nhận đơn
  TIMESTAMP(DATETIME(x.vf_tao, 'Asia/Ho_Chi_Minh'))                            AS ngay_tao_phieu_vietful,
  TIMESTAMP(DATETIME(x.shipped_date, 'Asia/Ho_Chi_Minh'))                      AS ngay_xuat_kho,
  TIMESTAMP(DATETIME(COALESCE(x.ngayhoanthanhdon, x.actual_delivery_time, x.ngayhoanthanh), 'Asia/Ho_Chi_Minh')) AS ngay_giao_thanh_cong,
  TIMESTAMP(DATETIME(x.ngayhoantradon, 'Asia/Ho_Chi_Minh'))                    AS ngay_hoan,
  TIMESTAMP(DATETIME(x.ngaydoisoat, 'Asia/Ho_Chi_Minh'))                        AS ngay_doi_soat,
  TIMESTAMP(DATETIME(x.ss_hoan_thanh, 'Asia/Ho_Chi_Minh'))                     AS ngay_hoan_thanh_supership,
  TIMESTAMP(DATETIME(COALESCE(x.ngaycapnhat, x.write_date), 'Asia/Ho_Chi_Minh')) AS thoi_gian_cap_nhat,
  -- ===== Nhân sự (để tính hoa hồng) =====
  x.congtycon_id_name                                                          AS cong_ty,
  x.team_id_name                                                               AS team,
  x.nhanvienmarketing_id_name                                                  AS marketer,
  x.user_id_name                                                               AS sale,
  -- ===== Cờ tính doanh số / hoa hồng (1 = có) =====
  IF(x.ngayxacnhan IS NOT NULL
     AND x.giaidoan_id_name NOT IN ('Hủy', 'Lưu nháp', 'Chờ xác nhận', 'Gửi QL xác nhận'), 1, 0) AS tinh_doanh_so_sale,   -- đơn đã xác nhận, không hủy
  IF(x.giao_ok, 1, 0)                                                          AS da_giao_thanh_cong,
  IF(x.trangthaiketoan = 'dathanhtoan' OR x.ss_thu IS NOT NULL, 1, 0)          AS da_thanh_toan,         -- kế toán đã ghi nhận / SuperShip đã đối soát
  IF(x.hoan, 1, 0)                                                             AS hoan_hang,
  IF(x.giao_ok AND NOT x.hoan, IFNULL(x.tongsauchietkhaubosung, x.amount_total), 0) AS doanh_so_thuc_nhan,
  IF(x.or_code IS NOT NULL, 1, 0)                                              AS co_phieu_vietful,
  x.brand,                                                                     -- các brand sản phẩm trong đơn (bảng giá)
  CAST(x.id AS STRING)                                                         AS ma_don          -- KHÓA
FROM x
ORDER BY stt
