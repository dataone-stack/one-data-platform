-- BÁO CÁO ADS THEO KÊNH (n8n, node "Query Channel"), khớp Power BI (chế độ "Không cộng").
-- Sửa so với bản cũ:
--   * Lấy mọi company (bản cũ chỉ lấy One5 + Max Eagle nên mất toàn bộ dòng company 'Total' – phần lớn chi phí Facebook).
--   * Chi phí = chi_phi_agency, không cộng phí sàn (bản cũ cộng ABS(tong_phi_san)).
--   * DS mới cùng công thức với bot Toàn Công Ty: Max Eagle = sàn + doanh_so_moi, còn lại = sàn + ladi.
--   * MTD = ngày 1 → hôm qua (bản cũ tính tới hôm nay, cộng cả số dở dang trong ngày).
WITH
params AS (
  SELECT
    DATE_SUB(CURRENT_DATE('Asia/Ho_Chi_Minh'), INTERVAL 1 DAY)                    AS d1,   -- hôm qua
    DATE_TRUNC(DATE_SUB(CURRENT_DATE('Asia/Ho_Chi_Minh'), INTERVAL 1 DAY), MONTH) AS som   -- đầu tháng của hôm qua
),
-- Gộp kênh con về 1 kênh. channel_key VIẾT HOA.
channel_map AS (
  SELECT * FROM UNNEST([
    STRUCT('WEB'  AS channel_key, 'Facebook' AS channel_group),
    STRUCT('ZALO' AS channel_key, 'Facebook' AS channel_group)
  ])
),
ads AS (
  SELECT
    t.date_start,
    CASE
      WHEN t.channel IS NULL OR TRIM(t.channel) = '' OR LOWER(TRIM(t.channel)) = 'null' THEN 'Khác'
      ELSE COALESCE(m.channel_group, TRIM(t.channel))
    END AS channel,
    SUM(CASE WHEN TRIM(t.company) = 'Max Eagle'
               THEN IFNULL(t.doanh_so_san, 0) + IFNULL(t.doanh_so_moi, 0)
             ELSE IFNULL(t.doanh_so_san, 0) + IFNULL(t.doanhThuLadi, 0) END) AS doanh_so_moi,
    SUM(IFNULL(t.doanh_so_cu, 0))     AS doanh_so_cu,
    SUM(IFNULL(t.chi_phi_agency, 0))  AS chiPhiAds
  FROM `crypto-arcade-453509-i8`.`dtm`.`t3_ads_total_with_tkqc` t
  CROSS JOIN params p
  LEFT JOIN channel_map m ON UPPER(TRIM(t.channel)) = m.channel_key
  WHERE t.date_start BETWEEN p.som AND p.d1
  GROUP BY 1, 2
)
SELECT
  a.channel,

  -- 1. HÔM QUA (D-1)
  SUM(IF(a.date_start = p.d1, a.chiPhiAds,    0)) AS chi_hom_qua,
  SUM(IF(a.date_start = p.d1, a.doanh_so_moi, 0)) AS ds_moi_hom_qua,
  SUM(IF(a.date_start = p.d1, a.doanh_so_cu,  0)) AS ds_cu_hom_qua,
  ROUND(SAFE_DIVIDE(SUM(IF(a.date_start = p.d1, a.chiPhiAds,    0)),
                    SUM(IF(a.date_start = p.d1, a.doanh_so_moi, 0))), 4) AS cir_hom_qua,

  -- 2. LŨY KẾ THÁNG (MTD, ngày 1 → hôm qua)
  SUM(a.chiPhiAds)    AS chi_mtd,
  SUM(a.doanh_so_moi) AS ds_moi_mtd,
  SUM(a.doanh_so_cu)  AS ds_cu_mtd,
  ROUND(SAFE_DIVIDE(SUM(a.chiPhiAds), SUM(a.doanh_so_moi)), 4) AS cir_mtd
FROM ads a
CROSS JOIN params p
GROUP BY 1
HAVING SUM(a.doanh_so_moi) <> 0 OR SUM(a.chiPhiAds) <> 0
ORDER BY chi_mtd DESC, a.channel
