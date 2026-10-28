import { useEffect, useRef, useState } from 'react'
import { Bot, CheckCircle2, ChevronDown, Play, RotateCcw, Settings2, Timer, UserRound } from 'lucide-react'
import { j } from '../http'

const STEPS: [string, number][] = [
  ['Deschide documentele și le sortează pe tip', 1], ['Preia identitatea, angajatorul și contul', 2],
  ['Validează CNP, IBAN și CUI', 0.5], ['Compară venitul între documente', 1.5],
  ['Identifică încasările salariale din extras', 2], ['Verifică integritatea documentelor', 1],
  ['Verifică ratele și gradul de îndatorare', 1.5], ['Consultă sancțiunile și datele angajatorului', 1],
  ['Pregătește cererea de documente, dacă e necesară', 1], ['Precompletează fișa de credit', 1.5],
]
const AGENT_RO: Record<string, string> = {
  extract: 'Citire documente și proveniență', resolve: 'Identitate și angajator', verify: 'Verificări încrucișate',
  investigate: 'Explicații pentru diferențe', criticize: 'Controlul explicațiilor', plan: 'Planificarea documentelor necesare', report: 'Rezumat cu dovezi',
}
const SPEED = 1 // one hypothetical manual minute per display second
const KEY = 'cg.race.minutes.v2'
const defaults = STEPS.map(s => s[1])
function loadMinutes() {
  try { const a = JSON.parse(localStorage.getItem(KEY) ?? 'null'); return Array.isArray(a) && a.length === STEPS.length && a.every(x => Number.isFinite(x) && x >= 0 && x <= 120) && a.some(x => x > 0) ? a : defaults } catch { return defaults }
}
const fmt = (m: number) => `${m.toLocaleString('en-GB', { maximumFractionDigits: 1 })} min`

