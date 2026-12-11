# 02 — DATA SOURCES

> Trong API, Data Source và Destination dùng **chung 1 bảng `datasource`**, phân biệt bằng `is_destination` (0/1).
> Ảnh: `screenshots/data_sources/`

---

## 1. Màn danh sách — `/en/app/datasource`

Ảnh: `01_list.png`

- Header "Data Sources" + nút **"+ Create data source"**
- **Chip trạng thái:** `All` · `Needs Authorization` (is_authorized=false, token hết hạn) · `Connections Failed` (có connection fail) · `Not Used` (0 connection)
- Ô **"Search by name or host..."** + select **"All types"** (chỉ liệt kê loại đang dùng: `GET /datasource/type?is_destination=0&include_used_type_only=1`)
- **Bảng:** Name · Type (logo + tên loại) · Status (badge `Authorized` xanh / `Needs Authorization`) · Connections (số, link sang Connections đã lọc, có sort) · Last updated (sort, mặc định giảm dần)
- Phân trang 10/page: `GET /datasource?is_destination=0&page=1&page_size=10&order_by=changed_on&order_direction=descend` (order_direction phải là `ascend|descend`)
- Thống kê: `GET /datasource/stats?is_destination=0`

**Trường mỗi dòng:** `id, name, datasource_type_id, datasource_type_code_name, datasource_type_name, datasource_image_source, datasource_host, datasource_port, is_active, is_authorized, is_destination, active_connection_count_by_source, failed_connection_count, active_transformation_count_by_source, failed_transformation_count, datasource_tags, email, last_scan_metadata, created_on, changed_on, tenant_id`.

---

## 2. Màn chi tiết — `/app/datasource/{id}`

Ảnh: `02_detail_facebookads.png`

- Breadcrumb `Data Sources / {name}`, badge **Active** + **Authorized**
- Nút: `Edit` · `Disable` · `Show documentation` · `Delete` (đỏ, góc phải)
- **General information:** Type (logo+tên), Name, Description, Connections ("25 connections" link), Last updated
- **Configuration:** các field cấu hình (secret hiện `**********`); với nguồn OAuth: nút **Re-authorize**
- API: `GET /datasource/{id}?is_destination=0`; đếm connection: `GET /pipeline?page=0&limit=1&datasource_id={id}` (+ `&status=running`, `&status=failed`)

## 3. Edit — `/app/datasource/{id}/edit`
Form giống Create, nút `Cancel` · `Save`. Không đổi được Type.

---

## 4. Tạo data source

Ảnh: `03_create_choose_type.png`, `create_forms/*.png` (đủ 94 loại)

1. Bấm "Create data source" → **modal "Choose a data source type"** ("The type can't be changed after the data source is created"), ô search, lưới thẻ 4 cột (logo + tên). Danh sách: `GET /datasource/type?is_destination=0`.
2. Chọn thẻ → trang `/en/app/datasource/create?sourceTypeId={id}`:
   - **General information:** Type (khoá), Name, Description
   - **Configuration:** field riêng theo loại (bảng mục 6)
   - **Advanced settings** (collapse, với DB): Private IP, Ensure UTC, Secret key
   - Nút: `Test connection` (DB/API key) · `Cancel` · `Create data source`
   - `Show documentation` mở panel docs bên phải
3. **Nguồn OAuth** (Shopee, TikTok, Facebook, Google, Lazada, Zalo...): form chỉ có Name/Account name + ghi chú *"You'll authorize this data source with X after you create it."* → sau khi tạo, ở trang chi tiết bấm **Authorize/Re-authorize** → redirect sang trang đăng nhập của nền tảng → callback lưu token vào `extra_config`.

---

## 5. Dữ liệu lưu cho 1 data source (model)

```
datasource {
  id, tenant_id, name, description, is_destination, is_active, is_delete, is_authorized,
  datasource_type_id → datasource_type, datasource_type_category ("api"|"database"|...),
  datasource_host, datasource_port, datasource_database, datasource_username,
  datasource_password (mã hoá), datasource_secret / datasource_secret_raw (JSON credentials, mã hoá),
  email, project (GCP project id), default_region_name,
  default_config (JSON – "Default settings" cho Basic mode),
  extra_config (JSON – token OAuth & thông tin tài khoản),
  token_expired_time, refresh_token_expires_at, last_scan_metadata,
  created_on, changed_on
}
```

