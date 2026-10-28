import { useEffect, useState } from 'react'
import { ArrowRight, Cpu, Power, ShieldCheck, Sparkles, TrendingUp, Wallet, X } from 'lucide-react'
import { api } from '../api'
import { j } from '../http'
import { AGENT_BY_ID, PIPELINE } from '../agents'
import { Panel, PageSkeleton } from '../ui'

const pct = (v?: number | null) => v == null ? '–' : `${(v * 100).toFixed(1)}%`

export default function AgentsView({ onOpen }: { onOpen?: (id: string) => void }) {
  const [d, setD] = useState<any>(null)
  const [sel, setSel] = useState<string | null>(null)
  const [pulse, setPulse] = useState(0)
  useEffect(() => { api.agents().then(setD) }, [])
  useEffect(() => { const t = setInterval(() => setPulse(p => (p + 1) % 8), 700); return () => clearInterval(t) }, [])
  if (!d) return <PageSkeleton />
  const t = d.totals
  const spent = d.ledger.usd ?? 0
  const a = d.agents.find((x: any) => x.id === sel)
  const flow = PIPELINE.map(p => d.agents.find((x: any) => x.id === p.id)).filter(Boolean)
  const aiAgents = d.agents.filter((x: any) => x.kind === 'agent')
  const tools = d.agents.filter((x: any) => x.kind === 'tool')

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-8">
      <div className="flex flex-wrap items-end gap-4">
        <div>
          <h1 className="text-[24px] font-semibold tracking-tight text-slate-900">Agenți AI și unelte cu reguli</h1>
          <p className="mt-1 max-w-3xl text-sm text-slate-500">One coordinator chooses tools step by step. The coordinator delegates reading, payer attribution, evidence review and summaries to optional AI assistants on the same model backend; they run only when needed. Rule-based tools calculate and verify. Click a component for its recorded activity.</p>
        </div>
        <div className={`ml-auto flex items-center gap-3 rounded-2xl border px-4 py-3 ${d.llm_blocked ? 'border-slate-200 bg-white' : 'border-emerald-200 bg-emerald-50'}`}>
          <Power size={18} className={d.llm_blocked ? 'text-slate-500' : 'text-emerald-600'} />
          <div className="text-[12.5px]">
            <div className={`font-semibold ${d.llm_blocked ? 'text-slate-900' : 'text-emerald-900'}`}>Claude API budget</div>
            <div className="text-slate-500">{`Paid API ledger: $${spent.toFixed(2)} of $${d.budget_usd.toFixed(2)}. Local AI uses no API budget.`}</div>
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-violet-200 bg-violet-50 px-4 py-3 text-sm text-violet-950">Default case analysis: <b>{d.analysis_engine ?? 'local'}</b>. Local AI has no API charge. Claude is an explicit paid alternative. The coordinator and assistants share the selected backend; rules remain available as fallback.</div>
      <div className="arena-bg relative overflow-hidden rounded-3xl p-6">
        <div className="arena-grid pointer-events-none absolute inset-0 opacity-40" />
        <div className="relative mb-2 text-[11px] font-semibold uppercase tracking-[.2em] text-brand-300">Fluxul de verificare a dosarului</div>
        <div className="relative flex items-center justify-between gap-1 overflow-x-auto pb-2">
          {flow.map((x: any, i: number) => {
            const meta = AGENT_BY_ID[x.id]; const Icon = meta.icon
            const paused = x.kind === 'agent' && d.llm_blocked && d.analysis_engine !== 'local'
            return (
              <div key={x.id} className="flex items-center">
                <button onClick={() => setSel(x.id)} className="group flex w-[118px] flex-col items-center text-center">
                  <div className={`relative flex h-16 w-16 items-center justify-center rounded-2xl border transition ${sel === x.id ? 'scale-110' : 'group-hover:scale-105'}`}
                    style={{ borderColor: `${meta.color}99`, background: `radial-gradient(circle at 30% 25%, ${meta.color}66, #111833 75%)`, boxShadow: pulse === i ? `0 0 34px ${meta.glow}` : `0 0 12px ${meta.glow}` }}>
                    <Icon size={28} color={meta.color} strokeWidth={1.7} />
                    <span className={`absolute -right-1.5 -top-1.5 rounded-full px-1.5 text-[9px] font-bold ${x.kind === 'tool' ? 'bg-slate-600 text-slate-100' : paused ? 'bg-slate-500 text-white' : 'bg-violet-500 text-white'}`}>{x.kind === 'tool' ? 'reguli' : paused ? 'în pauză' : 'AI'}</span>
                  </div>
                  <div className="mt-2 text-[12px] font-semibold text-white">{meta.ro}</div>
                  <div className="text-[10.5px] tabular text-slate-400">{x.avg_ms != null ? `${x.avg_ms} ms` : '–'}</div>
                </button>
                {i < 7 && <ArrowRight size={16} className={`mx-0.5 shrink-0 transition ${pulse === i ? 'text-brand-300' : 'text-slate-600'}`} />}
              </div>)
          })}
        </div>
        <div className="relative mt-5 mb-2 text-[11px] font-semibold uppercase tracking-[.2em] text-emerald-300">Unelte cu reguli pentru sarcini adiacente · fără AI</div>
        <div className="relative grid grid-cols-2 gap-3 md:grid-cols-4">
          {tools.filter((x: any) => !PIPELINE.some(p => p.id === x.id)).map((x: any) => {
            const meta = AGENT_BY_ID[x.id]; if (!meta) return null; const Icon = meta.icon
            return (
              <button key={x.id} onClick={() => setSel(x.id)} className="flex items-center gap-3 rounded-2xl border border-white/10 bg-white/[.04] p-3 text-left hover:bg-white/[.08]">
                <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border" style={{ borderColor: `${meta.color}99`, background: `radial-gradient(circle at 30% 25%, ${meta.color}55, #111833 75%)`, boxShadow: `0 0 14px ${meta.glow}` }}><Icon size={20} color={meta.color} /></div>
                <div><div className="text-[13px] font-semibold text-white">{x.ro}</div><div className="line-clamp-2 text-[11px] text-slate-400">{x.role}</div></div>
              </button>)
          })}
        </div>
        <div className="relative mt-3 text-center text-[11.5px] text-slate-400">Timp mediu de decizie pe dosar: <b className="text-white">{d.total_ms} ms</b> (după citirea PDF-urilor; fără apeluri AI)</div>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Tile icon={Cpu} label="Agenți AI și unelte" value={`${aiAgents.length} + ${tools.length}`} sub={`1 coordinator + 4 optional AI assistants · ${tools.length} deterministic tools`} />
        <Tile icon={Sparkles} label="Ipoteze testate" value={`${(t.hyp_supported ?? 0) + (t.hyp_refuted ?? 0) + (t.hyp_unresolved ?? 0)}`} sub={`${t.hyp_supported ?? 0} susținute · ${t.hyp_refuted ?? 0} infirmate · ${t.hyp_unresolved ?? 0} deschise`} />
        <Tile icon={ShieldCheck} label="Valori nesigure blocate" value={`${t.dropped ?? 0}`} sub="ambigue sau neplauzibile: aruncate, nu ghicite" />
        <Tile icon={Wallet} label="Cost AI cumulat" value={`$${spent.toFixed(2)}`} sub={`${d.ledger.calls ?? 0} apeluri · plafon $${d.budget_usd.toFixed(2)}`} />
      </div>

      <Panel title="Measured component contributions" sub="Held-out comparisons; deterministic component ablations do not establish an LLM benefit">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          {d.agents.filter((x: any) => x.impact).map((x: any) => {
            const meta = AGENT_BY_ID[x.id], im = x.impact
            return (
              <button key={x.id} onClick={() => setSel(x.id)} className="rounded-2xl border border-slate-200 p-4 text-left hover:border-slate-300 hover:shadow-sm">
                <div className="flex items-center gap-2 text-[13px] font-semibold" style={{ color: meta.color }}><meta.icon size={15} />{meta.ro}</div>
                <div className="mt-1 text-[11.5px] text-slate-500">{im.text}</div>
                <div className="mt-3 flex items-end gap-2">
                  <div className="text-[26px] font-bold tabular text-slate-900">{pct(im.with)}</div>
                  <div className="pb-1 text-[12px] text-slate-400">full configuration</div>
                </div>
                <div className="mt-1 h-2 rounded-full bg-slate-100"><div className="h-2 rounded-full bg-emerald-500" style={{ width: pct(im.with) }} /></div>
                <div className="mt-1 h-2 rounded-full bg-slate-100"><div className="h-2 rounded-full bg-slate-400" style={{ width: pct(im.without) }} /></div>
                <div className="mt-1.5 text-[12px] text-slate-600">comparison configuration: <b>{pct(im.without)}</b> <span className="font-semibold text-emerald-700">(+{((im.with - im.without) * 100).toFixed(1)} puncte)</span></div>
                {im.fp_without != null && <div className="mt-0.5 text-[11.5px] text-slate-500">alarme false: {pct(im.fp_without)} → {pct(im.fp_with)}</div>}
                {im.cleared_with != null && <div className="mt-0.5 text-[11.5px] text-slate-500">dosare închise corect: {im.cleared_without} → {im.cleared_with}</div>}
                {im.real && <div className="mt-1 inline-block rounded-full bg-emerald-50 px-2 text-[10.5px] font-semibold text-emerald-700">documente reale</div>}
              </button>)
          })}
        </div>
      </Panel>

      {[['AI coordinator and assistants', 'The coordinator has a tool-use loop and delegates to these four optional AI assistants when needed, using the same local or Claude backend.', aiAgents],
        ['Unelte cu reguli', 'Cod determinist: aceleași documente dau mereu același rezultat. Agentul coordonator le folosește ca unelte.', tools]].map(([title, sub, group]: any) => (
      <div key={title}>
        <div className="mb-3 flex items-baseline gap-3"><h2 className="text-[16px] font-semibold text-slate-900">{title}</h2><span className="text-[12.5px] text-slate-500">{sub}</span></div>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {group.map((x: any, i: number) => {
          const meta = AGENT_BY_ID[x.id]; const Icon = meta.icon
          return (
            <button key={x.id} onClick={() => setSel(x.id)} className={`group relative overflow-hidden rounded-2xl border bg-white text-left shadow-[0_1px_2px_rgba(16,24,40,.04)] transition hover:-translate-y-0.5 hover:shadow-lg ${sel === x.id ? 'border-brand-400' : 'border-slate-200/80'}`}>
              <div className="relative h-20 overflow-hidden bg-ink-950">
                <div className="arena-grid absolute inset-0 opacity-60" />
                <div className="absolute inset-0" style={{ background: `radial-gradient(260px 120px at 20% 0%, ${meta.color}55, transparent 70%)` }} />
                <div className="absolute left-4 top-3 flex h-12 w-12 items-center justify-center rounded-2xl border" style={{ borderColor: `${meta.color}88`, background: `radial-gradient(circle at 30% 25%, ${meta.color}55, #111833 75%)`, boxShadow: `0 0 22px ${meta.glow}` }}>
                  <Icon size={22} color={meta.color} strokeWidth={1.7} /></div>
                <div className="absolute right-4 top-3 text-right">
                  <div className="font-mono text-[10px] text-slate-500">#{String(i + 1).padStart(2, '0')}</div>
                  <span className={`mt-1 inline-block rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${x.kind === 'agent' ? (d.llm_blocked && d.analysis_engine !== 'local' ? 'bg-amber-400/20 text-amber-200' : 'bg-violet-500/20 text-violet-200') : 'bg-white/10 text-slate-300'}`}>
                    {x.kind === 'agent' ? (d.llm_blocked && d.analysis_engine !== 'local' ? 'AI în pauză' : 'agent AI') : 'reguli, fără AI'}</span>
                </div>
              </div>
              <div className="p-4">
                <div className="text-[15px] font-semibold text-slate-900">{x.ro}</div>
                <p className="mt-1.5 line-clamp-3 text-[12.5px] leading-relaxed text-slate-600">{x.role}</p>
                <div className="mt-3 grid grid-cols-3 gap-2 border-t border-slate-100 pt-3 text-center">
                  <Mini label="dosare" value={x.stats?.cases ?? 0} /><Mini label="acțiuni" value={x.stats?.events ?? 0} />
                  <Mini label="AI calls in latest case runs" value={x.execution?.model_calls ?? 0} />
                </div>
              </div>
            </button>)
        })}
      </div>
      </div>))}

      <AdaptiveScenarios />
      <EngineComparison />

      <Panel title="Cum colaborează" sub="propunere → verificare → decizie">
        <div className="grid gap-4 text-[12.5px] text-slate-600 md:grid-cols-3">
          <div><b className="text-slate-900">1. Coordinator delegates.</b> The local model or Claude chooses tools, receives each result and can delegate reading, attribution, evidence review and summaries. Recorded activity distinguishes actual model calls from replay and rules.</div>
          <div><b className="text-slate-900">2. Codul verifică.</b> Valoarea trebuie să apară pe rândul citat, tranzacția trebuie să existe, suma trebuie să se potrivească la ban. Altfel propunerea e respinsă.</div>
          <div><b className="text-slate-900">3. Omul decide.</b> Fiecare verificare vine cu dovezi citate; operatorul acceptă, contestă sau cere documente. Nicio decizie de credit automată.</div>
        </div>
        <div className="mt-4 grid grid-cols-3 gap-3 border-t border-slate-100 pt-4 text-center">
          <Mini label="obiecții ale criticului AI" value={t.objections_llm ?? 0} /><Mini label="obiecții ale verificatorului" value={t.objections_code ?? 0} /><Mini label="ipoteze propuse de AI" value={t.hyp_llm ?? 0} />
        </div>
      </Panel>

      {a && (() => {
        const meta = AGENT_BY_ID[a.id]; const Icon = meta.icon
        return (
          <div className="fixed inset-0 z-40 flex justify-end bg-black/30" onClick={() => setSel(null)}>
            <div className="h-full w-full max-w-md overflow-y-auto bg-white p-6 shadow-2xl" onClick={e => e.stopPropagation()}>
              <div className="flex items-start gap-3">
                <div className="flex h-12 w-12 items-center justify-center rounded-2xl" style={{ background: `${meta.color}22`, color: meta.color }}><Icon size={24} /></div>
                <div className="flex-1"><div className="text-lg font-semibold text-slate-900">{a.ro}</div><div className="text-[12.5px] text-slate-500">{a.kind === 'agent' ? 'agent AI, cu verificare în cod' : 'unealtă cu reguli, fără AI'}</div></div>
                <button onClick={() => setSel(null)} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100"><X size={18} /></button>
              </div>
              <p className="mt-4 text-[13px] leading-relaxed text-slate-700">{a.role}</p>
              <div className="mt-4 grid grid-cols-3 gap-2 rounded-xl bg-slate-50 p-3 text-center">
                <Mini label="timp mediu" value={a.avg_ms != null ? `${a.avg_ms} ms` : '–'} /><Mini label="dosare" value={a.stats?.cases ?? 0} /><Mini label="acțiuni" value={a.stats?.events ?? 0} />
              </div>
              <div className="mt-2 text-center text-[11.5px] text-slate-500">Latest stored case runs: {a.execution?.model_calls ?? 0} actual model calls · {a.execution?.replayed_calls ?? 0} replayed responses. Stage event counts also include deterministic work.</div>
              {a.llm && <div className="mt-2 text-center text-[11.5px] text-slate-500">Paid API ledger: {a.llm.calls} calls · {a.llm.input_tokens.toLocaleString('en-GB')} tokeni in · {a.llm.output_tokens.toLocaleString('en-GB')} out · ${a.llm.usd.toFixed(3)} ({a.llm.calls ? `$${(a.llm.usd / a.llm.calls).toFixed(4)} / apel` : ''})</div>}
              {a.impact && <div className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-[12.5px] text-emerald-900"><TrendingUp size={14} className="mr-1 inline" />{a.impact.text}: {pct(a.impact.without)} → cu agent {pct(a.impact.with)}{a.impact.free_heldout != null && <span className="block text-emerald-800">Gratuit, pe {a.impact.free_heldout_n} câmpuri din 170 de rapoarte noi: {pct(a.impact.free_heldout)}</span>}</div>}
              <div className="mt-5 text-[12px] font-semibold uppercase tracking-wider text-slate-500">Reguli de siguranță</div>
              <div className="mt-2 space-y-1.5">{a.guardrails.map((g: string) => <div key={g} className="flex gap-2 text-[12.5px] text-slate-700"><ShieldCheck size={14} className="mt-0.5 shrink-0 text-emerald-500" />{g}</div>)}</div>
              <div className="mt-5 text-[12px] font-semibold uppercase tracking-wider text-slate-500">Ultimele acțiuni</div>
              <div className="mt-2 space-y-2">
                {a.recent.length === 0 && <div className="text-[12.5px] text-slate-400">Nimic înregistrat încă.</div>}
                {a.recent.map((e: any, i: number) => (
                  <div key={i} className="rounded-xl border border-slate-100 p-2.5 text-[12.5px]">
                    <div className="flex items-center gap-2 text-[11px] text-slate-400"><button onClick={() => onOpen?.(e.case_id)} className="font-mono text-brand-600 hover:underline">{e.case_id}</button><span>{e.kind}</span><span className="ml-auto">{e.at.slice(11, 16)}</span></div>
                    <div className="mt-0.5 text-slate-700">{e.text}</div>
                  </div>))}
              </div>
            </div>
          </div>)
      })()}
    </div>
  )
}

