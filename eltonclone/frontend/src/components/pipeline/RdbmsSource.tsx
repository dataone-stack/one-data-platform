'use client';

import { Alert, Form, Input, Select, Space, Tag } from 'antd';
import { useEffect, useState } from 'react';
import { api } from '@/lib/api';

type TableInfo = { name: string; kind: string; rows_estimate: number };
type Columns = { columns: { name: string; type: string; bigquery_type: string }[]; primary_key: string[]; auto_watermark: string | null };

const EXTRACT_MODES = [['full', 'Full'], ['incremental', 'Incremental']];
const LOAD_STRATEGIES = [
  ['merge', 'Merge — upsert rows by key (primary key or Key fields)'],
  ['overwrite', 'Overwrite — replace all rows of the table each run'],
  ['append', 'Append — only add rows'],
];

/** Source Config for a PostgreSQL source: schema / tables picked from the database itself. */
export default function RdbmsSource({ dsId }: { dsId?: number }) {
  const form = Form.useFormInstance();
  const catalog: string = Form.useWatch(['source_config', 'catalog'], form) ?? 'public';
  const tables: string[] = Form.useWatch('table_name', form) ?? [];
  const extractMode = Form.useWatch(['source_config', 'extract_mode'], form);
  const strategy = Form.useWatch('load_strategy', form);
  const [schemas, setSchemas] = useState<string[] | null>(null);
  const [list, setList] = useState<{ items: TableInfo[]; error?: string; loading?: boolean }>({ items: [] });
  const [info, setInfo] = useState<Record<string, Columns | string>>({});

  useEffect(() => {
    if (!dsId) return;
    api.get<string[]>(`/datasource/${dsId}/rdbms/schemas`).then(setSchemas).catch(() => setSchemas([]));
  }, [dsId]);
  useEffect(() => {
    if (!dsId) return;
    setList({ items: [], loading: true });
    api.get<TableInfo[]>(`/datasource/${dsId}/rdbms/tables?schema=${encodeURIComponent(catalog)}`)
      .then((items) => setList({ items })).catch((e) => setList({ items: [], error: (e as Error).message }));
  }, [dsId, catalog]);
  // Key and incremental column of each selected table, so the choices below can be checked at a glance.
  useEffect(() => {
    if (!dsId) return;
    for (const t of tables) {
      const k = `${catalog}.${t}`;
      if (info[k]) continue;
      api.get<Columns>(`/datasource/${dsId}/rdbms/columns?schema=${encodeURIComponent(catalog)}&table=${encodeURIComponent(t)}`)
        .then((c) => setInfo((m) => ({ ...m, [k]: c }))).catch((e) => setInfo((m) => ({ ...m, [k]: (e as Error).message })));
    }
  }, [dsId, catalog, tables, info]);

  const fmt = (n: number) => n.toLocaleString('en-US');
  return (<>
    <Form.Item name={['source_config', 'catalog']} label="Catalog (schema)">
      <Select showSearch options={(schemas ?? ['public']).map((s) => ({ value: s, label: s }))} loading={schemas === null} />
    </Form.Item>
    <Form.Item name="table_name" label="Table name(s)" rules={[{ required: true, message: 'Select at least one table' }]}
      extra={list.error ? <span style={{ color: '#dc2626' }}>{list.error}</span> : list.loading ? 'Loading tables from the database…' : undefined}>
      <Select mode={list.error ? 'tags' : 'multiple'} placeholder="Select tables" loading={list.loading} allowClear optionFilterProp="label"
        options={list.items.map((t) => ({ value: t.name, label: `${t.name}${t.kind === 'table' ? '' : ` (${t.kind})`} · ~${fmt(t.rows_estimate)} rows` }))} />
    </Form.Item>
    <Form.Item name={['source_config', 'extract_mode']} label="Extract mode" rules={[{ required: true }]}
      extra={extractMode === 'incremental' ? 'Each run reads only rows whose Max field is at or past the last value loaded.' : 'Each run reads the whole table.'}>
      <Select options={EXTRACT_MODES.map(([v, l]) => ({ value: v, label: l }))} />
    </Form.Item>
    <Form.Item name="load_strategy" label="Load strategy" rules={[{ required: true }]}>
      <Select options={LOAD_STRATEGIES.map(([v, l]) => ({ value: v, label: l }))} />
    </Form.Item>
    {extractMode === 'incremental' && strategy === 'overwrite' && (
      <Alert type="error" showIcon style={{ marginBottom: 16 }} message="Incremental + Overwrite would keep only the rows changed since the last run: use Merge or Append." />
    )}
    <Form.Item name="key_fields" label="Key field(s)" extra="Comma separated. Empty = the table's primary key. Used by Merge.">
      <Input placeholder="Auto (primary key)" />
    </Form.Item>
    {extractMode === 'incremental' && (
      <Form.Item name="max_fields" label="Max field(s)" extra="Column that grows when a row changes. Empty = auto (updated_at, modified_at, write_date…).">
        <Input placeholder="Auto" />
      </Form.Item>
    )}
    <Form.Item name={['source_config', 'additional_where_clause']} label="Additional where clause"
      extra="Optional SQL condition added to every query, e.g. status <> 'draft'. The connection is read-only.">
      <Input.TextArea rows={2} placeholder="deleted_at IS NULL" />
    </Form.Item>
    {tables.length > 0 && (
      <Space direction="vertical" size={4} style={{ marginBottom: 16 }}>
        {tables.map((t) => {
          const c = info[`${catalog}.${t}`];
          if (!c) return <span key={t} className="breadcrumb-muted">{t}: checking…</span>;
          if (typeof c === 'string') return <span key={t} style={{ color: '#dc2626' }}>{t}: {c}</span>;
          const noKey = strategy === 'merge' && !c.primary_key.length && !form.getFieldValue('key_fields');
          const noWm = extractMode === 'incremental' && !c.auto_watermark && !form.getFieldValue('max_fields');
          return (
            <Space key={t} wrap size={4}>
              <b>{t}</b><span className="breadcrumb-muted">{c.columns.length} columns</span>
              <Tag color={noKey ? 'error' : 'default'}>key: {c.primary_key.join(', ') || 'none'}</Tag>
              {extractMode === 'incremental' && <Tag color={noWm ? 'error' : 'default'}>incremental: {c.auto_watermark ?? 'none found'}</Tag>}
              {noKey && <span style={{ color: '#dc2626' }}>no primary key: set Key field(s) or use Overwrite/Append</span>}
            </Space>
          );
        })}
      </Space>
    )}
  </>);
}
