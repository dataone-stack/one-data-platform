-- TikTok affiliate order lines (toàn bộ lịch sử) từ dtm.t2_tiktok_affilliate_order_line_toa.
-- Khóa: ma_dong = id_don_hang | id_sku (dữ liệu cũ 01/2025–03/2026 không có id_sku thì dùng 'p' + id_san_pham) | số thứ tự.
--   * Dữ liệu mới: id_don_hang + id_sku đã duy nhất, nên đuôi luôn là |1.
--   * Dữ liệu cũ: cùng đơn + cùng sản phẩm có thể nhiều biến thể (khác số lượng/hoa hồng), đánh |1, |2, ...
-- CTE src bỏ các dòng trùng y hệt mọi cột (~26.6k dòng, chủ yếu dữ liệu cũ; bỏ đi tổng doanh_thu không đổi).
-- Muốn giữ các dòng trùng đó: thay "FROM src s" bằng "FROM `dtm.t2_tiktok_affilliate_order_line_toa` s" – khóa vẫn duy nhất.
WITH src AS (
  SELECT t.*
  FROM `dtm.t2_tiktok_affilliate_order_line_toa` t
  QUALIFY ROW_NUMBER() OVER (PARTITION BY TO_JSON_STRING(t)) = 1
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
  s.brand,
  s.shop_id,
  s.shop
FROM src s
