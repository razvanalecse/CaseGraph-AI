import SavingsStrip from './SavingsStrip'
import { QUIET, actionRo } from '../actions'
import { useEffect, useState } from 'react'
import { Bar, BarChart, Cell, Layer, Pie, PieChart, Rectangle, ResponsiveContainer, Sankey, Tooltip, XAxis, YAxis } from 'recharts'
import { AlertTriangle, ArrowRight, BellRing, CheckCircle2, Clock, FilePlus2, FileWarning, Hand, Inbox, Layers, Network, PlayCircle, Radio, ShieldAlert, Timer, UserCheck, Zap, FileArchive } from 'lucide-react'
import { api, HYP_LABEL, RULE_LABEL, type CaseRow } from '../api'
import { Panel, RoutingBadge, CountUp, Sparkline } from '../ui'
export { Panel }

const ACTION_LABEL: Record<string, string> = {
  request_full_statement: 'Extras complet', request_fx_proof: 'Dovadă curs valutar', request_payslip: 'Fluturaș lipsă',
  request_employer_letter: 'Confirmare angajator', request_certificate_reissue: 'Adeverință nouă', operator_check: 'Verificare internă',
  request_missing_documents: 'Documente lipsă',
}
const ROUTE_COLORS: Record<string, string> = { clear: '#10b981', request_evidence: '#f59e0b', human_review: '#f43f5e' }
const ROUTE_LABEL: Record<string, string> = { clear: 'Fără probleme', request_evidence: 'Cer documente', human_review: 'Revizuire umană' }
const STATUS_COL = ['consistent', 'explained', 'insufficient_evidence', 'contradicted'] as const
const HEAT: Record<string, string> = { consistent: '16,185,129', explained: '14,165,233', insufficient_evidence: '245,158,11', contradicted: '244,63,94' }

