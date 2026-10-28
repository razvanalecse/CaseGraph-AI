import { useEffect, useState } from 'react'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Activity, AlertTriangle, BellRing, CheckCircle2, Info, ShieldAlert } from 'lucide-react'
import { Panel, PageSkeleton } from '../ui'
import { j } from '../http'

const LV: Record<string, [string, any]> = { critical: ['border-rose-300 bg-rose-50 text-rose-900', ShieldAlert], warning: ['border-amber-300 bg-amber-50 text-amber-900', AlertTriangle], info: ['border-sky-200 bg-sky-50 text-sky-900', Info] }

export default function MonitoringView() {
  const [d, setD] = useState<any>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => { const load = () => j('/api/monitoring').then(setD).catch(e => setErr(e.message)); load(); const t = setInterval(load, 10000); return () => clearInterval(t) }, [])
  if (err) return <div className="p-8 text-sm text-rose-600">{err}</div>
  if (!d) return <PageSkeleton />
  const k = d.kpis
  const s = d.series.map((p: any) => ({ ...p, label: d.granularity === 'oră' ? p.bucket.slice(11, 16) : p.bucket.slice(5) }))
  const tiles = [
    ['Analize', k.runs, `${k.cases} dosare`], ['Mediana duratei', `${k.p50_ms} ms`, 'pe analiză, fără LLM'],
    ['La analist', `${Math.round(k.human_share * 100)}%`, 'din analize'], ['Suprascrieri umane', k.override_rate == null ? '–' : `${Math.round(k.override_rate * 100)}%`, `${Object.values(k.reviews).reduce((a: number, b: any) => a + b, 0)} revizuiri`],
    ['Coadă / peste SLA', `${k.queue.open} / ${k.queue.overdue}`, 'dosare deschise'], ['Webhook-uri livrate', `${k.webhooks.delivered}/${k.webhooks.total}`, 'după reîncercări'],
  ]
  return (
    <div className="mx-auto max-w-7xl space-y-6 p-8">
      <div className="flex items-end">
        <div><div className="mb-1 inline-flex rounded-md bg-slate-100 px-2 py-0.5 text-[11.5px] font-medium text-slate-600">AI Act, articolul 72</div>
          <h1 className="mt-1 text-[24px] font-semibold tracking-tight text-slate-900">Monitorizare în producție</h1>
          <p className="mt-1 max-w-3xl text-sm text-slate-500">Cum se comportă sistemul în timp și când deviază: calculat din analizele salvate, revizuirile umane, coada de lucru, joburi, webhook-uri și jurnalul de audit. Se actualizează la 10 secunde.</p></div>
        <div className={`ml-auto flex items-center gap-2 rounded-full px-3 py-1.5 text-sm font-semibold ${k.chain_ok ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'}`}>{k.chain_ok ? <CheckCircle2 size={15} /> : <ShieldAlert size={15} />} jurnal {k.chain_ok ? 'intact' : 'modificat'} · {k.audit_entries}</div>
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-6">
        {tiles.map(([l, v, sub]: any) => <div key={l} className="rounded-2xl border border-slate-200 bg-white p-4"><div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">{l}</div><div className="mt-2 text-2xl font-bold tabular text-slate-900">{v}</div><div className="text-[11px] text-slate-400">{sub}</div></div>)}
      </div>
      <Panel title="Alerte" sub="reguli de deviere evaluate la fiecare actualizare" right={<BellRing size={16} className="text-slate-400" />}>
        {d.alerts.length === 0 ? <div className="flex items-center gap-2 text-sm text-emerald-700"><CheckCircle2 size={16} /> Nicio alertă: sistemul se comportă ca de obicei.</div> : (
          <div className="space-y-2">{d.alerts.map((a: any, i: number) => { const [tone, Icon] = LV[a.level]; return (
            <div key={i} className={`flex items-start gap-3 rounded-xl border p-3 ${tone}`}><Icon size={17} className="mt-0.5" /><div><div className="text-[13.5px] font-semibold">{a.title}</div><div className="text-[12.5px] opacity-80">{a.detail}</div></div></div>) })}</div>)}
      </Panel>
      <div className="grid gap-5 lg:grid-cols-2">
        <Panel title="Volum și verdicte" sub={`pe ${d.granularity}`}>
          <div className="h-64"><ResponsiveContainer><BarChart data={s}><CartesianGrid strokeDasharray="3 3" stroke="#eef2f7" /><XAxis dataKey="label" fontSize={11} /><YAxis fontSize={11} /><Tooltip /><Legend wrapperStyle={{ fontSize: 12 }} />
            <Bar isAnimationActive={false} dataKey="clear" name="Fără probleme" stackId="a" fill="#10b981" /><Bar isAnimationActive={false} dataKey="request_evidence" name="Cere documente" stackId="a" fill="#f59e0b" />
            <Bar isAnimationActive={false} dataKey="human_review" name="Analist" stackId="a" fill="#f43f5e" /></BarChart></ResponsiveContainer></div>
        </Panel>
        <Panel title="Ponderea dosarelor la analist" sub="o creștere bruscă semnalează documente sau șabloane noi">
          <div className="h-64"><ResponsiveContainer><AreaChart data={s}><CartesianGrid strokeDasharray="3 3" stroke="#eef2f7" /><XAxis dataKey="label" fontSize={11} /><YAxis fontSize={11} tickFormatter={v => `${Math.round(v * 100)}%`} /><Tooltip formatter={(v: any) => `${Math.round(v * 100)}%`} />
            <Area isAnimationActive={false} dataKey="human_share" name="La analist" stroke="#f43f5e" fill="#fecdd3" /></AreaChart></ResponsiveContainer></div>
        </Panel>
        <Panel title="Durata analizei (mediană)" sub="ms per dosar">
          <div className="h-56"><ResponsiveContainer><LineChart data={s}><CartesianGrid strokeDasharray="3 3" stroke="#eef2f7" /><XAxis dataKey="label" fontSize={11} /><YAxis fontSize={11} /><Tooltip />
            <Line isAnimationActive={false} dataKey="p50_ms" name="ms" stroke="#2556e0" strokeWidth={2} dot /></LineChart></ResponsiveContainer></div>
        </Panel>
        <Panel title="Calitate și integritate" sub="întrebări deschise în medie și documente editate">
          <div className="h-56"><ResponsiveContainer><LineChart data={s}><CartesianGrid strokeDasharray="3 3" stroke="#eef2f7" /><XAxis dataKey="label" fontSize={11} /><YAxis fontSize={11} /><Tooltip /><Legend wrapperStyle={{ fontSize: 12 }} />
            <Line isAnimationActive={false} dataKey="avg_open" name="Întrebări deschise / dosar" stroke="#f59e0b" strokeWidth={2} />
            <Line isAnimationActive={false} dataKey="forensic_high" name="Documente editate" stroke="#e11d48" strokeWidth={2} /></LineChart></ResponsiveContainer></div>
        </Panel>
      </div>
      <div className="flex items-center gap-2 text-[12px] text-slate-400"><Activity size={13} /> Generat {d.generated_at.replace('T', ' ')} · cereri către clienți: {k.requests.total} ({k.requests.fulfilled} rezolvate{k.requests.median_wait_h != null ? `, mediana ${k.requests.median_wait_h} h` : ''}) · eșecuri de autentificare 24 h: {k.failed_logins_24h}</div>
    </div>
  )
}
