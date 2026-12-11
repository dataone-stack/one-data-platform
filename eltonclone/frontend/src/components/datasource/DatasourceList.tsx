'use client';

import { AppstoreOutlined, CloseCircleOutlined, DisconnectOutlined, ExclamationCircleOutlined, PlusOutlined } from '@ant-design/icons';
import { Badge, Button, Input, Select, Space, Table, Tag } from 'antd';
import { useRouter } from 'next/navigation';
import { useCallback, useEffect, useState } from 'react';
import { api, qs } from '@/lib/api';
import type { Datasource, DatasourceType } from '@/lib/types';
import { StatusTag, TypeLabel, TypePickerModal, ago } from '../common';

type Stats = { all: number; needs_authorization: number; connections_failed: number; not_used: number };

export default function DatasourceList({ isDestination }: { isDestination: boolean }) {
  const router = useRouter();
  const base = isDestination ? '/app/destination' : '/app/datasource';
  const [rows, setRows] = useState<Datasource[]>([]);
  const [total, setTotal] = useState(0);
  const [stats, setStats] = useState<Stats | null>(null);
  const [types, setTypes] = useState<DatasourceType[]>([]);
  const [loading, setLoading] = useState(false);
  const [picker, setPicker] = useState(false);
  const [f, setF] = useState({ page: 1, page_size: 10, search: '', datasource_type_id: undefined as number | undefined,
    status: 'all', order_direction: 'descend' });

  const load = useCallback(async () => {
    setLoading(true);
    const flag = isDestination ? 1 : 0;
    try {
      const res = await api.page<Datasource[]>(`/datasource${qs({ is_destination: flag, ...f, order_by: 'changed_on' })}`);
      setRows(res.data);
      setTotal(res.pagination?.total ?? 0);
      setStats(await api.get<Stats>(`/datasource/stats?is_destination=${flag}`));
    } finally {
      setLoading(false);
    }
  }, [f, isDestination]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    api.get<{ datasource_types: DatasourceType[] }>(`/datasource/type?is_destination=${isDestination ? 1 : 0}&include_used_type_only=1`)
      .then((d) => setTypes(d.datasource_types));
  }, [isDestination]);

  const chips = [
    { key: 'all', label: 'All', icon: <AppstoreOutlined /> },
    ...(isDestination ? [] : [{ key: 'needs_authorization', label: 'Needs Authorization', icon: <ExclamationCircleOutlined /> }]),
    { key: 'connections_failed', label: 'Connections Failed', icon: <CloseCircleOutlined /> },
    { key: 'not_used', label: 'Not Used', icon: <DisconnectOutlined /> },
  ];
  const title = isDestination ? 'Destinations' : 'Data Sources';

  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <h1 className="page-title">{title}</h1>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setPicker(true)}>
          Create {isDestination ? 'destination' : 'data source'}
        </Button>
      </div>
      <div className="card">
        <Space wrap style={{ marginBottom: 16 }}>
          <span style={{ color: '#6b7280' }}>Status</span>
          {chips.map((c) => (
            <Tag.CheckableTag key={c.key} checked={f.status === c.key} onChange={() => setF({ ...f, status: c.key, page: 1 })}
              style={{ border: '1px solid #e5e7eb', padding: '2px 8px' }}>
              {c.icon} {c.label} {stats && c.key !== 'all' && stats[c.key as keyof Stats] ? <b>{stats[c.key as keyof Stats]}</b> : null}
            </Tag.CheckableTag>
          ))}
        </Space>
        <Space wrap>
          <Input.Search placeholder="Search by name or host..." allowClear style={{ width: 400 }}
            onSearch={(v) => setF({ ...f, search: v, page: 1 })} />
          <Select placeholder="All types" allowClear style={{ width: 260 }} value={f.datasource_type_id}
            onChange={(v) => setF({ ...f, datasource_type_id: v, page: 1 })}
            options={types.map((t) => ({ value: t.id, label: <TypeLabel image={t.image_source} name={t.name} /> }))} />
        </Space>
      </div>
      <div className="card">
        <Table<Datasource> rowKey="id" loading={loading} dataSource={rows}
          onRow={(r) => ({ onClick: () => router.push(`${base}/${r.id}`), style: { cursor: 'pointer' } })}
          onChange={(p, _f, s) => {
            const order = Array.isArray(s) ? s[0]?.order : s.order;
            setF({ ...f, page: p.current ?? 1, page_size: p.pageSize ?? 10, order_direction: order === 'ascend' ? 'ascend' : 'descend' });
          }}
          pagination={{ current: f.page, pageSize: f.page_size, total, showSizeChanger: true,
            showTotal: (t, r) => `${r[0]}-${r[1]} of ${t}` }}
          columns={[
            { title: 'Name', dataIndex: 'name', render: (n, r) => (
              <div><div style={{ fontWeight: 500 }}>{n}</div>
                {isDestination && r.datasource_host ? <div className="mono">{r.datasource_host}:{r.datasource_port}</div> : null}</div>) },
            { title: 'Type', render: (_, r) => <TypeLabel image={r.datasource_image_source} name={r.datasource_type_name} /> },
            ...(isDestination ? [] : [{ title: 'Status', render: (_: unknown, r: Datasource) =>
              <StatusTag status={r.is_authorized ? 'authorized' : 'needs_authorization'} /> }]),
            { title: 'Connections', align: 'right' as const, render: (_, r) => (
              <a onClick={(e) => { e.stopPropagation(); router.push(`/app/pipeline?${isDestination ? 'destination_id' : 'datasource_id'}=${r.id}`); }}>
                {r.failed_connection_count ? <Badge status="error" style={{ marginRight: 6 }} /> : null}{r.active_connection_count}
              </a>) },
            { title: 'Last updated', dataIndex: 'changed_on', sorter: true, sortOrder: f.order_direction as 'ascend' | 'descend',
              render: (v) => <span style={{ color: '#6b7280' }}>{ago(v)}</span> },
          ]}
        />
      </div>
      <TypePickerModal open={picker} isDestination={isDestination} onClose={() => setPicker(false)}
        onPick={(t) => router.push(`${base}/create?sourceTypeId=${t.id}`)} />
    </>
  );
}