export default function Dashboard({ status, onOpen, goCases }: { status: Record<string, any> | null; onOpen: (id: string) => void; goCases: () => void }) {
  const [p, setP] = useState<Awaited<ReturnType<typeof api.portfolio>> | null>(null)
  const [cases, setCases] = useState<CaseRow[]>([])
  const [busy, setBusy] = useState(false)
  const [series, setSeries] = useState<any[]>([])
  const load = () => { api.portfolio().then(setP); api.cases().then(setCases); fetch('/api/monitoring').then(r => r.ok ? r.json() : null).then(m => m && setSeries(m.series ?? [])).catch(() => null) }
  const sp = (k: string) => series.map((x: any) => Number(x[k] ?? 0))
  useEffect(load, [])

  const runAll = async () => {
    setBusy(true)
    for (const c of cases.filter(c => !c.routing)) await api.investigate(c.case_id, false).catch(() => null)
    setBusy(false); load()
  }

  const routeData = Object.entries(p?.routing ?? {}).map(([k, v]) => ({ name: ROUTE_LABEL[k] ?? k, key: k, value: v }))
  const explData = Object.entries(p?.explanations ?? {}).sort((a, b) => b[1] - a[1]).map(([k, v]) => ({ name: HYP_LABEL[k] ?? k, value: v }))
  const actData = Object.entries(p?.top_actions ?? {}).sort((a, b) => b[1] - a[1]).map(([k, v]) => ({ name: ACTION_LABEL[k] ?? k, value: v }))
  const total = p?.cases ?? 0
  const flaggedNaive = p ? Object.values(p.matrix).reduce((s, m) => s + (m.explained ?? 0), 0) : 0
  const queue = cases.filter(c => c.routing && c.routing !== 'clear').slice(0, 7)

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-8">
      <Today onOpen={onOpen} />

      <div className="flex items-end justify-between pt-4">
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-slate-900">Portofoliul de dosare</h2>
          <p className="mt-1 text-sm text-slate-500">Date demo sintetice și fictive. Fiecare cifră vine din investigațiile rulate în aplicație.</p>
        </div>
        <button onClick={runAll} disabled={busy}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50">
          <PlayCircle size={17} /> {busy ? 'Se investighează portofoliul…' : `Investighează dosarele noi (${cases.filter(c => !c.routing).length})`}
        </button>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
        <Kpi icon={Layers} label="Dosare investigate" value={`${total}`} sub={`din ${status?.cases ?? '…'} în sistem`} accent="#2556e0" spark={sp('runs')} />
        <Kpi icon={CheckCircle2} label="Închise fără probleme" value={`${p?.routing?.clear ?? 0}`} sub={total ? `${Math.round((p?.routing?.clear ?? 0) / total * 100)}% din portofoliu` : '–'} accent="#10b981" spark={sp('clear')} />
        <Kpi icon={FileWarning} label="Așteaptă documente" value={`${p?.routing?.request_evidence ?? 0}`} sub="cerere precisă generată" accent="#f59e0b" spark={sp('request_evidence')} />
        <Kpi icon={UserCheck} label="Revizuire umană" value={`${p?.routing?.human_review ?? 0}`} sub="neconcordanțe neexplicate" accent="#f43f5e" spark={sp('human_review')} />
        <Kpi icon={Clock} label="Discrepanțe explicate" value={`${flaggedNaive}`} sub={`alarme evitate · ${p?.avg_ms ?? '–'} ms/dosar`} accent="#2556e0" spark={sp('p50_ms')} />
      </div>

      <Capabilities forensics={(p as any)?.forensics} />

      {p?.flows && p.flows.length > 0 && <FlowPanel flows={p.flows} />}

      <div className="grid gap-4 lg:grid-cols-3">
        <Panel title="Rezultatul investigațiilor" sub="Rutarea propusă operatorului">
          <div className="relative h-56">
            <ResponsiveContainer>
              <PieChart>
                <Pie isAnimationActive={false} data={routeData} dataKey="value" innerRadius={62} outerRadius={88} paddingAngle={3} stroke="none">
                  {routeData.map(d => <Cell key={d.key} fill={ROUTE_COLORS[d.key]} />)}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
            <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
              <div className="text-3xl font-bold tabular text-slate-900">{total}</div>
              <div className="text-xs text-slate-500">dosare</div>
            </div>
          </div>
          <div className="mt-2 flex justify-center gap-4 text-xs">
            {routeData.map(d => <span key={d.key} className="flex items-center gap-1.5"><span className="h-2 w-2 rounded-full" style={{ background: ROUTE_COLORS[d.key] }} />{d.name} <b className="tabular">{d.value}</b></span>)}
          </div>
        </Panel>

        <Panel title="Explicații confirmate de agenți" sub="Discrepanțe care nu mai cer alarmă">
          <div className="h-64">
            <ResponsiveContainer>
              <BarChart data={explData} layout="vertical" margin={{ left: 10 }}>
                <XAxis type="number" hide />
                <YAxis type="category" dataKey="name" width={130} tick={{ fontSize: 11, fill: '#475569' }} axisLine={false} tickLine={false} />
                <Tooltip cursor={{ fill: '#f1f5f9' }} />
                <Bar isAnimationActive={false} dataKey="value" fill="#0ea5e9" radius={[0, 6, 6, 0]} barSize={16} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Panel>

        <Panel title="Ce documente cerem cel mai des" sub="Prima acțiune recomandată pe dosar">
          <div className="h-64">
            <ResponsiveContainer>
              <BarChart data={actData} layout="vertical" margin={{ left: 10 }}>
                <XAxis type="number" hide />
                <YAxis type="category" dataKey="name" width={130} tick={{ fontSize: 11, fill: '#475569' }} axisLine={false} tickLine={false} />
                <Tooltip cursor={{ fill: '#f1f5f9' }} />
                <Bar isAnimationActive={false} dataKey="value" fill="#10b981" radius={[0, 6, 6, 0]} barSize={16} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Panel>
      </div>

      <div className="grid gap-4 lg:grid-cols-5">
        <Panel title="Harta verificărilor" sub="Cele 15 verificări pe tot portofoliul" className="lg:col-span-3">
          <table className="w-full text-[12px]">
            <thead>
              <tr className="text-left text-[10px] uppercase tracking-wider text-slate-400">
                <th className="pb-2 font-semibold">Verificare</th>
                {STATUS_COL.map(s => <th key={s} className="pb-2 text-center font-semibold">{{ consistent: 'Consistent', explained: 'Explicat', insufficient_evidence: 'Insuficient', contradicted: 'Contrazis' }[s]}</th>)}
              </tr>
            </thead>
            <tbody>
              {Object.entries(p?.matrix ?? {}).map(([rid, m]) => {
                const max = Math.max(1, total)
                return (
                  <tr key={rid}>
                    <td className="py-[3px] pr-2 text-slate-600"><span className="mr-1.5 font-mono text-[10px] text-slate-400">{rid}</span>{RULE_LABEL[rid]}</td>
                    {STATUS_COL.map(s => {
                      const v = m[s] ?? 0
                      return (
                        <td key={s} className="p-[2px]">
                          <div className="flex h-6 items-center justify-center rounded-md text-[11px] font-semibold tabular"
                            style={{ background: v ? `rgba(${HEAT[s]},${0.12 + 0.75 * v / max})` : '#f8fafc', color: v / max > .5 ? '#fff' : v ? `rgb(${HEAT[s]})` : '#cbd5e1' }}>
                            {v || '·'}
                          </div>
                        </td>
                      )
                    })}
                  </tr>
                )
              })}
            </tbody>
          </table>
        </Panel>

        <Panel title="Coada de lucru" sub="Dosare care cer atenție" className="lg:col-span-2"
          right={<button onClick={goCases} className="flex items-center gap-1 text-xs font-medium text-brand-600 hover:underline">toate <ArrowRight size={13} /></button>}>
          <ul className="divide-y divide-slate-100">
            {queue.map(c => (
              <li key={c.case_id} className="flex cursor-pointer items-center gap-3 py-2.5 hover:bg-slate-50" onClick={() => onOpen(c.case_id)}>
                <div className="min-w-0 flex-1">
                  <div className="font-mono text-[12px] font-semibold text-slate-800">{c.case_id}</div>
                  <div className="truncate text-[11.5px] text-slate-500">{c.description}</div>
                </div>
                <RoutingBadge r={c.routing} />
              </li>
            ))}
            {queue.length === 0 && <li className="py-6 text-center text-sm text-slate-400">Investighează dosarele ca să populezi coada.</li>}
          </ul>
        </Panel>
      </div>
    </div>
  )
}

