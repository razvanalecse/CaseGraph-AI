import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { CheckCircle2, CircleDashed, CircleAlert, CircleHelp, Play, RotateCcw, Sparkles, Timer, Coins, Zap, Gauge } from 'lucide-react'
import { RULE_LABEL, STATUS_LABEL, type CaseResult, type Status } from '../api'
import { PIPELINE as AGENTS, AGENT_BY_ID, type AgentEvent } from '../agents'

// Stage geometry (logical 1200 x 560, scaled to fit).
const W = 1200, H = 560
const POS: Record<string, [number, number]> = {
  intake: [95, 300], extract: [250, 160], resolve: [410, 330], verify: [575, 160],
  investigate: [740, 330], criticize: [900, 160], plan: [1035, 330], report: [1120, 160],
  coordinate: [600, 468],                 // the coordinator agent: it hands each task to an agent and reads the result back
}
const ORDER = AGENTS.map(a => a.id)
const NODES = [...AGENTS, AGENT_BY_ID.coordinate].filter(Boolean)
const at = (agent: string) => POS[agent] ? agent : 'coordinate'   // an agent without a place on the stage speaks through the coordinator
// The agent each coordinator tool hands the work to: the coordinator's steps light up the agent doing the work.
const TOOL_AGENT: Record<string, string> = {
  read_documents: 'extract', read_with_ai: 'extract', check_authenticity: 'verify', cross_check: 'verify',
  investigate_income: 'investigate', attribute_payers_ai: 'investigate', review_explanations_ai: 'criticize',
  check_requirements: 'plan', check_loans: 'plan', check_property: 'plan', assess_affordability: 'plan', request_documents: 'plan',
  check_employer: 'resolve', screen_sanctions: 'resolve', write_summary_ai: 'report', finish: 'intake',
}
const place = (e: AgentEvent) => e.agent === 'coordinate' && e.kind === 'tool' ? (TOOL_AGENT[e.data?.tool] ?? 'coordinate') : at(e.agent)
const curve = (a: string, b: string) => {
  const [x1, y1] = POS[a], [x2, y2] = POS[b]
  const mx = (x1 + x2) / 2
  return `M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}`
}
const PACE_MS = 420          // visual pace between replayed events
const N_RULES = Object.keys(RULE_LABEL).length

type Token = { id: number; from: string; to: string; color: string }
const MISSION_ICON = { consistent: CheckCircle2, explained: Sparkles, contradicted: CircleAlert, insufficient_evidence: CircleHelp }
const MISSION_COLOR: Record<Status, string> = { consistent: 'text-emerald-400', explained: 'text-sky-400', contradicted: 'text-rose-400', insufficient_evidence: 'text-amber-400' }