**`extra_config` theo loại OAuth (key quan sát được):**

| Loại | Keys |
|---|---|
| shopee / shopee_ads | access_token, refresh_token, expires_at, expire_in, partner_id, shop_id, shop_id_list, selected_shop_id, available_shops, shop_info{shop_name, region, status, auth_time, expire_time, is_cb, is_main_shop, ...}, user_id_list, token_raw, request_id |
| tiktok_shop | access_token, refresh_token, access_token_expire_in, refresh_token_expire_in, open_id, seller_name, seller_base_region, shop_cipher, granted_scopes, token_raw |
| tiktok_ads | access_token, advertiser_ids, app_type, scope, token_raw |
| tiktok_account_insights | access_token, refresh_token, open_id, scope, refresh_token_expires_at |
| facebook_ads | access_token, expires_at, token_type, token_raw |
| google_ad_manager (Google Ads) | access_token, refresh_token, scope, token_type, expires_at |
| lazada / lazada_ads | access_token, refresh_token, account, account_platform, country, country_user_info(_list), refresh_expires_in |
| vietful | realm (+ client id/secret ở secret) |
| caresoft | domain (+ token) |

**Background job cần có:** refresh token định kỳ (Shopee token hết hạn sau 4h — `expire_in: 14400`), đánh dấu `is_authorized=false` khi refresh fail → hiện "Needs Authorization" và connection fail với lỗi *"Cannot refresh access token! It might be expired, please try re-authorizing."*

---

## 6. Form tạo cho từng loại nguồn (94 loại)

Danh mục: **Google Cloud** (2), **Database** (5), **API** (84), **Pub Sub System** (1), **Google Suite** (2).
Cột "Auth": OAuth = phải bấm Authorize sau khi tạo; Key = nhập key/secret; DB = host/port/user/pass.
Mọi form đều có thêm **Name** + **Description** ở phần General information.


### Google Cloud (2)

| Loại | code_name (id) | Auth | Field cấu hình (* = bắt buộc) | Ghi chú trên form | Đang dùng |
|---|---|---|---|---|---|
| **BigQuery** | `google_bigquery` (1) | Key/Config | JSON Credentials *; Project ID; Default settings |  | 1 |
| **Google Play Store** | `google_play_store` (87) | Key/Config | Note; JSON Credentials; Authorized bucket ID | If the connection test fails, this is likely due to the synchronization delay from the Google Play Console. Wait 24 hours, then test the connection again. |  |

### Database (5)

| Loại | code_name (id) | Auth | Field cấu hình (* = bắt buộc) | Ghi chú trên form | Đang dùng |
|---|---|---|---|---|---|
| **MongoDB** | `mongodb` (4) | DB | SRV record; Hosts and ports (comma-separated) *; Direct connection; Port; Username *; Password *; Authentication database *; Advanced settings; Private IP; Read preference; Replica set name; Extra config (JSON format) | Leave blank for a replica set or several MongoDB instances. |  |
| **Microsoft SQL Server** | `rdbms_mssql` (16) | DB | Host *; Port *; User *; Password *; Database *; Advanced settings; Private IP; Ensure UTC; Secret key |  | 1 |
| **MySQL** | `rdbms_mysql` (3) | DB | Host *; Port *; User *; Password *; Database *; Advanced settings; Private IP; Ensure UTC; Secret key |  |  |
| **Oracle Database** | `rdbms_oracledb` (34) | DB | Host *; Port *; User *; Password *; Service name; Advanced settings; Private IP; Ensure UTC; Secret key |  |  |
| **PostgreSQL** | `rdbms_postgres` (2) | DB | Host *; Port *; User *; Password *; Database *; Advanced settings; Private IP; Ensure UTC; Secret key |  | 2 |

### API (84)