export function Kpi({ icon: Icon, label, value, sub, accent, spark }: { icon: any; label: string; value: string; sub: string; accent: string; spark?: number[] }) {
  return (
    <div className="kpi-card rounded-xl border border-slate-200 bg-white p-4">
      <div className="flex items-center gap-2 text-[12px] font-medium text-slate-500">
        <Icon size={15} style={{ color: accent }} />{label}
      </div>
      <div className="mt-2 text-[26px] font-semibold leading-none tracking-tight tabular text-slate-900"><CountUp value={value} /></div>
      <div className="mt-1.5 text-[11.5px] text-slate-500">{sub}</div>
      {spark && spark.length > 1 && <div className="mt-2 -mx-1"><Sparkline data={spark} color={accent} /></div>}
    </div>
  )
}



const NODE_COLOR: Record<string, string> = { 'Dosare': '#2556e0', 'Fără probleme': '#10b981', 'Cer documente': '#f59e0b', 'Revizuire umană': '#f43f5e' }

function FlowPanel({ flows }: { flows: { routing: string; action: string; n: number }[] }) {
  const routes = ['clear', 'request_evidence', 'human_review']
  const names = ['Dosare', ...routes.map(r => ROUTE_LABEL[r])]
  const actName = (f: { routing: string; action: string }) => f.action === '—' ? 'Escaladare către analist' : (ACTION_LABEL[f.action] ?? f.action)
  const acts = Array.from(new Set(flows.filter(f => f.routing !== 'clear').map(actName)))
  acts.forEach(a => names.push(a))
  const idx = (n: string) => names.indexOf(n)
  const links: { source: number; target: number; value: number }[] = []
  routes.forEach(r => {
    const v = flows.filter(f => f.routing === r).reduce((a, f) => a + f.n, 0)
    if (v) links.push({ source: 0, target: idx(ROUTE_LABEL[r]), value: v })
  })
  flows.filter(f => f.routing !== 'clear').forEach(f =>
    links.push({ source: idx(ROUTE_LABEL[f.routing]), target: idx(actName(f)), value: f.n }))
  const data = { nodes: names.map(name => ({ name })), links }
  const Node = (props: any) => {
    const { x, y, width, height, payload } = props
    const color = NODE_COLOR[payload.name] ?? '#64748b'
    const right = x > 500
    return (
      <Layer>
        <Rectangle x={x} y={y} width={width} height={height} fill={color} fillOpacity={0.95} radius={3} />
        <text x={right ? x - 8 : x + width + 8} y={y + height / 2} textAnchor={right ? 'end' : 'start'} dominantBaseline="middle" fontSize={12} fill="#334155" fontWeight={600}>
          {payload.name} · {payload.value}
        </text>
      </Layer>
    )
  }
  return (
    <Panel title="Fluxul portofoliului" sub="De la dosar la verdict și la documentul cerut, pe ultimele investigații">
      <div className="h-72">
        <ResponsiveContainer>
          <Sankey data={data} node={<Node />} nodePadding={18} nodeWidth={12} margin={{ left: 20, right: 180, top: 10, bottom: 10 }}
            link={{ stroke: '#bfd3fe', strokeOpacity: 0.55 }}>
            <Tooltip />
          </Sankey>
        </ResponsiveContainer>
      </div>
    </Panel>
  )
}

