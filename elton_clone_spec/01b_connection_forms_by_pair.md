# 01b — Form cấu hình Connection theo từng cặp Source → Destination

> Lấy từ wizard "Create connection" (không bấm Save). Ảnh: `screenshots/connections/wizard_forms/<pair>.png`.
> Phần **General info** (Name*, Description, Tags, Owner, Sync frequency, Max retry attempts) giống nhau ở mọi cặp — xem 01_connections.md mục 4.1.


---

## facebook_ads → google_bigquery

![](screenshots/connections/wizard_forms/facebook_ads__google_bigquery.png)

**Các field (theo thứ tự trên form):**

```
Source Config
Select Ads accounts (0/715 selected)
Select ad accounts to load
Ignore invalid accounts
Select 1 or many type of data
Select data to load
Please select at least 1 type of data
Insights Level
Ads
Custom attribution windows
Insights Breakdowns
For more than one breakdown, only certain combinations are available! See
Combining Breakdowns
for more information.
NOTE: If you change breakdown, please reload data to avoid duplication!!!
Choose breakdown for insights report
First load
Load data since
Delay between accounts (minutes)
Incremental load
Time range to scan
Last 1 day
Configuration mode
In Basic mode, Elton Data will use default config of this destination to help you save time configuring connection. If you have not set default config yet, please set up default config or we will generate default value.
In Advanced mode, you set your own configs.
Basic mode
Advanced mode
Google Cloud Storage Config
Staging GCS Bucket
Staging GCS Prefix
BigQuery Config
Please checkout
best practices
for dataset naming convention.
Staging dataset and destination dataset must be different.
Staging dataset
Destination dataset
Ignore Partition
```

**Option của các dropdown:**

| Field | Options |
|---|---|
| Select 1 or many type of data | Ad Account · Campaigns · Ad Sets · Ads · Ad Creatives (Ads must be selected) · Insights |
| Insights Level | Ads · Ad Set · Campaign · Account |
| Insights Breakdowns | publisher_platform · platform_position · device_platform · ad_format_asset · age · app_id · body_asset · call_to_action_asset · country · description_asset |
| Time range to scan | Last 1 day · Last 3 days · Last 7 days · Last 14 days · Last 30 days · Last 90 days |

---

## google_ad_manager → google_bigquery

![](screenshots/connections/wizard_forms/google_ad_manager__google_bigquery.png)

**Các field (theo thứ tự trên form):**

```
Source Config
Service type *
Ad Management
Turn off ad blockers for this page, they can stop ad accounts from loading. If accounts still don't appear, seeknown issues.
Select 1 or many Ads accounts
Select ad accounts to load
Please select at least 1 Ads account
Ignore invalid accounts
Reserved Google Ad old metrics name
Predefined report
Select a report to fill in the query, or write your own below
Google Ad Query
Remember to include {{ date_params }} in WHERE clause. Build your query · Validate your query
Date param name
Key fields
First load
Load data since
Incremental load
Time range to scan
Predefined
The last 7 days not including today
Custom timeout
Configuration mode
In Basic mode, Elton Data will use default config of this destination to help you save time configuring connection. If you have not set default config yet, please set up default config or we will generate default value.
In Advanced mode, you set your own configs.
Basic mode
Advanced mode
Google Cloud Storage Config
Staging GCS Bucket
Staging GCS Prefix
BigQuery Config
Please checkout
best practices
for dataset naming convention.
Staging dataset and destination dataset must be different.
Staging dataset
Custom staging partition
Destination dataset
Destination table name
Sanitize table name
Reference Schema
Auto Update schema
Is Partitioned Table
Destination Table Require Partition Filter?
Destination Table Clustering Fields
Unix Timestamp Columns
Unix Timestamp Type
Seconds
Seconds
```

**Option của các dropdown:**

| Field | Options |
|---|---|
| Predefined report | Basic (ad group, no PMax) — One row per ad per day · campaigns with ad groups, so no PMax · Product feed (including PMax) — One row per product, campaign and day · Shopping and PMax · All ad types (campaign level) — One row per campaign per day · every campaign type, PMax included |
| Time range to scan | Predefined · Custom |
| Unix Timestamp Type | Seconds · Millisecond · Microsecond |

---

## google_bigquery → rdbms_postgres

![](screenshots/connections/wizard_forms/google_bigquery__rdbms_postgres.png)

**Các field (theo thứ tự trên form):**

