'use client';

import { DeleteOutlined, EditOutlined, StopOutlined, CheckCircleOutlined } from '@ant-design/icons';
import { Alert, App, Button, Descriptions, Space, Spin } from 'antd';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { useCallback, useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { Datasource } from '@/lib/types';
import { StatusTag, TypeLabel, fmtDate } from '../common';
import BigQueryPanel from './BigQueryPanel';
import FacebookAuth from './FacebookAuth';

export default function DatasourceDetail({ id, isDestination }: { id: number; isDestination: boolean }) {
  const router = useRouter();
  const pathname = usePathname();
  const sp = useSearchParams();
  const { message, modal } = App.useApp();
  const [d, setD] = useState<Datasource | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);
  const [redirecting, setRedirecting] = useState(false);
  const base = isDestination ? '/app/destination' : '/app/datasource';

  const load = useCallback(() => api.get<{ datasource: Datasource }>(`/datasource/${id}`).then((r) => setD(r.datasource)), [id]);
  useEffect(() => { load().catch((e) => message.error(e.message)); }, [load, message]);

  // Result of the OAuth round trip (the backend callback redirects here with ?authorized=1 or ?auth_error=...).
  useEffect(() => {
    if (sp.get('authorized')) message.success('Authorized successfully');
    if (sp.get('auth_error')) setAuthError(sp.get('auth_error'));
    if (sp.get('authorized') || sp.get('auth_error')) router.replace(pathname);
  }, [sp, message, router, pathname]);

  if (!d) return <Spin />;

  const authorize = async () => {
    setRedirecting(true);
    try {
      const { url } = await api.get<{ url: string }>(`/datasource/${d.id}/oauth/authorize-url`);
      window.location.href = url;
    } catch (e) {
      setAuthError((e as Error).message);
      setRedirecting(false);
    }
  };

  const type = d.datasource_type!;
  const fields = (isDestination ? type.destination_form : type.source_form) ?? [];
  const act = async (fn: () => Promise<unknown>, ok: string) => {
    try { await fn(); message.success(ok); await load(); } catch (e) { message.error((e as Error).message); }
  };

  return (
    <>
      <h1 className="page-title"><span className="breadcrumb-muted">{isDestination ? 'Destinations' : 'Data Sources'} / </span>{d.name}</h1>
      <Space style={{ margin: '10px 0' }}>
        <StatusTag status={d.is_active ? 'active' : 'disabled'} />
        <StatusTag status={d.is_authorized ? 'authorized' : 'needs_authorization'} />
      </Space>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 16 }}>
        <Space>
          <Button icon={<EditOutlined />} onClick={() => router.push(`${base}/${d.id}/edit`)}>Edit</Button>
          <Button icon={d.is_active ? <StopOutlined /> : <CheckCircleOutlined />}
            onClick={() => act(() => api.post(`/datasource/${d.id}/toggle`), d.is_active ? 'Disabled' : 'Enabled')}>
            {d.is_active ? 'Disable' : 'Enable'}
          </Button>
        </Space>
        <Button danger icon={<DeleteOutlined />} onClick={() => modal.confirm({
          title: `Delete ${d.name}?`, okButtonProps: { danger: true }, okText: 'Delete',
          onOk: () => api.del(`/datasource/${d.id}`).then(() => router.push(base)).catch((e) => message.error(e.message)),
        })}>Delete</Button>
      </div>
      <div className="card">
        <h3 style={{ marginTop: 0 }}>General information</h3>
        <Descriptions column={2} layout="vertical" items={[
          { label: 'Type', children: <TypeLabel image={type.image_source} name={type.name} /> },
          { label: 'Name', children: d.name },
          { label: 'Description', children: d.description || <span className="breadcrumb-muted">No description</span>, span: 2 },
          { label: 'Connections', children: (
            <Space>
              <a onClick={() => router.push(`/app/pipeline?${isDestination ? 'destination_id' : 'datasource_id'}=${d.id}`)}>{d.active_connection_count} connections</a>
              {d.failed_connection_count ? <span style={{ color: '#dc2626' }}>{d.failed_connection_count} failed</span> : null}
            </Space>) },
          { label: 'Last updated', children: fmtDate(d.changed_on) },
        ]} />
      </div>
      <div className="card">
        <h3 style={{ marginTop: 0 }}>Configuration</h3>
        {authError && <Alert type="error" showIcon closable onClose={() => setAuthError(null)} style={{ marginBottom: 12 }}
          message="Authorization failed" description={authError} />}
        {type.code_name === 'facebook_ads' ? (
          <FacebookAuth d={d} authorizing={redirecting} onAuthorize={authorize} onChanged={load} />
        ) : type.auth_kind === 'oauth' ? (
          <Space direction="vertical">
            {d.config?.facebook_user_name ? (
              <span>Connected as <b>{String(d.config.facebook_user_name)}</b>
                {d.token_expires_at ? <span className="breadcrumb-muted"> · token expires {fmtDate(d.token_expires_at)}</span> : null}</span>
            ) : null}
            {d.config?.tiktok_seller_name ? (
              <span>Authorized by <b>{String(d.config.tiktok_seller_name)}</b>
                {d.token_expires_at ? <span className="breadcrumb-muted"> · authorization expires {fmtDate(d.token_expires_at)}</span> : null}</span>
            ) : null}
            {d.config?.shopee_shop_id ? (
              <span>Shop <b>{String(d.config.shopee_shop_name || d.config.shopee_shop_id)}</b>
                <span className="breadcrumb-muted"> ({String(d.config.shopee_region || '')}, ID {String(d.config.shopee_shop_id)})
                  {d.token_expires_at ? ` · authorization expires ${fmtDate(d.token_expires_at)} (renewed on every run)` : ''}</span></span>
            ) : null}
            {Array.isArray(d.config?.tiktok_shops) && (
              <span>Shops: {(d.config.tiktok_shops as { id: string; name: string; region: string }[])
                .map((s) => `${s.name} (${s.region}, ID ${s.id})`).join(', ') || 'none'}</span>
            )}
            {Array.isArray(d.config?.tiktok_ads_advertisers) && (
              <span>Advertisers ({(d.config.tiktok_ads_advertisers as unknown[]).length}): {(d.config.tiktok_ads_advertisers as { id: string; name: string }[])
                .slice(0, 20).map((a) => `${a.name || a.id} (${a.id})`).join(', ') || 'none'}
                {(d.config.tiktok_ads_advertisers as unknown[]).length > 20 ? ', …' : ''}</span>
            )}
            <Button type={d.is_authorized ? 'default' : 'primary'} loading={redirecting} onClick={authorize}>
              {d.is_authorized ? 'Re-authorize' : 'Authorize'}
            </Button>
          </Space>
        ) : null}
        {type.code_name === 'google_bigquery' ? <BigQueryPanel d={d} /> : (
          <Descriptions column={1} layout="vertical" style={{ marginTop: 12 }}
            items={fields.map((f) => ({ label: f.label, children: String(d.config?.[f.key] ?? '—') }))} />
        )}
      </div>
    </>
  );
}
