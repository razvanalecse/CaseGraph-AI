import { useEffect, useState } from 'react'
import { ShieldCheck } from 'lucide-react'
import { api } from '../api'
import { j } from '../http'
import { Panel, PageSkeleton } from '../ui'

const pct = (v?: number | null) => v == null ? '–' : `${(v * 100).toFixed(1)}%`

const COMPONENTS: Record<string, {name: string; when: string; fallback: string}> = {
  extract: {name: 'Document reading assistant', when: 'The parser cannot reliably read fields. AI proposals must cite the source text.', fallback: 'PDF parsing and local OCR; unread fields remain unresolved.'},
  investigate: {name: 'Payer attribution assistant', when: 'In the AI-enabled pipeline, R07 is unresolved and bank credits cannot be linked to the employer. Proposes payer attribution.', fallback: 'Deterministic hypothesis catalogue and numeric tests.'},
  criticize: {name: 'Explanation review assistant', when: 'In the AI-enabled pipeline, a finding has an explanation. Looks for omitted contradictory evidence.', fallback: 'Deterministic evidence verifier.'},
  report: {name: 'Summary writing assistant', when: 'The AI-enabled pipeline requests an operator summary. Cited evidence IDs are validated.', fallback: 'A template built from the verified findings.'},
}
const TOOL_NAMES: Record<string, string> = {intake: 'Intake and routing', resolve: 'Identity matching', verify: 'Cross-document rules', plan: 'Evidence request planner', cashflow: 'Cash-flow analysis', eligibility: 'Affordability calculator', sanctions: 'EU sanctions lookup', anaf: 'ANAF employer lookup'}