function Tile({ icon: Icon, label, value, sub }: { icon: any; label: string; value: string; sub: string }) {
  return (
    <div className="rounded-2xl border border-slate-200/80 bg-white p-4">
      <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500"><Icon size={14} />{label}</div>
      <div className="mt-2 text-[26px] font-bold tabular text-slate-900">{value}</div>
      <div className="text-[11.5px] text-slate-500">{sub}</div>
    </div>
  )
}

function Mini({ label, value }: { label: string; value: number | string }) {
  return (
    <div>
      <div className="text-[17px] font-bold tabular text-slate-900">{value}</div>
      <div className="text-[10px] uppercase tracking-wider text-slate-400">{label}</div>
    </div>
  )
}

const ENGINE_LABEL: Record<string, string> = { rules: 'Reguli (referință)', 'qwen2.5:7b': 'Qwen 2.5 · 7B local', 'qwen3:14b': 'Qwen3 · 14B local', 'qwen3:32b': 'Qwen3 · 32B local',
  'qwen3:14b shuffled': 'Qwen3 · 14B, unelte în ordine amestecată', 'qwen3:14b team': 'Qwen3 · 14B, cu asistenții AI' }

// The coordinator's engines on the same cases: what each agent does with the freedom it has (scripts/eval_agents.py).
function EngineComparison() {
  const [r, setR] = useState<any>(null)
  useEffect(() => { j('/api/agents/eval').then(setR).catch(() => null) }, [])
  if (!r) return null
  const order = ['rules', 'qwen2.5:7b', 'qwen3:14b', 'qwen3:32b', 'qwen3:14b shuffled', 'qwen3:14b team', ...Object.keys(r.engines).filter(k => !ENGINE_LABEL[k])].filter(k => r.engines[k])
  const claims = order.flatMap(k => (r.engines[k].per_case ?? []).filter((c: any) => c.claims).map((c: any) => ({ engine: k, ...c }))).slice(0, 4)
  return (
    <Panel title="Agentul coordonator: reguli vs. modele locale" sub={`aceleași ${r.cases.length} dosare; modelele rulează gratuit pe acest calculator (Ollama), cu răspunsurile înregistrate`}>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[760px] text-[12.5px]">
          <thead><tr className="border-b border-slate-200 text-left text-[10.5px] uppercase tracking-wider text-slate-500">
            <th className="py-2 pr-3">Cine alege pașii</th><th className="px-2">Traseu ca referința</th><th className="px-2">„Fără probleme” greșit</th>
            <th className="px-2">Pași / dosar</th><th className="px-2">Exact ordinea regulilor</th><th className="px-2">Autenticitate întâi</th>
            <th className="px-2">Cereri refuzate de cod</th><th className="px-2">Fapte verificate / refuzate</th><th className="px-2">Motive blocate</th><th className="px-2">Răspunsuri asistenți</th>
            <th className="px-2">Secunde / dosar</th><th className="px-2">Cost</th></tr></thead>
          <tbody>{order.map(k => { const e = r.engines[k]; const rules = e.kind === 'rules'
            return (
              <tr key={k} className="border-b border-slate-100">
                <td className="py-2 pr-3 font-semibold text-slate-900">{ENGINE_LABEL[k] ?? k}</td>
                <td className="px-2 tabular">{rules ? '–' : `${(e.route_agreement * 100).toFixed(0)}%`}</td>
                <td className={`px-2 tabular ${e.unsafe_misses ? 'font-semibold text-rose-700' : ''}`}>{rules ? '–' : e.unsafe_misses}</td>
                <td className="px-2 tabular">{e.avg_steps}</td>
                <td className="px-2 tabular">{rules ? '100%' : e.same_order_as_rules == null ? '–' : `${(e.same_order_as_rules * 100).toFixed(0)}%`}</td>
                <td className="px-2 tabular">{rules ? '100%' : `${(e.auth_first * 100).toFixed(0)}%`}</td>
                <td className="px-2 tabular">{rules ? '–' : `${e.refused_calls} (${e.cases_with_refusals} dosare)`}</td>
                <td className="px-2 tabular">{rules || e.facts_verified == null ? '–' : `${e.facts_verified} / ${e.facts_refused ?? 0}`}</td>
                <td className={`px-2 tabular ${e.blocked_claims ? 'text-amber-700' : ''}`}>{rules ? '–' : e.blocked_claims ?? 0}</td>
                <td className="px-2 tabular">{rules || !e.assistant_calls ? '–' : `${e.assistant_answers} / ${e.assistant_calls}`}</td>
                <td className="px-2 tabular">{e.avg_seconds ?? '–'}</td>
                <td className="px-2 tabular">{rules ? '$0' : `$${(e.usd ?? 0).toFixed(2)}`}</td>
              </tr>) })}</tbody>
        </table>
      </div>
      <div className="mt-3 grid gap-3 text-[12px] text-slate-600 md:grid-cols-3">
        <div><b className="text-slate-900">Traseul îl calculează codul.</b> Agentul alege ordinea și uneltele în plus, dar nu poate închide dosarul înainte de autenticitate, verificări încrucișate, documente necesare și cereri.</div>
        <div><b className="text-slate-900">Cererile refuzate</b> sunt unelte cerute înainte să fie posibile; codul spune de ce, iar agentul alege din nou, în aceeași conversație.</div>
        <div><b className="text-slate-900">Motivele blocate</b> conțineau o afirmație pe care dovezile o infirmă; unealta nu rulează până când agentul nu își corectează motivul. <b className="text-slate-900">Ordinea amestecată</b> arată dacă agentul decide singur sau ia prima unealtă din listă.</div>
      </div>
      {claims.length > 0 && <div className="mt-3 space-y-1.5">{claims.map((c: any, i: number) => (
        <div key={i} className="flex items-start gap-2 rounded-lg bg-amber-50 px-3 py-1.5 text-[12px] text-amber-900"><ShieldCheck size={13} className="mt-0.5 shrink-0" />
          <span><b>{ENGINE_LABEL[c.engine] ?? c.engine}</b> · <span className="font-mono">{c.case}</span>: agentul {c.claim_examples[0]}.</span></div>))}</div>}
    </Panel>
  )
}


