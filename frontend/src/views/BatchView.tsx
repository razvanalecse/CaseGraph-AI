import { useEffect, useRef, useState } from 'react'
import { ArrowRight, Download, FlaskConical, Gauge, History, Play, ShieldAlert, Square, Timer, Zap } from 'lucide-react'
import { j } from '../http'

const TONE: Record<string, string> = {
  clear: 'bg-emerald-500 shadow-sm', request_evidence: 'bg-amber-400 shadow-sm',
  human_review: 'bg-rose-500 shadow-sm', error: 'bg-slate-500',
}
const LABEL: Record<string, string> = { clear: 'Fără probleme deschise', request_evidence: 'Cere documente', human_review: 'Revizuire umană' }
const SHORT: Record<string, string> = { clear: 'fără probleme', request_evidence: 'cere documente', human_review: 'analist' }

export default function BatchView({ onOpen }: { onOpen: (id: string) => void }) {
  const [tiles, setTiles] = useState<any[]>([])
  const [n, setN] = useState(0)
  const [done, setDone] = useState<any>(null)
  const [batch, setBatch] = useState<string | null>(null)
  const [save, setSave] = useState(false)
  const [workers, setWorkers] = useState(4)
  const [scope, setScope] = useState('all')
  const [scopes, setScopes] = useState<any>(null)
  const [policy, setPolicy] = useState<{ key: string; value: string }>({ key: '', value: '' })
  const [manual, setManual] = useState(20)
  const [hover, setHover] = useState<any>(null)
  const [hist, setHist] = useState<any[]>([])
  const [elapsed, setElapsed] = useState(0)
  const t0 = useRef(0)
  const loadMeta = () => { j('/api/batch/scopes').then(setScopes); j('/api/batch/history').then(setHist) }
  useEffect(() => { loadMeta() }, [])
  const running = !!batch && !done

  const start = () => {
    setTiles([]); setDone(null); setN(0); t0.current = performance.now()
    const p = new URLSearchParams({ save: save && !policy.key ? '1' : '0', workers: String(workers), scope })
    if (policy.key && policy.value !== '') { p.set('policy_key', policy.key); p.set('policy_value', policy.value) }
    const es = new EventSource(`/api/batch/stream?${p}`)
    const tick = setInterval(() => setElapsed(performance.now() - t0.current), 50)
    es.addEventListener('start', (e: MessageEvent) => { const d = JSON.parse(e.data); setBatch(d.batch_id); setN(d.n) })
    es.addEventListener('case', (e: MessageEvent) => { const d = JSON.parse(e.data); setTiles(t => [...t, d]) })
    es.addEventListener('done', (e: MessageEvent) => { setDone(JSON.parse(e.data)); es.close(); clearInterval(tick); setElapsed(performance.now() - t0.current); loadMeta() })
    es.onerror = () => { es.close(); clearInterval(tick); setBatch(null) }
  }
  const stop = () => batch && fetch(`/api/batch/${batch}/cancel`, { method: 'POST' })
  const exportCsv = () => {
    const cols = ['case_id', 'routing', 'before', 'changed', 'open', 'forensics', 'ms', 'description']
    const csv = [cols.join(';'), ...tiles.map(t => cols.map(c => `"${String(t[c] ?? '').replaceAll('"', '""')}"`).join(';'))].join('\n')
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob(['﻿' + csv], { type: 'text/csv;charset=utf-8' }))
    a.download = `lot_${done?.batch_id ?? 'rezultate'}.csv`; a.click()
  }
  const count = (r: string) => tiles.filter(t => t.routing === r).length
  const forensic = tiles.filter(t => t.forensics === 'high').length
  const engineMs = tiles.reduce((s, t) => s + (t.ms ?? 0), 0)
  const wall = done?.total_ms ?? elapsed
  const perHour = wall ? Math.round(tiles.length / (wall / 3_600_000)) : 0
  const changed = tiles.filter(t => t.changed)
  const pol = scopes?.policies?.[policy.key]

  return (
    <div className="relative min-h-full p-8 text-slate-700">
      <div className="relative mx-auto max-w-7xl space-y-5">
        <div>
          <h1 className="text-[24px] font-semibold tracking-tight text-slate-900">Tot portofoliul, într-o singură trecere</h1>
          <p className="mt-1 max-w-3xl text-sm text-slate-500">Fiecare dosar trece prin reguli, investigator, critic, planificator și criminalistică. Timpii sunt reali, măsurați pe acest calculator, fără apeluri LLM. Simularea de politică rulează cu un prag schimbat temporar și arată ce verdicte s-ar schimba, fără să salveze nimic.</p>
        </div>

        <div className="grid gap-3 rounded-2xl border border-slate-200 bg-white p-4 md:grid-cols-[1fr_1fr_1.6fr_auto]">
          <label className="text-[12px] text-slate-500">Ce procesez
            <select value={scope} onChange={e => setScope(e.target.value)} className="mt-1 block w-full rounded-lg border border-slate-200 bg-white px-2 py-2 text-sm text-slate-900">
              <option value="all">Toate dosarele ({scopes?.all ?? '…'})</option>
              <option value="new">Neanalizate ({scopes?.new ?? 0})</option>
              {Object.entries(scopes?.routing ?? {}).map(([k, v]: any) => <option key={k} value={`routing:${k}`}>{LABEL[k]} ({v})</option>)}
              {(scopes?.sources?.real ?? 0) > 0 && <option value="source:real">Documente reale ({scopes.sources.real})</option>}
              {Object.entries(scopes?.families ?? {}).map(([k, v]: any) => <option key={k} value={`family:${k}`}>Scenariu {k} ({v})</option>)}
            </select></label>
          <label className="text-[12px] text-slate-500">Fire de lucru în paralel
            <div className="mt-1 flex rounded-lg border border-slate-200 bg-white p-0.5">{[1, 2, 4, 8].map(w => <button key={w} onClick={() => setWorkers(w)} className={`flex-1 rounded-md py-1.5 text-sm ${workers === w ? 'bg-brand-500 text-white' : 'text-slate-500'}`}>{w}</button>)}</div></label>
          <label className="text-[12px] text-slate-500"><span className="inline-flex items-center gap-1"><FlaskConical size={12} /> Simulare de politică (opțional)</span>
            <div className="mt-1 flex gap-2">
              <select value={policy.key} onChange={e => setPolicy({ key: e.target.value, value: e.target.value ? String(scopes.policies[e.target.value].value) : '' })} className="flex-1 rounded-lg border border-slate-200 bg-white px-2 py-2 text-sm text-slate-900">
                <option value="">fără: pragurile actuale</option>
                {Object.entries(scopes?.policies ?? {}).map(([k, v]: any) => <option key={k} value={k}>{v.label} (acum {v.value})</option>)}
              </select>
              {policy.key && <input type="number" value={policy.value} min={pol?.min} max={pol?.max} step="any" onChange={e => setPolicy({ ...policy, value: e.target.value })} className="w-24 rounded-lg border border-brand-400/50 bg-white px-2 text-sm text-slate-900" />}
            </div></label>
          <div className="flex flex-col justify-end gap-2">
            <label className={`flex items-center gap-2 text-[12px] ${policy.key ? 'opacity-40' : 'text-slate-500'}`}><input type="checkbox" disabled={!!policy.key} checked={save && !policy.key} onChange={e => setSave(e.target.checked)} /> salvează rezultatele</label>
            {running ? <button onClick={stop} className="inline-flex items-center justify-center gap-2 rounded-xl bg-rose-600 px-5 py-2.5 text-sm font-semibold text-white"><Square size={15} /> Oprește</button>
              : <button onClick={start} className="inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-brand-500 to-violet-500 px-5 py-2.5 text-sm font-semibold text-white shadow-sm"><Play size={16} /> {policy.key ? 'Simulează' : tiles.length ? 'Rulează din nou' : 'Pornește lotul'}</button>}
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3 md:grid-cols-6">
          <Big icon={Gauge} label="Procesate" value={`${tiles.length}${n ? ` / ${n}` : ''}`} />
          <Big icon={Timer} label="Timp real" value={wall ? `${(wall / 1000).toFixed(2)} s` : '–'} sub={tiles.length ? `${workers} fire · motor ${(engineMs / 1000).toFixed(2)} s` : ''} />
          <Big icon={Zap} label="Accelerare" value={wall && engineMs ? `×${(engineMs / wall).toFixed(1)}` : '–'} sub="față de un singur fir" />
          <Big icon={Zap} label="Capacitate" value={perHour ? perHour.toLocaleString('ro-RO') : '–'} sub="dosare / oră" />
          <Big icon={Timer} label="Echivalent manual" value={tiles.length ? `${(tiles.length * manual / 60).toFixed(1)} h` : '–'} sub={<span>la <input type="number" value={manual} min={1} onChange={e => setManual(Number(e.target.value) || 1)} className="w-10 rounded bg-slate-100 px-1 text-center text-slate-900" /> min / dosar</span>} />
          <Big icon={ShieldAlert} label="Verdicte schimbate" value={`${changed.length}`} tone={changed.length ? 'text-amber-600' : 'text-slate-900'} sub="față de ultima analiză salvată" />
        </div>

        {done?.policy && (
          <div className="pop-in rounded-2xl border border-violet-400/30 bg-violet-500/10 p-5">
            <div className="flex items-center gap-2 text-[12px] font-semibold uppercase tracking-wider text-violet-300"><FlaskConical size={14} /> Rezultatul simulării</div>
            <div className="mt-2 text-lg text-slate-900">Dacă „{done.policy.label}” ar fi <b>{done.policy.value}</b>, {done.changed.length ? <><b>{done.changed.length} dosare</b> și-ar schimba verdictul.</> : 'niciun verdict nu s-ar schimba.'}</div>
            <div className="mt-1 text-[12.5px] text-violet-200/70">Simulare: nicio analiză reală nu a fost suprascrisă, iar pragul real a rămas neschimbat.</div>
          </div>)}

        <div className="grid gap-5 lg:grid-cols-[1fr_340px]">
          <div className="rounded-3xl border border-slate-200 bg-white p-5">
            <div className="mb-3 flex flex-wrap gap-4 text-[12.5px]">
              {(['clear', 'request_evidence', 'human_review'] as const).map(r => <span key={r} className="flex items-center gap-2"><span className={`h-3 w-3 rounded ${TONE[r]}`} />{LABEL[r]} <b className="tabular text-slate-900">{count(r)}</b></span>)}
              <span className="flex items-center gap-2"><span className="h-3 w-3 rounded ring-2 ring-rose-400" />document editat <b className="text-slate-900">{forensic}</b></span>
              <span className="flex items-center gap-2"><span className="h-3 w-3 rounded ring-2 ring-violet-400" />verdict schimbat</span>
              <span className="ml-auto text-slate-500">ceas: {(elapsed / 1000).toFixed(1)} s</span>
            </div>
            <div className="grid grid-cols-[repeat(auto-fill,minmax(28px,1fr))] gap-1.5">
              {Array.from({ length: Math.max(n, tiles.length, 96) }).map((_, i) => {
                const t = tiles[i]
                return <button key={i} onMouseEnter={() => setHover(t)} onMouseLeave={() => setHover(null)} onClick={() => t && onOpen(t.case_id)}
                  className={`aspect-square rounded-md transition-all duration-300 ${t ? `${TONE[t.error ? 'error' : t.routing]} pop-in ${t.changed ? 'ring-2 ring-violet-300 ring-offset-2 ring-offset-white' : t.forensics === 'high' ? 'ring-2 ring-rose-300 ring-offset-2 ring-offset-white' : ''}` : 'bg-slate-100'}`} />
              })}
            </div>
            <div className="mt-4 min-h-[56px] rounded-xl bg-slate-50 p-3 text-[12.5px]">
              {hover ? <>
                <div className="flex flex-wrap items-center gap-2"><b className="font-mono text-slate-900">{hover.case_id}</b><span className="text-slate-500">· {LABEL[hover.routing] ?? hover.error}</span><span className="text-slate-500">· {hover.ms} ms · {hover.open} întrebări deschise</span>
                  {hover.changed && <span className="rounded-full bg-brand-50 px-2 text-brand-700">era: {SHORT[hover.before]}</span>}
                  {hover.forensics === 'high' && <span className="rounded-full bg-rose-50 px-2 text-rose-700">document editat</span>}</div>
                <div className="mt-1 text-slate-500">{hover.description}</div>
                {hover.action && <div className="mt-1 text-amber-200/80">Următorul pas: {hover.action}</div>}
              </> : <span className="text-slate-500">Treci cu mouse-ul peste un dosar pentru detalii; clic îl deschide.</span>}
            </div>
            {done && <div className="mt-3 flex items-center gap-3 text-[13px] text-emerald-200">
              <span><b>{done.cases} dosare în {(done.total_ms / 1000).toFixed(2)} s</b>{done.cancelled ? ' (oprit)' : ''}. {done.policy ? 'Simulare, nimic salvat.' : save ? 'Rezultatele sunt salvate și au intrat în coada de lucru.' : 'Rezultatele nu au fost salvate.'}</span>
              <button onClick={exportCsv} className="ml-auto inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-[12.5px] text-slate-700 hover:bg-slate-100"><Download size={13} /> CSV</button>
            </div>}
          </div>
          <div className="space-y-4">
            <div className="rounded-2xl border border-slate-200 bg-white p-4">
              <div className="text-[12px] font-semibold uppercase tracking-wider text-slate-500">Verdicte schimbate</div>
              {changed.length === 0 && <div className="mt-2 text-[12.5px] text-slate-500">{tiles.length ? 'Niciunul față de ultima analiză salvată.' : 'Apar aici după rulare.'}</div>}
              <div className="mt-2 max-h-64 space-y-1.5 overflow-y-auto">
                {changed.map(t => <button key={t.case_id} onClick={() => onOpen(t.case_id)} className="flex w-full items-center gap-2 rounded-lg bg-slate-50 px-2.5 py-1.5 text-left text-[12px] hover:bg-slate-50">
                  <span className="font-mono text-slate-900">{t.case_id}</span><span className="ml-auto text-slate-500">{SHORT[t.before]}</span><ArrowRight size={12} className="text-slate-500" /><span className="text-amber-200">{SHORT[t.routing]}</span></button>)}
              </div>
            </div>
            <div className="rounded-2xl border border-slate-200 bg-white p-4">
              <div className="flex items-center gap-1.5 text-[12px] font-semibold uppercase tracking-wider text-slate-500"><History size={13} /> Istoric rulări</div>
              <div className="mt-2 max-h-72 space-y-1.5 overflow-y-auto">
                {hist.map(h => (
                  <div key={h.batch_id} className="rounded-lg bg-slate-50 px-2.5 py-2 text-[11.5px]">
                    <div className="flex items-center gap-2 text-slate-600"><span className="tabular">{h.started_at.slice(5, 16).replace('T', ' ')}</span><span className="truncate text-slate-500" title={h.scope}>{scopeRo(h.scope, scopes?.policies)}</span><span className="ml-auto tabular">{h.cases} · {(h.total_ms / 1000).toFixed(1)} s</span></div>
                    <div className="mt-0.5 flex gap-2 text-slate-500"><span>{h.workers} fire</span>{h.saved ? <span className="text-emerald-600">salvat</span> : <span>nesalvat</span>}{h.changed.length > 0 && <span className="text-amber-600">{h.changed.length} schimbări</span>}<span className="ml-auto">{h.started_by}</span></div>
                  </div>))}
                {hist.length === 0 && <div className="text-[12.5px] text-slate-500">Nicio rulare încă.</div>}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

function Big({ icon: Icon, label, value, sub, tone = 'text-slate-900' }: { icon: any; label: string; value: string; sub?: any; tone?: string }) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4">
      <div className="flex items-center gap-1.5 text-[11px] uppercase tracking-wider text-slate-500"><Icon size={13} />{label}</div>
      <div className={`mt-2 text-[24px] font-bold tabular ${tone}`}>{value}</div>
      {sub && <div className="text-[11px] text-slate-500">{sub}</div>}
    </div>
  )
}


// "all · simulare tolerances.certificate_max_age_days=365" -> "toate dosarele · simulare: vechime maximă adeverință = 365"
function scopeRo(scope: string, policies?: Record<string, any>) {
  const [what, sim] = scope.split(' · simulare ')
  const SC: Record<string, string> = { all: 'toate dosarele', new: 'dosarele noi' }
  const base = SC[what] ?? what.replace(/^routing:/, 'verdict ').replace(/^family:/, 'scenariul ').replace(/^source:real/, 'documente reale')
  if (!sim) return base
  const [k, v] = sim.split('=')
  return `${base} · simulare: ${policies?.[k]?.label ?? k} = ${v}`
}
