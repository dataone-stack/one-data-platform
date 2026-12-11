'use client';

import { ArrowLeftOutlined, BulbOutlined, CaretRightOutlined, CopyOutlined, DeleteOutlined, DownOutlined, EditOutlined, ReloadOutlined, StopOutlined, SyncOutlined } from '@ant-design/icons';
import { Alert, App, Button, DatePicker, Dropdown, Modal, Space, Spin, Switch, Table, Tabs, Tooltip, Typography } from 'antd';
import dayjs, { type Dayjs } from 'dayjs';
import { useRouter, useSearchParams } from 'next/navigation';
import { useCallback, useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { Pipeline, RunLog } from '@/lib/types';
import { StatusTag, TypeLabel, ago, fmtDate } from '../common';
import DagGraph from './DagGraph';
import PipelineForm from './PipelineForm';
import { scheduleText } from './PipelineList';

type RunTask = {
  task_id: string; status: string | null; rows: number | null; attempted_number: number;
  start_time: string | null; end_time: string | null; error_message: string | null; logs?: string[];
};
type Latest = {
  graph: { nodes: never[]; edges: never[] }; run_info_available: boolean; id?: number; status?: string; run_type?: string;
  start_time?: string; duration?: number | null; tasks?: RunTask[]; extra_data?: { error_message?: string };
};
const POLL_MS = 3000;

const dur = (s?: number | null) => (s == null ? '—' : s < 60 ? `${Math.round(s)}s` : `${Math.floor(s / 60)}m ${Math.round(s % 60)}s`);
const span = (a: string | null, b: string | null) => (a ? dur(((b ? new Date(b) : new Date()).getTime() - new Date(a).getTime()) / 1000) : '—');

/** Per-task status, row counts and log lines of one run. */
function RunTasks({ run }: { run: Latest }) {
  if (!run.tasks?.length) return null;
  return (<>
    {run.extra_data?.error_message && <Alert type="error" showIcon style={{ margin: '12px 0' }} message={run.extra_data.error_message} />}
    <Table<RunTask> size="small" rowKey="task_id" style={{ marginTop: 12 }} dataSource={run.tasks} pagination={false}
      expandable={{ rowExpandable: (t) => !!t.logs?.length, expandedRowRender: (t) => (
        <pre className="mono" style={{ margin: 0, whiteSpace: 'pre-wrap', maxHeight: 320, overflow: 'auto' }}>{t.logs!.join('\n')}</pre>) }}
      columns={[
        { title: 'Step', dataIndex: 'task_id' },
        { title: 'Status', dataIndex: 'status', width: 150, render: (s) => (s ? <StatusTag status={s} /> : <span className="breadcrumb-muted">Waiting</span>) },
        { title: 'Rows', dataIndex: 'rows', width: 110, render: (v) => (v == null ? '—' : v.toLocaleString()) },
        { title: 'Duration', width: 110, render: (_, t) => span(t.start_time, t.end_time) },
        { title: 'Error', dataIndex: 'error_message', render: (v) => v ?? '' },
      ]} />
  </>);
}

export default function PipelineDetail({ id }: { id: number }) {
  const router = useRouter();
  const sp = useSearchParams();
  const { message, modal } = App.useApp();
  const [p, setP] = useState<Pipeline | null>(null);
  const [latest, setLatest] = useState<Latest | null>(null);
  const [logs, setLogs] = useState<RunLog[]>([]);
  const [runGraph, setRunGraph] = useState<Latest | null>(null);
  const [reload, setReload] = useState<{ open: boolean; range?: [Dayjs, Dayjs] }>({ open: false });
  const [tab, setTab] = useState(sp.get('tab') ?? 'information');

  const load = useCallback(async () => {
    const [pp, lt, rl] = await Promise.all([
      api.get<Pipeline>(`/pipeline/${id}`),
      api.get<Latest>(`/pipeline/${id}/run-logs/latest`),
      api.get<{ run_logs: RunLog[] }>(`/pipeline/${id}/run-logs`),
    ]);
    setP(pp); setLatest(lt); setLogs(rl.run_logs);
  }, [id]);
  useEffect(() => { load().catch((e) => message.error(e.message)); }, [load, message]);

  // While a run is in progress, refresh status, steps and the run being viewed.
  const running = ['running', 'queued'].includes(p?.status ?? '') || ['running', 'queued'].includes(runGraph?.status ?? '');
  const viewedRun = runGraph?.id;
  useEffect(() => {
    if (!running) return;
    const t = setInterval(() => {
      load().catch(() => undefined);
      if (viewedRun) api.get<Latest>(`/pipeline/${id}/run-logs/${viewedRun}`).then(setRunGraph).catch(() => undefined);
    }, POLL_MS);
    return () => clearInterval(t);
  }, [running, viewedRun, id, load]);

  if (!p) return <Spin />;

  const runNow = (body: object, ok: string) => api.post(`/pipeline/${id}/run`, body)
    .then(() => { message.success(ok); setTab('steps'); return load(); })
    .catch((e) => {
      modal.error({ title: 'Cannot run yet', width: 560, content: (
        <ul style={{ paddingLeft: 18 }}>{(e as Error).message.replace(/^Cannot run yet: /, '').split('; ').map((m) => <li key={m}>{m}</li>)}</ul>) });
    });

  const act = async (fn: () => Promise<unknown>, ok: string) => {
    try { await fn(); message.success(ok); await load(); } catch (e) { message.error((e as Error).message); }
  };
  const failed = p.run_log_latest_info?.failed_tasks ?? [];

  return (
    <>
      <h1 className="page-title" style={{ marginBottom: 16, display: 'flex', alignItems: 'center', gap: 12 }}>
        <Button icon={<ArrowLeftOutlined />} onClick={() => router.push('/app/pipeline')}>Connections</Button>
        <span><a className="breadcrumb-muted" onClick={() => router.push('/app/pipeline')}>Connections / </a>{p.name}</span>
      </h1>
      {p.status === 'failed' && (
        <>
          <Alert type="error" style={{ marginBottom: 12 }} message="Connection failed" description={
            <ul style={{ margin: 0, paddingLeft: 18 }}>
              {failed.length ? failed.map((t) => <li key={t.task_id}><a>{t.task_id}</a>: {t.error_message}</li>)
                : <li>{p.run_log_latest_info?.error_message}</li>}
            </ul>} />
          <Alert type="info" icon={<BulbOutlined />} showIcon style={{ marginBottom: 12 }} message="Gợi ý khắc phục"
            description="Không tìm thấy cách khắc phục! Liên hệ đội data hoặc kiểm tra lại quyền truy cập của data source." />
        </>
      )}
      <div className="card" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <Space wrap>
          <Button type="primary" icon={<CaretRightOutlined />} loading={running} onClick={() => modal.confirm({
            title: 'Run this connection now?',
            content: `Data is extracted from ${p.source_name} and loaded into ${p.destination_name} (dataset ${String(p.destination_config?.destination_dataset ?? '')}).`,
            okText: 'Run', onOk: () => runNow({}, 'Run started'),
          })}>{p.status === 'running' ? 'Running' : p.status === 'queued' ? 'Queued' : 'Run'}</Button>
          <Button icon={<EditOutlined />} onClick={() => router.push(`/app/pipeline/${id}/edit`)}>Edit</Button>
          <Button icon={<ReloadOutlined />} onClick={() => setReload({ open: true })}>Partial Reload</Button>
          <Button icon={<SyncOutlined />} onClick={() => modal.confirm({
            title: 'Full reload?', content: 'All data will be reloaded from the first load date.',
            onOk: () => runNow({ mode: 'full_reload' }, 'Full reload started'),
          })}>Full Reload</Button>
          <Dropdown menu={{
            items: [
              { key: 'dup', icon: <CopyOutlined />, label: 'Duplicate' },
              { key: 'term', icon: <StopOutlined />, label: 'Terminate' },
              { key: 'del', icon: <DeleteOutlined />, label: 'Delete', danger: true },
            ],
            onClick: ({ key }) => {
              if (key === 'dup') router.push(`/app/pipeline/create?duplicate=${id}`);
              if (key === 'term') act(() => api.post(`/pipeline/${id}/terminate`), 'Terminated');
              if (key === 'del') modal.confirm({ title: `Delete ${p.name}?`, okText: 'Delete', okButtonProps: { danger: true },
                onOk: () => api.del(`/pipeline/${id}`).then(() => router.push('/app/pipeline')) });
            },
          }}><Button>More <DownOutlined /></Button></Dropdown>
        </Space>
        <Space size="large">
          <Tooltip title={p.schedule_time === 'on_demand' ? 'Choose a Sync frequency first (Edit)'
            : 'On: runs automatically on its schedule. Off: only when you press Run.'}>
            <Space>
              <span>Auto schedule</span>
              <Switch checked={p.schedule_enabled} disabled={!p.is_active || p.schedule_time === 'on_demand'}
                onChange={(on) => on ? modal.confirm({
                  title: 'Turn on the schedule?',
                  content: `${p.name} will then run automatically: ${scheduleText(p)}. The first run is at the next scheduled time, not now.`,
                  okText: 'Turn on',
                  onOk: () => act(() => api.post(`/pipeline/${id}/schedule`, { enabled: true }), 'Schedule on'),
                }) : act(() => api.post(`/pipeline/${id}/schedule`, { enabled: false }), 'Schedule off')} />
            </Space>
          </Tooltip>
          <Space>
            <span>Active</span>
            <Switch checked={p.is_active} onChange={() => act(() => api.post(`/pipeline/${id}/toggle`), p.is_active ? 'Disabled' : 'Enabled')} />
          </Space>
        </Space>
      </div>
      <div className="card">
        <Tabs activeKey={tab} onChange={(k) => { setTab(k); setRunGraph(null); }}
          tabBarExtraContent={<span className="mono">{dayjs().format('MMM D, YYYY • HH:mm')}</span>} items={[
          { key: 'information', label: 'Information', children: (
            <table className="info-table"><tbody>
              <tr><td>Connection</td><td><Space>
                <TypeLabel image={p.source_datasource.image} name={p.source_name} href={`/app/datasource/${p.source_datasource.id}`} /> →
                <TypeLabel image={p.destination_datasource.image} name={p.destination_name} href={`/app/destination/${p.destination_datasource.id}`} />
              </Space></td></tr>
              <tr><td>Status</td><td><StatusTag status={p.status} /></td></tr>
              <tr><td>Reference ID</td><td><Typography.Text copyable>{p.dag_id}</Typography.Text></td></tr>
              <tr><td>Last run</td><td>{ago(p.last_run)}</td></tr>
              <tr><td>Schedule</td><td>{scheduleText(p)}{p.schedule_time !== 'on_demand' && !p.schedule_enabled
                && <span className="breadcrumb-muted"> · off (runs only when you press Run)</span>}</td></tr>
              <tr><td>Next run</td><td>{p.next_run ? <>{ago(p.next_run)} <span className="breadcrumb-muted">({fmtDate(p.next_run)})</span></> : '—'}</td></tr>
              <tr><td>Owner</td><td>{p.owner ?? '—'}</td></tr>
              <tr><td>Created on</td><td>{fmtDate(p.created_at, 'MMMM D, YYYY')}</td></tr>
            </tbody></table>) },
          { key: 'steps', label: 'Steps', children: latest && (<>
            <Space style={{ marginBottom: 12 }}>
              <span>Last run</span>
              {latest.run_info_available ? (<>
                <StatusTag status={latest.status!} />
                <span>{fmtDate(latest.start_time, 'MMM D, HH:mm')} · {dur(latest.duration)}</span>
                <a onClick={() => setTab('runlogs')}>View run logs</a>
              </>) : <span className="breadcrumb-muted">Never run — showing planned steps</span>}
            </Space>
            <DagGraph graph={latest.graph} />
            <RunTasks run={latest} />
          </>) },
          { key: 'runlogs', label: 'Run logs', children: runGraph ? (<>
            <Button onClick={() => setRunGraph(null)} style={{ marginBottom: 12 }}>← Back to run logs</Button>
            <DagGraph graph={runGraph.graph} />
            <RunTasks run={runGraph} />
          </>) : (
            <Table<RunLog> rowKey="id" dataSource={logs} pagination={{ pageSize: 10 }} columns={[
              { title: '#', dataIndex: 'id' },
              { title: 'Start time', dataIndex: 'start_time', render: (v) => <div>{fmtDate(v, 'HH:mm:ss')}<div className="mono">{fmtDate(v, 'YYYY-MM-DD')}</div></div> },
              { title: 'Duration', dataIndex: 'duration', render: dur },
              { title: 'Run type', dataIndex: 'run_type', render: (v: string) => v.replace('_', ' ').replace(/^./, (c) => c.toUpperCase()) },
              { title: 'Status', dataIndex: 'status', render: (s) => <StatusTag status={s} /> },
              { title: '', render: (_, r) => <Button onClick={() => api.get<Latest>(`/pipeline/${id}/run-logs/${r.id}`).then(setRunGraph)}>View detail</Button> },
            ]} />) },
          { key: 'configuration', label: 'Configuration', children: <PipelineForm mode="view" id={id} /> },
        ]} />
      </div>
      <Modal open={reload.open} title="Partial reload" okText="Reload" onCancel={() => setReload({ open: false })}
        okButtonProps={{ disabled: !reload.range }}
        onOk={() => runNow({ mode: 'partial_reload', start_date: reload.range![0].format('YYYY-MM-DD'),
          end_date: reload.range![1].format('YYYY-MM-DD') }, 'Partial reload started').then(() => setReload({ open: false }))}>
        <p>Reload data in this date range:</p>
        <DatePicker.RangePicker value={reload.range} onChange={(v) => setReload({ open: true, range: v as [Dayjs, Dayjs] })} />
      </Modal>
    </>
  );
}
