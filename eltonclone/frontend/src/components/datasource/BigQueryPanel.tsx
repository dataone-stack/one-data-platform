'use client';

import { CheckCircleFilled, CloseCircleFilled, ExclamationCircleFilled, SafetyCertificateOutlined } from '@ant-design/icons';
import { Alert, App, Button, Descriptions, List, Space, Tag } from 'antd';
import { useState } from 'react';
import { api } from '@/lib/api';
import type { Datasource } from '@/lib/types';

type Check = { name: string; ok: boolean; required: boolean; message: string };
type CheckResult = { success: boolean; message: string; checks: Check[]; datasets: string[] };

/** Configuration card body for BigQuery: key facts, default settings and a live permission check. */
export default function BigQueryPanel({ d }: { d: Datasource }) {
  const { message } = App.useApp();
  const [checking, setChecking] = useState(false);
  const [result, setResult] = useState<CheckResult | null>(null);
  const cfg = d.config ?? {};
  const defaults = d.default_config ?? {};
  const dash = (v: unknown) => (v ? String(v) : <span className="breadcrumb-muted">System generated</span>);

  const runCheck = async () => {
    setChecking(true);
    try {
      setResult(await api.post<CheckResult>(`/datasource/${d.id}/google/check`));
    } catch (e) {
      message.error((e as Error).message);
    } finally {
      setChecking(false);
    }
  };

  return (
    <Space direction="vertical" style={{ width: '100%' }}>
      <Descriptions column={2} layout="vertical" items={[
        { label: 'Project ID', children: d.project || '—' },
        { label: 'Service account', children: cfg.service_account_email ? String(cfg.service_account_email) : '—' },
        { label: 'JSON Credentials', children: '**********' },
        { label: 'Dataset location', children: defaults.location ? String(defaults.location) : 'US (default)' },
        { label: 'Destination dataset', children: dash(defaults.destination_dataset) },
      ]} />
      <Button icon={<SafetyCertificateOutlined />} loading={checking} onClick={runCheck}>Check connection</Button>

      {result && (
        <>
          <Alert type={result.success ? 'success' : 'error'} showIcon message={result.message} closable onClose={() => setResult(null)} />
          {result.checks.length > 0 && (
            <List size="small" bordered dataSource={result.checks} renderItem={(c) => (
              <List.Item>
                <Space align="start">
                  {c.ok ? <CheckCircleFilled style={{ color: '#16a34a' }} />
                    : c.required ? <CloseCircleFilled style={{ color: '#dc2626' }} /> : <ExclamationCircleFilled style={{ color: '#d97706' }} />}
                  <span><b>{c.name}</b>{!c.required && <span className="breadcrumb-muted"> (optional)</span>}
                    {!c.ok && <div className="breadcrumb-muted">{c.message}</div>}</span>
                </Space>
              </List.Item>
            )} />
          )}
          {result.success && (
            <Descriptions column={1} layout="vertical" items={[
              { label: `Datasets (${result.datasets.length})`, children: result.datasets.length
                ? <Space wrap>{result.datasets.map((x) => <Tag key={x}>{x}</Tag>)}</Space>
                : <span className="breadcrumb-muted">No datasets yet — they are created on the first run.</span> },
            ]} />
          )}
        </>
      )}
    </Space>
  );
}
