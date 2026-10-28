import { useEffect, useState } from 'react'
import { CheckCircle2, ChevronDown, ChevronRight, CircleAlert, FlaskConical, Loader2, Play, XCircle } from 'lucide-react'
import { j, post } from '../http'
import { RoutingBadge } from '../ui'

type Scenario = { id: string; title: string; inject: string; expect: string; evidence: string }
type Result = { id: string; ok: boolean; ms: number; observed: string[]; checks: { label: string; ok: boolean }[]
  run: { routing: any; steps: { n: number; label: string; observation: string; status: string; decided_by: string; note?: string }[] } | null }

export default function ResilienceView() {
  const [list, setList] = useState<Scenario[]>([])
  const [res, setRes] = useState<Record<string, Result>>({})
  const [busy, setBusy] = useState<Set<string>>(new Set())
  const [open, setOpen] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => { j<Scenario[]>('/api/resilience').then(setList).catch(e => setErr(e.message)) }, [])

  const runOne = async (id: string) => {
    setBusy(b => new Set(b).add(id))
    try { const r = await post<Result>(`/api/resilience/${id}`); setRes(x => ({ ...x, [id]: r })) }
    catch (e: any) { setErr(e.message) }
    finally { setBusy(b => { const n = new Set(b); n.delete(id); return n }) }
  }
  const runAll = async () => { for (const s of list) await runOne(s.id) }
  const done = list.filter(s => res[s.id])
  const passed = done.filter(s => res[s.id].ok).length

  return (
    <div className="space-y-5">
      <div className="space-y-4 rounded-2xl bg-gradient-to-r from-slate-800 to-slate-900 p-5 text-white">
        <div className="flex items-start gap-4">
          <FlaskConical size={30} className="shrink-0" />
          <div className="min-w-0 flex-1">
            <div className="text-lg font-semibold">Situații neprevăzute</div>
            <div className="text-sm opacity-80">Fiecare scenariu strică ceva pe o copie temporară a unui dosar demo și rulează sistemul real pe ea, acum. Nimic nu e simulat în interfață și nimic nu e scris în dosare. Fiecare rulare își verifică singură rezultatul.</div>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <button onClick={runAll} disabled={busy.size > 0 || !list.length} className="inline-flex items-center gap-2 rounded-lg bg-white px-4 py-2 text-sm font-semibold text-slate-900 disabled:opacity-60">
            {busy.size ? <Loader2 size={15} className="animate-spin" /> : <Play size={15} />} Rulează toate
          </button>
          {done.length > 0 && <span className={`rounded-full px-3 py-1 text-sm font-semibold ${passed === done.length ? 'bg-emerald-500/20 text-emerald-200' : 'bg-rose-500/25 text-rose-100'}`}>
            {passed} din {done.length} trec</span>}
        </div>
      </div>

      {err && <div className="rounded-xl bg-rose-50 p-4 text-sm text-rose-700">{err}</div>}

      <div className="grid gap-4 lg:grid-cols-2">
        {list.map(s => {
          const r = res[s.id], running = busy.has(s.id)
          return (
            <div key={s.id} className={`flex flex-col rounded-2xl border bg-white p-4 ${r ? (r.ok ? 'border-emerald-200' : 'border-rose-300') : 'border-slate-200'}`}>
              <div className="flex items-start gap-3">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2 text-[15px] font-semibold text-slate-900">
                    {r ? (r.ok ? <CheckCircle2 size={17} className="text-emerald-600" /> : <XCircle size={17} className="text-rose-600" />) : <CircleAlert size={17} className="text-slate-400" />}
                    {s.title}
                  </div>
                  <div className="mt-1.5 text-[13px] text-slate-600"><span className="font-medium text-slate-800">Ce stricăm: </span>{s.inject}</div>
                  <div className="mt-1 text-[13px] text-slate-600"><span className="font-medium text-slate-800">Ce trebuie să facă: </span>{s.expect}</div>
                </div>
                <button onClick={() => runOne(s.id)} disabled={running} className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-[13px] font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60">
                  {running ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />} {r ? 'Din nou' : 'Rulează'}
                </button>
              </div>

              {r && <div className="mt-3 space-y-3 border-t border-slate-100 pt-3">
                <ul className="space-y-1 text-[13px] text-slate-700">{r.observed.map((o, i) => <li key={i} className="break-words">{o}</li>)}</ul>
                <ul className="space-y-1">{r.checks.map((c, i) => (
                  <li key={i} className={`flex items-center gap-2 text-[12.5px] ${c.ok ? 'text-emerald-700' : 'font-semibold text-rose-700'}`}>
                    {c.ok ? <CheckCircle2 size={13} /> : <XCircle size={13} />} {c.label}</li>))}
                </ul>
                <div className="flex flex-wrap items-center gap-2 text-[11.5px] text-slate-400">
                  {r.run?.routing && <RoutingBadge r={r.run.routing} />}
                  <span>{Math.round(r.ms)} ms</span><span>·</span><span>testat în <code>{s.evidence}</code></span>
                </div>
                {r.run && <button onClick={() => setOpen(open === s.id ? null : s.id)} className="inline-flex items-center gap-1 text-[12.5px] font-medium text-slate-600 hover:text-slate-900">
                  {open === s.id ? <ChevronDown size={14} /> : <ChevronRight size={14} />} Pașii coordonatorului ({r.run.steps.length})</button>}
                {open === s.id && r.run && <ol className="space-y-1.5 border-l-2 border-slate-200 pl-3 text-[12.5px]">
                  {r.run.steps.map(st => <li key={st.n} className={st.status === 'error' ? 'text-rose-700' : 'text-slate-600'}>
                    <span className="font-medium text-slate-800">{st.n}. {st.label}</span>: {st.observation}
                    {st.note && <div className="text-amber-700">{st.note}</div>}</li>)}
                </ol>}
              </div>}
            </div>
          )
        })}
      </div>
    </div>
  )
}
