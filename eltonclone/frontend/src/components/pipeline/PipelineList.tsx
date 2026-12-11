'use client';

import {
  CaretRightOutlined, CopyOutlined, DeleteOutlined, EditOutlined, EyeOutlined, MoreOutlined, PauseCircleOutlined,
  PlayCircleOutlined, PlusOutlined, SettingOutlined,
} from '@ant-design/icons';
import { App, Button, Checkbox, Dropdown, Input, Popover, Select, Space, Table, Tag, Tooltip } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { useRouter, useSearchParams } from 'next/navigation';
import { useCallback, useEffect, useState } from 'react';
import { api, qs } from '@/lib/api';
import type { Pipeline } from '@/lib/types';
import { STATUS, StatusTag, TypeLabel, ago } from '../common';

type ListData = {
  pipelines: Pipeline[]; total: number;
  pipeline_statuses_stats: Record<string, number>;
  data_sources_filter: { data_source_id: number; data_source_name: string }[];
  pipeline_owners: { id: number; email: string }[];
};
const CHIPS = ['failed', 'queued', 'running', 'success', 'skipped', 'initial', 'ready', 'terminated', 'disabled'];
const OPTIONAL_COLS = ['Tags', 'Source', 'Destination', 'Status', 'Schedule'];

export function scheduleText(p: Pipeline) {
  if (p.schedule_time === 'custom') return p.custom_schedule;
  if (p.schedule_time === 'on_demand') return 'On demand';
  return ({ '@hourly': 'every 1 hour', '@daily': 'every day', '@weekly': 'every week', '@monthly': 'every month', '@yearly': 'every year' } as Record<string, string>)[p.schedule_time]
    ?? p.schedule_time.replace('{minute_interval} 6-22/', 'every ').replace(' * * *', ' hours from 6 to 22');
}