export default function AgentsView({ onOpen }: { onOpen?: (id: string) => void }) {
  const [d, setD] = useState<any>(null)
  const [selected, setSelected] = useState<string | null>(null)
  useEffect(() => { api.agents().then(setD) }, [])
  if (!d) return <PageSkeleton />
  const helpers = d.agents.filter((a: any) => COMPONENTS[a.id])
  const tools = d.agents.filter((a: any) => TOOL_NAMES[a.id])
  const detail = d.agents.find((a: any) => a.id === selected)
  return <div className="mx-auto max-w-7xl space-y-6 p-8">
    <div><h1 className="text-2xl font-semibold text-slate-900">AI agents and verification tools</h1>
      <p className="mt-2 max-w-4xl text-sm text-slate-600">One tool-use coordinator, four optional AI assistants, and deterministic verification tools. These are different execution roles, not five autonomous agents communicating with one another.</p>
    </div>
    <Panel title="1. Coordinator agent" sub="The component with a multi-step agent loop">
      <div className="rounded-xl border border-violet-200 bg-violet-50 p-4 text-sm text-slate-700">
        <p className="font-semibold text-violet-950">Observe → choose a tool → validate the call → execute → return the observation → choose again</p>
        <p className="mt-2">Claude through the Anthropic SDK, or a local model through Ollama, chooses the next tool in one conversation. Code checks tool preconditions and known contradictions in its reason. Repeated invalid choices hand execution to the rules policy.</p>
        <p className="mt-2">The coordinator runs when you explicitly start it on a case. Normal case analysis uses the pipeline; it does not automatically start the coordinator. In rules mode, the same loop uses a deterministic policy and makes no model decisions.</p>
        <p className="mt-2">Implementation: custom orchestration with native tool use. No A2A protocol or OpenAI Agents SDK. The final routing is computed by code; credit decisions remain with a person.</p>
      </div>
    </Panel>
    <Panel title="2. Optional AI assistants" sub="Structured model calls for specific tasks; no independent tool-use loops">
      <div className="grid gap-4 md:grid-cols-2">{helpers.map((a: any) => <button key={a.id} onClick={() => setSelected(a.id)} className="rounded-xl border border-slate-200 p-4 text-left hover:border-violet-300">
        <h3 className="font-semibold text-slate-900">{COMPONENTS[a.id].name}</h3>
        <p className="mt-2 text-sm text-slate-600"><b>Used when:</b> {COMPONENTS[a.id].when}</p>
        <p className="mt-2 text-sm text-slate-600"><b>Without AI:</b> {COMPONENTS[a.id].fallback}</p>
        <p className="mt-3 text-xs text-slate-500">Paid calls in the saved ledger, across all runs: {a.llm?.calls ?? 0}. Local calls and replay are not included.</p>
      </button>)}</div>
    </Panel>
    <Panel title="3. How the two execution paths differ" sub="Capabilities shown here are not all active in every case">
      <div className="grid gap-4 text-sm text-slate-600 md:grid-cols-2">
        <div className="rounded-xl border border-slate-200 p-4"><h3 className="font-semibold text-slate-900">Coordinator run</h3><p className="mt-2">The model or rules policy selects tools. The cross-check tool runs B3 without an LLM client. The coordinator can separately call the document-reading assistant when enabled and permitted; local coordinator runs disable that reader. Payer attribution, AI review and AI reporting are not delegated by this coordinator.</p></div>
        <div className="rounded-xl border border-slate-200 p-4"><h3 className="font-semibold text-slate-900">Analysis pipeline</h3><p className="mt-2">Code runs the analysis stages. When AI is enabled and a stage needs it, the pipeline can call the reading, attribution, review and summary assistants. They return proposals to code, rather than sending tasks directly to each other.</p></div>
      </div>
      <p className="mt-3 text-xs text-slate-500">Configured model mode: {d.llm_mode}. This is configuration, not proof that an AI component is currently running. Paid API budget spent: ${(d.ledger.usd ?? 0).toFixed(2)} of ${d.budget_usd.toFixed(2)}.</p>
    </Panel>
    <Panel title="4. Deterministic tools" sub="Rules, arithmetic, parsing and registry queries; these are not AI agents">
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">{tools.map((a: any) => <button key={a.id} onClick={() => setSelected(a.id)} className="rounded-xl border border-slate-200 p-4 text-left hover:border-slate-400">
        <h3 className="text-sm font-semibold">{TOOL_NAMES[a.id]}</h3><p className="mt-2 text-xs text-slate-600">{a.role}</p>
      </button>)}</div>
      <p className="mt-3 text-xs text-slate-500">The coordinator also exposes document authenticity, requirements, income investigation and document-request tools. Stage names above describe the wider application, not a one-to-one list of callable coordinator tools.</p>
    </Panel>
    <Panel title="5. What the benchmark comparisons measure" sub="System component comparisons; not a measurement of autonomous agent contribution">
      <div className="grid gap-3 md:grid-cols-2">{d.agents.filter((a: any) => a.impact).map((a: any) => <div key={a.id} className="rounded-xl border border-slate-200 p-4 text-sm">
        <b>{a.id === 'extract' ? 'LLM-assisted financial-report extraction' : a.id === 'investigate' ? 'Deterministic investigation and verification' : TOOL_NAMES[a.id]}</b>
        <p className="mt-2 text-slate-600">{a.id === 'extract' ? 'Same financial-report evaluation set, with and without the AI reading path.' : 'Synthetic held-out evaluation of B3 against a simplified or ablated system. These figures do not establish an LLM benefit.'}</p>
        <p className="mt-2">Comparison: {pct(a.impact.without)} → {pct(a.impact.with)}</p>
      </div>)}</div>
    </Panel>
    <AdaptiveScenarios />
    <EngineComparison />
    {detail && <Panel title={`${COMPONENTS[detail.id]?.name || TOOL_NAMES[detail.id] || detail.id}: stage history`} sub="Stage events can come from deterministic execution; they do not establish AI use">
      <button className="mb-3 text-sm text-brand-600" onClick={() => setSelected(null)}>Close details</button>
      <div className="space-y-2">{detail.recent?.length ? detail.recent.map((e: any, i: number) => <div key={i} className="rounded-lg border border-slate-200 p-3 text-sm"><button className="font-mono text-brand-600" onClick={() => onOpen?.(e.case_id)}>{e.case_id}</button><p className="mt-1 text-slate-600">{e.text}</p></div>) : <p className="text-sm text-slate-500">No stored stage events.</p>}</div>
    </Panel>}
  </div>
}

