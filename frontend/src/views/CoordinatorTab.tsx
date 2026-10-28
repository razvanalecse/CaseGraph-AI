import { useState } from 'react'
import { AlertTriangle, Bot, CircleSlash, Compass, Play, Send } from 'lucide-react'
import { post } from '../http'
import { RoutingBadge } from '../ui'

type Step = { n: number; tool: string; label: string; reason: string; observation: string; status: 'ok' | 'error'; decided_by: string; ms: number; note?: string }
type Run = { steps: Step[]; skipped: { tool: string; label: string; why: string }[]; final: { routing: any; routing_ro: string; reasons: string[] } | null;
  duration_ms: number; policy: string; requests: { message: string }[] }

export default function CoordinatorTab({ id }: { id: string }) {
  const [run, setRun] = useState<Run | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [useAi, setUseAi] = useState(false)
  const [apply, setApply] = useState(false)
  const start = () => {
    setBusy(true); setErr(null)
    post<Run>(`/api/cases/${id}/coordinate`, { policy: useAi ? 'llm' : 'rules', use_llm: useAi, apply })
      .then(setRun).catch(e => setErr(e.message)).finally(() => setBusy(false))
  }

  return (
    <div className="space-y-5">
      <div className="space-y-4 rounded-2xl bg-gradient-to-r from-slate-800 to-slate-900 p-5 text-white">
        <div className="flex items-start gap-4">
          <Compass size={30} className="shrink-0" />
          <div className="min-w-0 flex-1">
            <div className="text-lg font-semibold">Agentul coordonator</div>
            <div className="text-sm opacity-80">După fiecare pas decide ce unealtă rulează mai departe și spune de ce. Traseul final e calculat din dovezi, nu ales de agent; decizia de credit rămâne la analist.</div>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-4">
        <div className="flex flex-1 flex-col gap-1.5 text-[13px]">
          <label className="flex items-center gap-2"><input type="checkbox" checked={useAi} onChange={e => setUseAi(e.target.checked)} /> Claude alege pașii (cost mic, politica deterministă ca rezervă)</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={apply} onChange={e => setApply(e.target.checked)} /> Trimite cererile în portalul clientului</label>
        </div>
        <button onClick={start} disabled={busy} className="inline-flex items-center gap-2 rounded-lg bg-white px-4 py-2 text-sm font-semibold text-slate-900 disabled:opacity-60">
          <Play size={15} /> {busy ? 'Rulează…' : run ? 'Rulează din nou' : 'Rulează coordonatorul'}
        </button>
        </div>
      </div>

      {err && <div className="rounded-xl bg-rose-50 p-4 text-sm text-rose-700">{err}</div>}
      {!run && !busy && !err && <div className="rounded-xl border border-dashed border-slate-300 p-6 text-sm text-slate-500">Pornește coordonatorul ca să vezi ce unelte alege pentru acest dosar, în ce ordine și de ce.</div>}

      {run && <>
        {run.final && <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-slate-200 bg-white p-4">
          <span className="text-sm font-semibold text-slate-800">Propunere pentru analist:</span>
          <RoutingBadge r={run.final.routing} />
          <span className="text-xs text-slate-500">{run.steps.length} pași în {Math.round(run.duration_ms)} ms · {run.policy === 'llm' ? 'pași aleși de Claude' : 'politică deterministă'}</span>
          {run.final.reasons.length > 0 && <ul className="w-full list-disc pl-5 text-[13px] text-slate-600">{run.final.reasons.map((r, i) => <li key={i}>{r}</li>)}</ul>}
        </div>}

        <ol className="relative space-y-3 border-l-2 border-slate-200 pl-6">
          {run.steps.map(s => (
            <li key={s.n} className="relative">
              <span className={`absolute -left-[35px] top-3 flex h-6 w-6 items-center justify-center rounded-full text-[11px] font-bold text-white ${s.status === 'error' ? 'bg-rose-500' : s.tool === 'finish' ? 'bg-emerald-600' : 'bg-slate-700'}`}>{s.n}</span>
              <div className="rounded-xl border border-slate-200 bg-white p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-semibold text-slate-900">{s.label}</span>
                  <code className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-500">{s.tool}</code>
                  <span className="ml-auto inline-flex items-center gap-1 text-[11px] text-slate-400">{s.decided_by === 'llm' && <Bot size={12} />}{s.decided_by === 'llm' ? 'ales de Claude' : 'regulă'} · {s.ms} ms</span>
                </div>
                <div className="mt-2 text-[13px] text-slate-600"><span className="font-medium text-slate-800">De ce: </span>{s.reason}</div>
                <div className={`mt-1 text-[13px] ${s.status === 'error' ? 'text-rose-700' : 'text-slate-600'}`}><span className="font-medium text-slate-800">Ce a aflat: </span>{s.observation}</div>
                {s.note && <div className="mt-2 inline-flex items-center gap-1.5 rounded-md bg-amber-50 px-2 py-1 text-[12px] text-amber-800"><AlertTriangle size={12} /> {s.note}</div>}
              </div>
            </li>
          ))}
        </ol>

        <div className="grid gap-4 md:grid-cols-2">
          <div className="rounded-2xl border border-slate-200 bg-white p-4">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-800"><CircleSlash size={15} /> Unelte sărite și de ce</h3>
            {run.skipped.length === 0 ? <p className="mt-2 text-[13px] text-slate-500">Au rulat toate uneltele.</p>
              : <ul className="mt-2 space-y-1.5 text-[13px]">{run.skipped.map(x => <li key={x.tool}><span className="font-medium text-slate-800">{x.label}:</span> <span className="text-slate-600">{x.why}</span></li>)}</ul>}
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-4">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-800"><Send size={15} /> Cereri către client</h3>
            {run.requests.length === 0 ? <p className="mt-2 text-[13px] text-slate-500">Nu e nimic de cerut.</p>
              : <ul className="mt-2 list-disc space-y-1 pl-5 text-[13px] text-slate-600">{run.requests.map((r, i) => <li key={i} className="whitespace-pre-line">{r.message}</li>)}</ul>}
            {run.requests.length > 0 && <p className="mt-2 text-[11px] text-slate-400">{apply ? 'Trimise în portal.' : 'Simulare: nu au fost trimise.'}</p>}
          </div>
        </div>
      </>}
    </div>
  )
}
