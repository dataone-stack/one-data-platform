# Shopee income – Doanh thu (`shopee_income_doanh_thu_elton_dtm.sql`)

Bảng thu nhập Shopee, cùng cột với sheet **"Doanh thu"** trong file xuất của Seller Centre (Tài chính › Doanh thu › Xuất báo cáo).

## Tổng quan

| Mục | Nội dung |
|---|---|
| Nguồn | `dtm.t1_shopee_shop_wallet_total` (tiền về ví), `dtm.t1_shopee_shop_fee_total` (chi tiết escrow: phí, vận chuyển, voucher, thuế, sản phẩm), `dtm.t1_shopee_shop_order_detail_total` (đơn hàng) |
| Mức chi tiết | Mỗi đơn đã được thanh toán về ví (`ESCROW_VERIFIED_ADD` / `_MINUS`) có **1 dòng `Order`** và thêm **1 dòng `Sku` cho mỗi sản phẩm** trong đơn, giống file xuất |
| Cộng tổng | Chỉ cộng các dòng `don_hang_san_pham = 'Order'`. Dòng `Sku` chỉ mang số tiền riêng của sản phẩm đó |
| Dấu số tiền | Giữ dấu như file xuất: phí và thuế là **số âm**, tiền nhận là số dương |
| Đã đối chiếu | File xuất ChaChing 01–07/11/2026 (112 đơn): mọi cột có ánh xạ đều khớp từng đơn |
| Không có ở đây | Tiền hoàn sau khi đã thanh toán (`ADJUSTMENT_FOR_RR_AFTER_ESCROW_VERIFIED`). File xuất để phần này ở sheet "Adjustment" |
| Cột NULL | Những cột API Shopee không trả về (ghi chú "API không có") |

## Khóa chính

- `ma_giao_dich` là **số thứ tự dòng** theo từng shop, sắp theo thời gian thanh toán, giống file xuất. Số này chỉ duy nhất trong một lần chạy và **sẽ đổi** khi có dữ liệu về muộn. **Không dùng làm khóa** để merge hoặc upsert.
- Khóa ổn định là tổ hợp **`shop_id` + `ma_don_hang` + `line`**:
  - `line = 0` là dòng Order;
  - `line = 1…n` là dòng Sku thứ n trong đơn.
- `line` hiện chỉ có bên trong SQL. Muốn có khóa thì thêm vào SELECT cuối:
  ```sql
  line,
  CONCAT(shop_id, '|', ma_don_hang, '|', CAST(line AS STRING)) AS ma_dong,  -- KEY
  ```
- Nếu chỉ lấy dòng Order thì `shop_id` + `ma_don_hang` là đủ làm khóa.

## Danh sách cột

### Thông tin shop
| Cột | Kiểu | Ý nghĩa | Nguồn / cách tính |
|---|---|---|---|
| `company` | STRING | Công ty sở hữu shop | `fee.company` |
| `brand` | STRING | Thương hiệu | `fee.brand` |
| `shop` | STRING | Tên shop | `fee.shop` |
| `shop_id` | STRING | ID shop Shopee | `fee.shop_id` |

### Thông tin đơn hàng
| Cột | Kiểu | Ý nghĩa (tên cột trong file xuất) | Nguồn / cách tính |
|---|---|---|---|
| `ma_giao_dich` | INTEGER | Mã giao dịch: số thứ tự dòng trong shop (không phải khóa, xem trên) | `ROW_NUMBER()` theo `shop_id`, sắp theo `paid_at, ma_don_hang, line` |
| `don_hang_san_pham` | STRING | Đơn hàng / Sản phẩm: `Order` hoặc `Sku` | – |
| `ma_don_hang` | STRING | Mã đơn hàng | `wallet.order_id` |
| `ma_so_thue` | STRING | Mã số thuế | `fee.tax_code` |
| `ma_yeu_cau_hoan_tien` | STRING | Mã yêu cầu hoàn tiền (nếu có, nối bằng dấu phẩy) | `wallet.refund_sn` |
| `ma_san_pham` | STRING | Mã sản phẩm (chỉ dòng Sku) | `items[].item_id` |
| `ten_san_pham` | STRING | Tên sản phẩm (chỉ dòng Sku) | `items[].item_name` |
| `ngay_dat_hang` | DATE | Ngày đặt hàng (giờ VN) | `order_detail.create_time` |
| `ngay_hoan_thanh_thanh_toan` | DATE | Ngày hoàn thành thanh toán: ngày tiền vào ví (giờ VN) | lần đầu tiên có giao dịch `ESCROW_VERIFIED_*` trong ví |
| `phuong_thuc_thanh_toan` | STRING | Phương thức thanh toán cho người bán, luôn là `Số dư TK Shopee` | cố định |
| `phan_loai` | STRING | Phân loại | NULL (API không có) |
| `san_pham_ban_chay` | STRING | Sản phẩm bán chạy | NULL (API không có) |

