-- TikTok Shop withdrawals (Tài chính › Số tiền rút › Lịch sử): gộp tất cả bảng *_withdrawal của Elton trong project.
-- Nguồn: API GET /finance/202309/withdrawals (types WITHDRAW, SETTLE, TRANSFER, REVERSE).
--   type SETTLE   = "Quyết toán đơn hàng" (tiền vào số dư)
--   type WITHDRAW = "Rút tiền" (chuyển về ngân hàng). API trả số dương; so_tien đổi dấu thành âm như trên màn hình.
-- shop_id của từng bảng xác định bằng cách khớp số tiền SETTLE với tổng settlement của statement bên income
--   (dtm.t1_tiktok_brand_statement_transaction_order_tot), cùng ngày ±2. Tên bảng Elton không đáng tin (vd bảng
--   *_dr_diva_vietnam_withdrawal trong umebeautynaturalvn thực ra là The UME Lab).
-- Nhiều shop có 2 bảng (đổi tên connection, kéo lại) trùng id: giữ 1 dòng mỗi (shop_id, id), ưu tiên bảng có dữ liệu mới nhất.
-- Khóa: ma_dong = shop_id | id.
-- Chưa có bảng withdrawal: Chaching Brand (VNLCQUWAWR).
-- Thời gian: TIMESTAMP mang giờ VN (nhãn UTC, không cộng 7h) để reverse ETL sang Postgres được.
WITH src AS (
  SELECT 'VNLCRGWEMH' AS shop_id, 'ancung_tiktok_shop_dwh.tiktok_shop_an_cung_brand_withdrawal' AS bang_nguon, * FROM `ancung_tiktok_shop_dwh.tiktok_shop_an_cung_brand_withdrawal`
  UNION ALL SELECT 'VNLCRPWAYM', 'be20vietnam3_tiktok_shop_dwh.tiktok_shop_dr_diva_withdrawal', * FROM `be20vietnam3_tiktok_shop_dwh.tiktok_shop_dr_diva_withdrawal`
  UNION ALL SELECT 'VNLCLEWEQ4', 'be20vietnamstore_tiktok_shop_dwh.tiktok_shop_be20_viet_nam_withdrawal', * FROM `be20vietnamstore_tiktok_shop_dwh.tiktok_shop_be20_viet_nam_withdrawal`
  UNION ALL SELECT 'VNLC6ELWDS', 'bellestorevn_tiktok_shop_dwh.tiktok_shop_belle_store_vn_withdrawal', * FROM `bellestorevn_tiktok_shop_dwh.tiktok_shop_belle_store_vn_withdrawal`
  UNION ALL SELECT 'VNLCRYWADW', 'caphechanhtaystore_tiktok_shop_dwh.tiktok_shop_ca_phe_chanh_tay_store_withdrawal', * FROM `caphechanhtaystore_tiktok_shop_dwh.tiktok_shop_ca_phe_chanh_tay_store_withdrawal`
  UNION ALL SELECT 'VNLCRYWADW', 'caphechanhtaystore_tiktok_shop_dwh.tiktok_shop_withdrawal_ca_phe_chanh_tay_store', * FROM `caphechanhtaystore_tiktok_shop_dwh.tiktok_shop_withdrawal_ca_phe_chanh_tay_store`
  UNION ALL SELECT 'VNLCHNL2QH', 'caphemamxoishop_tiktok_shop_dwh.tiktok_shop_ca_phe_mam_xoi_shop_withdrawal', * FROM `caphemamxoishop_tiktok_shop_dwh.tiktok_shop_ca_phe_mam_xoi_shop_withdrawal`
  UNION ALL SELECT 'VNLCHNL2QH', 'caphemamxoishop_tiktok_shop_dwh.tiktok_shop_withdrawal_ca_phe_mam_xoi_shop', * FROM `caphemamxoishop_tiktok_shop_dwh.tiktok_shop_withdrawal_ca_phe_mam_xoi_shop`
  UNION ALL SELECT 'VNLC7YLW9G', 'chaching_2_tiktok_shop_dwh.tiktok_shop_cha_ching_fashion_withdrawal', * FROM `chaching_2_tiktok_shop_dwh.tiktok_shop_cha_ching_fashion_withdrawal`
  UNION ALL SELECT 'VNLC9ELWHC', 'chaching_beauty_tiktok_shop_dwh.tiktok_shop_cha_ching_beauty_withdrawal', * FROM `chaching_beauty_tiktok_shop_dwh.tiktok_shop_cha_ching_beauty_withdrawal`
  UNION ALL SELECT 'cham_soc_lan_da_trang_min', 'chamsoclandatrangmin_tiktok_shop_dwh.tiktok_shop_cham_soc_lan_da_trang_min_withdrawal', * FROM `chamsoclandatrangmin_tiktok_shop_dwh.tiktok_shop_cham_soc_lan_da_trang_min_withdrawal`
  UNION ALL SELECT 'VNLC92WTPP', 'doseandremedy_tiktokshop_dwh.tiktok_shop_withdrawal_dose_and_remedy_vn', * FROM `doseandremedy_tiktokshop_dwh.tiktok_shop_withdrawal_dose_and_remedy_vn`
  UNION ALL SELECT 'VNLCRPWAYM', 'drdiva_tiktok_shop_danh_dwh.tiktok_shop_withdrawal_dr_diva', * FROM `drdiva_tiktok_shop_danh_dwh.tiktok_shop_withdrawal_dr_diva`
  UNION ALL SELECT 'VNLCDSLL3S', 'drdivavietnamstore_tiktok_shop_dwh.tiktok_shop_dr_diva_viet_nam_store_withdrawal', * FROM `drdivavietnamstore_tiktok_shop_dwh.tiktok_shop_dr_diva_viet_nam_store_withdrawal`
  UNION ALL SELECT 'VNLCDSLL3S', 'drdivavietnamstore_tiktok_shop_dwh.tiktok_shop_dr_diva_vietnam_withdrawal', * FROM `drdivavietnamstore_tiktok_shop_dwh.tiktok_shop_dr_diva_vietnam_withdrawal`
  UNION ALL SELECT 'VNLCQCW2VD', 'lemoncoffee_tiktok_shop_dwh.tiktok_shop_cafe_chanh_tay__lemon_coffee_withdrawal', * FROM `lemoncoffee_tiktok_shop_dwh.tiktok_shop_cafe_chanh_tay__lemon_coffee_withdrawal`
  UNION ALL SELECT 'VNLCQCW2VD', 'lemoncoffee_tiktok_shop_dwh.tiktok_shop_withdrawal_cafe_chanh_tay__lemon_coffee', * FROM `lemoncoffee_tiktok_shop_dwh.tiktok_shop_withdrawal_cafe_chanh_tay__lemon_coffee`
  UNION ALL SELECT 'VNLCXTWWYS', 'lyb_tiktok_shop_dwh.tiktok_shop_lyb_brand_withdrawal', * FROM `lyb_tiktok_shop_dwh.tiktok_shop_lyb_brand_withdrawal`
  UNION ALL SELECT 'VNLCUFWEX9', 'lybbeauty_tiktok_shop_dwh.tiktok_shop_lyb_beauty_withdrawal', * FROM `lybbeauty_tiktok_shop_dwh.tiktok_shop_lyb_beauty_withdrawal`
  UNION ALL SELECT 'VNLCE6WXRX', 'lybcosmetic_tiktok_shop_dwh.tiktok_shop_lyb_cosmetic_withdrawal', * FROM `lybcosmetic_tiktok_shop_dwh.tiktok_shop_lyb_cosmetic_withdrawal`
  UNION ALL SELECT 'VNLCE6WXRX', 'lybcosmeticvn_tiktok_shop_dwh.tiktok_shop_lyb_cosmetic_withdrawal', * FROM `lybcosmeticvn_tiktok_shop_dwh.tiktok_shop_lyb_cosmetic_withdrawal`
  UNION ALL SELECT 'omazo_vietnam', 'omazo_tiktok_shop_dwh.tiktok_shop_omazo_vietnam_withdrawal', * FROM `omazo_tiktok_shop_dwh.tiktok_shop_omazo_vietnam_withdrawal`
  UNION ALL SELECT 'VNLC67WVJH', 'ume_tiktok_shop_dwh.tiktok_shop_ume_viet_nam_withdrawal', * FROM `ume_tiktok_shop_dwh.tiktok_shop_ume_viet_nam_withdrawal`
  UNION ALL SELECT 'VNLCFXWHC8', 'umebeautynaturalvn_tiktok_shop_dwh.tiktok_shop_dr_diva_vietnam_withdrawal', * FROM `umebeautynaturalvn_tiktok_shop_dwh.tiktok_shop_dr_diva_vietnam_withdrawal`
  UNION ALL SELECT 'VNLCFXWHC8', 'umebeautynaturalvn_tiktok_shop_dwh.tiktok_shop_the_ume_lab_withdrawal', * FROM `umebeautynaturalvn_tiktok_shop_dwh.tiktok_shop_the_ume_lab_withdrawal`
  UNION ALL SELECT 'VNLCFXWHC8', 'umebeautynaturalvn_tiktok_shop_dwh.tiktok_shop_ume_beauty_natural_viet_nam_withdrawal', * FROM `umebeautynaturalvn_tiktok_shop_dwh.tiktok_shop_ume_beauty_natural_viet_nam_withdrawal`
  UNION ALL SELECT 'VNLCYYLW99', 'umebeautyvietnam_tiktok_shop_dwh.tiktok_shop_ume_beauty_vietnam_withdrawal', * FROM `umebeautyvietnam_tiktok_shop_dwh.tiktok_shop_ume_beauty_vietnam_withdrawal`
  UNION ALL SELECT 'VNLCYYLW99', 'umebeautyvietnam_tiktok_shop_dwh.tiktok_shop_vu_cong_son_withdrawal', * FROM `umebeautyvietnam_tiktok_shop_dwh.tiktok_shop_vu_cong_son_withdrawal`
),
dedup AS (
  SELECT *
  FROM (SELECT s.*, MAX(s.create_time) OVER (PARTITION BY s.bang_nguon) AS _src_latest FROM src s)
  QUALIFY ROW_NUMBER() OVER (PARTITION BY shop_id, id ORDER BY _src_latest DESC, bang_nguon) = 1
),
shop_dim AS (   -- tên shop / brand / công ty mới nhất theo shop_id (shop đổi tên thì lấy tên gần nhất)
  SELECT shop_id,
         ARRAY_AGG(STRUCT(company, brand, shop) ORDER BY statement_create_time DESC LIMIT 1)[OFFSET(0)] AS d
  FROM `dtm.t1_tiktok_brand_statement_transaction_order_tot`
  GROUP BY shop_id
)
SELECT
  CONCAT(w.shop_id, '|', w.id) AS ma_dong,                                       -- KEY
  sd.d.company AS company,
  sd.d.brand AS brand,
  sd.d.shop AS shop,
  w.shop_id,
  w.id AS so_tham_chieu,
  w.type AS loai_goc,
  CASE w.type WHEN 'SETTLE' THEN 'Quyết toán đơn hàng' WHEN 'WITHDRAW' THEN 'Rút tiền'
              WHEN 'TRANSFER' THEN 'Chuyển khoản' WHEN 'REVERSE' THEN 'Hoàn ngược' ELSE w.type END AS loai,
  IF(w.type = 'WITHDRAW', -w.amount, w.amount) AS so_tien,                       -- như màn hình: rút tiền là số âm
  w.amount AS so_tien_goc,
  w.currency AS don_vi_tien_te,
  w.status AS trang_thai,                                                        -- SUCCESS / PROCESSING / FAILED
  TIMESTAMP(DATETIME(w.create_time, 'Asia/Ho_Chi_Minh')) AS thoi_gian,          -- giờ VN
  w.bang_nguon
FROM dedup w
LEFT JOIN shop_dim sd USING (shop_id)
