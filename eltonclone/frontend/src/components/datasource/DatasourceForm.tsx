'use client';

import { Alert, App, Button, Collapse, Form, Input, Space, Spin } from 'antd';
import { useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { Datasource, DatasourceType } from '@/lib/types';
import { TypeLabel } from '../common';
import { DynamicFields } from '../DynamicFields';

const BQ_LOCATIONS: [string, string][] = [
  ['US', 'US (multi-region)'], ['EU', 'EU (multi-region)'], ['asia-southeast1', 'Singapore (asia-southeast1)'],
  ['asia-southeast2', 'Jakarta (asia-southeast2)'], ['asia-east1', 'Taiwan (asia-east1)'], ['asia-northeast1', 'Tokyo (asia-northeast1)'],
];

const DEFAULT_SETTINGS_FIELDS = {
  google_bigquery: [
    { key: 'destination_dataset', label: 'Destination dataset', type: 'text' as const },
    {
      key: 'location', label: 'Dataset location', type: 'select' as const,
      help: 'Where new datasets are created. Existing datasets keep their own location.',
      options: BQ_LOCATIONS,
    },
  ],
};

/** Create (typeId given) or edit (id given) a data source / destination. */
export default function DatasourceForm({ isDestination, typeId, id }: { isDestination: boolean; typeId?: number; id?: number }) {
  const router = useRouter();
  const { message } = App.useApp();
  const [form] = Form.useForm();
  const [type, setType] = useState<DatasourceType | null>(null);
  const [existing, setExisting] = useState<Datasource | null>(null);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const base = isDestination ? '/app/destination' : '/app/datasource';
  const what = isDestination ? 'destination' : 'data source';

  useEffect(() => {
    (async () => {
      if (id) {
        const d = (await api.get<{ datasource: Datasource }>(`/datasource/${id}`)).datasource;
        setExisting(d);
        setType(d.datasource_type!);
        form.setFieldsValue({ name: d.name, description: d.description, config: d.config, default_config: d.default_config });
      } else if (typeId) {
        setType((await api.get<{ datasource_type: DatasourceType }>(`/datasource/type/${typeId}`)).datasource_type);
      }
    })().catch((e) => message.error(e.message));
  }, [id, typeId, form, message]);

  if (!type) return <Spin />;
  const fields = (isDestination ? type.destination_form : type.source_form) ?? [];
  const defaultFields = DEFAULT_SETTINGS_FIELDS[type.code_name as keyof typeof DEFAULT_SETTINGS_FIELDS];

  const submit = async () => {
    const v = await form.validateFields();
    setSaving(true);
    try {
      const body = { ...v, config: v.config ?? {}, is_destination: isDestination, datasource_type_id: type.id };
      const d = existing
        ? (await api.put<{ datasource: Datasource }>(`/datasource/${existing.id}`, body)).datasource
        : (await api.post<{ datasource: Datasource }>('/datasource', body)).datasource;
      message.success(existing ? 'Saved' : `${type.name} ${what} created`);
      router.push(`${base}/${d.id}`);
    } catch (e) {
      message.error((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const test = async () => {
    const v = form.getFieldsValue();
    setTesting(true);
    try {
      const r = await api.post<{ success: boolean; message: string }>('/datasource/test-connection',
        { datasource_type_id: type.id, config: v.config ?? {}, datasource_id: existing?.id });
      if (r.success) message.success(r.message);
      else message.error(r.message);
    } finally {
      setTesting(false);
    }
  };

  return (
    <div>
      <h1 className="page-title" style={{ marginBottom: 20 }}>
        <span className="breadcrumb-muted">{isDestination ? 'Destinations' : 'Data Sources'} / </span>
        {existing ? <>{existing.name} <span className="breadcrumb-muted">/ Edit</span></> : `Create ${what}`}
      </h1>
      <Form form={form} layout="vertical" requiredMark>
        <div className="card">
          <h3 style={{ marginTop: 0 }}>General information</h3>
          <Form.Item label="Type">
            <div style={{ background: '#f1f5f9', padding: '8px 12px', borderRadius: 6 }}>
              <TypeLabel image={type.image_source} name={type.name} />
            </div>
          </Form.Item>
          <Form.Item name="name" label="Name"><Input /></Form.Item>
          <Form.Item name="description" label="Description"><Input.TextArea rows={3} /></Form.Item>
        </div>
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Configuration</h3>
          {type.code_name === 'google_bigquery' && (
            <Alert type="info" showIcon style={{ marginBottom: 16 }} message="Service account key"
              description={<>GCP Console → IAM &amp; Admin → Service Accounts → create one with roles <b>BigQuery Data Editor</b> and{' '}
                <b>BigQuery Job User</b> → Keys → Add key → JSON. Paste the whole file below.
                Project ID defaults to the key&apos;s project.</>} />
          )}
          <DynamicFields fields={fields} namePrefix={['config']} />
          {defaultFields && isDestination && (
            <Collapse style={{ marginBottom: 16 }} items={[{
              key: 'd', label: 'Default settings', forceRender: true,
              children: (<>
                <Alert type="info" style={{ marginBottom: 12 }} message="These settings serve as the default configurations for new connections in Basic mode. Leave empty to let the system generate names." />
                <DynamicFields fields={defaultFields} namePrefix={['default_config']} />
              </>),
            }]} />
          )}
          {type.auth_kind === 'oauth' && (
            <Alert type="info" showIcon message={existing
              ? `This ${what} is connected through ${type.oauth_provider}. Use Authorize / Re-authorize on the ${what} page to refresh access.`
              : `You'll authorize this ${what} with ${type.oauth_provider} after you create it.`} />
          )}
          {type.can_test_connection && <Button onClick={test} loading={testing}>Test connection</Button>}
        </div>
        <Space style={{ display: 'flex', justifyContent: 'flex-end' }}>
          <Button onClick={() => router.back()}>Cancel</Button>
          <Button type="primary" onClick={submit} loading={saving}>{existing ? 'Save' : `Create ${what}`}</Button>
        </Space>
      </Form>
    </div>
  );
}