### Chi tiết doanh thu (chỉ dòng Order, trừ khi ghi khác)
| Cột | Kiểu | Ý nghĩa (tên cột trong file xuất) | Nguồn / cách tính |
|---|---|---|---|
| `tong_tien_da_thanh_toan` | FLOAT | Tổng tiền đã thanh toán: tiền thực về ví | tổng `amount` của các dòng `ESCROW_VERIFIED_ADD/MINUS` |
| `gia_san_pham` | FLOAT | Giá sản phẩm (dòng Sku: giá của sản phẩm đó) | tổng `items[].discounted_price` |
| `so_tien_hoan_lai` | FLOAT | Số tiền hoàn lại | API không có. Tính bằng phần còn lại: tiền về ví trừ đi mọi thành phần khác |
| `phi_van_chuyen_nguoi_mua_tra` | FLOAT | Phí vận chuyển người mua trả | `buyer_paid_shipping_fee` |
| `phi_van_chuyen_thuc_te` | FLOAT | Phí vận chuyển thực tế (âm) | `-actual_shipping_fee` |
| `phi_van_chuyen_duoc_tro_gia_tu_shopee` | FLOAT | Phí vận chuyển được trợ giá từ Shopee | `shopee_shipping_rebate` |
| `phi_van_chuyen_tra_hang_don_tra_hang_hoan_tien` | FLOAT | Phí vận chuyển trả hàng (đơn trả hàng/hoàn tiền) (âm) | `-reverse_shipping_fee` |
| `phi_van_chuyen_duoc_hoan_boi_piship` | FLOAT | Phí vận chuyển được hoàn bởi PiShip | `rsf_seller_protection_fee_claim_amount` |
| `phi_van_chuyen_tra_hang_don_giao_khong_thanh_cong` | FLOAT | Phí vận chuyển trả hàng (đơn giao không thành công) (âm) | `-final_return_to_seller_shipping_fee` |
| `san_pham_duoc_tro_gia_tu_shopee` | FLOAT | Sản phẩm được trợ giá từ Shopee (có cả ở dòng Sku) | tổng `items[].shopee_discount` |
| `ma_uu_dai_do_nguoi_ban_chiu` | FLOAT | Mã ưu đãi do người bán chịu (âm; có cả ở dòng Sku) | `-voucher_from_seller`; dòng Sku: `-items[].discount_from_voucher_seller` |
| `ma_uu_dai_dong_tai_tro_do_nguoi_ban_chiu` | FLOAT | Mã ưu đãi đồng tài trợ do người bán chịu | NULL (API không có) |
| `ma_hoan_xu_do_nguoi_ban_chiu` | FLOAT | Mã hoàn xu do người bán chịu | NULL (API không có) |
| `ma_hoan_xu_dong_tai_tro_do_nguoi_ban_chiu` | FLOAT | Mã hoàn xu đồng tài trợ do người bán chịu | NULL (API không có) |
| `phi_co_dinh` | FLOAT | Phí cố định (âm) | `-commission_fee` |
| `phi_dich_vu` | FLOAT | Phí dịch vụ (âm) | `-service_fee` |
| `phi_xu_ly_giao_dich` | FLOAT | Phí xử lý giao dịch (âm) | `-seller_transaction_fee` |
| `phi_hoa_hong_tiep_thi_lien_ket` | FLOAT | Phí hoa hồng tiếp thị liên kết (âm) | `-order_ams_commission_fee` |
| `phi_dich_vu_piship` | FLOAT | Phí dịch vụ PiShip (âm) | `-shipping_seller_protection_fee_amount` |
| `phi_dvht_nap_tien_tu_dong` | FLOAT | Phí DVHT nạp tiền tự động | NULL (API không có) |
| `thue_gtgt` | FLOAT | Thuế GTGT (âm) | `-withholding_vat_tax` |
| `thue_tncn` | FLOAT | Thuế TNCN (âm) | `-withholding_pit_tax` |
| `phi_lap_dat_nguoi_mua_tra` | FLOAT | Phí lắp đặt người mua trả | NULL (API không có) |
| `phi_lap_dat_thuc_te` | FLOAT | Phí lắp đặt thực tế | NULL (API không có) |
| `trade_in_bonus_by_seller` | FLOAT | Trade-in bonus by seller | NULL (API không có) |