| Loại | code_name (id) | Auth | Field cấu hình (* = bắt buộc) | Ghi chú trên form | Đang dùng |
|---|---|---|---|---|---|
| **Adjust** | `adjust` (79) | Key/Config | API Token |  |  |
| **Amazon** | `amazon` (81) | OAuth | App type; Elton app; Account name; Seller Central marketplace; US | You'll authorize this data source with Amazon after you create it. |  |
| **Amazon Ads** | `amazon_ads` (82) | OAuth | Region; North America (NA) | You'll authorize this data source with Amazon Ads after you create it. |  |
| **Anchanto** | `anchanto` (88) | Key/Config | API Secret |  |  |
| **Apple App Store** | `apple_app_store` (53) | Key/Config | Follow; instruction; API Key Type *; API Key *; Private Key *; App *; Select an app | to create API Key. |  |
| **Baspro** | `basprovn` (75) | Key/Config | API client code; API client secret; Request client code; Warehouse code |  |  |
| **CareSoft** | `caresoft` (26) | Key/Config | Domain *; API Token * |  | 1 |
| **Cin7 Core** | `cin7_core` (70) | Key/Config | Account ID; Application key |  |  |
| **Cloud Team** | `cloud_team` (25) | Key/Config | API Base Url *; Secret * |  |  |
| **Criteo** | `criteo` (21) | Key/Config | Client ID *; Client Secret * |  |  |
| **CukCuk** | `cukcuk` (50) | Key/Config | App ID *; Domain *; Secret * |  |  |
| **Email** | `email` (6) | Key/Config | Email server; Email; Password |  |  |
| **Facebook Ads** | `facebook_ads` (13) | OAuth | — | You'll authorize this data source with Facebook after you create it. | 5 |
| **Facebook Page Insights** | `facebook_page_insights` (32) | OAuth | — | You'll authorize this data source with Facebook after you create it. |  |
| **Flash Fulfillment** | `flash_fulfillment` (100) | Key/Config | Base URL; Merchant ID; API Key |  |  |
| **FPT VMSmart** | `fpt_vmsmart` (89) | Key/Config | API Key |  |  |
| **GetFly CRM** | `getfly` (28) | Key/Config | Company name; API Key; Getfly version; v6 |  |  |
| **Giao Hang Nhanh** | `ghn` (62) | Key/Config | Token API * |  |  |
| **Giao Hang Tiet Kiem** | `ghtk` (64) | Key/Config | Token API * |  |  |
| **Google Ad Manager** | `google_ad_manager` (14) | OAuth | Get all ad account levels; Get active accounts only | You'll authorize this data source with Google after you create it. Only ad accounts at levels 0 and 1 are fetched by default. Enable 'Get all ad account levels' to retrieve accounts from all hierarchy levels. | 75 |
| **Google Analytics v4** | `google_analytics_v4` (15) | OAuth | — | You'll authorize this data source with Google after you create it. |  |
| **Google Business Profile** | `google_business_profile` (83) | Key/Config | App ID; App secret |  |  |
| **Google Search Console** | `google_search_console` (56) | OAuth | — | You'll authorize this data source with Google after you create it. |  |
| **Haravan** | `haravan` (23) | Key/Config | — |  |  |
| **HighLevel** | `high_level` (95) | Key/Config | Location IDs; API Token |  |  |
| **HTsoft** | `htsoft` (52) | Key/Config | Client Tag * |  |  |
| **Huboo** | `huboo` (74) | Key/Config | API Token |  |  |
| **Insiders Analytics** | `insider_analytics` (65) | Key/Config | Partner name; Partner ID; API Key |  |  |
| **Insiders Web Push** | `insider_web_push` (31) | Key/Config | Partner ID; API Key |  |  |
| **Instagram Insights** | `instagram_insights` (43) | OAuth | — | You'll authorize this data source with Instagram after you create it. |  |
| **iStore iSend** | `istore_isend` (96) | Key/Config | Base URL; Account number; Password |  |  |
| **JST ERP** | `jst_erp` (85) | Key/Config | — |  |  |
| **KiotViet Retail** | `kiotviet` (24) | Key/Config | Làm theo; hướng dẫn từ KiotViet; để lấy Client ID và Client Secret; Client ID *; Client Secret *; Shop name * |  |  |
| **KiotViet F&B** | `kiotviet_fnb` (59) | Key/Config | Làm theo; hướng dẫn từ KiotViet; để lấy Client ID và Client Secret; Client ID *; Client Secret *; Shop name * |  |  |
| **Klaviyo** | `klaviyo` (80) | Key/Config | Account name; API Key |  |  |
| **Lark Base** | `lark` (27) | OAuth | App type; Elton app | You'll authorize this data source with Lark after you create it. |  |
| **Lark Admin** | `lark_admin` (91) | Key/Config | App type; Custom app; App ID; App secret |  |  |
| **Lark Approval** | `lark_approval` (77) | Key/Config | App type; Custom app; App ID; App secret |  |  |
| **Lark Attendance** | `lark_attendance` (94) | Key/Config | App type; Custom app; App ID; App secret |  |  |
| **Lark Sheets** | `lark_sheets` (76) | OAuth | App type; Elton app | You'll authorize this data source with Lark after you create it. |  |
| **Lazada** | `lazada` (9) | OAuth | — | You'll authorize this data source with Lazada after you create it. | 7 |
| **Lazada Ads** | `lazada_ads` (58) | OAuth | — | You'll authorize this data source with Lazada after you create it. | 2 |
| **Loyverse** | `loyverse` (66) | Key/Config | Access token * |  |  |
| **MePuzz** | `mepuzz` (54) | Key/Config | App Code * |  |  |
| **MISA AMIS** | `misa_amis` (41) | Key/Config | Org company code; App ID; Access code |  |  |
| **MISA CRM** | `misa_crm` (68) | Key/Config | App ID; App secret |  |  |
| **Mixpanel** | `mixpanel` (37) | Key/Config | Service account username *; Service account secret *; Server location; US |  |  |
| **Mux** | `mux` (35) | Key/Config | Token ID *; Token Secret * |  |  |
| **Namitech** | `namitech` (61) | Key/Config | API Sub Domain *; API Token * |  |  |
| **Nhanh.vn** | `nhanhvn` (20) | Key/Config | API Version; v3; Business name |  |  |
| **Notion** | `notion` (39) | OAuth | — | You'll authorize this data source with Notion after you create it. |  |
| **OmiCall** | `omicallvn` (92) | Key/Config | API Key |  |  |
| **OnCustomer** | `oncustomer` (49) | Key/Config | Domain *; API Token * |  |  |
| **OpenAI Ads** | `openai_ads` (99) | Key/Config | API Token |  |  |
| **Oracle BI Publisher** | `oracle_soap` (30) | Key/Config | URL *; User ID *; Password * |  |  |
| **Oviro** | `oviro` (93) | Key/Config | Account name; API Key; API Secret; Company ID; Base URL |  |  |
| **Palexy** | `palexy` (33) | Key/Config | API Key * |  |  |
| **Pancake Chat** | `pancake` (46) | Key/Config | Access Token * |  | 5 |
| **Pancake POS** | `pancake_pos` (38) | Key/Config | Account name; Shop ID; API Key |  | 6 |
| **Paypal** | `paypal` (40) | Key/Config | Client ID *; Client secret *; Account name |  |  |
| **Pinterest** | `pinterest` (73) | OAuth | — | You'll authorize this data source with Pinterest after you create it. |  |
| **PiTEL Call Center** | `pitel_call_center` (90) | Key/Config | API URL; API Key |  |  |
| **Sapo Invoice** | `sapo_invoice` (97) | Key/Config | Account name; Client ID; Client secret; Connected tenant ID; Connected tenant name | Contact Sapo to create a private app for Sapo Invoice and get its app info. |  |
| **Sapo POS** | `sapo_pos` (63) | Key/Config | Store Name *; API Key *; Secret Key * | Contact Sapo to create a private app for Sapo POS and get its app info. |  |
| **Sapo Web** | `sapo_web` (45) | Key/Config | Store name; Version; v3; Làm theo; hướng dẫn ở bước 1; API Key; Secret key | để lấy thông tin. |  |
| **ShopBase** | `shopbase` (42) | Key/Config | API key *; Password *; Base Url * |  |  |
| **Shopee** | `shopee` (18) | OAuth | Account name | Optional. If left blank, the shop name from Shopee is used as the table suffix. You'll authorize this data source with Shopee after you create it. | 43 |
| **Shopee Ads** | `shopee_ads` (51) | OAuth | — | You'll authorize this data source with Shopee after you create it. | 29 |
| **Shopee Affiliate Marketing Solution** | `shopee_ams` (84) | OAuth | Account name | Optional. If left blank, the shop name from Shopee is used as the table suffix. You'll authorize this data source with Shopee after you create it. |  |
| **Shopee Brand Portal** | `shopee_brand_portal` (98) | OAuth | Timezone; GMT+7 | You'll authorize this data source with Shopee after you create it. Sign in as a principal administrator — a Shopee account without Brand Portal access cannot complete this. |  |
| **Shopify** | `shopify` (44) | Key/Config | Shop name *; App type; Dev Dashboard app; Client ID *; Client Secret *; Shopify plan; Basic; App has read_users permission | Recommended for apps created in the Shopify Dev Dashboard. Follow the instruction to get your Client ID & Client Secret. |  |
| **Smax** | `smax` (55) | Key/Config | Business Alias *; Token * |  |  |
| **South Telecom VN** | `south_telecom_vn` (86) | Key/Config | API Secret |  |  |
| **Stocky (Shopify App)** | `stocky` (67) | Key/Config | Shop name *; API Key * |  |  |
| **Stripe** | `stripe` (36) | Key/Config | API Key *; Account name |  |  |
| **Subiz Chat** | `subiz` (29) | Key/Config | Enable webhook |  |  |
| **Tiktok Account Insights** | `tiktok_account_insights` (47) | OAuth | App type; Elton app | You'll authorize this data source with TikTok after you create it. | 6 |
| **TikTok Ads** | `tiktok_ads` (19) | Key/Config | App type; Elton app |  | 17 |
| **Tiktok Shop** | `tiktok_shop` (8) | OAuth | App type; Elton app | You'll authorize this data source with TikTok Shop after you create it. | 36 |
| **VietFul** | `vietful` (60) | Key/Config | Realm *; Client ID *; Client Secret * |  | 3 |
| **Xero** | `xero` (69) | OAuth | — | You'll authorize this data source with Xero after you create it. |  |
| **XML Endpoint** | `xml_endpoint` (22) | Key/Config | Endpoint URL * |  |  |
| **YouTube Analytics** | `youtube_analytics` (17) | OAuth | — | You'll authorize this data source with Google after you create it. |  |
| **Zalo OA** | `zalo_oa` (48) | OAuth | Account name | You'll authorize this data source with Zalo after you create it. | 1 |