function Capabilities({ forensics }: { forensics?: Record<string, number> }) {
  const [net, setNet] = useState<any>(null)
  const [q, setQ] = useState<any[] | null>(null)
  useEffect(() => {
    fetch('/api/network').then(r => r.ok ? r.json() : null).then(setNet)
    fetch('/api/queue').then(r => r.ok ? r.json() : null).then(setQ)
  }, [])
  const overdue = q?.filter(x => x.overdue).length ?? 0
  const cards = [
    { icon: ShieldAlert, ic: 'text-rose-600', label: 'Dosare cu documente editate', value: forensics?.high ?? 0, sub: 'casete peste sume, fonturi străine', href: '#/case/f01-00-m/forensics' },
    { icon: Network, ic: 'text-amber-600', label: 'Dosare legate între ele', value: net?.stats?.linked_cases ?? '–', sub: `${net?.stats?.shared_accounts ?? 0} conturi comune · ${net?.stats?.shared_documents ?? 0} documente identice`, href: '#/network' },
    { icon: Timer, ic: 'text-brand-600', label: 'Coadă de lucru', value: q?.length ?? '–', sub: overdue ? `${overdue} peste SLA` : 'toate în termen', href: '#/queue' },
    { icon: Radio, ic: 'text-brand-600', label: 'Sesiune cu clientul', value: '2 → 0', sub: 'cerere, document, reanaliză, live', href: '#/live/s03-01-t' },
    { icon: Zap, ic: 'text-emerald-600', label: 'Procesare în lot', value: '~2 s', sub: 'tot portofoliul prin motorul complet', href: '#/batch' },
  ]
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
      {cards.map(c => (
        <a key={c.label} href={c.href} className="group rounded-xl border border-slate-200 bg-white p-4 hover:border-slate-300">
          <div className="flex items-center gap-2 text-[12px] font-medium text-slate-500"><c.icon size={15} className={c.ic} />{c.label}</div>
          <div className="mt-2 text-[24px] font-semibold tabular text-slate-900">{c.value}</div>
          <div className="mt-0.5 text-[11.5px] text-slate-500">{c.sub}</div>
        </a>))}
    </div>
  )
}