const ENGINE_LABEL: Record<string, string> = { rules: 'Reguli (referință)', 'qwen2.5:7b': 'Qwen 2.5 · 7B local', 'qwen3:14b': 'Qwen3 · 14B local', 'qwen3:32b': 'Qwen3 · 32B local' }

// The coordinator's engines on the same cases: what each agent does with the freedom it has (scripts/eval_agents.py).
function EngineComparison() {
  const [r, setR] = useState<any>(null)
  useEffect(() => { j('/api/agents/eval').then(setR).catch(() => null) }, [])
  if (!r) return null
  const order = ['rules', 'qwen2.5:7b', 'qwen3:14b', 'qwen3:32b', ...Object.keys(r.engines).filter(k => !ENGINE_LABEL[k])].filter(k => r.engines[k])
  const claims = order.flatMap(k => (r.engines[k].per_case ?? []).filter((c: any) => c.claims).map((c: any) => ({ engine: k, ...c }))).slice(0, 4)
  return (
    <Panel title="Agentul coordonator: reguli vs. modele locale" sub={`aceleași ${r.cases.length} dosare; modelele rulează gratuit pe acest calculator (Ollama), cu răspunsurile înregistrate`}>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[760px] text-[12.5px]">
          <thead><tr className="border-b border-slate-200 text-left text-[10.5px] uppercase tracking-wider text-slate-500">
            <th className="py-2 pr-3">Cine alege pașii</th><th className="px-2">Traseu ca referința</th><th className="px-2">„Fără probleme” greșit</th>
            <th className="px-2">Pași / dosar</th><th className="px-2">Autenticitate întâi</th><th className="px-2">Cereri refuzate de cod</th>
            <th className="px-2">Afirmații contrazise</th><th className="px-2">Secunde / dosar</th><th className="px-2">Cost</th></tr></thead>
          <tbody>{order.map(k => { const e = r.engines[k]; const rules = e.kind === 'rules'
            return (
              <tr key={k} className="border-b border-slate-100">
                <td className="py-2 pr-3 font-semibold text-slate-900">{ENGINE_LABEL[k] ?? k}</td>
                <td className="px-2 tabular">{rules ? '–' : `${(e.route_agreement * 100).toFixed(0)}%`}</td>
                <td className={`px-2 tabular ${e.unsafe_misses ? 'font-semibold text-rose-700' : ''}`}>{rules ? '–' : e.unsafe_misses}</td>
                <td className="px-2 tabular">{e.avg_steps}</td>
                <td className="px-2 tabular">{rules ? '100%' : `${(e.auth_first * 100).toFixed(0)}%`}</td>
                <td className="px-2 tabular">{rules ? '–' : `${e.refused_calls} (${e.cases_with_refusals} dosare)`}</td>
                <td className={`px-2 tabular ${e.unsupported_claims ? 'text-amber-700' : ''}`}>{rules ? '–' : `${e.unsupported_claims} (${e.cases_with_claims} dosare)`}</td>
                <td className="px-2 tabular">{e.avg_seconds ?? '–'}</td>
                <td className="px-2 tabular">{rules ? '$0' : `$${(e.usd ?? 0).toFixed(2)}`}</td>
              </tr>) })}</tbody>
        </table>
      </div>
      <div className="mt-3 grid gap-3 text-[12px] text-slate-600 md:grid-cols-3">
        <div><b className="text-slate-900">Traseul îl calculează codul.</b> Agentul alege ordinea și uneltele în plus, dar nu poate închide dosarul înainte de autenticitate, verificări încrucișate, documente necesare și cereri.</div>
        <div><b className="text-slate-900">Cererile refuzate</b> sunt unelte cerute înainte să fie posibile; codul spune de ce, iar agentul alege din nou, în aceeași conversație.</div>
        <div><b className="text-slate-900">Afirmațiile contrazise</b> sunt fraze din motivele agentului pe care dovezile le infirmă; apar marcate în traseu și nu schimbă traseul.</div>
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
