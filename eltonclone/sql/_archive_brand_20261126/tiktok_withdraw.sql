-- TikTok Shop WITHDRAW – giống sheet "Lịch sử rút tiền" của file xuất Seller Center
-- (Tài chính › Thu nhập › Xuất, ví dụ income_20261125145834(UTC+7).xlsx) = mục Số tiền rút › Lịch sử trên web.
-- Nguồn: bảng *_withdrawal của Elton = API GET /finance/202309/withdrawals (types WITHDRAW, SETTLE, TRANSFER, REVERSE).
--   Dataform chưa có t1 cho bảng này nên SQL tự gộp, gắn company/brand/shop giống t1_tiktok_brand_statement_transaction_order_tot.
-- 1 dòng = 1 giao dịch số dư: Earnings (= SETTLE, 1 kỳ quyết toán vào số dư) hoặc Withdrawal (= WITHDRAW, rút về ngân hàng).
-- Cột 1–7: đúng thứ tự file sàn; sau đó là cột thêm (shop, khóa).
-- Nhiều shop có 2–3 bảng Elton trùng giao dịch (connection cũ/mới): giữ 1 dòng mỗi (shop_id, id), lấy bảng có dữ liệu mới nhất.
-- Đã đối chiếu file UME Viet Nam 01–07/11/2026: 9/9 dòng khớp ID, loại, số tiền, ngày.
WITH src AS (
  SELECT 'VNLCRGWEMH' AS shop_id, 'ancung_tiktok_shop_dwh.tiktok_shop_an_cung_brand_withdrawal' AS bang_nguon, * FROM `ancung_tiktok_shop_dwh.tiktok_shop_an_cung_brand_withdrawal`
  UNION ALL SELECT 'VNLCQUWAWR', 'chaching_tiktok_shop_dwh.tiktok_shop_chaching_brand_withdrawal', * FROM `chaching_tiktok_shop_dwh.tiktok_shop_chaching_brand_withdrawal`
  UNION ALL SELECT 'VNLCRPWAYM', 'be20vietnam3_tiktok_shop_dwh.tiktok_shop_dr_diva_withdrawal', * FROM `be20vietnam3_tiktok_shop_dwh.tiktok_shop_dr_diva_withdrawal`
  UNION ALL SELECT 'VNLCRPWAYM', 'drdiva_tiktok_shop_danh_dwh.tiktok_shop_withdrawal_dr_diva', * FROM `drdiva_tiktok_shop_danh_dwh.tiktok_shop_withdrawal_dr_diva`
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
  -- 3 bảng dưới đều là The UME Lab (VNLCFXWHC8), kể cả bảng tên *_dr_diva_vietnam_* (đã khớp số tiền với income).
  UNION ALL SELECT 'VNLCFXWHC8', 'umebeautynaturalvn_tiktok_shop_dwh.tiktok_shop_dr_diva_vietnam_withdrawal', * FROM `umebeautynaturalvn_tiktok_shop_dwh.tiktok_shop_dr_diva_vietnam_withdrawal`
  UNION ALL SELECT 'VNLCFXWHC8', 'umebeautynaturalvn_tiktok_shop_dwh.tiktok_shop_the_ume_lab_withdrawal', * FROM `umebeautynaturalvn_tiktok_shop_dwh.tiktok_shop_the_ume_lab_withdrawal`
  UNION ALL SELECT 'VNLCFXWHC8', 'umebeautynaturalvn_tiktok_shop_dwh.tiktok_shop_ume_beauty_natural_viet_nam_withdrawal', * FROM `umebeautynaturalvn_tiktok_shop_dwh.tiktok_shop_ume_beauty_natural_viet_nam_withdrawal`
  UNION ALL SELECT 'VNLCYYLW99', 'umebeautyvietnam_tiktok_shop_dwh.tiktok_shop_ume_beauty_vietnam_withdrawal', * FROM `umebeautyvietnam_tiktok_shop_dwh.tiktok_shop_ume_beauty_vietnam_withdrawal`
  UNION ALL SELECT 'VNLCYYLW99', 'umebeautyvietnam_tiktok_shop_dwh.tiktok_shop_vu_cong_son_withdrawal', * FROM `umebeautyvietnam_tiktok_shop_dwh.tiktok_shop_vu_cong_son_withdrawal`
),
w AS (
  SELECT *, DATE(create_time, 'Asia/Ho_Chi_Minh') AS d
  FROM (SELECT s.*, MAX(s.create_time) OVER (PARTITION BY s.bang_nguon) AS _src_latest FROM src s)
  QUALIFY ROW_NUMBER() OVER (PARTITION BY shop_id, id ORDER BY _src_latest DESC, bang_nguon) = 1
)
SELECT
  CASE w.type WHEN 'SETTLE' THEN 'Earnings' WHEN 'WITHDRAW' THEN 'Withdrawal'
              WHEN 'TRANSFER' THEN 'Transfer' WHEN 'REVERSE' THEN 'Reverse' ELSE w.type END AS loai_giao_dich,   -- 1 Loại giao dịch
  w.id                                                                         AS id_tham_chieu,          -- 2 ID tham chiếu
  w.d                                                                          AS thoi_gian_yeu_cau,      -- 3 Thời gian yêu cầu (ngày, giờ VN)
  IF(w.type IN ('WITHDRAW', 'REVERSE'), -ABS(w.amount), w.amount)             AS so_tien,                -- 4 Số tiền (rút tiền là số âm như file sàn; REVERSE chưa gặp, giả định âm)
  CASE w.status WHEN 'SUCCESS' THEN 'Transferred' WHEN 'PROCESSING' THEN 'Processing'
                WHEN 'FAILED' THEN 'Failed' ELSE w.status END                  AS trang_thai,             -- 5 Trạng thái
  IF(w.status = 'SUCCESS', w.d, NULL)                                          AS thoi_gian_thanh_cong,   -- 6 Thời gian thành công (API không có; file sàn luôn = ngày yêu cầu nên lấy ngày yêu cầu)
  CAST(NULL AS STRING)                                                         AS tai_khoan_ngan_hang,    -- 7 Tài khoản ngân hàng (THIẾU: cần API /finance/202309/payments)
  -- ---- cột thêm (không có trong file sàn) ----
  CASE
    WHEN w.shop_id IN ('VNLCRGWEMH', 'VNLCQUWAWR', 'VNLC7YLW9G', 'VNLCXTWWYS', 'VNLC9ELWHC', 'omazo_vietnam', 'cham_soc_lan_da_trang_min') THEN 'One5'
    WHEN w.shop_id = 'VNLC67WVJH' THEN IF(w.d < '2026-01-01', 'One5', 'Max Eagle')
    ELSE 'Max Eagle'
  END AS company,
  CASE w.shop_id
    WHEN 'VNLCRGWEMH' THEN 'An Cung'       WHEN 'VNLC7YLW9G' THEN 'Chaching'      WHEN 'VNLCQUWAWR' THEN 'Chaching'
    WHEN 'VNLCXTWWYS' THEN 'LYB'
    WHEN 'VNLC9ELWHC' THEN 'Chaching Beauty' WHEN 'omazo_vietnam' THEN 'Omazo'
    WHEN 'VNLCUFWEX9' THEN 'LYB Cosmetics' WHEN 'VNLCE6WXRX' THEN 'LYB Cosmetics'
    WHEN 'VNLCLEWEQ4' THEN 'BE20'          WHEN 'VNLCRPWAYM' THEN IF(w.d < '2026-04-01', 'BE20', 'Dr Diva')
    WHEN 'VNLCDSLL3S' THEN 'Dr Diva'       WHEN 'VNLCHNL2QH' THEN 'Cà Phê Mâm Xôi'
    WHEN 'VNLCQCW2VD' THEN 'Chanh tây'     WHEN 'VNLCRYWADW' THEN 'Chanh tây'      WHEN 'VNLC92WTPP' THEN 'DRVN'
    ELSE 'UME'   -- VNLC67WVJH, VNLCFXWHC8, VNLCYYLW99, VNLC6ELWDS, cham_soc_lan_da_trang_min
  END AS brand,
  CASE w.shop_id
    WHEN 'VNLCRGWEMH' THEN 'An Cung Brand'   WHEN 'VNLC7YLW9G' THEN 'Chaching Fashion' WHEN 'VNLCXTWWYS' THEN 'LYB Brand'
    WHEN 'VNLCQUWAWR' THEN 'Chaching Brand'
    WHEN 'VNLC67WVJH' THEN 'UME Viet Nam'    WHEN 'omazo_vietnam' THEN 'omazo_vietnam' WHEN 'VNLC9ELWHC' THEN 'Chaching Beauty'
    WHEN 'cham_soc_lan_da_trang_min' THEN 'cham_soc_lan_da_trang_min'
    WHEN 'VNLCUFWEX9' THEN 'LYB Beauty'      WHEN 'VNLCLEWEQ4' THEN 'BE20 Việt Nam Store'
    WHEN 'VNLCRPWAYM' THEN IF(w.d < '2026-04-01', 'BE20 Việt Nam', 'Dr Diva')
    WHEN 'VNLCFXWHC8' THEN 'The UME Lab'
    WHEN 'VNLCYYLW99' THEN IF(w.d < '2026-04-01', 'UME Beauty VN', 'SunCare by UME')
    WHEN 'VNLCE6WXRX' THEN 'LYB Cosmetics'   WHEN 'VNLC6ELWDS' THEN 'Belle Store VN'
    WHEN 'VNLCDSLL3S' THEN IF(w.d < '2026-04-01', 'DR Diva VN Store', 'DR Diva Viet Nam')
    WHEN 'VNLCHNL2QH' THEN 'Cà phê mâm xôi shop' WHEN 'VNLCQCW2VD' THEN 'Lemon Coffee'
    WHEN 'VNLCRYWADW' THEN 'Cà phê chanh tây store' WHEN 'VNLC92WTPP' THEN 'Dose and Remedy VN'
  END AS shop,
  w.shop_id,
  w.type                                                                       AS loai_giao_dich_goc,     -- mã loại của API
  w.amount                                                                     AS so_tien_goc,            -- số tiền API trả (luôn dương)
  TIMESTAMP(DATETIME(w.create_time, 'Asia/Ho_Chi_Minh'))                       AS thoi_gian_tao,          -- giờ VN đầy đủ (nhãn UTC, không cộng 7h)
  CONCAT(w.shop_id, '|', w.id)                                                 AS ma_dong,                -- KHÓA
  w.bang_nguon
FROM w