function Today({ onOpen }: { onOpen: (id: string) => void }) {
  const [d, setD] = useState<any>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const load = () => fetch('/api/dashboard/me').then(r => r.ok ? r.json() : null).then(setD)
  useEffect(() => { load() }, [])
  if (!d) return null
  const c = d.counts
  const claim = async (case_id?: string) => {
    const r = await fetch('/api/queue/claim', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ case_id }) })
    const x = await r.json()
    if (!r.ok) { setMsg(x.detail); return }
    onOpen(x.case_id)
  }
  const chips = [
    { label: 'Dosarele mele', v: c.mine, href: '#/queue', num: 'text-slate-900' },
    { label: 'Peste termen', v: c.overdue, href: '#/queue', num: c.overdue ? 'text-rose-600' : 'text-slate-900' },
    { label: 'Termen în 8 ore', v: c.due_soon, href: '#/queue', num: c.due_soon ? 'text-amber-600' : 'text-slate-900' },
    { label: 'Neasignate', v: c.unassigned, href: '#/queue', num: 'text-slate-900' },
    { label: 'Așteaptă clientul', v: c.waiting_client, href: '#/queue', num: 'text-slate-900' },
  ]
  const today = ((t: string) => t.charAt(0).toUpperCase() + t.slice(1))(new Date().toLocaleDateString('ro-RO', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }))
  return (
    <div className="space-y-4">
      <div className="hero-banner relative overflow-hidden rounded-2xl px-7 py-6 text-white">
        <div className="relative flex flex-wrap items-center gap-6">
          <div className="min-w-0 flex-1">
            <div className="text-[12px] font-medium text-blue-100/80">{today}</div>
            <h1 className="mt-1 text-[28px] font-semibold tracking-tight text-white">{d.greeting}</h1>
            <p className="mt-1 text-[14px] text-blue-100/90">{c.overdue ? `${c.overdue} dosare au depășit termenul și cer atenție azi.` : c.mine ? `Ai ${c.mine} dosare în lucru.` : c.unassigned ? `${c.unassigned} dosare așteaptă un analist.` : 'Nu ai nimic urgent.'} Agenții au pregătit restul.</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <a href="#/race" className="inline-flex items-center gap-1.5 rounded-lg bg-white/10 px-3.5 py-2 text-[13px] font-medium text-white ring-1 ring-white/20 backdrop-blur hover:bg-white/15"><Timer size={15} /> Manual vs. agenți</a>
            <a href="#/intake" className="inline-flex items-center gap-1.5 rounded-lg bg-white/10 px-3.5 py-2 text-[13px] font-medium text-white ring-1 ring-white/20 backdrop-blur hover:bg-white/15"><FilePlus2 size={15} /> Dosar nou</a>
            <a href="#/pile" className="hero-cta inline-flex items-center gap-2 rounded-lg bg-white px-4 py-2 text-[13px] font-semibold text-ink-900 shadow-lg hover:bg-blue-50"><FileArchive size={15} className="text-brand-600" /> Teanc de documente <span className="rounded bg-brand-600 px-1.5 py-px text-[10px] font-bold uppercase tracking-wide text-white">nou</span></a>
          </div>
        </div>
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        {chips.map(x => (
          <a key={x.label} href={x.href} className="kpi-card rounded-xl border border-slate-200 bg-white px-4 py-3">
            <div className="text-[12px] font-medium text-slate-500">{x.label}</div>
            <div className={`mt-1 text-[26px] font-semibold leading-none tabular ${x.num}`}><CountUp value={x.v} /></div>
          </a>))}
      </div>
      <div className="grid gap-4 lg:grid-cols-[1.4fr_1fr]">
      <div className="space-y-4">
        {d.next && (
          <div className="hero-card rounded-xl border border-slate-200 border-l-4 border-l-brand-600 p-5">
            <div className="text-[12px] font-semibold uppercase tracking-wider text-slate-500">Următorul dosar recomandat</div>
            <div className="mt-2 flex flex-wrap items-center gap-4">
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2"><span className="font-mono text-[15px] font-semibold text-slate-900">{d.next.case_id}</span>
                  <span className={`rounded px-1.5 py-0.5 text-[11px] font-medium ${d.next.overdue ? 'bg-rose-50 text-rose-700' : 'bg-slate-100 text-slate-600'}`}>termen {d.next.due_at ? `${d.next.due_at.slice(8, 10)}.${d.next.due_at.slice(5, 7)} ${d.next.due_at.slice(11, 16)}` : '–'}{d.next.overdue ? ' · depășit' : ''}</span></div>
                <div className="mt-1 text-[13.5px] text-slate-600">{d.next.description}</div>
              </div>
              <button onClick={() => d.next.assignee ? onOpen(d.next.case_id) : claim(d.next.case_id)} className="inline-flex items-center gap-1.5 rounded-lg bg-ink-900 px-4 py-2 text-sm font-semibold text-white hover:bg-ink-800">
                <Hand size={15} /> {d.next.assignee ? 'Deschide dosarul' : 'Preia și deschide'}</button>
            </div>
            {msg && <div className="mt-2 text-sm text-rose-600">{msg}</div>}
          </div>)}
        <SavingsStrip go={() => { window.location.hash = '#/efficiency' }} />
      </div>
      <div className="flex flex-col gap-4">
        {d.alerts.length > 0 && (
          <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4">
            <div className="flex items-center gap-2 text-[12px] font-semibold uppercase tracking-wider text-amber-700"><BellRing size={14} /> Alerte de monitorizare</div>
            {d.alerts.slice(0, 3).map((a: any, i: number) => <div key={i} className="mt-2 flex gap-2 text-[13px] text-amber-900"><AlertTriangle size={14} className="mt-0.5 shrink-0" /><span><b>{a.title}.</b> {a.detail}</span></div>)}
          </div>)}
        {d.received.length > 0 && (
          <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4">
            <div className="flex items-center gap-2 text-[12px] font-semibold uppercase tracking-wider text-emerald-700"><Inbox size={14} /> Documente primite de la clienți</div>
            {d.received.slice(0, 4).map((r: any, i: number) => <button key={i} onClick={() => onOpen(r.case_id)} className="mt-1.5 flex w-full items-center gap-2 text-left text-[13px] text-emerald-900 hover:underline"><span className="font-mono">{r.case_id}</span><span className="truncate">{r.fulfilled_doc}</span><span className="ml-auto text-[11px] text-emerald-700">{r.fulfilled_at?.slice(11, 16)}</span></button>)}
          </div>)}
        <div className="flex-1 rounded-2xl border border-slate-200 bg-white p-4">
          <div className="text-[12px] font-semibold uppercase tracking-wider text-slate-500">Activitate recentă</div>
          <div className="mt-2 space-y-1.5">
            {d.activity.filter((a: any) => !QUIET.has(a.action)).reduce((acc: any[], a: any) => {
              const last = acc[acc.length - 1]
              if (last && last.action === a.action && last.username === a.username) { last.n += 1; if (last.case_id !== a.case_id) last.case_id = null }
              else acc.push({ ...a, n: 1 })
              return acc
            }, []).slice(0, 8).map((a: any, i: number) => (
              <div key={i} className="flex items-center gap-2 text-[12.5px]">
                <span className="w-11 shrink-0 tabular text-slate-400">{a.at.slice(11, 16)}</span>
                <span className="truncate text-slate-700"><b>{a.username === 'system' ? 'sistem' : a.username}</b> {actionRo(a.action)}{a.n > 1 && <span className="text-slate-400"> ×{a.n}</span>}</span>
                {a.case_id && <button onClick={() => onOpen(a.case_id)} className="ml-auto shrink-0 font-mono text-[11.5px] text-brand-600 hover:underline">{a.case_id}</button>}
              </div>))}
          </div>
        </div>
      </div>
      </div>
    </div>
  )
}