export default function RaceView({ onOpen }: { onOpen: (id: string) => void }) {
  const [caseId, setCaseId] = useState('s03-00-m')
  const [cases, setCases] = useState<any[]>([])
  const [minutes, setMinutes] = useState<number[]>(loadMinutes)
  const [settings, setSettings] = useState(false)
  const [manualMin, setManualMin] = useState(0)
  const [running, setRunning] = useState(false)
  const [manualRunning, setManualRunning] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [agent, setAgent] = useState<{ stages: any[]; total: number; formOk: boolean } | null>(null)
  const raf = useRef(0)
  const controller = useRef<AbortController | null>(null)
  const mounted = useRef(true)
  const total = minutes.reduce((s, m) => s + m, 0)
  const busy = running || manualRunning
  useEffect(() => { j('/api/cases').then((d: any) => setCases((Array.isArray(d) ? d : d.cases ?? []).filter((c: any) => !String(c.case_id).startsWith('up-')))).catch(e => setError(e.message)) }, [])
  useEffect(() => { try { localStorage.setItem(KEY, JSON.stringify(minutes)) } catch { /* restricted browser storage */ } }, [minutes])
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; cancelAnimationFrame(raf.current); controller.current?.abort() } }, [])
  const start = async () => {
    if (busy) return
    setRunning(true); setManualRunning(true); setManualMin(0); setAgent(null); setError(null)
    cancelAnimationFrame(raf.current)
    const ctrl = new AbortController(); controller.current = ctrl
    const t0 = performance.now()
    const tick = (t: number) => {
      const m = Math.min(total, (t - t0) / 1000 * SPEED)
      setManualMin(m)
      if (m < total) raf.current = requestAnimationFrame(tick); else setManualRunning(false)
    }
    raf.current = requestAnimationFrame(tick)
    try {
      const a0 = performance.now()
      const r = await j(`/api/cases/${caseId}/investigate`, { method: 'POST', body: JSON.stringify({ use_llm: false }), signal: ctrl.signal })
      const f0 = performance.now()
      let formOk = true
      try { await j(`/api/cases/${caseId}/credit-form`, { signal: ctrl.signal }) } catch (e) { if (ctrl.signal.aborted) throw e; formOk = false }
      if (!mounted.current) return
      setAgent({ stages: [...(r.result?.log ?? []), { stage: 'form', duration_ms: performance.now() - f0 }], total: performance.now() - a0, formOk })
    } catch (e) {
      if (mounted.current && !ctrl.signal.aborted) { setError(e instanceof Error ? e.message : 'Analiza nu a putut fi finalizată.'); cancelAnimationFrame(raf.current); setManualRunning(false) }
    } finally { if (mounted.current) setRunning(false) }
  }
  let acc = 0
  const doneIdx = minutes.findIndex(m => (acc += m) > manualMin)
  const manualDone = manualMin >= total
  const change = (i: number, value: number) => { setMinutes(a => a.map((x, n) => n === i ? Math.min(120, Math.max(0, Number.isFinite(value) ? value : 0)) : x)); setAgent(null); setManualMin(0) }
  return <div className="mx-auto max-w-7xl space-y-6 p-5 md:p-8">
    <div className="flex flex-wrap items-end gap-4">
      <div><div className="text-xs font-semibold uppercase tracking-wider text-slate-400">Comparație transparentă</div><h1 className="mt-2 text-2xl font-semibold tracking-tight text-slate-900">Manual vs. agenți</h1><p className="mt-2 max-w-2xl text-sm leading-relaxed text-slate-500">Un scenariu manual ales de tine, alături de durata măsurată a motorului. Estimările manuale sunt ipoteze de lucru; le poți calibra după echipa ta.</p></div>
      <button onClick={() => setSettings(s => !s)} disabled={busy} className="ml-auto inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-600 disabled:opacity-50"><Settings2 size={16} /> Ajustează timpii <ChevronDown size={14} /></button>
    </div>
    <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-slate-200 bg-white p-4">
      <label htmlFor="race-case" className="text-xs font-semibold text-slate-500">Dosar de test</label>
      <select id="race-case" value={caseId} onChange={e => { setCaseId(e.target.value); setAgent(null); setManualMin(0) }} disabled={busy} className="min-w-0 flex-1 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm text-slate-800">
        {(cases.length ? cases : [{ case_id: 's03-00-m' }]).map((c: any) => <option key={c.case_id} value={c.case_id}>{c.case_id}{c.description ? ` · ${c.description}` : ''}</option>)}
      </select>
      <button onClick={start} disabled={busy || total <= 0} className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50">{agent || manualMin ? <RotateCcw size={16} /> : <Play size={16} />} {busy ? 'În desfășurare…' : agent || manualMin ? 'Rulează din nou' : 'Pornește comparația'}</button>
    </div>
    {settings && <div className="rounded-2xl border border-sky-200 bg-sky-50/50 p-5"><div className="flex flex-wrap items-center justify-between gap-2"><div><h2 className="text-sm font-semibold text-slate-800">Scenariu inițial: {fmt(defaults.reduce((a, b) => a + b, 0))}</h2><p className="mt-1 text-xs text-slate-500">Exemplu prudent pentru un dosar simplu, cu documente lizibile. Nu este un timp validat prin studiu. Pune 0 pentru un pas deja automatizat sau neaplicabil.</p></div><button disabled={busy} onClick={() => { setMinutes(defaults); setAgent(null); setManualMin(0) }} className="text-xs font-medium text-sky-700 underline">Resetează scenariul</button></div><div className="mt-4 grid gap-3 md:grid-cols-2">{STEPS.map(([label], i) => <label key={label} className="flex items-center justify-between gap-3 text-xs text-slate-600">{label}<span className="flex shrink-0 items-center gap-1.5"><input aria-label={`Minute: ${label}`} disabled={busy} type="number" min="0" max="120" step="0.5" value={minutes[i]} onChange={e => change(i, e.target.valueAsNumber)} className="w-16 rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-right" />min</span></label>)}</div></div>}
    {error && <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">{error}</div>}
    <div className="grid gap-5 lg:grid-cols-2">
      <div className="rounded-2xl border border-slate-200 bg-white p-5">
        <div className="flex items-center gap-3"><div className="flex h-11 w-11 items-center justify-center rounded-xl bg-slate-100 text-slate-500"><UserRound size={21} /></div><div><h2 className="text-sm font-semibold text-slate-900">Analist · scenariu manual</h2><p className="mt-0.5 text-xs text-slate-400">Estimare editabilă, pentru pașii selectați</p></div><div className="ml-auto text-right"><div className="text-2xl font-semibold tabular text-slate-900">{fmt(manualMin)}</div><div className="text-xs text-slate-400">din {fmt(total)}</div></div></div>
        <div className="mt-5 h-1.5 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-slate-400" style={{ width: `${total ? manualMin / total * 100 : 0}%` }} /></div>
        <ol className="mt-4 space-y-1">{STEPS.map(([label], i) => { const done = manualDone || i < doneIdx; const active = manualRunning && i === doneIdx; return <li key={label} className={`flex items-center gap-2.5 rounded-lg px-2 py-2 text-xs ${active ? 'bg-amber-50 text-amber-800' : done ? 'text-slate-500' : 'text-slate-400'}`}>{done ? <CheckCircle2 size={14} /> : active ? <Timer size={14} /> : <span className="h-3.5 w-3.5 shrink-0 rounded-full border border-slate-200" />}<span className="flex-1">{label}</span><span className="tabular">{fmt(minutes[i])}</span></li> })}</ol>
        <p className="mt-3 border-t border-slate-100 pt-3 text-[11px] text-slate-400">Animație accelerată: 1 secundă pe ecran = 1 minut estimat. Nu cronometrează un analist.</p>
      </div>
      <div className="rounded-2xl border border-brand-100 bg-white p-5">
        <div className="flex items-center gap-3"><div className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-50 text-brand-600"><Bot size={21} /></div><div><h2 className="text-sm font-semibold text-slate-900">Motor CaseGraph</h2><p className="mt-0.5 text-xs text-slate-400">Reguli și agenți deterministici · fără LLM</p></div><div className="ml-auto text-right"><div className="text-2xl font-semibold tabular text-brand-700">{agent ? `${(agent.total / 1000).toLocaleString('en-GB', { maximumFractionDigits: 2 })} s` : '—'}</div><div className="text-xs text-slate-400">{running ? 'se măsoară acum' : agent ? 'durată măsurată' : 'în așteptare'}</div></div></div>
        <div className="mt-5 h-1.5 overflow-hidden rounded-full bg-slate-100"><div className={`h-full rounded-full bg-brand-500 ${running ? 'animate-pulse' : ''}`} style={{ width: agent ? '100%' : running ? '15%' : '0%' }} /></div>
        <ol className="mt-4 space-y-1">{(agent?.stages ?? [...Object.keys(AGENT_RO).map(stage => ({ stage })), { stage: 'form' }]).map((s: any, i: number) => <li key={s.stage + i} className={`flex items-center gap-2.5 rounded-lg px-2 py-2 text-xs ${agent ? 'text-slate-700' : 'text-slate-400'}`}><CheckCircle2 size={14} className={agent ? 'text-emerald-500' : 'text-slate-200'} /><span className="flex-1">{s.stage === 'form' ? agent?.formOk === false ? 'Fișa de credit · indisponibilă' : 'Precompletarea fișei de credit' : AGENT_RO[s.stage] ?? s.stage}</span>{agent && <span className="tabular text-slate-400">{Number(s.duration_ms ?? 0).toLocaleString('en-GB', { maximumFractionDigits: 1 })} ms</span>}</li>)}</ol>
        <p className="mt-3 border-t border-slate-100 pt-3 text-[11px] leading-relaxed text-slate-400">Durata include răspunsul API și cererea fișei de credit. Documentele pot fi deja citite, iar serviciile externe pot folosi date memorate sau simulate; nu măsurăm aici un flux complet de la primirea dosarului.</p>
      </div>
    </div>
    {agent && <div className="race-finish flex flex-wrap items-center gap-4 rounded-2xl border border-sky-200 bg-sky-50 p-5"><div className="flex-1"><div className="text-base font-semibold text-sky-950">{fmt(total)} estimați pentru pașii manuali · {(agent.total / 1000).toLocaleString('en-GB', { maximumFractionDigits: 2 })} secunde măsurate pentru motor</div><p className="mt-1 text-xs leading-relaxed text-sky-800">Aceasta este o comparație orientativă între o ipoteză și o execuție software, nu o economie de timp demonstrată. Analistul verifică rezultatele, clarifică excepțiile și ia decizia finală.</p></div><button onClick={() => onOpen(caseId)} className="rounded-xl bg-ink-900 px-4 py-2.5 text-sm font-semibold text-white">Vezi rezultatele dosarului</button></div>}
  </div>
}
