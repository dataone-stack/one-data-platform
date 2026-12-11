# Đơn hàng TikTok Shop

## Mô tả

- Mỗi dòng là **một SKU trong một đơn hàng**. Đơn có 3 SKU khác nhau thì có 3 dòng; thông tin chung của đơn (trạng thái, phí ship, địa chỉ…) lặp lại ở mỗi dòng.
- Có đơn ở **mọi trạng thái**: chờ thanh toán, đang giao, hoàn tất, hủy.
- Dùng để: đếm số đơn, xem bán được sản phẩm gì, doanh số theo SKU và brand sản phẩm.
- Thời gian theo **giờ Việt Nam**.

## Quan hệ với các bảng khác

```
tiktok_affiliate ──(id_don_hang = order_id)──┐
  đơn do KOC mang về, hoa hồng               ▼
                tiktok_order ──(order_id)──► tiktok_income ──(statement)──► tiktok_withdraw
                  đơn khách đặt              tiền TikTok quyết toán         tiền vào/ra số dư shop
```

- **Order → Income:** `tiktok_order.order_id` = `tiktok_income.id_don_hang_dieu_chinh` (các dòng `loai_giao_dich_goc = 'ORDER'`).
  - Một đơn có **0, 1 hoặc nhiều** dòng income: chưa quyết toán thì chưa có; có hoàn tiền hoặc điều chỉnh thì thêm dòng.
  - Muốn nối thì **gom income theo đơn trước** (`GROUP BY id_don_hang_dieu_chinh`), sau đó mới join với order. Nếu không, số tiền sẽ bị nhân lên.
- **Order → Affiliate:** `tiktok_order.order_id` = `tiktok_affiliate.id_don_hang`; theo SKU thì thêm `sku_id` = `id_sku`.
  - Chỉ đơn có nhà sáng tạo (KOC) bán giúp mới có dòng affiliate. Đơn không có dòng affiliate là đơn khách tự mua trong shop.
  - Dùng để tách doanh số **đơn KOC / đơn shop tự bán**, và biết đơn đó của nhà sáng tạo nào, qua video hay LIVE.
  - Dữ liệu affiliate cũ (trước 03/2026) không có `id_sku`, nên chỉ nối được theo `order_id`.
- **Order và Withdraw:** không nối trực tiếp, phải đi qua income.
- Các bảng đều có `shop_id` để lọc theo shop.

## Khóa

`ma_dong` = `order_id|sku_id`. Mỗi dòng có một khóa riêng, không trùng.

## Các cột

