-- Bot Telegram "Báo cáo bán hàng" (n8n, node "query"): 2 dòng MTD và "Hôm qua".
-- Sửa so với bản cũ:
--   * Ngày theo giờ VN (CURRENT_DATE('Asia/Ho_Chi_Minh')); bản cũ dùng CURRENT_DATE() = giờ UTC, lúc 08:30 VN vẫn còn là ngày hôm trước.
--   * "Hôm qua" = đúng 1 ngày D-1, so với hôm kia D-2. Bản cũ lấy 2 ngày (D-1 → D0) và so với D-3 → D-2.
--   * MTD = ngày 1 → hôm qua, so với cùng kỳ tháng trước. Bản cũ cộng thêm phí sàn vào chi phí tháng trước, nên CIR so sánh bị lệch.
-- Công thức doanh thu và chi phí giữ như cũ, khớp với Power BI (chi phí = chi_phi_agency; doanh thu = sàn + ladi).
WITH
p AS (SELECT DATE_SUB(CURRENT_DATE('Asia/Ho_Chi_Minh'), INTERVAL 1 DAY) AS d1),

ky AS (
  SELECT 'MTD' AS period, DATE_TRUNC(d1, MONTH) AS s, d1 AS e,
         DATE_TRUNC(DATE_SUB(d1, INTERVAL 1 MONTH), MONTH) AS ps, DATE_SUB(d1, INTERVAL 1 MONTH) AS pe
  FROM p
  UNION ALL
  SELECT 'Hôm qua', d1, d1, DATE_SUB(d1, INTERVAL 1 DAY), DATE_SUB(d1, INTERVAL 1 DAY) FROM p
),

ads AS (
  SELECT
    date_start AS d,
    SUM(CASE WHEN company = 'Max Eagle'
               THEN COALESCE(doanh_so_san, 0) + COALESCE(doanh_so_moi, 0) + COALESCE(doanh_so_cu, 0)
             ELSE COALESCE(doanh_so_san, 0) + COALESCE(doanhThuLadi, 0) END) AS tong,
    SUM(CASE WHEN company = 'Max Eagle'
               THEN COALESCE(doanh_so_san, 0) + COALESCE(doanh_so_moi, 0)
             ELSE COALESCE(doanh_so_san, 0) + COALESCE(doanhThuLadi, 0) END) AS moi,
    SUM(COALESCE(doanh_so_cu, 0)) AS cu,
    SUM(COALESCE(chi_phi_agency, 0)) AS cp
  FROM `crypto-arcade-453509-i8.dtm.t3_ads_total_with_tkqc`, p
  WHERE date_start BETWEEN DATE_TRUNC(DATE_SUB(d1, INTERVAL 1 MONTH), MONTH) AND d1
  GROUP BY 1
),

don AS (
  SELECT
    DATE(ngay_tao_don) AS d,
    COUNT(DISTINCT IF(status <> 'Đã hủy', ma_don_hang, NULL)) AS so_don,
    COUNT(DISTINCT IF(status = 'Đã hoàn', ma_don_hang, NULL)) AS so_don_hoan
  FROM `crypto-arcade-453509-i8.dtm.t3_revenue_all_channel`, p
  WHERE DATE(ngay_tao_don) BETWEEN DATE_TRUNC(DATE_SUB(d1, INTERVAL 1 MONTH), MONTH) AND d1
  GROUP BY 1
),

kpi AS (
  SELECT SUM(t) AS target_tong FROM (
    SELECT SUM(kpi_doanh_so_tong) AS t FROM `crypto-arcade-453509-i8.dtm.t1_me_kpi_manager`, p
    WHERE DATE(year, month, 1) = DATE_TRUNC(d1, MONTH)
    UNION ALL
    SELECT SUM(kpi_ds_tong) FROM `crypto-arcade-453509-i8.dtm.t1_kpi_ads_total`, p
    WHERE company = 'One5' AND DATE(year, month, 1) = DATE_TRUNC(d1, MONTH)
  )
),

agg AS (
  SELECT
    k.period,
    SUM(IF(a.d BETWEEN k.s AND k.e, a.tong, 0))   AS tong_doanh_so,
    SUM(IF(a.d BETWEEN k.s AND k.e, a.moi, 0))    AS doanh_so_moi,
    SUM(IF(a.d BETWEEN k.s AND k.e, a.cu, 0))     AS doanh_so_cu,
    SUM(IF(a.d BETWEEN k.s AND k.e, a.cp, 0))     AS chi_phi_ads,
    SUM(IF(a.d BETWEEN k.ps AND k.pe, a.tong, 0)) AS tong_doanh_so_prev,
    SUM(IF(a.d BETWEEN k.ps AND k.pe, a.cp, 0))   AS chi_phi_ads_prev
  FROM ky k CROSS JOIN ads a
  GROUP BY 1
),

agg_don AS (
  SELECT
    k.period,
    SUM(IF(o.d BETWEEN k.s AND k.e, o.so_don, 0))      AS so_don,
    SUM(IF(o.d BETWEEN k.s AND k.e, o.so_don_hoan, 0)) AS so_don_hoan,
    SUM(IF(o.d BETWEEN k.ps AND k.pe, o.so_don, 0))    AS so_don_prev
  FROM ky k CROSS JOIN don o
  GROUP BY 1
)

SELECT
  a.period,
  a.tong_doanh_so,
  o.so_don,
  SAFE_DIVIDE(a.tong_doanh_so, o.so_don)                     AS aov,
  a.tong_doanh_so_prev,
  o.so_don_prev,
  SAFE_DIVIDE(a.tong_doanh_so_prev, o.so_don_prev)           AS aov_prev,
  SAFE_DIVIDE(a.tong_doanh_so, a.tong_doanh_so_prev) - 1     AS growth_vs_prev,
  a.chi_phi_ads,
  SAFE_DIVIDE(a.chi_phi_ads, a.tong_doanh_so)                AS cir,
  SAFE_DIVIDE(a.chi_phi_ads, a.doanh_so_moi)                 AS cir_new,
  SAFE_DIVIDE(a.chi_phi_ads_prev, a.tong_doanh_so_prev)      AS cir_prev,
  a.doanh_so_moi,
  a.doanh_so_cu,
  IF(a.period = 'MTD', kpi.target_tong, 0)                   AS muc_tieu_thang,
  IF(a.period = 'MTD', SAFE_DIVIDE(a.tong_doanh_so, kpi.target_tong), NULL) AS ty_le_dat_kpi,
  IF(a.period = 'MTD', o.so_don_hoan, 0)                     AS tong_don_hoan_mtd,
  IF(a.period = 'MTD', SAFE_DIVIDE(o.so_don_hoan, o.so_don), NULL) AS ty_le_hoan_don_pct
FROM agg a
JOIN agg_don o USING (period)
CROSS JOIN kpi
ORDER BY IF(a.period = 'MTD', 1, 2)
