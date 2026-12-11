'use client';

import { Background, Controls, ReactFlow, type Edge, type Node } from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { useMemo } from 'react';

type GNode = { id: string; type: string; data: { label: string; error_message?: string | null } };
type GEdge = { id: string; source: string; target: string; animated?: boolean };

const COLORS: Record<string, string> = {
  task_failed: '#dc2626', task_success: '#16a34a', task_running: '#E4572E', task_skipped: '#9ca3af', task_terminated: '#9ca3af', task_upstream_failed: '#d97706',
};

/** Lay out start -> tasks -> end in columns by longest path from start . */
export default function DagGraph({ graph }: { graph: { nodes: GNode[]; edges: GEdge[] } }) {
  const { nodes, edges } = useMemo(() => {
    const depth: Record<string, number> = { start: 0 };
    for (let i = 0; i < graph.nodes.length; i++) {
      for (const e of graph.edges) depth[e.target] = Math.max(depth[e.target] ?? 0, (depth[e.source] ?? 0) + 1);
    }
    const cols: Record<number, string[]> = {};
    graph.nodes.forEach((n) => (cols[depth[n.id] ?? 0] ??= []).push(n.id));
    const nodes: Node[] = graph.nodes.map((n) => {
      const col = depth[n.id] ?? 0;
      const row = cols[col].indexOf(n.id) - (cols[col].length - 1) / 2;
      const terminal = n.type === 'start' || n.type === 'end';
      const color = COLORS[n.type];
      return {
        id: n.id, position: { x: col * 300, y: row * 70 },
        data: { label: <span title={n.data.error_message ?? undefined}>{n.data.label}</span> },
        type: terminal ? (n.type === 'start' ? 'input' : 'output') : 'default',
        style: terminal
          ? { width: 70, borderRadius: 20, fontSize: 11, padding: 4 }
          : { width: 240, fontSize: 11, borderColor: color ?? '#d1d5db', borderWidth: color ? 2 : 1, textAlign: 'left' },
      };
    });
    const edges: Edge[] = graph.edges.map((e) => ({ id: e.id, source: e.source, target: e.target, animated: e.animated, type: 'smoothstep' }));
    return { nodes, edges };
  }, [graph]);

  return (
    <div style={{ height: 460, border: '1px solid #e5e7eb', borderRadius: 8 }}>
      <ReactFlow nodes={nodes} edges={edges} fitView nodesDraggable={false} nodesConnectable={false} proOptions={{ hideAttribution: true }}>
        <Background gap={16} />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