export default function PipelineList() {
  const router = useRouter();
  const sp = useSearchParams();
  const [data, setData] = useState<ListData | null>(null);
  const [destinations, setDestinations] = useState<{ id: number; name: string }[]>([]);
  const [loading, setLoading] = useState(false);
  const [cols, setCols] = useState(OPTIONAL_COLS);
  const [f, setF] = useState({
    page: 0, limit: 20, search: '', reference_id: '', status: undefined as string | undefined, owner_id: undefined as number | undefined,
    datasource_id: sp.get('datasource_id') ? Number(sp.get('datasource_id')) : undefined,
    destination_id: sp.get('destination_id') ? Number(sp.get('destination_id')) : undefined,
  });

  const load = useCallback(() => {
    setLoading(true);
    api.get<ListData>(`/pipeline${qs(f)}`).then(setData).finally(() => setLoading(false));
  }, [f]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => { api.get<{ id: number; name: string }[]>('/datasource?is_destination=1&return_as_filter=1').then(setDestinations); }, []);

  const { message, modal } = App.useApp();
  const act = async (fn: () => Promise<unknown>, ok: string) => {
    try { await fn(); message.success(ok); load(); } catch (e) { message.error((e as Error).message); }
  };
  const run = (p: Pipeline) => modal.confirm({
    title: `Run ${p.name}?`, content: 'Start a run now with the current settings.', okText: 'Run',
    onOk: () => api.post(`/pipeline/${p.id}/run`, {}).then(() => { message.success('Run started'); load(); }).catch((e) => {
      modal.error({ title: 'Cannot run yet', width: 560, content: (
        <ul style={{ paddingLeft: 18 }}>{(e as Error).message.replace(/^Cannot run yet: /, '').split('; ').map((m) => <li key={m}>{m}</li>)}</ul>) });
    }),
  });
  const actions = (p: Pipeline) => (
    <Space size={2} className="row-actions" onClick={(e) => e.stopPropagation()}>
      <Tooltip title="Edit"><Button type="text" size="small" icon={<EditOutlined />} onClick={() => router.push(`/app/pipeline/${p.id}/edit`)} /></Tooltip>
      <Tooltip title={p.status === 'running' ? 'Running' : p.status === 'queued' ? 'Queued' : 'Run'}>
        <Button type="text" size="small" icon={<CaretRightOutlined />} disabled={['running', 'queued'].includes(p.status)} onClick={() => run(p)} />
      </Tooltip>
      <Tooltip title="Duplicate"><Button type="text" size="small" icon={<CopyOutlined />} onClick={() => router.push(`/app/pipeline/create?duplicate=${p.id}`)} /></Tooltip>
      <Dropdown trigger={['click']} menu={{
        items: [
          { key: 'view', icon: <EyeOutlined />, label: 'View details' },
          { key: 'toggle', icon: p.is_active ? <PauseCircleOutlined /> : <PlayCircleOutlined />, label: p.is_active ? 'Disable' : 'Enable' },
          { type: 'divider' },
          { key: 'del', icon: <DeleteOutlined />, label: 'Delete', danger: true },
        ],
        onClick: ({ key }) => {
          if (key === 'view') router.push(`/app/pipeline/${p.id}`);
          if (key === 'toggle') act(() => api.post(`/pipeline/${p.id}/toggle`), p.is_active ? 'Disabled' : 'Enabled');
          if (key === 'del') modal.confirm({ title: `Delete ${p.name}?`, content: 'Data already loaded into the destination is kept.',
            okText: 'Delete', okButtonProps: { danger: true }, onOk: () => act(() => api.del(`/pipeline/${p.id}`), 'Deleted') });
        },
      }}><Button type="text" size="small" icon={<MoreOutlined />} /></Dropdown>
    </Space>
  );

  const stats = data?.pipeline_statuses_stats ?? {};
  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <h1 className="page-title">Connections</h1>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => router.push('/app/pipeline/create')}>Create connection</Button>
      </div>
      <div className="card">
        <Space wrap style={{ marginBottom: 16 }}>
          <span style={{ color: '#6b7280' }}>Status</span>
          {CHIPS.map((s) => (
            <Tag.CheckableTag key={s} checked={f.status === s} onChange={(c) => setF({ ...f, status: c ? s : undefined, page: 0 })}
              style={{ border: '1px solid #e5e7eb', padding: '2px 8px' }}>
              {STATUS[s].icon} {STATUS[s].label} {stats[`${s}_pipelines`] ? <b>{stats[`${s}_pipelines`]}</b> : null}
            </Tag.CheckableTag>
          ))}
        </Space>
        <Space wrap>
          <Input.Search placeholder="Search connections..." allowClear style={{ width: 240 }} onSearch={(v) => setF({ ...f, search: v, page: 0 })} />
          <Select placeholder="Source" allowClear showSearch optionFilterProp="label" style={{ width: 160 }} value={f.datasource_id}
            onChange={(v) => setF({ ...f, datasource_id: v, page: 0 })}
            options={data?.data_sources_filter.map((d) => ({ value: d.data_source_id, label: d.data_source_name }))} />
          <Select placeholder="Destination" allowClear style={{ width: 160 }} value={f.destination_id}
            onChange={(v) => setF({ ...f, destination_id: v, page: 0 })} options={destinations.map((d) => ({ value: d.id, label: d.name }))} />
          <Select placeholder="Owners" allowClear style={{ width: 160 }} onChange={(v) => setF({ ...f, owner_id: v, page: 0 })}
            options={data?.pipeline_owners.map((o) => ({ value: o.id, label: o.email }))} />
          <Input.Search placeholder="Reference ID..." allowClear style={{ width: 180 }} onSearch={(v) => setF({ ...f, reference_id: v, page: 0 })} />
          <Popover trigger="click" placement="bottomRight" title="Visible columns"
            content={<Checkbox.Group style={{ display: 'grid', gap: 6 }} value={cols} onChange={(v) => setCols(v as string[])} options={OPTIONAL_COLS} />}>
            <Button icon={<SettingOutlined />}>Columns</Button>
          </Popover>
        </Space>
      </div>
      <div className="card">
        <Table<Pipeline> rowKey="id" loading={loading} dataSource={data?.pipelines}
          pagination={{ current: f.page + 1, pageSize: f.limit, total: data?.total, showSizeChanger: true,
            showTotal: (t, r) => `${r[0]}-${r[1]} of ${t}`, onChange: (p, s) => setF({ ...f, page: p - 1, limit: s }) }}
          columns={([
            { title: 'Name', width: 420, render: (_, p) => (
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                <a onClick={() => router.push(`/app/pipeline/${p.id}`)}>{p.name}</a>
                {actions(p)}
              </div>) },
            { title: 'Tags', key: 'Tags', render: (_, p) => p.tags.map((t) => <Tag key={t}>{t}</Tag>) },
            { title: 'Source', key: 'Source', render: (_, p) => <TypeLabel image={p.source_datasource.image} name={p.source_name} href={`/app/datasource/${p.source_datasource.id}`} /> },
            { title: 'Destination', key: 'Destination', render: (_, p) => <TypeLabel image={p.destination_datasource.image} name={p.destination_name} href={`/app/destination/${p.destination_datasource.id}`} /> },
            { title: 'Status', key: 'Status', render: (_, p) => (
              <div><StatusTag status={p.status} /><div className="mono">{p.last_run ? ago(p.last_run) : ''}</div></div>) },
            { title: 'Schedule', key: 'Schedule', render: (_, p) => (
              <div>{scheduleText(p)}<div className="mono">{p.next_run ? `Next ${ago(p.next_run)}`
                : p.schedule_time !== 'on_demand' && !p.schedule_enabled ? 'Schedule off' : ''}</div></div>) },
          ] as ColumnsType<Pipeline>).filter((c) => !c.key || cols.includes(c.key as string))}
        />
      </div>
    </>
  );
}