```
Source Config
Direct
Query
Dataset *
Table *
Load strategy *
Merge
Key fields *
Please select key fields
Configuration mode
In Basic mode, Elton Data will use default config of this destination to help you save time configuring connection. If you have not set default config yet, please set up default config or we will generate default value.
In Advanced mode, you set your own configs.
Basic mode
Advanced mode
Destination Config
Destination catalog
Destination table name
Auto create destination table
Follow destination schema strictly
Setup data life cycle
```

**Option của các dropdown:**

| Field | Options |
|---|---|
| Load strategy * | Merge · Overwrite · Append |

---

## lazada → google_bigquery

![](screenshots/connections/wizard_forms/lazada__google_bigquery.png)

**Các field (theo thứ tự trên form):**

```
Source Config
Select 1 or many type of data *
Select data to load
First load
Load data since *
Incremental load
Time range to scan
Last 1 day
Configuration mode
In Basic mode, Elton Data will use default config of this destination to help you save time configuring connection. If you have not set default config yet, please set up default config or we will generate default value.
In Advanced mode, you set your own configs.
Basic mode
Advanced mode
Google Cloud Storage Config
Staging GCS Bucket
Staging GCS Prefix
BigQuery Config
Please checkout
best practices
for dataset naming convention.
Staging dataset and destination dataset must be different.
Staging dataset
Destination dataset
Ignore Partition
```

**Option của các dropdown:**

| Field | Options |
|---|---|
| Select 1 or many type of data * | Discovery Report Campaign · Report Overview |
| Time range to scan | Last 1 day · Last 3 days · Last 7 days · Last 30 days |

---

## lazada_ads → google_bigquery

![](screenshots/connections/wizard_forms/lazada_ads__google_bigquery.png)

**Các field (theo thứ tự trên form):**

```
Source Config
Select 1 or many type of data *
Select data to load
First load
Load data since *
Incremental load
Time range to scan
Last 1 day
Configuration mode
In Basic mode, Elton Data will use default config of this destination to help you save time configuring connection. If you have not set default config yet, please set up default config or we will generate default value.
In Advanced mode, you set your own configs.
Basic mode
Advanced mode
Google Cloud Storage Config
Staging GCS Bucket
Staging GCS Prefix
BigQuery Config
Please checkout
best practices
for dataset naming convention.
Staging dataset and destination dataset must be different.
Staging dataset
Destination dataset
Ignore Partition
```

**Option của các dropdown:**

| Field | Options |
|---|---|
| Select 1 or many type of data * | Discovery Report Campaign · Report Overview |
| Time range to scan | Last 1 day · Last 3 days · Last 7 days · Last 30 days |

---

## pancake → google_bigquery

![](screenshots/connections/wizard_forms/pancake__google_bigquery.png)

**Các field (theo thứ tự trên form):**

```
Source Config
Select pages (0/13 selected)
Select pages
Pages with token errors
7
Inactive pages
6
Show page ID
Select 1 or many type of reports *
Select reports to load
First load
Load data since *
Configuration mode
In Basic mode, Elton Data will use default config of this destination to help you save time configuring connection. If you have not set default config yet, please set up default config or we will generate default value.
In Advanced mode, you set your own configs.
Basic mode
Advanced mode
Google Cloud Storage Config
Staging GCS Bucket
Staging GCS Prefix
BigQuery Config
Please checkout
best practices
for dataset naming convention.
Staging dataset and destination dataset must be different.
Staging dataset
Destination dataset
Ignore Partition
```

**Option của các dropdown:**

| Field | Options |
|---|---|
| Select pages (0/13 selected) | Be20 Beauty Skin (facebook) · Cà Phê Gừng Đen Mật Ong Giảm Cân VN Chính Hãng (facebook) · Cà Phê Mâm Xôi Giảm Cân Chính Hãng VN (facebook) · CHA CHING (facebook) · CHA CHING (facebook) · CHA CHING (facebook) · CHA CHING (facebook) · CHA CHING (facebook) · CHA CHING (facebook) · CSKH CHA CHING (facebook) · CHA CHING Fashion Brand (facebook) · Kênh Tư Vấn Mâm Xôi - Chính Hãng Toàn Quốc (facebook) · CHA CHING Fashion (facebook) |
| Select 1 or many type of reports * | Conversations · Messages (Conversations must be selected) · Customers · Posts · Customers Engagement Statistics · Users Engagement Statistics · Users Statistics · New Customers Statistics |

---

## pancake_pos → google_bigquery

![](screenshots/connections/wizard_forms/pancake_pos__google_bigquery.png)

**Các field (theo thứ tự trên form):**

