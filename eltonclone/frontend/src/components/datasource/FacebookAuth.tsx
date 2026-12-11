'use client';

import { KeyOutlined, SafetyCertificateOutlined } from '@ant-design/icons';
import { Alert, App, Button, Descriptions, Input, Modal, Space, Table, Tag } from 'antd';
import { useState } from 'react';
import { api } from '@/lib/api';
import type { Datasource } from '@/lib/types';
import { fmtDate } from '../common';

type AdAccount = { id: string; name: string; status: number; currency: string };
type CheckResult = { success: boolean; message: string; accounts: AdAccount[] };

const EXPIRING_DAYS = 7;
// https://developers.facebook.com/docs/marketing-api/reference/ad-account/ (account_status)
const ACCOUNT_STATUS: Record<number, [string, string]> = {
  1: ['Active', 'success'], 2: ['Disabled', 'error'], 3: ['Unsettled', 'warning'], 7: ['Pending risk review', 'warning'],
  8: ['Pending settlement', 'warning'], 9: ['In grace period', 'warning'], 100: ['Pending closure', 'default'], 101: ['Closed', 'default'],
};

/** Configuration card body for Facebook Ads: Authorize (login) or paste a System User token, then check it. */
export default function FacebookAuth({ d, authorizing, onAuthorize, onChanged }: {
  d: Datasource; authorizing: boolean; onAuthorize: () => void; onChanged: () => Promise<unknown>;
}) {
  const { message } = App.useApp();
  const [pasteOpen, setPasteOpen] = useState(false);
  const [token, setToken] = useState('');
  const [saving, setSaving] = useState(false);
  const [checking, setChecking] = useState(false);
  const [check, setCheck] = useState<CheckResult | null>(null);

  const cfg = d.config ?? {};
  const connected = Boolean(cfg.facebook_user_name);
  const manual = cfg.facebook_token_source === 'manual';
  const expires = d.token_expires_at ? new Date(d.token_expires_at) : null;
  const daysLeft = expires ? Math.floor((expires.getTime() - Date.now()) / 86_400_000) : null;
  const expired = daysLeft !== null && expires!.getTime() <= Date.now();
  const dataAccess = cfg.facebook_data_access_expires_at ? String(cfg.facebook_data_access_expires_at) : null;

  const saveToken = async () => {
    setSaving(true);
    try {
      await api.post(`/datasource/${d.id}/facebook/token`, { access_token: token });
      message.success('Token saved');
      setPasteOpen(false);
      setToken('');
      setCheck(null);
      await onChanged();
    } catch (e) {
      message.error((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const runCheck = async () => {
    setChecking(true);
    try {
      setCheck(await api.post<CheckResult>(`/datasource/${d.id}/facebook/check`));
      await onChanged();
    } catch (e) {
      message.error((e as Error).message);
    } finally {
      setChecking(false);
    }
  };

  return (
    <Space direction="vertical" style={{ width: '100%' }}>
      {expired ? (
        <Alert type="error" showIcon message="Token expired"
          description="Connections using this data source will fail. Re-authorize or paste a new token." />
      ) : daysLeft !== null && daysLeft < EXPIRING_DAYS ? (
        <Alert type="warning" showIcon message={`Token expires in ${Math.max(daysLeft, 0)} day(s)`}
          description="Re-authorize now, or use a System User token that never expires." />
      ) : null}

      {connected ? (
        <Descriptions column={2} layout="vertical" items={[
          { label: 'Connected as', children: <b>{String(cfg.facebook_user_name)}</b> },
          { label: 'Token type', children: manual ? 'Access token (System User)' : 'Facebook Login' },
          { label: 'Token expires', children: expires ? `${fmtDate(d.token_expires_at!)}${expired ? '' : ` (${daysLeft} days left)`}` : 'Never' },
          ...(dataAccess ? [{ label: 'Data access expires', children: fmtDate(dataAccess) }] : []),
          ...(Array.isArray(cfg.facebook_permissions) ? [{
            label: 'Permissions', span: 2,
            children: <Space wrap>{(cfg.facebook_permissions as string[]).map((p) => <Tag key={p}>{p}</Tag>)}</Space>,
          }] : []),
        ]} />
      ) : (
        <span className="breadcrumb-muted">
          Authorize with Facebook (token valid ~60 days), or paste a System User access token from Business Manager that never expires.
        </span>
      )}

      <Space wrap>
        <Button type={d.is_authorized ? 'default' : 'primary'} loading={authorizing} onClick={onAuthorize}>
          {connected ? 'Re-authorize' : 'Authorize'}
        </Button>
        <Button icon={<KeyOutlined />} onClick={() => setPasteOpen(true)}>Use access token</Button>
        {connected && <Button icon={<SafetyCertificateOutlined />} loading={checking} onClick={runCheck}>Check connection</Button>}
      </Space>

      {check && (
        <>
          <Alert type={check.success ? 'success' : 'error'} showIcon message={check.message} closable onClose={() => setCheck(null)} />
          {check.success && (
            <Table<AdAccount> size="small" rowKey="id" dataSource={check.accounts} pagination={{ pageSize: 10, hideOnSinglePage: true }}
              columns={[
                { title: 'Ad account', dataIndex: 'name' },
                { title: 'ID', dataIndex: 'id', render: (v) => `act_${v}` },
                { title: 'Currency', dataIndex: 'currency', width: 100 },
                { title: 'Status', dataIndex: 'status', width: 180, render: (s: number) => {
                  const [label, color] = ACCOUNT_STATUS[s] ?? [String(s), 'default'];
                  return <Tag color={color}>{label}</Tag>;
                } },
              ]} />
          )}
        </>
      )}

      <Modal title="Use access token" open={pasteOpen} okText="Save" confirmLoading={saving} okButtonProps={{ disabled: !token.trim() }}
        onOk={saveToken} onCancel={() => setPasteOpen(false)} destroyOnClose>
        <p className="breadcrumb-muted" style={{ marginTop: 0 }}>
          Business Manager → Business settings → System users → Generate new token. Choose this app, expiration <b>Never</b>,
          and permissions <code>ads_read</code>, <code>business_management</code>. Assign the ad accounts to the system user.
        </p>
        <Input.TextArea rows={4} value={token} onChange={(e) => setToken(e.target.value)} placeholder="EAA..." autoComplete="off" />
      </Modal>
    </Space>
  );
}
