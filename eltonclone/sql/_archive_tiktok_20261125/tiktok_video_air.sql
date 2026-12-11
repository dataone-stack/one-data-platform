-- Số video air (video đăng lên) của shop TikTok Chaching Brand trong khoảng ngày.
-- Nguồn: bảng Shop Video Performance (Analytics) của TikTok Shop, cũng là nguồn của dtm.t1_tiktok_shop_video_info.
-- Bảng là ảnh chụp hằng ngày (elton_record_date), một video lặp lại nhiều ngày, nên đếm DISTINCT video_id.
-- Ngày đăng lấy DATE(video_post_time) như đang lưu, không đổi múi giờ: cách này ra đúng 157 video cho 29/10–04/11/2026
-- (đổi sang giờ VN thì ra 160).
SELECT
  'Chaching Brand'          AS shop,
  COUNT(DISTINCT video_id)  AS so_video_air
FROM `crypto-arcade-453509-i8.chaching_tiktok_shop_dwh.tiktok_shop_chaching_brand_analytics_shop_video_performance`
WHERE DATE(video_post_time) BETWEEN '2026-10-29' AND '2026-11-04'