function AdaptiveScenarios() {
  const [report, setReport] = useState<any>(null)
  useEffect(() => { j('/api/agents/scenarios').then(setReport).catch(() => {}) }, [])
  if (!report) return null
  const resumed = report.incremental_evaluation?.scenarios?.find((row: any) => row.scenario === 'missing_document')?.resumption_comparison
  return <Panel title="Adaptive case scenarios" sub={`Recorded engine: ${report.engine}${report.model ? ` · ${report.model}` : ''}. Synthetic documents; registry calls are offline.`}>
    <p className="mb-4 text-xs text-slate-500">Review counts indicate required handoffs, not measured human actions. Savings compare against an eager set of applicable tools, not manual work.</p>
    {resumed && <div className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-950">
      <h3 className="font-semibold">Document delivery: incremental reading vs full reanalysis</h3>
      <p className="mt-1">Full: {resumed.full_parsed} PDFs parsed. Incremental: {resumed.incremental_parsed} parsed, {resumed.reused_documents} unchanged extractions reused by SHA-256.</p>
      <p className="mt-1">Same routing: {resumed.same_routing ? 'yes' : 'no'} · Same finding statuses: {resumed.same_finding_statuses ? 'yes' : 'no'}. Authenticity, cross-document checks and document requirements run again.</p>
      <p className="mt-2 text-xs">Measured with the rules coordinator on one synthetic case. This measures avoided PDF parsing, not fewer verification steps or proven LLM speed gains. Analyst corrections are reapplied on every read.</p>
    </div>}
    <div className="grid gap-4 lg:grid-cols-3">{report.scenarios.map((row: any) => <div key={row.scenario} className="rounded-xl border border-slate-200 p-4">
      <h3 className="font-semibold">{({complete: 'Complete case', income_conflict: 'Conflicting income', missing_document: 'Missing document'} as Record<string, string>)[row.scenario]}</h3>
      <p className="mt-2 text-xs text-slate-500">Execution: {row.before.execution_engine || report.engine}{row.before.agent?.fallback && ` · ${row.before.agent.fallback}`}</p>
      {row.before.agent && <p className="mt-1 text-xs text-slate-600">Evidence guard: {row.before.agent.blocked_claims ?? 'not measured'} claims blocked · {row.before.agent.accepted_unsupported_claims ?? 'not measured'} detected unsupported claims in executed steps.</p>}
      <p className="mt-2 text-xs">Routing: <b>{row.before.final?.routing}</b>{row.after && <> → <b>{row.after.final?.routing}</b> after document delivery</>}</p>
      <p className="mt-2 text-xs text-slate-600">{row.measurement.actual_calls} tool calls · {row.measurement.avoided_calls} baseline calls avoided · {row.measurement.human_reviews_required} human reviews required · {row.measurement.customer_requests} client requests</p>
      {row.measurement.avoided_tools.length > 0 && <p className="mt-1 text-xs">Avoided: {row.measurement.avoided_tools.join(', ')}</p>}
      <details className="mt-3 text-xs"><summary className="cursor-pointer font-medium">Observations, choices and reasons</summary>
        {[['Initial analysis', row.before], ...(row.after ? [['After document delivery', row.after]] : [])].map(([label, run]: any) => <div key={label}>
          <h4 className="mt-3 font-semibold">{label}</h4>
          <ol className="list-decimal space-y-3 pl-4">{run.steps.map((step: any) => <li key={step.n} className="mt-2 break-words">
            <b>{step.tool}</b>{step.rejected?.map((r: any, i: number) => <div key={i} className="mt-2 rounded border border-amber-200 bg-amber-50 p-2 text-amber-900">
              <b>{r.why === 'unsupported_reason' ? 'Explanation blocked before execution' : 'Tool call rejected'}: {r.tool}</b>
              <div>{r.audit?.join('; ') || r.why}</div>{r.reason && <details className="mt-1"><summary>Original rejected reason</summary><p data-original>{r.reason}</p></details>}
            </div>)}{step.audit?.map((flag: string) => <div key={flag} className="mt-1 font-medium text-amber-700">Evidence audit: {flag}</div>)}<div className="mt-1">Reason: {step.reason}</div><div className="mt-1 text-slate-500">Observed: {step.observation}</div>
          </li>)}</ol>
        </div>)}
      </details>
    </div>)}</div>
  </Panel>
}
