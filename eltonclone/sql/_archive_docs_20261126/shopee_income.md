Doanh thu Shopee đã thanh toán về ví

- Giống sheet **Doanh thu** của file xuất từ Seller Centre › Tài chính › Doanh thu › Đã thanh toán › Xuất (ví dụ `Income.đã phát hành.vn.20261101_20261105.xlsx`).
- Chỉ có **đơn đã được Shopee trả tiền về Số dư TK Shopee**. Đơn đang giao, chưa quyết toán hay đã hủy thì chưa có ở đây.
- Mỗi đơn có:
  - **1 dòng `Order`**: số tiền của cả đơn;
  - **1 dòng `Sku` cho mỗi sản phẩm**: số tiền của đơn **chia cho từng sản phẩm** theo tỷ lệ giá (phí vận chuyển chia theo số lượng), giống file sàn.
- Số tiền **giữ dấu như file sàn**: tiền vào là số dương, phí và thuế là số âm.
- SQL: [`shopee_income.sql`](../shopee_income.sql). Nguồn Dataform t1: `t1_shopee_shop_wallet_total` (tiền về ví), `t1_shopee_shop_fee_total` (chi tiết escrow), `t1_shopee_shop_order_detail_total` (đơn).

## Khóa

`ma_dong` = `shop_id|ma_don_hang|line`, trong đó `line = 0` là dòng Order, `1..n` là dòng Sku thứ n. Mỗi dòng có một khóa riêng, không trùng.

> Cột 1 `ma_giao_dich` chỉ là số thứ tự như file sàn, **thay đổi mỗi lần chạy**, không dùng làm khóa.

## Các cột

✅ giống file sàn · ⚠️ có nhưng khác một chút · ❌ chưa có (API Shopee không trả)

### Thông tin đơn hàng

| # | Cột | Ý nghĩa | |
|---|---|---|---|
| 1 | `ma_giao_dich` | Số thứ tự dòng (không phải khóa) | ⚠️ |
| 2 | `don_hang_san_pham` | `Order` (cả đơn) hoặc `Sku` (từng sản phẩm) | ✅ |
| 3 | `ma_don_hang` | Mã đơn hàng | ✅ |
| 4 | `ma_so_thue` | Mã số thuế của shop | ⚠️ nhiều shop API trả rỗng, file sàn có ghi |
| 5 | `ma_yeu_cau_hoan_tien` | Mã yêu cầu trả hàng/hoàn tiền | ✅ |
| 6 | `ma_san_pham` | Mã sản phẩm (dòng Sku) | ✅ |
| 7 | `ten_san_pham` | Tên sản phẩm (dòng Sku) | ✅ |
| 8 | `ngay_dat_hang` | Ngày đặt đơn | ✅ |
| 9 | `ngay_hoan_thanh_thanh_toan` | **Ngày tiền về ví** | ✅ |
| 10 | `phuong_thuc_thanh_toan` | Luôn "Số dư TK Shopee" | ✅ |
| 11 | `phan_loai` | Luôn "Đơn thường" | ⚠️ API không có, để như file sàn |
| 12 | `san_pham_ban_chay` | Luôn `NO` | ⚠️ API không có, để như file sàn |

### Chi tiết doanh thu

| # | Cột | Ý nghĩa | |
|---|---|---|---|
| 13 | `tong_tien_da_thanh_toan` | **Tiền shop thực nhận về ví** cho đơn | ✅ |
| 14 | `gia_san_pham` | Tiền hàng (giá sau giảm của shop) | ✅ |
| 15 | `so_tien_hoan_lai` | Tiền hoàn cho khách (số âm) | ✅ |
| 16 | `phi_van_chuyen_nguoi_mua_tra` | Phí ship khách trả | ✅ |
| 17 | `phi_van_chuyen_thuc_te` | Phí ship thực tế (số âm) | ✅ |
| 18 | `phi_van_chuyen_duoc_tro_gia_tu_shopee` | Shopee trợ phí ship | ✅ |
| 19 | `phi_van_chuyen_tra_hang_don_tra_hang_hoan_tien` | Phí ship trả hàng (đơn trả hàng) | ✅ |
| 20 | `phi_van_chuyen_duoc_hoan_boi_piship` | Phí ship được PiShip hoàn | ✅ |
| 21 | `phi_van_chuyen_tra_hang_don_giao_khong_thanh_cong` | Phí ship hoàn về (giao không thành công) | ✅ |
| 22 | `san_pham_duoc_tro_gia_tu_shopee` | Shopee trợ giá sản phẩm | ✅ |
| 23 | `ma_uu_dai_do_nguoi_ban_chiu` | Voucher shop chịu | ✅ |
| 24 | `ma_uu_dai_dong_tai_tro_do_nguoi_ban_chiu` | Voucher đồng tài trợ shop chịu | ❌ |
| 25 | `ma_hoan_xu_do_nguoi_ban_chiu` | Hoàn xu shop chịu | ✅ |
| 26 | `ma_hoan_xu_dong_tai_tro_do_nguoi_ban_chiu` | Hoàn xu đồng tài trợ shop chịu | ❌ |
| 27 | `phi_co_dinh` | Phí cố định (hoa hồng sàn) | ✅ |
| 28 | `phi_dich_vu` | Phí dịch vụ | ✅ |
| 29 | `phi_xu_ly_giao_dich` | Phí thanh toán | ✅ |
| 30 | `phi_hoa_hong_tiep_thi_lien_ket` | Hoa hồng affiliate (KOC) | ✅ |
| 31 | `phi_dich_vu_piship` | Phí PiShip (chỉ dòng Order) | ✅ |
| 32 | `phi_dvht_nap_tien_tu_dong` | Phí nạp tiền quảng cáo tự động từ doanh thu đơn | ✅ |
| 33 | `thue_gtgt` | Thuế GTGT Shopee khấu trừ | ✅ |
| 34 | `thue_tncn` | Thuế TNCN Shopee khấu trừ | ✅ |
| 35–36 | `phi_lap_dat_nguoi_mua_tra`, `phi_lap_dat_thuc_te` | Phí lắp đặt | ❌ |
| 37 | `trade_in_bonus_by_seller` | Thu cũ đổi mới do shop chịu | ✅ |

