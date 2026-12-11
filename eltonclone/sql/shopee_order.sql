-- Shopee ORDER – giống file "Order.all.*.xlsx" xuất từ Seller Centre › Quản lý đơn hàng › Tất cả › Xuất.
-- 1 dòng = 1 sản phẩm (item + phân loại) trong 1 đơn; thông tin chung của đơn lặp lại ở mỗi dòng như file sàn.
-- Nguồn (Dataform definitions/t1/):
--   dtm.t1_shopee_shop_order_detail_total  đơn hàng (API get_order_detail): trạng thái, ngày, item_list, ĐVVC, lý do hủy
--   dtm.t1_shopee_shop_fee_total           escrow (API get_escrow_detail): người mua, phí, voucher, phí ship, trợ giá Shopee
--   dtm.t1_shopee_shop_order_retrurn_total trả hàng/hoàn tiền
-- Cột 1–62 đúng thứ tự file sàn; sau đó là cột thêm (shop, khóa). Thời gian: TIMESTAMP giờ VN (nhãn UTC, không cộng 7h).
-- Cột ghi THIẾU: nguồn hiện tại không có (cần API khác của Shopee).
-- Đơn chưa/không có escrow (đơn hủy, đơn chưa quyết toán): các cột phí để 0 như file sàn.
WITH o AS (
  SELECT *
  FROM `dtm.t1_shopee_shop_order_detail_total`
  WHERE TRUE
  QUALIFY ROW_NUMBER() OVER (PARTITION BY shop_id, order_id ORDER BY create_time DESC) = 1
),
f AS (
  SELECT *
  FROM `dtm.t1_shopee_shop_fee_total`
  WHERE TRUE
  QUALIFY ROW_NUMBER() OVER (PARTITION BY shop_id, order_id) = 1
),
fi AS (   -- sản phẩm trong escrow: trợ giá Shopee, voucher Shopee theo item + phân loại
  SELECT
    f.shop_id, f.order_id,
    JSON_VALUE(x, '$.item_id')  AS item_id,
    JSON_VALUE(x, '$.model_id') AS model_id,
    SUM(SAFE_CAST(JSON_VALUE(x, '$.shopee_discount') AS FLOAT64))              AS shopee_discount,
    SUM(SAFE_CAST(JSON_VALUE(x, '$.discount_from_voucher_shopee') AS FLOAT64)) AS voucher_shopee,
    SUM(SAFE_CAST(JSON_VALUE(x, '$.discount_from_coin') AS FLOAT64))           AS coin
  FROM f, UNNEST(JSON_QUERY_ARRAY(f.items)) x
  GROUP BY 1, 2, 3, 4
),
ret AS (  -- trả hàng/hoàn tiền (bỏ yêu cầu đã hủy)
  SELECT
    r.shop_id, r.order_id,
    CAST(it.item_id AS STRING)  AS item_id,
    CAST(it.model_id AS STRING) AS model_id,
    SUM(it.amount)              AS qty_returned,
    ANY_VALUE(r.status)         AS return_status
  FROM `dtm.t1_shopee_shop_order_retrurn_total` r, UNNEST(r.item) it
  WHERE r.status != 'CANCELLED'
  GROUP BY 1, 2, 3, 4
),
li AS (
  SELECT
    o.shop_id, o.order_id,
    JSON_VALUE(x, '$.item_id')    AS item_id,
    JSON_VALUE(x, '$.model_id')   AS model_id,
    JSON_VALUE(x, '$.item_name')  AS item_name,
    JSON_VALUE(x, '$.item_sku')   AS item_sku,
    JSON_VALUE(x, '$.model_sku')  AS model_sku,
    JSON_VALUE(x, '$.model_name') AS model_name,
    SAFE_CAST(JSON_VALUE(x, '$.weight') AS FLOAT64)                   AS weight,
    SAFE_CAST(JSON_VALUE(x, '$.model_original_price') AS FLOAT64)     AS original_price,
    SAFE_CAST(JSON_VALUE(x, '$.model_discounted_price') AS FLOAT64)   AS discounted_price,
    SAFE_CAST(JSON_VALUE(x, '$.model_quantity_purchased') AS INT64)   AS qty,
    pos
  FROM o, UNNEST(JSON_QUERY_ARRAY(SAFE.PARSE_JSON(o.item_list))) x WITH OFFSET pos
)
SELECT
  o.order_id                                                              AS ma_don_hang,                 -- 1 Mã đơn hàng
  (SELECT STRING_AGG(JSON_VALUE(p, '$.package_number'), ', ')
     FROM UNNEST(JSON_QUERY_ARRAY(SAFE.PARSE_JSON(o.package_list))) p)     AS ma_kien_hang,                -- 2 Mã Kiện Hàng (API trả mã dạng OFG…, khác mã số trong file sàn)
  TIMESTAMP(DATETIME(o.create_time, 'Asia/Ho_Chi_Minh'))                  AS ngay_dat_hang,               -- 3 Ngày đặt hàng
  CASE o.order_status
    WHEN 'UNPAID'             THEN 'Chờ thanh toán'
    WHEN 'READY_TO_SHIP'      THEN 'Chờ lấy hàng'
    WHEN 'PROCESSED'          THEN 'Chờ lấy hàng'
    WHEN 'SHIPPED'            THEN 'Đang giao'
    WHEN 'TO_CONFIRM_RECEIVE' THEN 'Đã giao'
    WHEN 'COMPLETED'          THEN 'Hoàn thành'
    WHEN 'CANCELLED'          THEN 'Đã hủy'
    WHEN 'IN_CANCEL'          THEN 'Đang hủy'
    WHEN 'TO_RETURN'          THEN 'Trả hàng/Hoàn tiền'
    ELSE o.order_status
  END                                                                     AS trang_thai_don_hang,         -- 4 Trạng Thái Đơn Hàng
  'N'                                                                     AS san_pham_ban_chay,           -- 5 Sản Phẩm Bán Chạy (API không có; file sàn "N")
  IF(o.order_status = 'CANCELLED' AND NULLIF(COALESCE(NULLIF(o.buyer_cancel_reason, ''), o.cancel_reason), '') IS NOT NULL,
     CONCAT(CASE LOWER(o.cancel_by) WHEN 'seller' THEN 'Hủy bởi người bán' WHEN 'system' THEN 'Hủy bởi hệ thống'
                 ELSE 'Hủy bởi người mua' END,
       '  lí do là: ',
       CASE COALESCE(NULLIF(o.buyer_cancel_reason, ''), o.cancel_reason)
         WHEN 'Need to input / Change Voucher Code' THEN 'Muốn nhập/thay đổi mã Voucher'
         WHEN 'Need to change delivery address'     THEN 'Muốn thay đổi địa chỉ giao hàng'
         WHEN 'Need to Change Delivery Address'     THEN 'Muốn thay đổi địa chỉ giao hàng'
         WHEN 'Need to Modify Order'                THEN 'Thay đổi đơn hàng'
         WHEN 'Modify existing order (colour, size, address, voucher, etc.)' THEN 'Thay đổi đơn hàng'
         WHEN "Don't Want to Buy Anymore"           THEN 'Không muốn mua nữa'
         WHEN 'Found Cheaper Elsewhere'             THEN 'Tìm thấy giá rẻ hơn ở chỗ khác'
         WHEN 'Others / change of mind'             THEN 'Lý do khác'
         WHEN 'Others'                              THEN 'Lý do khác'
         ELSE COALESCE(NULLIF(o.buyer_cancel_reason, ''), o.cancel_reason)
       END),
     NULL)                                                                AS ly_do_huy,                   -- 6 Lý do hủy
  NULLIF(o.message_to_seller, '')                                         AS nhan_xet_tu_nguoi_mua,       -- 7 Nhận xét từ Người mua
  CAST(NULL AS STRING)                                                    AS ma_van_don,                  -- 8 Mã vận đơn (THIẾU: cần API tracking number)
  CONCAT(o.checkout_shipping_carrier,
         IF(NULLIF(o.shipping_carrier, '') IS NULL OR o.shipping_carrier = o.checkout_shipping_carrier,
            '', CONCAT('-', o.shipping_carrier)))                         AS don_vi_van_chuyen,           -- 9 Đơn Vị Vận Chuyển
  IF(o.order_status IN ('UNPAID', 'CANCELLED'), NULL, 'Sắp xếp lấy hàng') AS phuong_thuc_giao_hang,       -- 10 Phương thức giao hàng (suy ra; THIẾU thông tin gửi tại bưu cục)
  CAST(NULL AS STRING)                                                    AS loai_don_hang,               -- 11 Loại đơn hàng
  TIMESTAMP(DATETIME(o.ship_by_date, 'Asia/Ho_Chi_Minh'))                 AS ngay_giao_hang_du_kien,      -- 12 Ngày giao hàng dự kiến
  TIMESTAMP(DATETIME(DATE(o.pickup_done_time, 'Asia/Ho_Chi_Minh'), TIME(16, 0, 0)))
                                                                          AS ngay_gui_hang,               -- 13 Ngày gửi hàng (file sàn ghi ngày lấy hàng, giờ luôn 16:00)
  TIMESTAMP(DATETIME(o.pickup_done_time, 'Asia/Ho_Chi_Minh'))            AS thoi_gian_giao_hang,         -- 14 Thời gian giao hàng (= lúc ĐVVC lấy hàng xong)
  CASE ret.return_status WHEN 'ACCEPTED' THEN 'Đã chấp nhận' WHEN 'REQUESTED' THEN 'Đã yêu cầu'
       WHEN 'PROCESSING' THEN 'Đang xử lý' WHEN 'CLOSED' THEN 'Đã đóng' ELSE ret.return_status END
                                                                          AS trang_thai_tra_hang_hoan_tien, -- 15 Trạng thái Trả hàng/Hoàn tiền
  NULLIF(li.item_sku, '')                                                 AS sku_san_pham,                -- 16 SKU sản phẩm
  li.item_name                                                            AS ten_san_pham,                -- 17 Tên sản phẩm
  li.weight * li.qty                                                      AS can_nang_san_pham,           -- 18 Cân nặng sản phẩm (cân nặng × số lượng của dòng)
  SUM(li.weight * li.qty) OVER (PARTITION BY o.shop_id, o.order_id)       AS tong_can_nang,               -- 19 Tổng cân nặng (cả đơn)
  NULLIF(li.model_sku, '')                                                AS sku_phan_loai_hang,          -- 20 SKU phân loại hàng
  li.model_name                                                           AS ten_phan_loai_hang,          -- 21 Tên phân loại hàng
  li.original_price                                                       AS gia_goc,                     -- 22 Giá gốc
  (li.original_price - li.discounted_price) * li.qty                      AS nguoi_ban_tro_gia,           -- 23 Người bán trợ giá (của dòng)
  IFNULL(fi.shopee_discount, 0)                                           AS duoc_shopee_tro_gia,         -- 24 Được Shopee trợ giá
  (li.original_price - li.discounted_price) * li.qty                      AS tong_so_tien_nguoi_ban_tro_gia, -- 25 Tổng số tiền được người bán trợ giá
  li.discounted_price                                                     AS gia_uu_dai,                  -- 26 Giá ưu đãi
  li.qty                                                                  AS so_luong,                    -- 27 Số lượng
  IFNULL(ret.qty_returned, 0)                                             AS so_luong_san_pham_hoan_tra,  -- 28 Số lượng sản phẩm được hoàn trả
  li.discounted_price * li.qty                                            AS tong_so_tien_nguoi_mua_thanh_toan_sp, -- 29 Tổng số tiền Người mua thanh toán (của dòng sản phẩm)
  o.total_amount - IFNULL(f.buyer_paid_shipping_fee, 0)                   AS tong_gia_tri_don_hang,       -- 30 Tổng giá trị đơn hàng (VND): tiền khách trả trừ phí ship khách trả (đơn hủy không có escrow nên còn gồm phí ship)
  IFNULL(f.voucher_from_seller, 0)                                        AS ma_giam_gia_cua_shop,        -- 31 Mã giảm giá của Shop
  IFNULL(f.seller_coin_cash_back, 0)                                      AS hoan_xu,                     -- 32 Hoàn Xu
  IF(o.order_status = 'CANCELLED', 0, IFNULL(SUM(fi.voucher_shopee) OVER (PARTITION BY o.shop_id, o.order_id), 0))
                                                                          AS ma_giam_gia_cua_shopee,      -- 33 Mã giảm giá của Shopee (cả đơn)
  'N'                                                                     AS chi_tieu_combo_khuyen_mai,   -- 34 Chỉ tiêu Combo Khuyến Mãi
  0.0                                                                     AS giam_gia_tu_combo_shopee,    -- 35 Giảm giá từ combo Shopee (API không có)
  0.0                                                                     AS giam_gia_tu_combo_cua_shop,  -- 36 Giảm giá từ Combo của Shop (API không có)
  IFNULL(fi.coin, 0) / 100                                                AS shopee_xu_duoc_hoan,         -- 37 Shopee Xu được hoàn (số xu = tiền xu / 100)
  IFNULL(f.credit_card_promotion, 0)                                      AS so_tien_giam_the_ghi_no,     -- 38 Số tiền được giảm khi thanh toán bằng thẻ Ghi nợ
  0.0                                                                     AS trade_in_discount,           -- 39 Trade-in Discount (THIẾU)
  0.0                                                                     AS trade_in_bonus,              -- 40 Trade-in Bonus (THIẾU)
  IFNULL(f.estimated_shipping_fee, 0)                                     AS phi_van_chuyen_du_kien,      -- 41 Phí vận chuyển (dự kiến)
  IFNULL(f.trade_in_bonus_seller, 0)                                      AS trade_in_bonus_by_seller,    -- 42 Trade-in Bonus by Seller
  IFNULL(f.buyer_paid_shipping_fee, 0)                                    AS phi_van_chuyen_nguoi_mua_tra, -- 43 Phí vận chuyển mà người mua trả
  IF(o.order_status = 'CANCELLED', 0, IFNULL(f.estimated_shipping_fee, 0) - IFNULL(f.buyer_paid_shipping_fee, 0))
                                                                          AS phi_van_chuyen_shopee_tai_tro_du_kien, -- 44 Phí vận chuyển tài trợ bởi Shopee (dự kiến)
  IFNULL(f.reverse_shipping_fee, 0)                                       AS phi_van_chuyen_tra_hang,     -- 45 Phí vận chuyển trả hàng (đơn Trả hàng/hoàn tiền)
  IF(o.order_status = 'CANCELLED', 0, o.total_amount)                     AS tong_so_tien_nguoi_mua_thanh_toan, -- 46 Tổng số tiền người mua thanh toán
  IF(o.order_status = 'COMPLETED', TIMESTAMP(DATETIME(o.update_time, 'Asia/Ho_Chi_Minh')), NULL)
                                                                          AS thoi_gian_hoan_thanh_don_hang, -- 47 Thời gian hoàn thành đơn hàng (lần cập nhật cuối của đơn đã hoàn thành)
  TIMESTAMP(DATETIME(o.pay_time, 'Asia/Ho_Chi_Minh'))                    AS thoi_gian_don_hang_duoc_thanh_toan, -- 48 Thời gian đơn hàng được thanh toán (đúng với đơn trả trước; đơn COD file sàn dùng mốc khác)
  CASE o.payment_method
    WHEN 'Cash on Delivery'              THEN 'Thanh toán khi nhận hàng'
    WHEN 'Credit / Debit Card'           THEN 'Thẻ Tín dụng/Ghi nợ'
    WHEN 'Pay via QR'                    THEN 'Thanh toán QR'
    WHEN 'ShopeePay'                     THEN 'Ví ShopeePay'
    WHEN 'ShopeePay Linked Bank Account' THEN 'TK Ngân hàng liên kết ShopeePay'
    ELSE o.payment_method
  END                                                                     AS phuong_thuc_thanh_toan,      -- 49 Phương thức thanh toán
  IFNULL(f.commission_fee, 0)                                             AS phi_co_dinh,                 -- 50 Phí cố định
  IFNULL(f.service_fee, 0)                                                AS phi_dich_vu,                 -- 51 Phí Dịch Vụ
  IFNULL(f.seller_transaction_fee, 0)                                     AS phi_xu_ly_giao_dich,         -- 52 Phí xử lý giao dịch
  0.0                                                                     AS tien_ky_quy,                 -- 53 Tiền ký quỹ
  COALESCE(f.buyer_user_name, o.buyer_username)                          AS nguoi_mua,                   -- 54 Người Mua
  -- 55–60: API Shopee trả "****" (che toàn bộ) cho đơn đã xong; chỉ có dữ liệu thật khi đơn còn đang xử lý
  o.recipient_address.name                                                AS ten_nguoi_nhan,              -- 55 Tên Người nhận
  o.recipient_address.phone                                               AS so_dien_thoai,               -- 56 Số điện thoại
  o.recipient_address.state                                               AS tinh_thanh_pho,              -- 57 Tỉnh/Thành phố
  o.recipient_address.city                                                AS tp_quan_huyen,               -- 58 TP / Quận / Huyện
  NULLIF(o.recipient_address.district, '')                                AS quan,                        -- 59 Quận
  o.recipient_address.full_address                                        AS dia_chi_nhan_hang,           -- 60 Địa chỉ nhận hàng
  'VN'                                                                    AS quoc_gia,                    -- 61 Quốc gia
  NULLIF(o.note, '')                                                      AS ghi_chu,                     -- 62 Ghi chú
  -- ---- cột thêm (không có trong file sàn) ----
  bg.brand                                                                AS brand,                       -- brand của SKU theo dtm.t1_bang_gia_san_pham (NULL nếu SKU chưa có trong bảng giá)
  o.shop,
  o.shop_id,
  o.order_status                                                          AS trang_thai_goc,              -- mã trạng thái API
  CONCAT(o.shop_id, '|', o.order_id, '|', li.item_id, '|', li.model_id, '|', CAST(li.pos AS STRING)) AS ma_dong  -- KHÓA
FROM o
JOIN li       ON li.shop_id = o.shop_id AND li.order_id = o.order_id
LEFT JOIN f   ON f.shop_id = o.shop_id AND f.order_id = o.order_id
LEFT JOIN fi  ON fi.shop_id = o.shop_id AND fi.order_id = o.order_id AND fi.item_id = li.item_id AND fi.model_id = li.model_id
LEFT JOIN ret ON ret.shop_id = o.shop_id AND ret.order_id = o.order_id AND ret.item_id = li.item_id AND ret.model_id = li.model_id
LEFT JOIN `dtm.t1_bang_gia_san_pham` bg   -- cùng cách nối như Dataform t2_shopee_order_lines_tot (ma_sku duy nhất)
  ON TRIM(bg.ma_sku) = TRIM(CASE
       WHEN TRIM(IFNULL(li.model_sku, '')) = '' THEN TRIM(li.item_sku)
       WHEN TRIM(li.model_sku) = 'Nano-017'     THEN UPPER(TRIM(li.model_sku))
       ELSE TRIM(li.model_sku)
     END)