### Pub Sub System (1)

| Loại | code_name (id) | Auth | Field cấu hình (* = bắt buộc) | Ghi chú trên form | Đang dùng |
|---|---|---|---|---|---|
| **Kafka** | `kafka` (57) | Key/Config | Consumer group*; Offset Reset *; Earliest; Security protocol * | Bootstrap Servers * (single, or comma seperated) |  |

### Google Suite (2)

| Loại | code_name (id) | Auth | Field cấu hình (* = bắt buộc) | Ghi chú trên form | Đang dùng |
|---|---|---|---|---|---|
| **Google Drive** | `google_drive` (11) | Key/Config | App type; Service account; JSON Credentials * |  |  |
| **Google Sheets** | `google_sheets` (12) | Key/Config | App type; Service account; JSON Credentials * |  |  |

Ghi chú: các field kiểu select hiển thị giá trị mặc định ngay sau tên field (vd `App type | Elton app`, `Getfly version | v6`, `Server location | US`, `Offset Reset | Earliest`, `Region | North America (NA)`, `Timezone | GMT+7`, `Shopify plan | Basic`).
Database (PostgreSQL/MySQL/MSSQL/Oracle) còn có **Advanced settings**: `Private IP` (switch), `Ensure UTC` (switch), `Secret key`. MongoDB: `SRV record`, `Direct connection`, `Read preference`, `Replica set name`, `Extra config (JSON format)`.
