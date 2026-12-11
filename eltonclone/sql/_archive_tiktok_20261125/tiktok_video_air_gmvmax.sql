-- Số video air theo GMV Max: video ĐĂNG trong kỳ (giờ VN) và có xuất hiện trong báo cáo creative GMV Max.
-- Nguồn: dtm.t1_tiktok_gmvmax_product_creative (gộp team_a_tien + team_me).
-- GMV Max không có cột ngày đăng video; ngày đăng được lấy từ chính video_id (item_id): 32 bit đầu của ID
-- video TikTok là thời điểm tạo video (unix giây).
-- Lưu ý: GMV Max chỉ chứa video được đưa vào chạy quảng cáo, nên số này luôn ≤ số video đăng thật của shop.
DECLARE tu_ngay  DATE DEFAULT '2026-10-29';
DECLARE den_ngay DATE DEFAULT '2026-11-04';

WITH v AS (
  SELECT
    store_name,
    item_id,
    DATE(TIMESTAMP_SECONDS(CAST(CAST(item_id AS INT64) >> 32 AS INT64)), 'Asia/Ho_Chi_Minh') AS ngay_dang
  FROM `crypto-arcade-453509-i8.dtm.t1_tiktok_gmvmax_product_creative`
  WHERE item_id != '-1'                 -- -1 = thẻ sản phẩm, không phải video
    AND shop_content_type = 'VIDEO'
)
SELECT
  store_name,
  COUNT(DISTINCT item_id) AS so_video_air
FROM v
WHERE ngay_dang BETWEEN tu_ngay AND den_ngay
GROUP BY store_name
ORDER BY so_video_air DESC;
