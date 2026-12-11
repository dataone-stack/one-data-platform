'use client';

import {
  ApartmentOutlined, BookOutlined, DatabaseOutlined, ImportOutlined, LogoutOutlined, SettingOutlined,
  SwapOutlined, TagOutlined, TeamOutlined, DashboardOutlined,
} from '@ant-design/icons';
import { Avatar, Dropdown, Layout, Menu, Tag } from 'antd';
import { usePathname, useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';
import { api, getToken, setToken } from '@/lib/api';
import { Logo, BRAND } from '@/lib/brand';

const soon = <Tag bordered={false} style={{ marginLeft: 6, fontSize: 10, background: '#F3EFEC', color: '#A8A29E' }}>Soon</Tag>;

const items = [
  { key: '/app/pipeline', icon: <ApartmentOutlined />, label: 'Connections' },
  { key: '/app/transformation', icon: <SwapOutlined />, label: <>Transformations{soon}</>, disabled: true },
  { key: '/app/datasource', icon: <DatabaseOutlined />, label: 'Data Sources' },
  { key: '/app/destination', icon: <ImportOutlined />, label: 'Destinations' },
  {
    type: 'group' as const, label: 'WORKSPACE', children: [
      { key: '/app/user', icon: <TeamOutlined />, label: <>Users Management{soon}</>, disabled: true },
      { key: '/app/tags', icon: <TagOutlined />, label: <>Tags Management{soon}</>, disabled: true },
      { key: '/app/usage', icon: <DashboardOutlined />, label: <>Usage{soon}</>, disabled: true },
      { key: '/app/configuration', icon: <SettingOutlined />, label: <>Configuration{soon}</>, disabled: true },
    ],
  },
  { type: 'group' as const, label: 'ADVANCED', children: [
    { key: '/app/dictionary', icon: <BookOutlined />, label: <>Data Dictionary{soon}</>, disabled: true },
  ] },
];

export default function AppShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [me, setMe] = useState<{ full_name: string; email: string } | null>(null);

  useEffect(() => {
    if (!getToken()) {
      router.replace('/login');
      return;
    }
    api.get<{ user: { full_name: string; email: string } }>('/user/me').then((d) => setMe(d.user)).catch(() => undefined);
  }, [router]);

  const selected = ['/app/pipeline', '/app/datasource', '/app/destination'].find((k) => pathname.startsWith(k)) ?? pathname;
  const initials = (me?.full_name || '?').split(' ').map((s) => s[0]).join('').slice(0, 2).toUpperCase();

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Layout.Sider width={236} theme="light" className="shell-sider">
        <div className="shell-brand" onClick={() => router.push('/app/pipeline')}><Logo size={34} /></div>
        <Menu mode="inline" selectedKeys={[selected]} items={items} onClick={(e) => router.push(e.key)} style={{ border: 'none' }} />
        <div className="shell-user">
          <Dropdown menu={{ items: [{ key: 'logout', icon: <LogoutOutlined />, label: 'Log out' }], onClick: () => { setToken(null); router.replace('/login'); } }}>
            <div className="shell-user-inner">
              <Avatar style={{ background: BRAND.primary, flexShrink: 0 }}>{initials}</Avatar>
              <span style={{ minWidth: 0 }}>
                <span style={{ display: 'block', fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{me?.full_name}</span>
                <span style={{ display: 'block', fontSize: 12, color: BRAND.muted, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{me?.email}</span>
              </span>
            </div>
          </Dropdown>
        </div>
      </Layout.Sider>
      <Layout.Content className="shell-content">{children}</Layout.Content>
    </Layout>
  );
}
