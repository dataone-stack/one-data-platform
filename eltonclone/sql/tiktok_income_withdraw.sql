-- TIKTOK INCOME → WITHDRAW (EARNINGS): mỗi giao dịch income (đơn hàng / điều chỉnh) thuộc dòng quyết toán
-- (Earnings = SETTLE) nào bên withdraw. Không xét các lần rút tiền (Withdrawal).
-- Nguồn (bảng Elton tạo từ tiktok_income.sql / tiktok_withdraw.sql):
--   dtm.temp_data_income_tiktok     1 dòng = 1 giao dịch quyết toán, có statement_id (kỳ quyết toán)
--   dtm.temp_data_withdraw_tiktok   dòng loai_giao_dich = 'Earnings': 1 dòng = 1 kỳ quyết toán cộng vào số dư
-- API không có mã chung, nên nối KỲ QUYẾT TOÁN với dòng Earnings:
--   cùng shop_id, SUM(tong_so_tien_quyet_toan) của kỳ = so_tien Earnings (làm tròn đồng), ngày lệch ≤ 1.
--   Mỗi Earnings chỉ gán cho 1 kỳ. Khớp ~97,5% kỳ có tổng > 0 nằm trong khoảng ngày bảng withdraw có dữ liệu.
--   Kỳ tổng ≤ 0 (bị trừ tiền) không sinh dòng Earnings → không nối được.
-- Mọi dòng income cùng kỳ quyết toán nhận cùng 1 dòng Earnings (Earnings = tổng của cả kỳ, không phải từng đơn).
WITH inc AS (
  SELECT * FROM `crypto-arcade-453509-i8.dtm.temp_data_income_tiktok`
),
earn AS (
  SELECT * FROM `crypto-arcade-453509-i8.dtm.temp_data_withdraw_tiktok`
  WHERE loai_giao_dich = 'Earnings'
),
ky AS (   -- tổng tiền mỗi kỳ quyết toán
  SELECT shop_id, statement_id,
         ROUND(SUM(tong_so_tien_quyet_toan)) AS tong_ky,
         MIN(thoi_gian_quyet_toan_don_hang)  AS ngay_ky,
         COUNT(*)                            AS so_dong_ky
  FROM inc
  GROUP BY 1, 2
),
ky_earn AS (   -- kỳ → dòng Earnings (mỗi kỳ 1 Earnings, mỗi Earnings 1 kỳ)
  SELECT * FROM (
    SELECT ky.*, e.id_tham_chieu AS earn_id, e.so_tien AS earn_tien, e.thoi_gian_yeu_cau AS earn_ngay,
           e.thoi_gian_tao AS earn_luc, e.trang_thai AS earn_trang_thai
    FROM ky
    JOIN earn e
      ON e.shop_id = ky.shop_id
     AND ROUND(e.so_tien) = ky.tong_ky
     AND ABS(DATE_DIFF(e.thoi_gian_yeu_cau, ky.ngay_ky, DAY)) <= 1
    QUALIFY ROW_NUMBER() OVER (PARTITION BY ky.shop_id, ky.statement_id
                               ORDER BY ABS(DATE_DIFF(e.thoi_gian_yeu_cau, ky.ngay_ky, DAY)), e.thoi_gian_tao) = 1
  )
  QUALIFY ROW_NUMBER() OVER (PARTITION BY shop_id, earn_id ORDER BY ABS(DATE_DIFF(earn_ngay, ngay_ky, DAY))) = 1
),
cov AS (   -- khoảng ngày bảng withdraw có dòng Earnings, theo shop
  SELECT shop_id, MIN(thoi_gian_yeu_cau) AS wd_tu, MAX(thoi_gian_yeu_cau) AS wd_den FROM earn GROUP BY 1
)
SELECT
  -- ===== Income =====
  i.shop,
  i.shop_id,
  i.id_don_hang_dieu_chinh,
  i.loai_giao_dich,
  i.tong_so_tien_quyet_toan,
  i.thoi_gian_quyet_toan_don_hang,
  i.statement_id,
  k.so_dong_ky                                        AS so_dong_trong_ky,
  k.tong_ky                                           AS tong_tien_ky_quyet_toan,
  -- ===== Dòng quyết toán (Earnings) bên withdraw =====
  ke.earn_id                                          AS id_tham_chieu_withdraw,   -- = id_tham_chieu của dòng Earnings
  ke.earn_tien                                        AS so_tien_withdraw,
  ke.earn_ngay                                        AS thoi_gian_yeu_cau_withdraw,
  ke.earn_luc                                         AS thoi_gian_tao_withdraw,
  ke.earn_trang_thai                                  AS trang_thai_withdraw,
  CASE
    WHEN ke.earn_id IS NOT NULL                      THEN 'Khớp'
    WHEN cov.wd_tu IS NULL                           THEN 'Shop chưa có dữ liệu withdraw'
    WHEN k.ngay_ky NOT BETWEEN DATE_SUB(cov.wd_tu, INTERVAL 1 DAY) AND DATE_ADD(cov.wd_den, INTERVAL 1 DAY)
                                                     THEN 'Ngoài khoảng ngày có dữ liệu withdraw'
    WHEN k.tong_ky <= 0                              THEN 'Kỳ quyết toán âm/0 (không có Earnings)'
    ELSE 'Không tìm được Earnings khớp'
  END                                                 AS trang_thai_khop,
  i.ma_giao_dich                                      AS ma_dong   -- KHÓA: 1 dòng / giao dịch income
FROM inc i
JOIN ky k            ON k.shop_id = i.shop_id AND k.statement_id = i.statement_id
LEFT JOIN ky_earn ke ON ke.shop_id = i.shop_id AND ke.statement_id = i.statement_id
LEFT JOIN cov        ON cov.shop_id = i.shop_id