export default function Arena({ id, result, onDone }: { id: string; result: CaseResult | null; onDone: () => void }) {
  const [queue, setQueue] = useState<AgentEvent[]>([])
  const [shown, setShown] = useState<AgentEvent[]>([])
  const [active, setActive] = useState<string | null>(null)
  const [tokens, setTokens] = useState<Token[]>([])
  const [mission, setMission] = useState<Record<string, Status | 'pending'>>({})
  const [counts, setCounts] = useState<Record<string, number>>({})
  const [mode, setMode] = useState<'idle' | 'live' | 'replay'>('idle')
  const [streamDone, setStreamDone] = useState<{ routing: string; duration_ms: number; llm?: any } | null>(null)
  const [engine, setEngine] = useState<'rules' | 'local' | 'claude'>('local')
  const useLlm = engine === 'claude'
  const coordinated = shown.some(e => e.agent === 'coordinate')
  const [err, setErr] = useState<string | null>(null)
  const lastAgent = useRef<string>('intake')
  const tokenId = useRef(0)
  const logRef = useRef<HTMLDivElement>(null)
  const [scale, setScale] = useState(1)
  const boxRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const el = boxRef.current
    if (!el) return
    const ro = new ResizeObserver(() => setScale(el.clientWidth / W))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  const reset = useCallback(() => {
    setShown([]); setActive(null); setTokens([]); setCounts({}); setStreamDone(null); setErr(null)
    setMission(Object.fromEntries(Object.keys(RULE_LABEL).map(r => [r, 'pending'])))
    lastAgent.current = 'intake'
  }, [])
  useEffect(() => { reset() }, [id, reset])
  // presentation mode: #/case/<id>/arena?autoplay replays the last run on open
  useEffect(() => {
    if (window.location.hash.includes('autoplay') && result?.events?.length) {
      reset(); setMode('replay'); setQueue(result.events as AgentEvent[])
    }
  }, [result, reset])

  // player: one event per PACE_MS, so a 20 ms run is watchable; real timings are shown in the log
  useEffect(() => {
    if (queue.length === 0) return
    const t = setTimeout(() => {
      const [e, ...rest] = queue
      setQueue(rest)
      setShown(s => [...s, e])
      const who = place(e)
      const handoff = e.agent === 'coordinate' && who !== 'coordinate'      // the coordinator sends the task out
      setActive(who)
      setCounts(c => ({ ...c, [who]: (c[who] ?? 0) + 1, ...(handoff ? { coordinate: (c.coordinate ?? 0) + 1 } : {}) }))
      if (who !== lastAgent.current || handoff) {
        const from = handoff ? 'coordinate' : lastAgent.current
        const tok = { id: tokenId.current++, from, to: who, color: AGENT_BY_ID[handoff ? 'coordinate' : who]?.color ?? '#fff' }
        setTokens(ts => [...ts, tok])
        setTimeout(() => setTokens(ts => ts.filter(x => x.id !== tok.id)), 800)
        lastAgent.current = who
      }
      if (e.kind === 'rule') setMission(m => ({ ...m, [e.data.rule_id]: e.data.outcome === 'pass' ? 'consistent' : m[e.data.rule_id] }))
      if (e.kind === 'status') setMission(m => ({ ...m, [e.data.rule_id]: e.data.status }))
      if (e.kind === 'done') { setActive(null); if (mode === 'live') onDone() }
    }, PACE_MS)
    return () => clearTimeout(t)
  }, [queue, mode, onDone])

  useEffect(() => { logRef.current?.scrollTo({ top: 1e9, behavior: 'smooth' }) }, [shown])

  const startLive = () => {
    reset(); setMode('live')
    const es = new EventSource(`/api/cases/${id}/investigate/stream?use_llm=${useLlm}&engine=${engine}`)
    es.addEventListener('event', m => setQueue(q => [...q, JSON.parse((m as MessageEvent).data)]))
    es.addEventListener('done', m => { setStreamDone(JSON.parse((m as MessageEvent).data)); es.close() })
    es.addEventListener('error', m => {
      const data = (m as MessageEvent).data
      if (data) setErr(JSON.parse(data).message)
      es.close()
    })
  }
  const startReplay = () => {
    if (!result?.events?.length) return
    reset(); setMode('replay'); setQueue(result.events as AgentEvent[])
  }

  const done = shown.at(-1)?.kind === 'done'
  const routing = done ? (shown.at(-1)!.data.routing as string) : null
  const realMs = shown.at(-1)?.t ?? 0
  const missionVals = Object.values(mission)
  const closed = missionVals.filter(v => v === 'consistent' || v === 'explained').length
  const latestBy = useMemo(() => {
    const m: Record<string, AgentEvent> = {}
    shown.forEach(e => { m[place(e)] = e })
    return m
  }, [shown])
  const activeEvent = active ? latestBy[active] : null

  return (
    <div className="overflow-hidden rounded-2xl border border-ink-700 bg-ink-950 text-slate-200 shadow-xl">
      {/* HUD */}
      <div className="flex flex-wrap items-center gap-x-6 gap-y-2 border-b border-white/10 bg-ink-900/80 px-5 py-3">
        <div className="text-xs font-semibold uppercase tracking-[.2em] text-brand-400">Analiză pas cu pas</div>
        <Hud icon={Timer} label="timp real" value={`${realMs < 10 ? realMs.toFixed(1) : realMs.toFixed(0)} ms`} />
        <Hud icon={Zap} label="evenimente" value={String(shown.length)} />
        <Hud icon={Gauge} label="misiune" value={`${closed}/${N_RULES} închise`} />
        <Hud icon={Coins} label="AI" value={streamDone?.llm?.calls ? `${streamDone.llm.calls} apeluri` : engine === 'claude' ? 'Claude' : engine === 'local' ? 'model local' : 'fără AI'} />
        <div className="ml-auto flex flex-wrap items-center gap-2">
          <div className="flex rounded-lg border border-white/15 p-0.5 text-[11.5px]">
            {([['rules', 'Reguli · instant'], ['local', 'Coordonator · model local'], ['claude', 'Coordonator · Claude']] as const).map(([k, l]) => (
              <button key={k} onClick={() => setEngine(k)} className={`rounded-md px-2.5 py-1 ${engine === k ? 'bg-white/15 font-semibold text-white' : 'text-slate-400 hover:text-slate-200'}`}>{l}</button>))}
          </div>
          <button onClick={startReplay} disabled={!result?.events?.length || queue.length > 0}
            className="inline-flex items-center gap-1.5 rounded-lg border border-white/15 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-white/5 disabled:opacity-40">
            <RotateCcw size={14} /> Reluare
          </button>
          <button onClick={startLive} disabled={queue.length > 0}
            className="inline-flex items-center gap-1.5 rounded-lg bg-brand-500 px-3.5 py-1.5 text-xs font-semibold text-white shadow-sm hover:bg-brand-600 disabled:opacity-40">
            <Play size={14} /> Lansează investigația
          </button>
        </div>
      </div>

      <div className="grid lg:grid-cols-[1fr_300px]">
        {/* stage */}
        <div ref={boxRef} className="arena-bg relative" style={{ height: H * scale }}>
          <div className="arena-grid absolute inset-0" />
          <div className="absolute left-0 top-0 origin-top-left" style={{ width: W, height: H, transform: `scale(${scale})` }}>
            <svg width={W} height={H} className="absolute inset-0">
              <defs>
                <linearGradient id="road" x1="0" x2="1"><stop offset="0" stopColor="#2556e0" stopOpacity=".5" /><stop offset="1" stopColor="#10b981" stopOpacity=".5" /></linearGradient>
              </defs>
              {ORDER.slice(0, -1).map((a, i) => {
                const b = ORDER[i + 1]
                const hot = active === b || active === a
                return (
                  <g key={a}>
                    <path d={curve(a, b)} stroke="rgba(129,144,255,.12)" strokeWidth={14} fill="none" strokeLinecap="round" />
                    <path d={curve(a, b)} stroke="url(#road)" strokeWidth={2} fill="none" className={hot ? 'road-active' : ''} opacity={hot ? 1 : .55} />
                  </g>
                )
              })}
              {coordinated && ORDER.map(a => (
                <path key={`c-${a}`} d={curve('coordinate', a)} stroke="rgba(167,139,250,.28)" strokeWidth={1.5} strokeDasharray="4 6" fill="none"
                  className={active === a ? 'road-active' : ''} />))}
            </svg>

            {tokens.map(t => (
              <div key={t.id} className="token absolute left-0 top-0 h-3.5 w-3.5 rounded-full"
                style={{ offsetPath: `path('${curve(t.from, t.to)}')`, background: t.color, boxShadow: `0 0 16px 4px ${t.color}` }} />
            ))}

            {NODES.filter(a => a.id !== 'coordinate' || coordinated || engine !== 'rules').map(a => {
              const [x, y] = POS[a.id]
              const Icon = a.icon
              const isActive = active === a.id
              const n = counts[a.id] ?? 0
              return (
                <div key={a.id} className="absolute" style={{ left: x - 46, top: y - 46, width: 92 }}>
                  <div className="relative mx-auto h-[92px] w-[92px]">
                    {isActive && <div className="ring-pulse absolute inset-0 rounded-full" style={{ boxShadow: `0 0 0 3px ${a.color}` }} />}
                    <div className={`relative flex h-full w-full items-center justify-center rounded-full border transition-all duration-300 ${isActive ? 'scale-110' : n ? '' : 'opacity-60'}`}
                      style={{ background: `radial-gradient(circle at 30% 25%, ${a.color}55, #111833 70%)`, borderColor: `${a.color}${isActive ? 'ff' : '66'}`,
                        boxShadow: isActive ? `0 0 38px 6px ${a.glow}` : n ? `0 0 14px ${a.glow}` : 'none' }}>
                      <Icon size={34} color={a.color} strokeWidth={1.6} />
                    </div>
                    {n > 0 && (
                      <div className="absolute -right-1 -top-1 flex h-6 min-w-6 items-center justify-center rounded-full border border-white/20 bg-ink-800 px-1.5 text-[11px] font-bold tabular" style={{ color: a.color }}>{n}</div>
                    )}
                    {a.kind === 'agent' && (
                      <div className="absolute -bottom-1 left-1/2 -translate-x-1/2 rounded-full border border-violet-400/40 bg-violet-500/20 px-1.5 text-[9px] font-semibold uppercase tracking-wider text-violet-200">AI</div>
                    )}
                  </div>
                  <div className="mt-2 text-center">
                    <div className="text-[12px] font-semibold text-white">{a.ro}</div>
                    <div className="text-[10px] uppercase tracking-wider text-slate-500">{a.name}</div>
                  </div>
                </div>
              )
            })}

            {activeEvent && (() => {
              const [x, y] = POS[place(activeEvent)]
              const above = y > 250
              const left = Math.min(Math.max(x - 150, 10), W - 310)
              return (
                <div key={shown.length} className="pop-in absolute w-[300px] rounded-xl border border-white/15 bg-ink-800/95 p-3 text-[12px] leading-snug text-slate-100 shadow-2xl backdrop-blur"
                  style={{ left, top: above ? y - 170 : y + 95 }}>
                  <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider" style={{ color: AGENT_BY_ID[activeEvent.agent]?.color }}>
                    {AGENT_BY_ID[activeEvent.agent]?.ro} · {activeEvent.kind}{activeEvent.data?.llm ? ' · LLM' : ''}
                  </div>
                  {activeEvent.text}
                </div>
              )
            })()}

            {done && routing && (
              <div className="pop-in absolute left-1/2 top-6 -translate-x-1/2 rounded-2xl border px-6 py-3 text-center shadow-2xl backdrop-blur"
                style={{ borderColor: routing === 'clear' ? '#10b981' : routing === 'human_review' ? '#f43f5e' : '#f59e0b', background: 'rgba(17,24,51,.9)' }}>
                <div className="text-[10px] font-semibold uppercase tracking-[.25em] text-slate-400">Investigație încheiată</div>
                <div className="text-lg font-bold" style={{ color: routing === 'clear' ? '#34d399' : routing === 'human_review' ? '#fb7185' : '#fbbf24' }}>
                  {routing === 'clear' ? 'Fără probleme deschise' : routing === 'human_review' ? 'Revizuire umană necesară' : 'Cere documente suplimentare'}
                </div>
              </div>
            )}
            {mode === 'idle' && (
              <div className="absolute inset-x-0 bottom-6 text-center text-sm text-slate-400">
                Apasă <b className="text-white">Lansează investigația</b> ca să vezi agenții lucrând pe acest dosar, sau <b className="text-white">Reluare</b> pentru ultima rulare.
              </div>
            )}
          </div>
        </div>

        {/* mission panel */}
        <div className="border-l border-white/10 bg-ink-900/60 p-4">
          <div className="mb-2 flex items-center justify-between">
            <div className="text-xs font-semibold uppercase tracking-[.2em] text-slate-400">Misiune · {N_RULES} verificări</div>
            <div className="text-xs tabular text-slate-400">{closed}/{N_RULES}</div>
          </div>
          <div className="mb-3 h-1.5 overflow-hidden rounded-full bg-white/10">
            <div className="h-full rounded-full bg-gradient-to-r from-brand-500 to-emerald-400 transition-all duration-500" style={{ width: `${closed / N_RULES * 100}%` }} />
          </div>
          <ul className="space-y-1">
            {Object.keys(RULE_LABEL).map(r => {
              const st = mission[r] ?? 'pending'
              const Icon = st === 'pending' ? CircleDashed : MISSION_ICON[st]
              return (
                <li key={r} className="flex items-center gap-2 text-[12px]">
                  <Icon size={15} className={st === 'pending' ? 'text-slate-600' : MISSION_COLOR[st]} />
                  <span className="font-mono text-[10px] text-slate-500">{r}</span>
                  <span className={st === 'pending' ? 'text-slate-500' : 'text-slate-200'}>{RULE_LABEL[r]}</span>
                  {st !== 'pending' && st !== 'consistent' && <span className={`ml-auto text-[10px] ${MISSION_COLOR[st]}`}>{STATUS_LABEL[st]}</span>}
                </li>
              )
            })}
          </ul>
        </div>
      </div>

      {/* combat log */}
      <div ref={logRef} className="scroll-thin h-44 overflow-y-auto border-t border-white/10 bg-black/30 px-5 py-2 font-mono text-[11.5px]">
        {shown.map((e, i) => (
          <div key={i} className="pop-in flex gap-3 py-0.5">
            <span className="w-16 shrink-0 text-right tabular text-slate-500">{e.t.toFixed(1)} ms</span>
            <span className="w-28 shrink-0 font-semibold" style={{ color: AGENT_BY_ID[e.agent]?.color }}>{AGENT_BY_ID[e.agent]?.short}</span>
            <span className="text-slate-300">{e.text}</span>
          </div>
        ))}
        {err && <div className="text-rose-400">eroare: {err}</div>}
        {shown.length > 0 && <div className="pt-1 text-[10px] text-slate-600">Evenimentele sunt reale, din investigația rulată pe server. Sunt redate cu {PACE_MS} ms între ele ca să poată fi urmărite; coloana din stânga arată momentul real.</div>}
      </div>
    </div>
  )
}

function Hud({ icon: Icon, label, value }: { icon: any; label: string; value: string }) {
  return (
    <div className="flex items-center gap-2">
      <Icon size={15} className="text-slate-500" />
      <div className="leading-tight">
        <div className="text-[9px] uppercase tracking-wider text-slate-500">{label}</div>
        <div className="text-[13px] font-semibold tabular text-white">{value}</div>
      </div>
    </div>
  )
}
