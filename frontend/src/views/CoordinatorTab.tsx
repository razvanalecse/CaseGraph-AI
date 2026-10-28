import { useEffect, useState } from 'react'
import { AlertTriangle, Bot, CircleSlash, Compass, Play, Send, Sparkles } from 'lucide-react'
import { j, post } from '../http'
import { RoutingBadge } from '../ui'

type Step = { n: number; tool: string; label: string; reason: string; observation: string; status: 'ok' | 'error'; decided_by: string; ms: number; note?: string
  assistant_activity?: {assistant: string; mode: string; model_calls: number; replayed_calls: number; status: string; accepted?: boolean; error?: string | null}[]; rejected?: { tool: string; why: string; reason?: string; audit?: string[] }[]; audit?: string[]; facts?: { fact: string; text: string }[] }
type Run = { steps: Step[]; skipped: { tool: string; label: string; why: string }[]; final: { routing: any; routing_ro: string; reasons: string[] } | null;
  duration_ms: number; policy: string; engine?: string | null; requests: { message: string }[] }
type Recorded = { routing: any; rules_routing: any; model: string; usd?: number; decided_by_claude: number; recorded_on: string; current?: boolean
  steps: { n: number; tool: string; label: string; decided_by: string; reason: string; note?: string; facts?: { fact: string; text: string }[] }[]; rules_steps: string[] }