| # | Cột | Ý nghĩa | |
|---|---|---|---|
| 1 | `order_id` | Mã đơn hàng | ✅ |
| 2 | `order_status` | Trạng thái đơn: Chưa thanh toán / Cần gửi / Đã vận chuyển / Đã hoàn tất / Đã hủy | ✅ |
| 3 | `order_substatus` | Trạng thái chi tiết, ví dụ Đã giao, Đang vận chuyển | ✅ |
| 4 | `cancelation_return_type` | `Cancel` nếu SKU bị hủy, `Return/Refund` nếu bị trả hàng hoặc hoàn tiền | ✅ |
| 5 | `normal_or_pre_order` | Hàng thường (Normal) hay đặt trước (Pre-order) | ✅ |
| 6 | `sku_id` | Mã SKU của TikTok | ✅ |
| 7 | `seller_sku` | Mã SKU shop tự đặt | ✅ |
| 8 | `product_name` | Tên sản phẩm | ✅ |
| 9 | `variation` | Phân loại (màu, dung tích…) | ✅ |
| 10 | `quantity` | Số lượng mua | ✅ |
| 11 | `sku_quantity_of_return` | Số lượng bị hủy hoặc trả lại | ✅ |
| 12 | `sku_unit_original_price` | Giá gốc 1 sản phẩm | ✅ |
| 13 | `sku_subtotal_before_discount` | Giá gốc × số lượng | ✅ |
| 14 | `sku_platform_discount` | Giảm giá do TikTok tài trợ | ✅ |
| 15 | `sku_seller_discount` | Giảm giá do shop tài trợ | ✅ |
| 16 | `sku_subtotal_after_discount` | Tiền hàng sau mọi giảm giá (= 13 − 14 − 15) | ✅ |
| 17 | `shipping_fee_after_discount` | Phí ship khách trả sau giảm | ✅ |
| 18 | `original_shipping_fee` | Phí ship gốc | ✅ |
| 19 | `shipping_fee_seller_discount` | Phần phí ship shop giảm | ✅ |
| 20 | `shipping_fee_platform_discount` | Phần phí ship TikTok giảm | ✅ |
| 21 | `payment_platform_discount` | Giảm giá của cổng thanh toán (ví điện tử, thẻ…) | ✅ |
| 22 | `taxes` | Thuế | ✅ |
| 23 | `order_amount` | **Tổng tiền khách trả cho cả đơn** | ✅ |
| 24 | `order_refund_amount` | Tiền hoàn cho khách (đơn hủy hoặc trả hàng) | ✅ (lệch 1 dòng) |
| 25 | `created_time` | Thời gian đặt đơn | ✅ |
| 26 | `paid_time` | Thời gian thanh toán | ✅ |
| 27 | `rts_time` | Thời gian shop bấm "sẵn sàng giao" | ✅ |
| 28 | `shipped_time` | Thời gian giao cho đơn vị vận chuyển | ✅ |
| 29 | `delivered_time` | Thời gian giao tới khách | ✅ |
| 30 | `cancelled_time` | Thời gian hủy | ✅ |
| 31 | `cancel_by` | Ai hủy: User (khách) / System (hệ thống) / Seller (shop) | ✅ |
| 32 | `cancel_reason` | Lý do hủy | ✅ |
| 33 | `fulfillment_type` | Shop tự giao hay TikTok giao | ✅ |
| 34 | `warehouse_name` | Tên kho | ❌ chưa có |
| 35 | `tracking_id` | Mã vận đơn | ✅ |
| 36 | `delivery_option` | Phương thức giao hàng | ✅ |
| 37 | `shipping_provider_name` | Đơn vị vận chuyển (J&T, GHN…) | ✅ (lệch 1 dòng) |
| 38 | `buyer_message` | Lời nhắn của khách | ✅ |
| 39 | `buyer_username` | Tên tài khoản khách | ❌ API không có |
| 40–47 | `recipient`, `phone`, `country`, `province`, `district`, `commune`, `detail_address`, `additional_address_information` | Người nhận, số điện thoại, địa chỉ | ⚠️ TikTok che bằng `***`. Đơn hủy thì không có địa chỉ |
| 48 | `payment_method` | Cách khách thanh toán (COD, MoMo, thẻ…) | ✅ |
| 49 | `weight_kg` | Cân nặng gói hàng | ❌ chưa có |
| 50 | `product_category` | Ngành hàng | ❌ chưa có |
| 51 | `package_id` | Mã kiện hàng | ✅ |
| 52 | `seller_note` | Ghi chú của shop | ✅ |
| 53–54 | `checked_status`, `checked_marked_by` | Đánh dấu đã kiểm tra trên Seller Center | ❌ API không có |
| 55 | `order_channel` | Đơn đến từ: LIVE / Videos / Product cards | ⚠️ suy ra gần đúng: đơn từ video của chính shop bị tính là Product cards |
| 56 | `creator_handle` | Nhà sáng tạo (KOC) mang về đơn | ⚠️ chỉ có KOC affiliate, chưa có LIVE/video của tài khoản shop |

### Cột thêm

| Cột | Ý nghĩa |
|---|---|
| `brand` | Brand của **sản phẩm**, lấy từ bảng giá `dtm.t1_bang_gia_san_pham` theo `seller_sku`. Trống nếu SKU chưa có trong bảng giá |
| `shop` | Tên shop |
| `shop_id` | Mã shop TikTok |
| `order_status_goc` | Trạng thái gốc của API (COMPLETED, CANCELLED…) |
| `ma_dong` | Khóa của dòng |

## Lưu ý khi dùng

- **Đếm số đơn** thì dùng `COUNT(DISTINCT order_id)`, không đếm số dòng.
- **Tiền hàng** thì cộng cột 16 `sku_subtotal_after_discount`.
- Cột 17–24 là số của cả đơn, lặp lại trên mỗi dòng SKU. Đừng `SUM` thẳng các cột này: lấy 1 dòng mỗi đơn rồi mới cộng.