```
Source Config
Select 1 or many type of data
Select data to load
Please select at least 1 type of data
First load
Load data since *
Incremental load
Time range to scan
Last 1 day
Configuration mode
In Basic mode, Elton Data will use default config of this destination to help you save time configuring connection. If you have not set default config yet, please set up default config or we will generate default value.
In Advanced mode, you set your own configs.
Basic mode
Advanced mode
Google Cloud Storage Config
Staging GCS Bucket
Staging GCS Prefix
BigQuery Config
Please checkout
best practices
for dataset naming convention.
Staging dataset and destination dataset must be different.
Staging dataset
Destination dataset
Ignore Partition
```

**Option của các dropdown:**

| Field | Options |
|---|---|
| Select 1 or many type of data | Đơn hàng · Đơn trả hàng · Giao dịch · Danh sách nguồn đơn hàng · Sản phẩm · Thương hiệu sản phẩm · Danh mục sản phẩm · Khách hàng · Danh sách kho hàng · Phiếu nhập kho |
| Time range to scan | Last 1 day · Last 3 days · Last 7 days · Last 14 days · Last 21 days · Last 30 days |

---

## rdbms_mssql → rdbms_postgres

![](screenshots/connections/wizard_forms/rdbms_mssql__rdbms_postgres.png)

**Các field (theo thứ tự trên form):**

```
Source Config
Catalog
Table name(s) *
Select tables
Extract mode *
Full
Sort Field(s)
Load strategy *
Merge
Key field
Auto
Manual
Additional Where clause
Includes columns
Excludes columns
Encrypted columns
Hash (mask) columns
Values are hashed before loading, so raw values never reach your destination. The same value always gives the same hash, even across connections, so you can still join on hashed columns. Hashed columns are stored as text.
Values only match if they're stored the same way. Hashing is case-sensitive (A@x.com and a@x.com differ), and a number, date or time stored as text, or a time in another time zone, gives a different hash. A hash can't be turned back into the raw value.
Add tables above to pick the columns to hash.
Batch size unit
Default
Default
Configuration mode
In Basic mode, Elton Data will use default config of this destination to help you save time configuring connection. If you have not set default config yet, please set up default config or we will generate default value.
In Advanced mode, you set your own configs.
Basic mode
Advanced mode
Destination Config
Destination catalog
Destination table name
Auto create destination table
Follow destination schema strictly
Setup data life cycle
```

**Option của các dropdown:**

| Field | Options |
|---|---|
| Catalog | dbo · rpt |
| Extract mode * | Full · Incremental · Backfill |
| Load strategy * | Merge · Overwrite · Append |
| Batch size unit | Default · Size (MB) · Records |

---

## rdbms_postgres → google_bigquery

![](screenshots/connections/wizard_forms/rdbms_postgres__google_bigquery.png)

**Các field (theo thứ tự trên form):**

```
Source Config
Catalog
Table name(s) *
Select tables
Extract mode *
Full
Sort Field(s)
Load strategy *
Merge
Key field
Auto
Manual
Additional Where clause
Includes columns
Excludes columns
Encrypted columns
Hash (mask) columns
Values are hashed before loading, so raw values never reach your destination. The same value always gives the same hash, even across connections, so you can still join on hashed columns. Hashed columns are stored as text.
Values only match if they're stored the same way. Hashing is case-sensitive (A@x.com and a@x.com differ), and a number, date or time stored as text, or a time in another time zone, gives a different hash. A hash can't be turned back into the raw value.
Add tables above to pick the columns to hash.
Batch size unit
Default
Configuration mode
In Basic mode, Elton Data will use default config of this destination to help you save time configuring connection. If you have not set default config yet, please set up default config or we will generate default value.
In Advanced mode, you set your own configs.
Basic mode
Advanced mode
Google Cloud Storage Config
Staging GCS Bucket
Staging GCS Prefix
BigQuery Config
Please checkout
best practices
for dataset naming convention.
Staging dataset and destination dataset must be different.
Staging dataset
Custom staging partition
Destination dataset
Destination table name
Sanitize table name
Reference Schema
Auto Update schema
Is Partitioned Table
Destination Table Require Partition Filter?
Destination Table Clustering Fields
Unix Timestamp Columns
Unix Timestamp Type
Seconds
Seconds
```

**Option của các dropdown:**

| Field | Options |
|---|---|
| Catalog | public |
| Extract mode * | Full · Incremental · Backfill |
| Load strategy * | Merge · Overwrite · Append |
| Batch size unit | Default · Size (MB) · Records |
| Unix Timestamp Type | Seconds · Millisecond · Microsecond |

