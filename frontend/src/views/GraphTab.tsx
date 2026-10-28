import { englishText } from '../i18n/translate'
import { useEffect, useMemo, useState } from 'react'
import { Background, Controls, MarkerType, ReactFlow, type Edge, type Node } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { api, DOC_LABEL, RULE_LABEL } from '../api'
import { Card } from '../ui'

const COL: Record<string, number> = { entity: 0, document: 260, claim: 560, transaction: 560, finding: 900, hypothesis: 1220 }
const STATUS_COLOR: Record<string, string> = {
  consistent: '#10b981', explained: '#0ea5e9', contradicted: '#e11d48', insufficient_evidence: '#f59e0b',
  supported: '#10b981', refuted: '#94a3b8', unresolved: '#f59e0b',
}
const EDGE_COLOR: Record<string, string> = { supports: '#10b981', contradicts: '#e11d48', explains: '#0ea5e9' }

export default function GraphTab({ id }: { id: string }) {
  const [g, setG] = useState<{ nodes: any[]; edges: any[] } | null>(null)
  const [full, setFull] = useState(false)
  const [sel, setSel] = useState<any>(null)
  useEffect(() => { api.graph(id).then(setG) }, [id])

  const { nodes, edges } = useMemo(() => {
    if (!g) return { nodes: [] as Node[], edges: [] as Edge[] }
    // focused view: findings that are not consistent, plus everything they touch
    const keep = new Set<string>()
    if (full) g.nodes.forEach(n => keep.add(n.id))
    else {
      const focus = g.nodes.filter(n => n.type === 'finding' && n.status !== 'consistent').map(n => n.id)
      focus.forEach(f => keep.add(f))
      for (let i = 0; i < 3; i++) {
        g.edges.forEach(e => { if (keep.has(e.source) || keep.has(e.target)) { keep.add(e.source); keep.add(e.target) } })
      }
      if (focus.length === 0) g.nodes.filter(n => n.type !== 'claim' || true).forEach(n => keep.add(n.id))
    }
    const rows: Record<string, number> = {}
    const ns: Node[] = g.nodes.filter(n => keep.has(n.id)).map(n => {
      const col = COL[n.type] ?? 0
      const y = (rows[n.type] = (rows[n.type] ?? -1) + 1) * 64
      const color = STATUS_COLOR[n.status] ?? (n.state === 'hypothetical' ? '#d97706' : '#64748b')
      let label = n.label
      if (n.type === 'document') label = DOC_LABEL[n.label] ?? n.label
      if (n.type === 'finding') label = `${RULE_LABEL[n.id.split(':').at(-1)] ?? ''} · ${n.label.split(': ')[1]}`
      return {
        id: n.id, position: { x: col, y }, data: { label: englishText(label), raw: n },
        style: { border: `2px solid ${color}`, borderRadius: 10, fontSize: 11, padding: 6, width: 230,
          background: n.state === 'hypothetical' ? '#fffbeb' : '#fff' },
      }
    })
    const es: Edge[] = g.edges.filter(e => keep.has(e.source) && keep.has(e.target)).map(e => ({
      id: e.id, source: e.source, target: e.target, label: ['supports', 'contradicts', 'explains'].includes(e.type) ? e.type : undefined,
      style: { stroke: EDGE_COLOR[e.type] ?? '#cbd5e1', strokeWidth: EDGE_COLOR[e.type] ? 2 : 1 },
      markerEnd: { type: MarkerType.ArrowClosed, color: EDGE_COLOR[e.type] ?? '#cbd5e1' }, labelStyle: { fontSize: 10 },
    }))
    return { nodes: ns, edges: es }
  }, [g, full])

  return (
    <div className="grid gap-4 lg:grid-cols-4">
      <div className="h-[640px] rounded-xl border border-slate-200 bg-white lg:col-span-3">
        <ReactFlow nodes={nodes} edges={edges} fitView minZoom={0.2} onNodeClick={(_, n) => setSel(n.data.raw)}>
          <Background gap={20} color="#e2e8f0" />
          <Controls />
        </ReactFlow>
      </div>
      <div className="space-y-4">
        <Card title="Vizualizare">
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={full} onChange={e => setFull(e.target.checked)} /> tot graful</label>
          <p className="mt-2 text-xs text-slate-500">Implicit vezi doar constatările deschise sau explicate și dovezile lor. Coloane: entități → documente → valori și tranzacții → constatări → explicații.</p>
          <ul className="mt-3 space-y-1 text-xs">
            <li><span className="mr-1 inline-block h-2 w-4 bg-emerald-500" />susține</li>
            <li><span className="mr-1 inline-block h-2 w-4 bg-rose-600" />contrazice</li>
            <li><span className="mr-1 inline-block h-2 w-4 bg-sky-500" />explică</li>
          </ul>
        </Card>
        <Card title="Nod selectat">
          {sel ? (
            <dl className="space-y-1 text-xs">
              {Object.entries(sel).map(([k, v]) => <div key={k} className="flex gap-2"><dt className="w-14 shrink-0 text-slate-400">{k}</dt><dd className="break-all font-mono">{JSON.stringify(v)}</dd></div>)}
            </dl>
          ) : <p className="text-xs text-slate-500">Click pe un nod.</p>}
        </Card>
      </div>
    </div>
  )
}