Công thức kiểm tra trên dòng Order: `tong_tien_da_thanh_toan` = `gia_san_pham` + `san_pham_duoc_tro_gia_tu_shopee` + `so_tien_hoan_lai` + các khoản phí vận chuyển + ưu đãi + phí + thuế (các khoản này đã mang dấu âm).

### Thông tin người mua
| Cột | Kiểu | Ý nghĩa (tên cột trong file xuất) | Nguồn / cách tính |
|---|---|---|---|
| `nguoi_mua` | STRING | Người mua (username Shopee) | `fee.buyer_user_name` |
| `amount_paid_by_buyer` | FLOAT | Amount paid by buyer | NULL (không có trong bảng nguồn) |
| `transaction_fee_rate` | FLOAT | Transaction fee rate (%) | NULL (không có trong bảng nguồn) |
| `phuong_thuc_thanh_toan_cua_nguoi_mua` | STRING | Phương thức thanh toán của người mua (dịch sang tiếng Việt như file xuất) | `order_detail.payment_method` |
| `buyer_payment_method_details_1` | STRING | Buyer payment method details_1 | NULL (API không có) |
| `installment_plan` | STRING | Installment plan (trả góp, nếu có) | `fee.instalment_plan` |

### Thông tin tham chiếu
| Cột | Kiểu | Ý nghĩa (tên cột trong file xuất) | Nguồn / cách tính |
|---|---|---|---|
| `phi_van_chuyen_nguoi_ban_ho_tro` | FLOAT | Phí vận chuyển – người bán hỗ trợ | `fee.seller_shipping_discount` |
| `don_vi_van_chuyen` | STRING | Đơn vị vận chuyển (gói vận chuyển lúc đặt) | `order_detail.checkout_shipping_carrier` |
| `courier_name` | STRING | Courier name (hãng giao thực tế) | `order_detail.shipping_carrier` |
| `ma_voucher` | STRING | Mã voucher của người bán | `fee.seller_voucher_code` |
| `den_bu_don_mat_hang` | FLOAT | Đền bù đơn mất hàng | tổng `amount` của `LOST_PARCEL_SELLER_ADD` |

### Chi tiết số tiền hoàn (API không có, luôn NULL)
| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| `hoan_gia_san_pham_sau_khuyen_mai` | FLOAT | Giá sản phẩm (sau khuyến mãi) |
| `hoan_shopee_xu` | FLOAT | Shopee xu |
| `hoan_shopee_voucher` | FLOAT | Shopee voucher |
| `hoan_ngan_hang_khuyen_mai_the_tin_dung` | FLOAT | Ngân hàng khuyến mãi thanh toán trên thẻ tín dụng |
| `hoan_shopee_khuyen_mai_the_tin_dung` | FLOAT | Shopee khuyến mãi thanh toán trên thẻ tín dụng |
