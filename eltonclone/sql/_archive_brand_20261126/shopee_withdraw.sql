-- Shopee WITHDRAW – giống file "my_balance_transaction_report" (Tài chính › Số dư TK Shopee › Các giao dịch gần đây › Xuất).
-- 1 dòng = 1 giao dịch của ví Số dư TK Shopee: doanh thu đơn hàng về ví, điều chỉnh, cấn trừ (nạp quảng cáo…), rút tiền.
-- Nguồn: dtm.t1_shopee_shop_wallet_total (Dataform definitions/t1/, gộp bảng *_payment_wallet_transaction_* của Elton
--   = API /payment/get_wallet_transaction_list).
-- Cột 1–8 đúng thứ tự file sàn; sau đó là cột thêm (shop, mã gốc, khóa). Ngày giờ theo giờ VN.
-- Rút tiền: API trả 2 dòng cho 1 lần rút (WITHDRAWAL_CREATED trừ tiền, WITHDRAWAL_COMPLETED số tiền 0);
--   file sàn chỉ có 1 dòng → giữ WITHDRAWAL_CREATED (và WITHDRAWAL_CANCELLED nếu có).
-- API không có mã giao dịch → khóa ma_dong ghép từ shop, thời gian, loại, đơn, số tiền, số dư sau giao dịch.
SELECT
  TIMESTAMP(DATETIME(w.create_time, 'Asia/Ho_Chi_Minh'))           AS ngay,                 -- 1 Ngày (giờ VN; nhãn UTC, không cộng 7h)
  CASE w.transaction_tab_type
    WHEN 'wallet_order_income'      THEN 'Doanh Thu Đơn Hàng'
    WHEN 'wallet_adjustment_filter' THEN 'Điều chỉnh'
    WHEN 'wallet_wallet_payment'    THEN 'Cấn trừ Số dư TK Shopee'
    WHEN 'wallet_withdrawals'       THEN 'Rút Tiền'
    WHEN 'wallet_refund_from_order' THEN 'Giá trị hoàn được ghi nhận'
    ELSE w.transaction_tab_type
  END                                                              AS loai_giao_dich,       -- 2 Loại giao dịch
  w.description                                                    AS chi_tiet,             -- 3 Chi tiết
  IFNULL(NULLIF(w.order_id, ''), '-')                              AS ma_don_hang,          -- 4 Mã đơn hàng ("-" nếu không gắn đơn)
  CASE w.money_flow WHEN 'MONEY_IN' THEN 'Tiền vào' WHEN 'MONEY_OUT' THEN 'Tiền ra'
                    ELSE w.money_flow END                          AS dong_tien,            -- 5 Dòng tiền
  w.amount                                                         AS so_tien,              -- 6 Số tiền (tiền ra là số âm)
  CASE w.status WHEN 'COMPLETED' THEN 'Giao dịch thành công'
                WHEN 'FAILED'    THEN 'Giao dịch thất bại'
                WHEN 'PENDING'   THEN 'Đang xử lý'
                ELSE w.status END                                  AS trang_thai,           -- 7 Trạng thái
  w.current_balance                                                AS so_du_vi_sau_giao_dich, -- 8 Số dư Ví sau giao dịch
  -- ---- cột thêm (không có trong file sàn) ----
  w.company,
  w.brand,
  w.shop,
  w.shop_id,
  w.transaction_type                                               AS loai_giao_dich_goc,   -- mã loại của API
  w.withdrawal_id,                                                                          -- mã lệnh rút (dòng Rút Tiền)
  NULLIF(w.refund_sn, '')                                          AS ma_yeu_cau_hoan_tien,
  TO_HEX(MD5(FORMAT('%s|%t|%s|%s|%f|%f', w.shop_id, w.create_time, w.transaction_type,
                    IFNULL(w.order_id, ''), w.amount, IFNULL(w.current_balance, 0))))      AS ma_dong  -- KHÓA
FROM `dtm.t1_shopee_shop_wallet_total` w
WHERE w.transaction_type != 'WITHDRAWAL_COMPLETED'
