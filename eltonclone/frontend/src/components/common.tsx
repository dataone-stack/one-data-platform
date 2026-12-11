'use client';

import {
  CheckCircleOutlined, ClockCircleOutlined, CloseCircleOutlined, ExclamationCircleOutlined,
  MinusCircleOutlined, PauseCircleOutlined, StopOutlined, SyncOutlined,
} from '@ant-design/icons';
import { Input, Modal, Tag } from 'antd';
import dayjs from 'dayjs';
import relativeTime from 'dayjs/plugin/relativeTime';
import { useEffect, useMemo, useState } from 'react';
import { api } from '@/lib/api';
import type { DatasourceType } from '@/lib/types';

dayjs.extend(relativeTime);

export const STATUS: Record<string, { color: string; icon: React.ReactNode; label: string }> = {
  failed: { color: 'error', icon: <CloseCircleOutlined />, label: 'Failed' },
  queued: { color: 'blue', icon: <ClockCircleOutlined />, label: 'Queued' },
  running: { color: 'processing', icon: <SyncOutlined spin />, label: 'Running' },
  success: { color: 'success', icon: <CheckCircleOutlined />, label: 'Success' },
  skipped: { color: 'default', icon: <MinusCircleOutlined />, label: 'Skipped' },
  initial: { color: 'default', icon: <ClockCircleOutlined />, label: 'Initial' },
  ready: { color: 'cyan', icon: <CheckCircleOutlined />, label: 'Ready' },
  terminated: { color: 'default', icon: <StopOutlined />, label: 'Terminated' },
  upstream_failed: { color: 'warning', icon: <StopOutlined />, label: 'Upstream failed' },
  disabled: { color: 'default', icon: <PauseCircleOutlined />, label: 'Disabled' },
  active: { color: 'success', icon: <CheckCircleOutlined />, label: 'Active' },
  authorized: { color: 'success', icon: <CheckCircleOutlined />, label: 'Authorized' },
  needs_authorization: { color: 'warning', icon: <ExclamationCircleOutlined />, label: 'Needs Authorization' },
};

export function StatusTag({ status }: { status: string }) {
  const s = STATUS[status] ?? { color: 'default', icon: null, label: status };
  return <Tag color={s.color} icon={s.icon} style={{ fontWeight: 500 }}>{s.label}</Tag>;
}

export function TypeLabel({ image, name, href }: { image?: string; name: string; href?: string }) {
  const body = (
    <span className="type-cell">
      {image ? <img src={image} alt="" /> : null}
      <span>{name}</span>
    </span>
  );
  return href ? <a href={href}>{body}</a> : body;
}

export const ago = (s?: string | null) => (s ? dayjs(s).fromNow() : '—');
export const fmtDate = (s?: string | null, f = 'MMM D, YYYY') => (s ? dayjs(s).format(f) : '—');

/** "Choose a data source type" modal: searchable grid of connector cards. */
export function TypePickerModal({ open, isDestination, onClose, onPick }: {
  open: boolean; isDestination: boolean; onClose: () => void; onPick: (t: DatasourceType) => void;
}) {
  const [types, setTypes] = useState<DatasourceType[]>([]);
  const [q, setQ] = useState('');
  useEffect(() => {
    if (open) api.get<{ datasource_types: DatasourceType[] }>(`/datasource/type?is_destination=${isDestination ? 1 : 0}`).then((d) => setTypes(d.datasource_types));
  }, [open, isDestination]);
  const shown = useMemo(() => types.filter((t) => t.name.toLowerCase().includes(q.toLowerCase())), [types, q]);
  const what = isDestination ? 'destination' : 'data source';
  return (
    <Modal open={open} onCancel={onClose} footer={null} width={980}
      title={<div><div>Choose a {what} type</div><div style={{ fontWeight: 400, color: '#6b7280', fontSize: 14, marginTop: 4 }}>The type can&apos;t be changed after the {what} is created.</div></div>}>
      <Input.Search placeholder="Search by name" allowClear value={q} onChange={(e) => setQ(e.target.value)} style={{ marginBottom: 16 }} />
      <div className="type-grid">
        {shown.map((t) => (
          <div key={t.id} className="type-card" onClick={() => onPick(t)}>
            <img src={t.image_source} alt="" />
            <span>{t.name}</span>
          </div>
        ))}
      </div>
    </Modal>
  );
}