---

## shopee → google_bigquery

![](screenshots/connections/wizard_forms/shopee__google_bigquery.png)

**Các field (theo thứ tự trên form):**

```
Source Config
Select 1 or many type of data
Select data to load
First load
Load data since
Incremental load
Time range to scan
Last 1 day
Configuration mode
In Basic mode, Elton Data will use default config of this destination to help you save time configuring connection. If you have not set default config yet, please set up default config or we will generate default value.
In Advanced mode, you set your own configs.
Basic mode
Advanced mode
Google Cloud Storage Config
Staging GCS Bucket
Staging GCS Prefix
BigQuery Config
Please checkout
best practices
for dataset naming convention.
Staging dataset and destination dataset must be different.
Staging dataset
Destination dataset
Ignore Partition
```

**Option của các dropdown:**

| Field | Options |
|---|---|
| Time range to scan | Last 1 day · Last 3 days · Last 7 days · Last 30 days |

---

## shopee_ads → google_bigquery

![](screenshots/connections/wizard_forms/shopee_ads__google_bigquery.png)

**Các field (theo thứ tự trên form):**

```
Source Config
Select 1 or many type of data
Select data to load
Please select at least 1 type of data
First load
Load data since
Incremental load
Time range to scan
Last 1 day
Configuration mode
In Basic mode, Elton Data will use default config of this destination to help you save time configuring connection. If you have not set default config yet, please set up default config or we will generate default value.
In Advanced mode, you set your own configs.
Basic mode
Advanced mode
Google Cloud Storage Config
Staging GCS Bucket
Staging GCS Prefix
BigQuery Config
Please checkout
best practices
for dataset naming convention.
Staging dataset and destination dataset must be different.
Staging dataset
Destination dataset
Ignore Partition
```

**Option của các dropdown:**

| Field | Options |
|---|---|
| Select 1 or many type of data | CPC Ads Daily Performance · CPC Ads Hourly Performance · Product Campaign Daily Performance · Product Campaign Hourly Performance · GMS Campaign Daily Performance · GMS Item Daily Performance |
| Time range to scan | Last 1 day · Last 3 days · Last 7 days · Last 30 days |

---

## tiktok_ads → google_bigquery

![](screenshots/connections/wizard_forms/tiktok_ads__google_bigquery.png)

**Các field (theo thứ tự trên form):**

```
Source Config
Service type
Ads Reporting
Account ID source
Select from dropdown
Query from BigQuery
Do not use ad block in your browser or it may conflicts with account retrieval!
Select Ads accounts (0/225 selected)
Select ad accounts to load
Please select at least 1 Ads account
Ignore invalid accounts
Tiktok Ads relationship between advertising service type, report type, and report data level
Use Fill basic config button below to auto fill basic dimensions, metrics for quick setup.
Fill basic configs
Report type
Please select a report type
Data level
Please select data level
Dimensions
For supported dimensions of report type , please refer to TikTok Ads Document
Metrics
For supported metrics of report type , please refer to TikTok Ads Document
First load
Load data since
Incremental load
Time range to scan
Last 1 day
Configuration mode
In Basic mode, Elton Data will use default config of this destination to help you save time configuring connection. If you have not set default config yet, please set up default config or we will generate default value.
In Advanced mode, you set your own configs.
Basic mode
Advanced mode
Google Cloud Storage Config
Staging GCS Bucket
Staging GCS Prefix
BigQuery Config
Please checkout
best practices
for dataset naming convention.
Staging dataset and destination dataset must be different.
Staging dataset
Custom staging partition
Destination dataset
Destination table name
Sanitize table name
Reference Schema
Auto Update schema
Is Partitioned Table
Destination Table Require Partition Filter?
Destination Table Clustering Fields
Unix Timestamp Columns
Unix Timestamp Type
Seconds
Seconds
```

**Option của các dropdown:**