### Thông tin người mua và tham chiếu

| # | Cột | Ý nghĩa | |
|---|---|---|---|
| 38 | `nguoi_mua` | Tên tài khoản khách (chỉ dòng Order) | ✅ |
| 39 | `amount_paid_by_buyer` | Tổng tiền khách trả (chỉ dòng Order) | ✅ |
| 40 | `transaction_fee_rate` | Tỷ lệ phí giao dịch (%) | ❌ |
| 41 | `phuong_thuc_thanh_toan_cua_nguoi_mua` | Khách trả bằng COD, ví, thẻ… | ✅ |
| 42 | `buyer_payment_method_details_1` | Chi tiết phương thức thanh toán | ❌ |
| 43 | `installment_plan` | Gói trả góp | ✅ |
| 44 | `phi_van_chuyen_nguoi_ban_ho_tro` | Phí ship shop hỗ trợ (chỉ dòng Order) | ✅ |
| 45 | `don_vi_van_chuyen` | Đơn vị vận chuyển | ✅ |
| 46 | `courier_name` | Tên bên giao hàng | ✅ |
| 47 | `ma_voucher` | Mã voucher của shop | ✅ |
| 48 | `den_bu_don_mat_hang` | Shopee đền bù đơn mất hàng | ✅ |

### Chi tiết số tiền hoàn (chỉ dòng Order)

| # | Cột | Ý nghĩa | |
|---|---|---|---|
| 49 | `hoan_gia_san_pham_sau_khuyen_mai` | Tiền hàng được hoàn | ✅ |
| 50 | `hoan_shopee_xu` | Phần xu được hoàn | ✅ |
| 51 | `hoan_shopee_voucher` | Phần voucher Shopee được hoàn | ✅ |
| 52 | `hoan_ngan_hang_khuyen_mai_the_tin_dung` | Khuyến mãi thẻ của ngân hàng được hoàn | ✅ |
| 53 | `hoan_shopee_khuyen_mai_the_tin_dung` | Khuyến mãi thẻ của Shopee được hoàn | ✅ |

### Cột thêm (file sàn không có)

| Cột | Ý nghĩa |
|---|---|
| `shop`, `shop_id` | Tên shop, mã shop. Không có cột `company`, `brand`: brand theo shop không đúng brand sản phẩm, nên đã bỏ |
| `ma_dong` | Khóa của dòng |

## Lưu ý khi dùng

- **Cộng tiền thì chỉ cộng dòng `Order`** (`WHERE don_hang_san_pham = 'Order'`). Dòng Sku là số đã chia nhỏ của chính đơn đó, cộng cả hai sẽ bị gấp đôi.
- Muốn xem doanh thu theo sản phẩm thì dùng dòng `Sku`. Số chia đã làm tròn nên tổng các dòng Sku có thể lệch vài đồng so với dòng Order.
- Tiền hoàn **sau khi** đơn đã về ví (trả hàng muộn) không nằm ở đây; nó nằm ở `shopee_withdraw` với loại "Điều chỉnh".
- Lọc theo kỳ đối soát thì dùng cột 9 `ngay_hoan_thanh_thanh_toan` (ngày tiền về ví), không dùng ngày đặt hàng.

## Quan hệ với các bảng khác

```
shopee_order ──(ma_don_hang)──► shopee_income ──(ma_don_hang)──► shopee_withdraw
  đơn khách đặt                 tiền Shopee trả về ví             tiền vào/ra Số dư TK Shopee
```

- **Income → Order:** `ma_don_hang`. Một đơn trong order có tối đa **1 dòng Order** bên income.
- **Income → Withdraw:** dòng Order bên income ứng với các dòng **"Doanh Thu Đơn Hàng"** cùng `ma_don_hang` bên withdraw. Tổng `so_tien` các dòng đó = `tong_tien_da_thanh_toan`:

```sql
SELECT i.shop_id, i.ma_don_hang, i.tong_tien_da_thanh_toan, SUM(w.so_tien) AS tien_vao_vi
FROM shopee_income i
JOIN shopee_withdraw w
  ON w.shop_id = i.shop_id
 AND w.ma_don_hang = i.ma_don_hang
 AND w.loai_giao_dich = 'Doanh Thu Đơn Hàng'
WHERE i.don_hang_san_pham = 'Order'
GROUP BY 1, 2, 3
```

  Kiểm tra ngày 26/11/2026: 99.890 trên 99.890 đơn bên income khớp đúng số tiền. Có 3 đơn có tiền về ví nhưng chưa có dòng income, vì thiếu chi tiết escrow.
- Shopee **không có kỳ quyết toán** như TikTok: mỗi đơn về ví riêng, rồi shop rút số dư khi muốn.
