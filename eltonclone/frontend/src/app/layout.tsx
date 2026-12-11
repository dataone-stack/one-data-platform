import { AntdRegistry } from '@ant-design/nextjs-registry';
import { App as AntApp, ConfigProvider } from 'antd';
import type { Metadata } from 'next';
import { BRAND } from '@/lib/brand';
import './globals.css';

export const metadata: Metadata = { title: BRAND.name, description: 'ONE Group – kết nối dữ liệu về BigQuery' };

const FONT = '"Be Vietnam Pro", system-ui, -apple-system, "Segoe UI", sans-serif';

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="vi">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="" />
        <link href="https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;500;600;700;800&display=swap" rel="stylesheet" />
      </head>
      <body>
        <AntdRegistry>
          <ConfigProvider theme={{
            token: {
              colorPrimary: BRAND.primary, colorLink: BRAND.primary, colorInfo: BRAND.primary,
              colorTextBase: BRAND.ink, colorBgLayout: BRAND.bg, borderRadius: 8, fontFamily: FONT,
            },
            components: {
              Layout: { siderBg: '#fff', bodyBg: BRAND.bg },
              Menu: {
                itemSelectedBg: BRAND.primarySoft, itemSelectedColor: BRAND.primary, itemHoverBg: '#FFF7F3',
                itemBorderRadius: 8, itemMarginInline: 10, groupTitleColor: '#A8A29E', groupTitleFontSize: 11,
              },
              Table: { headerBg: '#FBF8F6', headerColor: BRAND.muted, rowHoverBg: '#FFF8F4' },
              Button: { primaryShadow: '0 2px 0 rgba(228,87,46,.15)', fontWeight: 500 },
              Card: { borderRadiusLG: 14 },
              Tag: { borderRadiusSM: 6 },
            },
          }}>
            <AntApp>{children}</AntApp>
          </ConfigProvider>
        </AntdRegistry>
      </body>
    </html>
  );
}