export default function CoordinatorTab({ id }: { id: string }) {
  const [run, setRun] = useState<Run | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [engine, setEngine] = useState<'rules' | 'llm' | 'local'>('local')
  const [apply, setApply] = useState(false)
  const [rec, setRec] = useState<Recorded | null>(null)
  const [showRec, setShowRec] = useState(false)
  useEffect(() => { setRec(null); setShowRec(false); j<Recorded>(`/api/cases/${id}/coordinate/recorded`).then(setRec).catch(() => null) }, [id])
  // The run is a background job: the steps arrive as they happen (a local model takes tens of seconds), and a
  // dropped connection reattaches to the same job, which replays the steps already done.
  const start = () => {
    setBusy(true); setErr(null)
    setRun({ steps: [], skipped: [], final: null, duration_ms: 0, policy: engine === 'rules' ? 'rules' : 'llm',
      engine: engine === 'llm' ? 'claude' : engine === 'local' ? 'local' : null, requests: [] })
    post<{ job_id: string }>(`/api/cases/${id}/coordinate/jobs`, { policy: engine, use_llm: engine === 'llm', apply })
      .then(({ job_id }) => {
        const es = new EventSource(`/api/coordinate/jobs/${job_id}/stream`)
        es.addEventListener('step', (e: MessageEvent) => {
          const st = JSON.parse(e.data) as Step
          setRun(r => r ? { ...r, steps: [...r.steps.filter(x => x.n !== st.n), st] } : r)
        })
        es.addEventListener('done', (e: MessageEvent) => { setRun(JSON.parse(e.data)); es.close(); setBusy(false) })
        es.addEventListener('error', (e: Event) => {
          const data = (e as MessageEvent).data
          if (data) { setErr(JSON.parse(data).message); es.close(); setBusy(false) }
          else if (es.readyState === EventSource.CLOSED) { setErr('Conexiunea cu serverul s-a întrerupt.'); setBusy(false) }
        })
      }).catch(e => { setErr(e.message); setBusy(false); setRun(null) })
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
          <div className="flex flex-wrap items-center gap-1.5"><span className="mr-1 opacity-80">Cine alege pașii:</span>
            {([['rules', 'Regulile (fără AI)'], ['llm', 'Claude (cost mic)'], ['local', 'Model local gratuit (Ollama)']] as const).map(([k, l]) => (
              <button key={k} onClick={() => setEngine(k)} className={`rounded-full px-3 py-1 text-[12px] font-medium ring-1 ${engine === k ? 'bg-white text-slate-900 ring-white' : 'text-white/85 ring-white/30 hover:bg-white/10'}`}>{l}</button>))}
          </div>
          {engine !== 'rules' && <div className="text-[12px] opacity-75">{engine === 'llm' ? 'Agent Claude cu tool use: vede rezultatul fiecărei unelte înainte să aleagă următoarea. Fără răspuns, regulile termină rularea.' : 'Același agent, cu un model open-source pe acest calculator: gratuit, documentele nu pleacă nicăieri. Mai slab decât Claude la raționament; traseul îl calculează tot codul.'}</div>}
          <label className="flex items-center gap-2"><input type="checkbox" checked={apply} onChange={e => setApply(e.target.checked)} /> Trimite cererile în portalul clientului</label>
        </div>
        {rec && <button onClick={() => setShowRec(!showRec)} className="inline-flex items-center gap-2 rounded-lg bg-white/10 px-4 py-2 text-sm font-semibold text-white ring-1 ring-white/25 hover:bg-white/15">
          <Sparkles size={15} /> {showRec ? 'Ascunde rularea cu Claude' : 'Rularea înregistrată cu Claude'}</button>}
        <button onClick={start} disabled={busy} className="inline-flex items-center gap-2 rounded-lg bg-white px-4 py-2 text-sm font-semibold text-slate-900 disabled:opacity-60">
          <Play size={15} /> {busy ? 'Rulează…' : run ? 'Rulează din nou' : 'Rulează coordonatorul'}
        </button>
        </div>
      </div>

      {rec && showRec && <div className="rounded-2xl border border-violet-200 bg-violet-50/40 p-5">
        <div className="flex flex-wrap items-center gap-3">
          <Sparkles size={17} className="text-violet-600" />
          <span className="text-[15px] font-semibold text-slate-900">Rulare reală cu Claude ca decident</span>
          <RoutingBadge r={rec.routing} />
          <span className="text-[12px] text-slate-500">{rec.decided_by_claude} din {rec.steps.length} pași aleși de Claude · {rec.model} · {rec.recorded_on}{rec.usd != null ? ` · $${rec.usd.toFixed(3)}` : ''}</span>
        </div>
        {!rec.current && <p className="mt-1 rounded-md bg-amber-50 px-2 py-1 text-[12px] text-amber-800">Înregistrată cu versiunea anterioară a agentului, care alegea fiecare pas separat, fără să vadă rezultatele pașilor de dinainte. Agentul de acum lucrează într-o singură conversație, cu tool use nativ.</p>}
        <p className="mt-1 text-[12.5px] text-slate-600">Claude a lucrat dosarul într-o singură conversație, cu tool use nativ: a chemat câte o unealtă, a citit rezultatul și a ales pasul următor, cu motivul lui și cu faptele pe care se sprijină, verificate de cod înainte de fiecare pas. Traseul final l-a calculat codul{rec.routing === rec.rules_routing ? ', identic cu cel al politicii deterministe' : ''}. Răspunsurile sunt înregistrate, așa că rularea se arată din nou fără cost; motivele sunt textul original al lui Claude.</p>
        <ol className="mt-3 space-y-2">{rec.steps.map(st => (
          <li key={st.n} className="rounded-xl border border-slate-200 bg-white p-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="flex h-5 w-5 items-center justify-center rounded-full bg-slate-700 text-[11px] font-bold text-white">{st.n}</span>
              <span className="text-[13.5px] font-semibold text-slate-900">{st.label}</span>
              <code className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-500">{st.tool}</code>
              <span className="ml-auto inline-flex items-center gap-1 text-[11px] text-slate-500">{st.decided_by === 'llm' ? <><Bot size={12} /> ales de Claude</> : 'regulă (plafonul de cost atins)'}</span>
            </div>
            <div className="mt-1 text-[12.5px] italic text-slate-700" data-original lang="ro">„{st.reason}”</div>
            {st.facts && st.facts.length > 0 && <div className="mt-1.5 flex flex-wrap gap-1.5 text-[11px]">{st.facts.map(f => <span key={f.fact} className="rounded-full bg-emerald-50 px-2 py-0.5 text-emerald-800 ring-1 ring-emerald-200">✓ {f.text}</span>)}</div>}
          </li>))}</ol>
        <p className="mt-2 text-[11.5px] text-slate-400">Fără Claude, politica deterministă alege: {rec.rules_steps.join(' → ')}.</p>
      </div>}

      {err && <div className="rounded-xl bg-rose-50 p-4 text-sm text-rose-700">{err}</div>}
      {!run && !busy && !err && <div className="rounded-xl border border-dashed border-slate-300 p-6 text-sm text-slate-500">Pornește coordonatorul ca să vezi ce unelte alege pentru acest dosar, în ce ordine și de ce.</div>}

      {run && <>
        {run.final && <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-slate-200 bg-white p-4">
          <span className="text-sm font-semibold text-slate-800">Propunere pentru analist:</span>
          <RoutingBadge r={run.final.routing} />
          <span className="text-xs text-slate-500">{run.steps.length} pași în {Math.round(run.duration_ms)} ms · {run.policy === 'llm' ? `pași aleși de agent · ${run.engine ?? ''}` : 'politică deterministă'}</span>
          {run.final.reasons.length > 0 && <ul className="w-full list-disc pl-5 text-[13px] text-slate-600">{run.final.reasons.map((r, i) => <li key={i}>{r}</li>)}</ul>}
        </div>}

        <ol className="relative space-y-3 border-l-2 border-slate-200 pl-6">
          {[...run.steps].sort((a, b) => a.n - b.n).map(s => (
            <li key={s.n} className="relative">
              <span className={`absolute -left-[35px] top-3 flex h-6 w-6 items-center justify-center rounded-full text-[11px] font-bold text-white ${s.status === 'error' ? 'bg-rose-500' : s.tool === 'finish' ? 'bg-emerald-600' : 'bg-slate-700'}`}>{s.n}</span>
              <div className="rounded-xl border border-slate-200 bg-white p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-semibold text-slate-900">{s.label}</span>
                  <code className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-500">{s.tool}</code>
                  <span className="ml-auto inline-flex items-center gap-1 text-[11px] text-slate-400">{s.decided_by === 'llm' && <Bot size={12} />}{s.decided_by === 'llm' ? (run.engine?.startsWith('claude') ? 'ales de Claude' : 'ales de modelul local') : 'regulă'} · {s.ms} ms</span>
                </div>
                <div className="mt-2 text-[13px] text-slate-600"><span className="font-medium text-slate-800">De ce: </span>{s.decided_by === 'llm' ? <span data-original lang="ro">{s.reason}</span> : s.reason}</div>
                <div className={`mt-1 text-[13px] ${s.status === 'error' ? 'text-rose-700' : 'text-slate-600'}`}><span className="font-medium text-slate-800">Ce a aflat: </span>{s.observation}</div>
                {s.assistant_activity?.map((a, i) => <div key={i} className="mt-2 rounded-md border border-violet-100 bg-violet-50 px-2 py-1 text-xs text-violet-950">Assistant: <b>{a.assistant}</b> · {a.mode} · {a.model_calls} model calls · {a.replayed_calls} replayed · {a.status}{a.accepted === false && ' · AI output rejected; template used'}{a.error && ` · ${a.error}`}</div>)}
                {s.note && <div className="mt-2 inline-flex items-center gap-1.5 rounded-md bg-amber-50 px-2 py-1 text-[12px] text-amber-800"><AlertTriangle size={12} /> {s.note}</div>}
                {s.facts && s.facts.length > 0 && <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[11.5px]"><span className="text-slate-500">Se sprijină pe fapte verificate în cod:</span>{s.facts.map(f => <span key={f.fact} className="rounded-full bg-emerald-50 px-2 py-0.5 text-emerald-800 ring-1 ring-emerald-200">✓ {f.text}</span>)}</div>}
                {s.rejected?.map((r, i) => <div key={i} className="mt-2 flex items-start gap-1.5 rounded-md bg-slate-50 px-2 py-1 text-[12px] text-slate-600"><CircleSlash size={12} className="mt-0.5 shrink-0" /><span>{r.why === 'unsupported_reason' ? <><b>Explanation blocked before execution.</b> The model requested <code>{r.tool}</code> with an unsupported reason. {r.audit?.join('; ')}{r.reason && <details className="mt-1"><summary>Original rejected reason</summary><p data-original>{r.reason}</p></details>}</> : <>Înainte de acest pas, agentul a cerut <code className="text-[11px]">{r.tool}</code>; codul a refuzat ({r.why}), iar agentul a ales din nou.</>}</span></div>)}
                {s.audit?.map((f, i) => <div key={i} className="mt-2 flex items-start gap-1.5 rounded-md bg-rose-50 px-2 py-1 text-[12px] text-rose-800"><AlertTriangle size={12} className="mt-0.5 shrink-0" /><span>Afirmație contrazisă de dovezi: agentul {f}. Traseul nu se bazează pe ea.</span></div>)}
              </div>
            </li>
          ))}
          {busy && <li className="relative">
            <span className="absolute -left-[35px] top-3 flex h-6 w-6 animate-pulse items-center justify-center rounded-full bg-slate-300 text-[11px] font-bold text-white">{run.steps.length + 1}</span>
            <div className="rounded-xl border border-dashed border-slate-300 p-4 text-[13px] text-slate-500">{run.policy === 'llm' ? 'Agentul citește rezultatul și alege pasul următor…' : 'Rulează pasul următor…'}</div>
          </li>}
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
