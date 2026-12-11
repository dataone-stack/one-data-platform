'use client';

import { ArrowLeftOutlined } from '@ant-design/icons';
import { Alert, App, Button, Collapse, DatePicker, Divider, Form, Input, InputNumber, Modal, Radio, Select, Space, Spin, Steps, Switch, Tag } from 'antd';
import dayjs from 'dayjs';
import { useRouter } from 'next/navigation';
import { type KeyboardEvent, useEffect, useMemo, useState } from 'react';
import { api } from '@/lib/api';
import type { Datasource, DatasourceType, FormField, Pipeline } from '@/lib/types';
import { TypeLabel } from '../common';
import { SchemaField } from '../DynamicFields';
import RdbmsSource from './RdbmsSource';

type Option = { id: number; name: string; datasource_type_id: number; datasource_image_source: string };
type Mode = 'create' | 'edit' | 'duplicate' | 'view';

const LOAD_STRATEGY = [['merge', 'Merge'], ['overwrite', 'Overwrite'], ['append', 'Append']] as [string, string][];

/** Create / edit / duplicate / read-only view of a connection. */
export default function PipelineForm({ mode, id }: { mode: Mode; id?: number }) {
  const router = useRouter();
  const { message } = App.useApp();
  const [form] = Form.useForm();
  const [sources, setSources] = useState<Option[]>([]);
  const [destinations, setDestinations] = useState<Option[]>([]);
  const [srcType, setSrcType] = useState<DatasourceType | null>(null);
  const [dstType, setDstType] = useState<DatasourceType | null>(null);
  const [pair, setPair] = useState<{ src?: number; dst?: number }>({});
  const [wizard, setWizard] = useState({ open: mode === 'create', step: 0 });
  const [users, setUsers] = useState<{ id: number; email: string }[]>([]);
  const [schedules, setSchedules] = useState<{ label: string; value: string }[]>([]);
  const [examples, setExamples] = useState<string[]>([]);
  const [saving, setSaving] = useState(false);
  // Saved values for edit/view/duplicate; the Form is only mounted once these are in, via initialValues.
  const [loaded, setLoaded] = useState<Record<string, unknown> | null>(null);
  const readOnly = mode === 'view';

  useEffect(() => {
    api.get<Option[]>('/datasource?is_destination=0&return_as_filter=1').then(setSources);
    api.get<Option[]>('/datasource?is_destination=1&return_as_filter=1').then(setDestinations);
    api.get<{ users: { id: number; email: string }[] }>('/tenant/users').then((d) => setUsers(d.users));
    api.get<{ schedule_frequency_options: { label: string; value: string }[]; custom_examples: string[] }>('/tenant/schedule_frequency_options')
      .then((d) => { setSchedules(d.schedule_frequency_options); setExamples(d.custom_examples); });
    if (id) {
      api.get<Pipeline>(`/pipeline/${id}`).then((p) => {
        setPair({ src: p.source_datasource_id, dst: p.destination_datasource_id });
        const sc = { ...p.source_config } as Record<string, unknown>;
        if (sc.first_load_start_date) sc.first_load_start_date = dayjs(sc.first_load_start_date as string);
        setLoaded({
          ...p, name: mode === 'duplicate' ? `${p.name}_copy` : p.name, max_retry_attempts: p.extra_config.max_retry_attempts,
          source_config: sc, table_name: p.table_name ? p.table_name.split(',') : undefined,
        });
      });
    }
  }, [id, mode]);

  // Load full type definitions (forms + config schema) whenever the pair changes.
  useEffect(() => {
    const typeOf = (list: Option[], dsId?: number) => list.find((x) => x.id === dsId)?.datasource_type_id;
    const s = typeOf(sources, pair.src), d = typeOf(destinations, pair.dst);
    if (s) api.get<{ datasource_type: DatasourceType }>(`/datasource/type/${s}`).then((r) => setSrcType(r.datasource_type));
    if (d) api.get<{ datasource_type: DatasourceType }>(`/datasource/type/${d}`).then((r) => setDstType(r.datasource_type));
  }, [pair, sources, destinations]);

  // Real ad account list for authorized Facebook Ads sources; other account pickers stay free-text.
  const [accounts, setAccounts] = useState<{ options: { value: string; label: string }[]; error?: string; loading?: boolean } | null>(null);
  useEffect(() => {
    setAccounts(null);
    if (!pair.src) return;
    if (srcType?.code_name === 'facebook_ads') {
      setAccounts({ options: [], loading: true });
      api.get<{ id: string; name: string; currency: string; status: number }[]>(`/datasource/${pair.src}/facebook/ad-accounts`)
        .then((list) => setAccounts({ options: [...list]
          .sort((a, b) => Number(b.status === 1) - Number(a.status === 1) || a.name.localeCompare(b.name))
          .map((a) => ({ value: a.id, label: `${a.name} (${a.id}) · ${a.currency}${a.status === 1 ? '' : ' · inactive'}` })) }))
        .catch((e) => setAccounts({ options: [], error: (e as Error).message }));
    } else if (srcType?.code_name === 'tiktok_ads') {
      setAccounts({ options: [], loading: true });
      api.get<{ id: string; name: string }[]>(`/datasource/${pair.src}/tiktok_ads/advertisers`)
        .then((list) => setAccounts({ options: [...list].sort((a, b) => a.name.localeCompare(b.name))
          .map((a) => ({ value: a.id, label: `${a.name || a.id} (${a.id})` })) }))
        .catch((e) => setAccounts({ options: [], error: (e as Error).message }));
    }
  }, [srcType, pair.src]);
  const platform = srcType?.code_name === 'tiktok_ads' ? 'TikTok' : 'Facebook';

  // TikTok Ads GMV Max: stores (TikTok Shops) of the selected advertisers, loaded on demand.
  const [stores, setStores] = useState<{ options: { value: string; label: string }[]; note?: string; error?: string; loading?: boolean } | null>(null);
  const loadStores = () => {
    const ids: string[] = form.getFieldValue(['source_config', 'account_ids']) ?? [];
    if (!pair.src || !ids.length) { setStores({ options: [], error: 'Select advertisers first' }); return; }
    setStores({ options: stores?.options ?? [], loading: true });
    api.get<{ stores: { id: string; name: string; bc_id: string; advertisers: number }[]; failed_advertisers: number }>(
      `/datasource/${pair.src}/tiktok_ads/stores?advertiser_ids=${ids.join(',')}`)
      .then((r) => setStores({
        options: r.stores.map((x) => ({ value: x.id, label: `${x.name || x.id} (${x.id}${x.bc_id ? ` · BC ${x.bc_id}` : ''})` })),
        note: `${r.stores.length} store(s) found in ${ids.length} advertiser(s)` + (r.failed_advertisers ? `, ${r.failed_advertisers} advertiser(s) could not be read` : ''),
      }))
      .catch((e) => setStores({ options: [], error: (e as Error).message }));
  };
  const reportType = Form.useWatch(['source_config', 'report_type'], form);
  const savedStores: string[] = Form.useWatch(['source_config', 'gmv_max_stores'], form) ?? [];
  const selectedAccounts: string[] = Form.useWatch(['source_config', 'account_ids'], form) ?? [];

  // Pancake Chat: the pages the data source's Access Token can see (a page needs a page token to be loaded).
  const [pages, setPages] = useState<{ options: { value: string; label: string; disabled?: boolean }[]; error?: string; loading?: boolean } | null>(null);
  useEffect(() => {
    setPages(null);
    if (srcType?.code_name !== 'pancake' || !pair.src) return;
    setPages({ options: [], loading: true });
    api.get<{ id: string; name: string; platform: string; has_token: boolean }[]>(`/datasource/${pair.src}/pancake/pages`)
      .then((list) => setPages({ options: [...list]
        .sort((a, b) => Number(b.has_token) - Number(a.has_token) || a.name.localeCompare(b.name))
        .map((x) => ({ value: x.id, label: `${x.name || x.id} · ${x.platform || 'page'} (${x.id})${x.has_token ? '' : ' · not admin, cannot load'}` })) }))
      .catch((e) => setPages({ options: [], error: (e as Error).message }));
  }, [srcType, pair.src]);
  const selectedPages: string[] = Form.useWatch(['source_config', 'pancake_page_ids'], form) ?? [];

  const schema = srcType?.source_config_schema;
  const isApi = schema?.kind === 'api';
  const dstCode = dstType?.code_name ?? '';
  const scheduleTime = Form.useWatch('schedule_time', form);
  const configMode = Form.useWatch('pipeline_config_mode', form);

  const submit = async () => {
    const v = await form.validateFields();
    const sc = { ...(v.source_config ?? {}) };
    if (sc.first_load_start_date) sc.first_load_start_date = dayjs(sc.first_load_start_date).format('YYYY-MM-DD');
    const body = {
      ...v, source_datasource_id: pair.src, destination_datasource_id: pair.dst, source_config: sc,
      destination_config: v.destination_config ?? {}, tags: v.tags ?? [],
      table_name: Array.isArray(v.table_name) ? v.table_name.join(',') : v.table_name,
    };
    setSaving(true);
    try {
      const p = mode === 'edit' ? await api.put<Pipeline>(`/pipeline/${id}`, body) : await api.post<Pipeline>('/pipeline', body);
      message.success('Saved');
      router.push(`/app/pipeline/${p.id}`);
    } catch (e) {
      message.error((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const optionOf = (o: Option) => ({ value: o.id, label: <TypeLabel image={o.datasource_image_source} name={o.name} />, search: o.name });
  const wizardModal = (
    <Modal open={wizard.open} title="Create connection" footer={null} onCancel={() => router.push('/app/pipeline')} width={520} maskClosable={false}>
      <Steps size="small" current={wizard.step} items={[{ title: 'Source' }, { title: 'Destination' }]} style={{ margin: '12px 0 20px' }} />
      <Form layout="vertical">
        {wizard.step === 0 ? (
          <Form.Item label="Source"><Select showSearch placeholder="Select a source" value={pair.src} optionFilterProp="search"
            onChange={(v) => setPair({ ...pair, src: v })} options={sources.map(optionOf)} /></Form.Item>
        ) : (
          <Form.Item label="Destination"><Select showSearch placeholder="Select a destination" value={pair.dst} optionFilterProp="search"
            onChange={(v) => setPair({ ...pair, dst: v })} options={destinations.map(optionOf)} /></Form.Item>
        )}
      </Form>
      <Space style={{ display: 'flex', justifyContent: 'flex-end' }}>
        {wizard.step === 1 && <Button onClick={() => setWizard({ ...wizard, step: 0 })}>Back</Button>}
        <Button type="primary" disabled={wizard.step === 0 ? !pair.src : !pair.dst}
          onClick={() => setWizard(wizard.step === 0 ? { ...wizard, step: 1 } : { open: false, step: 1 })}>Next</Button>
      </Space>
    </Modal>
  );

  if (mode !== 'create' && (!srcType || !dstType || !loaded)) return <Spin />;
  if (mode === 'create' && wizard.open) return wizardModal;
  if (!srcType || !dstType || !schema) return <Spin />;

  const schemaDefaults = Object.fromEntries((schema.extra_fields ?? []).filter((f) => f.default !== undefined).map((f) => [f.key, f.default]));
  const defaults = {
    schedule_time: 'on_demand', max_retry_attempts: 1, pipeline_config_mode: 'advanced', load_strategy: 'merge',
    source_config: { first_load_start_date: dayjs().subtract(1, 'day'), backload_time_to_scan: 86400, ...schemaDefaults },
    destination_config: { create_destination_table: true, need_backup_table: true },
  };
  const initialValues = loaded ? {
    ...defaults, ...loaded,
    source_config: { ...defaults.source_config, ...(loaded.source_config as object) },
    destination_config: { ...defaults.destination_config, ...(loaded.destination_config as object) },
  } : defaults;

  const field = (f: FormField, prefix: string[] = ['source_config']) =>
    <SchemaField key={f.key} f={f} namePrefix={prefix} applyDefault={false} />;

  // Enter in a text box saves (as in a normal form); Ctrl/Cmd+S saves from anywhere, text areas included.
  // Enter is left alone in text areas (new line), selects and date pickers (it picks the option / date there).
  const onKeyDown = (e: KeyboardEvent) => {
    if (readOnly || saving) return;
    const t = e.target as HTMLElement;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
      e.preventDefault();
      submit().catch(() => undefined);
      return;
    }
    if (e.key !== 'Enter' || e.shiftKey || e.nativeEvent.isComposing) return;
    if (t.tagName !== 'INPUT' || t.closest('.ant-select, .ant-picker') || t.getAttribute('role') === 'combobox') return;
    e.preventDefault();
    submit().catch(() => undefined);
  };

  return (
    <div onKeyDown={onKeyDown}>
      {mode !== 'view' && (
        <h1 className="page-title" style={{ marginBottom: 16, display: 'flex', alignItems: 'center', gap: 12 }}>
          <Button icon={<ArrowLeftOutlined />} onClick={() => (mode === 'edit' ? router.push(`/app/pipeline/${id}`) : router.push('/app/pipeline'))}>
            {mode === 'edit' ? 'Back' : 'Connections'}</Button>
          <span><a className="breadcrumb-muted" onClick={() => router.push('/app/pipeline')}>Connections / </a>
            {mode === 'edit' ? 'Edit connection' : 'Create connection'}</span>
        </h1>
      )}
      <Form form={form} layout="vertical" disabled={readOnly} requiredMark initialValues={initialValues}>
        <div className="card">
          <Space style={{ marginBottom: 12 }}>
            <TypeLabel image={srcType.image_source} name={sources.find((s) => s.id === pair.src)?.name ?? ''} /> →
            <TypeLabel image={dstType.image_source} name={destinations.find((s) => s.id === pair.dst)?.name ?? ''} />
          </Space>
          <h3>General info</h3>
          <Form.Item name="name" label="Name" rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item name="description" label="Description"><Input.TextArea rows={3} /></Form.Item>
          <Form.Item name="tags" label="Tags"><Select mode="tags" placeholder="Add tags" /></Form.Item>
          <Form.Item name="owner_id" label="Owner"><Select allowClear placeholder="Select a person in charge" options={users.map((u) => ({ value: u.id, label: u.email }))} /></Form.Item>
          <Form.Item name="schedule_time" label="Sync frequency"><Select options={schedules} /></Form.Item>
          {scheduleTime === 'custom' && (<>
            <div style={{ marginBottom: 8 }}><b style={{ marginRight: 6 }}>Example</b>
              {examples.map((e) => <Tag key={e} style={{ cursor: 'pointer' }} onClick={() => !readOnly && form.setFieldValue('custom_schedule', e)}>{e}</Tag>)}
            </div>
            <Form.Item name="custom_schedule" label="Custom" rules={[{ required: true }]}><Input placeholder="every 4 hour from 6 to 22" /></Form.Item>
          </>)}
          <Form.Item name="max_retry_attempts" label="Max retry attempts"><InputNumber min={0} max={10} /></Form.Item>
        </div>

        <div className="card">
          <Collapse ghost defaultActiveKey={['s']} style={{ margin: '-12px -16px' }} items={[{ key: 's', label: <h3 style={{ margin: 0 }}>Source Config</h3>, forceRender: true, children: (<>
            {isApi && (schema.data_to_extract?.length ?? 0) > 0 && (
              <Form.Item name={['source_config', 'data_to_extract']} label="Select 1 or many type of data" rules={[{ required: true, message: 'Please select at least 1 type of data' }]}>
                <Select mode="multiple" placeholder="Select data to load" options={schema.data_to_extract!.map(([v, l]) => ({ value: v, label: l }))} />
              </Form.Item>
            )}
            {schema.account_picker && accounts && !accounts.error && !accounts.loading && accounts.options.length > 0 && !readOnly && (
              <Space size={4} style={{ marginBottom: 4 }}>
                <Button size="small" onClick={() => form.setFieldValue(['source_config', 'account_ids'], accounts.options.map((o) => o.value))}>
                  Select all ({accounts.options.length})</Button>
                <Button size="small" onClick={() => form.setFieldValue(['source_config', 'account_ids'], [])}>Clear</Button>
              </Space>
            )}
            {schema.account_picker && (
              <Form.Item name={['source_config', 'account_ids']}
                label={accounts && !accounts.error && !accounts.loading ? `Select Ads accounts (${selectedAccounts.length}/${accounts.options.length} selected)` : 'Select Ads accounts'}
                extra={accounts?.error ? <span style={{ color: '#dc2626' }}>{accounts.error}</span>
                  : accounts?.loading ? `Loading ad accounts from ${platform}…` : accounts ? undefined : 'Account list loads from the platform after authorizing'}>
                <Select mode={accounts && !accounts.error ? 'multiple' : 'tags'} loading={accounts?.loading} placeholder="Select ad accounts to load"
                  options={accounts?.options} optionFilterProp="label" allowClear maxTagCount="responsive" />
              </Form.Item>
            )}
            {schema.account_picker && <Form.Item name={['source_config', 'ignore_invalid_accounts']} label="Ignore invalid accounts" valuePropName="checked"><Switch /></Form.Item>}
            {schema.page_picker && pages && !pages.error && !pages.loading && pages.options.length > 0 && !readOnly && (
              <Space size={4} style={{ marginBottom: 4 }}>
                <Button size="small" onClick={() => form.setFieldValue(['source_config', 'pancake_page_ids'],
                  pages.options.filter((o) => !o.label.includes('cannot load')).map((o) => o.value))}>
                  Select all ({pages.options.filter((o) => !o.label.includes('cannot load')).length})</Button>
                <Button size="small" onClick={() => form.setFieldValue(['source_config', 'pancake_page_ids'], [])}>Clear</Button>
              </Space>
            )}
            {schema.page_picker && (
              <Form.Item name={['source_config', 'pancake_page_ids']} rules={[{ required: true, message: 'Select at least 1 page' }]}
                label={pages && !pages.error && !pages.loading ? `Select pages (${selectedPages.length}/${pages.options.length} selected)` : 'Select pages'}
                extra={pages?.error ? <span style={{ color: '#dc2626' }}>{pages.error}</span>
                  : pages?.loading ? 'Loading pages from Pancake…' : undefined}>
                <Select mode={pages && !pages.error ? 'multiple' : 'tags'} loading={pages?.loading} placeholder="Select pages to load"
                  options={pages?.options} optionFilterProp="label" allowClear maxTagCount="responsive" />
              </Form.Item>
            )}
            {srcType.code_name === 'rdbms_postgres' && <RdbmsSource dsId={pair.src} />}
            {schema.kind === 'rdbms' && srcType.code_name !== 'rdbms_postgres' && (schema.extra_fields ?? []).map((f) => f.key === 'table_name'
              ? <Form.Item key="t" name="table_name" label="Table name(s)" rules={[{ required: true }]}><Select mode="tags" placeholder="table1, table2" /></Form.Item>
              : field(f))}
            {schema.kind !== 'rdbms' && (schema.extra_fields ?? []).map((f) => field(f))}
            {srcType.code_name === 'tiktok_ads' && reportType === 'GMV_MAX' && (<>
              {!readOnly && <Button size="small" style={{ marginBottom: 4 }} loading={stores?.loading} onClick={loadStores}>
                Load stores of the selected advertisers</Button>}
              <Form.Item name={['source_config', 'gmv_max_stores']} label={`GMV Max stores (${savedStores.length} selected)`}
                extra={stores?.error ? <span style={{ color: '#dc2626' }}>{stores.error}</span>
                  : stores?.note ?? 'Empty = every store of each advertiser. Pick stores to read only those (much faster with many advertisers).'}>
                <Select mode={stores && !stores.error ? 'multiple' : 'tags'} placeholder="All stores" allowClear maxTagCount="responsive"
                  options={stores?.options} optionFilterProp="label" loading={stores?.loading} />
              </Form.Item>
            </>)}
            {schema.kind !== 'api' && srcType.code_name !== 'rdbms_postgres' && (<>
              <Form.Item name="load_strategy" label="Load strategy" rules={[{ required: true }]}>
                <Select options={LOAD_STRATEGY.map(([v, l]) => ({ value: v, label: l }))} />
              </Form.Item>
              <Form.Item name="key_fields" label="Key fields" extra="Comma separated, used to merge (upsert) rows"><Input placeholder="id" /></Form.Item>
            </>)}
            {isApi && (<>
              <Divider orientation="left" plain>First load</Divider>
              <Form.Item name={['source_config', 'first_load_start_date']} label="Load data since"><DatePicker /></Form.Item>
              <Divider orientation="left" plain>Incremental load</Divider>
              <Form.Item name={['source_config', 'backload_time_to_scan']} label="Time range to scan">
                <Select options={schema.time_ranges.map(([v, l]) => ({ value: v, label: l }))} />
              </Form.Item>
            </>)}
          </>) }]} />
        </div>

        {dstCode === 'google_bigquery' && (<>
          <div className="card">
            <h3 style={{ marginTop: 0 }}>Configuration mode</h3>
            <p style={{ color: '#4b5563' }}>In <b>Basic mode</b>, the default config of this destination is used (names are generated if not set). In <b>Advanced mode</b>, you set your own configs.</p>
            <Form.Item name="pipeline_config_mode"><Radio.Group options={[{ value: 'basic', label: 'Basic mode' }, { value: 'advanced', label: 'Advanced mode' }]} /></Form.Item>
          </div>
          {configMode !== 'basic' && (<>
            <div className="card">
              <h3 style={{ marginTop: 0 }}>BigQuery Config</h3>
              <Alert type="info" style={{ marginBottom: 16 }} message="Data is loaded straight into the destination dataset, one table per type of data (no staging)." />
              <Form.Item name={['destination_config', 'destination_dataset']} label="Destination dataset" rules={[{ required: true }]}
                extra="Created on the first run. Must be a new dataset, not one created by another tool."><Input /></Form.Item>
              {srcType.code_name === 'rdbms_postgres' ? (
                <Alert type="info" style={{ marginBottom: 16 }} message="Each source table is loaded into a table of the same name in the destination dataset." />
              ) : srcType.code_name === 'tiktok_ads' ? (
                <Form.Item name={['destination_config', 'destination_table']} label="Destination table"
                  extra="Basic report table (ads go to <table>_ad); empty = tiktok_ads. GMV Max reports load into tiktok_ads_<report>.">
                  <Input placeholder="tiktok_ads" /></Form.Item>
              ) : !srcType.ignore_destination_table_name_config && (
                <Form.Item name={['destination_config', 'destination_table']} label="Destination table"><Input /></Form.Item>
              )}
              <Form.Item name={['destination_config', 'ignore_partition']} label="Ignore Partition" valuePropName="checked"><Switch /></Form.Item>
            </div>
          </>)}
        </>)}
        {dstCode.startsWith('rdbms_') && (
          <div className="card">
            <h3 style={{ marginTop: 0 }}>{dstType.name} Config</h3>
            <Form.Item name={['destination_config', 'destination_catalog']} label="Schema"><Input placeholder="public" /></Form.Item>
            <Form.Item name={['destination_config', 'destination_table']} label="Destination table"><Input /></Form.Item>
            <Form.Item name={['destination_config', 'create_destination_table']} label="Create destination table" valuePropName="checked"><Switch /></Form.Item>
            <Form.Item name={['destination_config', 'need_backup_table']} label="Backup table before overwrite" valuePropName="checked"><Switch /></Form.Item>
          </div>
        )}
        {!readOnly && (
          // Stays at the bottom of the screen: no scrolling down to save.
          <div style={{ position: 'sticky', bottom: 0, zIndex: 10, display: 'flex', justifyContent: 'flex-end', alignItems: 'center',
            gap: 8, padding: '12px 16px', margin: '0 -16px 24px', background: '#F8F6F4',
            borderTop: '1px solid rgba(0,0,0,0.06)' }}>
            <span className="breadcrumb-muted" style={{ marginRight: 'auto', fontSize: 12 }}>Enter hoặc Ctrl+S để lưu</span>
            <Button onClick={() => (mode === 'create' ? setWizard({ open: true, step: 1 })
              : router.push(mode === 'edit' ? `/app/pipeline/${id}` : '/app/pipeline'))}>Back</Button>
            <Button type="primary" onClick={submit} loading={saving}>Save</Button>
          </div>
        )}
      </Form>
    </div>
  );
}