| Field | Options |
|---|---|
| Select Ads accounts (0/225 selected) | BC 05 - Team Khanh - Thanhdt 04 (7002940543890096129) · BC 15 - Team Khanh - Thanhdt 09 (7117519666578358274) · BC 02 - Team Khanh - Thanhdt (7002935331523723266) · BC 04 - Team Khanh - Thanhdt02 (7002940415372427265) · BC 01 - Team Khanh - Thanhdt 05 - Ume (7002181317089640449) · BC 03 - Team Khanh - Sao + Linh (7002450468374839297) · BC 06 - Team Khanh - Thanhdt 15 (7007796712106426370) · BC 07 - Team Khanh - Thanhdt 06 - Ume (7007796881044537345) · BC 08 - Team Khanh - Thanhdt 12 (7007796940138102786) · BC 10_Team Khanh_Thanhdt 13 (7007798231237165057) · BC A01 (7007798326225584130) · IDi-0070_MATXI014 [PHUOC] (7483450157711917063) · IDi-0071_MATXI015 [PHUOC] (7483451118995898375) · LYB 02 (Oai Fashion) (7426277231279783952) · GMV Max_Seller 2 (7494176636443951111) · LYB LiveAGC (7438847984298786832) |
| Report type | Account Info · Basic · Audience · Playable Material · Catalog · GMV Max · Creative |
| Data level | AUCTION_AD · AUCTION_ADVERTISER · AUCTION_ADGROUP · AUCTION_CAMPAIGN · RESERVATION_AD · RESERVATION_ADVERTISER · RESERVATION_ADGROUP · RESERVATION_CAMPAIGN |
| Unix Timestamp Type | Seconds · Millisecond · Microsecond |

---

## tiktok_shop → google_bigquery

![](screenshots/connections/wizard_forms/tiktok_shop__google_bigquery.png)

**Các field (theo thứ tự trên form):**

```
Source Config
Select 1 or many type of data
Select data to load
Please select at least 1 type of data
First load
Load data since
Incremental load
Time range to scan
Last 1 day
Configuration mode
In Basic mode, Elton Data will use default config of this destination to help you save time configuring connection. If you have not set default config yet, please set up default config or we will generate default value.
In Advanced mode, you set your own configs.
Basic mode
Advanced mode
Google Cloud Storage Config
Staging GCS Bucket
Staging GCS Prefix
BigQuery Config
Please checkout
best practices
for dataset naming convention.
Staging dataset and destination dataset must be different.
Staging dataset
Destination dataset
Ignore Partition
```

**Option của các dropdown:**

| Field | Options |
|---|---|
| Select 1 or many type of data | Order · Order Statement Transactions · Unsettled Transactions · Return Order · Product · Product Category · Warehouse · Withdrawals · Seller Affiliate Order · Seller Affiliate Collaboration Creator (Product must be selected) |
| Time range to scan | Last 1 day · Last 3 days · Last 7 days · Last 30 days · Last 60 days · Last 90 days |

---

## vietful → google_bigquery

![](screenshots/connections/wizard_forms/vietful__google_bigquery.png)

**Các field (theo thứ tự trên form):**

```
Source Config
Select 1 or many type of data *
Select data to load
First load
Load data since *
Incremental load
Time range to scan
Last 1 day
Configuration mode
In Basic mode, Elton Data will use default config of this destination to help you save time configuring connection. If you have not set default config yet, please set up default config or we will generate default value.
In Advanced mode, you set your own configs.
Basic mode
Advanced mode
Google Cloud Storage Config
Staging GCS Bucket
Staging GCS Prefix
BigQuery Config
Please checkout
best practices
for dataset naming convention.
Staging dataset and destination dataset must be different.
Staging dataset
Destination dataset
Ignore Partition
```

**Option của các dropdown:**

| Field | Options |
|---|---|
| Select 1 or many type of data * | Products · Product Inventory · Product Inventory by Expired · Inbound Request · Outbound Request · Outbound Request Finance (Outbound Request must be selected) · Stock Transfer |
| Time range to scan | Last 1 day · Last 3 days · Last 7 days · Last 30 days |

---

## vietful → rdbms_postgres

![](screenshots/connections/wizard_forms/vietful__rdbms_postgres.png)

**Các field (theo thứ tự trên form):**

```
Source Config
Select 1 or many type of data *
Select data to load
First load
Load data since *
Incremental load
Time range to scan
Last 1 day
Last 1 day
Configuration mode
In Basic mode, Elton Data will use default config of this destination to help you save time configuring connection. If you have not set default config yet, please set up default config or we will generate default value.
In Advanced mode, you set your own configs.
Basic mode
Advanced mode
Destination Config
Destination catalog
```

**Option của các dropdown:**

| Field | Options |
|---|---|
| Select 1 or many type of data * | Products · Product Inventory · Product Inventory by Expired · Inbound Request · Outbound Request · Outbound Request Finance (Outbound Request must be selected) · Stock Transfer |
| Time range to scan | Last 1 day · Last 3 days · Last 7 days · Last 30 days |
