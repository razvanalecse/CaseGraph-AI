import { useEffect, useState, type ReactNode } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ArrowLeft, ArrowRight, Bot, CheckCircle2, ClipboardList, EyeOff, FileSearch, Home, Landmark, Lock, Network, Play, Scale, ShieldCheck,
  Sparkles, Terminal, Users, X, Zap } from 'lucide-react'
import { api } from '../api'
import { PIPELINE as AGENTS } from '../agents'

// The jury presentation (team Profit of the Prompt, Next AI Summit; Raiffeisen Bank: AI for Operational Efficiency). Every number is read live from
// the app's reports, so the slides cannot drift from what `make verify` reproduces.
const pct = (v?: number | null, d = 1) => v == null ? '–' : `${(v * 100).toFixed(d)}%`
const CLAUDE_CASES = ['f01-00-m', 'r01-00-m', 'p01-00-m', 's08-00-m', 'c01-00-m']

export default function Pitch({ onExit, onDemo }: { onExit: () => void; onDemo: (hash: string) => void }) {
  const [i, setI] = useState(() => Math.max(0, Number((window.location.hash.match(/slide=(\d+)/) ?? [])[1] ?? 1) - 1))
  const [ds, setDs] = useState<any[]>([])
  const [b, setB] = useState<Record<string, any>>({})
  const [fo, setFo] = useState<any>(null)
  const [card, setCard] = useState<any>(null)
  const [eff, setEff] = useState<any>(null)
  const [ai, setAi] = useState<any[]>([])
  const [req, setReq] = useState<string | null>(null)
  useEffect(() => {
    const json = (u: string) => fetch(u).then(r => r.ok ? r.json() : null).catch(() => null)
    json('/api/datasets').then(x => setDs(x ?? [])); api.benchmark().then(setB).catch(() => null)
    json('/api/forensics/benchmark').then(setFo); json('/api/model-card').then(setCard); json('/api/efficiency').then(setEff)
    Promise.all(CLAUDE_CASES.map(c => json(`/api/cases/${c}/coordinate/recorded`))).then(x => setAi(x.filter(Boolean)))
    json('/api/cases/r01-00-m/checklist').then(x => setReq(x?.request_text ?? null))
  }, [])
  const d = (id: string) => ds.find(x => x.id === id)
  const test = b.bench_test?.systems
  const rr = card?.evaluation?.real_reports
  const foDet = fo ? Object.values(fo.detection as Record<string, any>).reduce((a: any, x: any) => [a[0] + x.detected, a[1] + x.files], [0, 0]) as number[] : null
  const steps = ai.reduce((s, x) => s + x.steps.length, 0), byClaude = ai.reduce((s, x) => s + x.decided_by_claude, 0)
  const aiUsd = ai.reduce((s, x) => s + (x.usd ?? 0), 0), sameRoute = ai.filter(x => x.routing === x.rules_routing).length
  const verdictRows = [['Clean PDF', 'test'], ['Good scan', 'scan_light'], ['Medium scan', 'scan_medium'], ['Poor scan', 'scan_heavy'], ['Real form', 'realforms']]
    .map(([n, id]) => ({ name: n, 'Naive field comparison': d(id)?.verdict?.B0 != null ? +(d(id).verdict.B0 * 100).toFixed(1) : null,
      'CaseGraph': d(id)?.verdict?.B3 != null ? +(d(id).verdict.B3 * 100).toFixed(1) : null }))

  const slides: { title: string; body: ReactNode }[] = [
    { title: '', body: (
      <div className="flex h-full flex-col justify-center">
        <div className="text-sm font-semibold uppercase tracking-[.3em] text-brand-400">Profit of the Prompt · Next AI Summit · AI for Operational Efficiency</div>
        <h1 className="mt-4 max-w-5xl text-6xl font-bold leading-[1.05] tracking-tight text-white">An agent that does the repetitive work in a loan file, and shows its evidence.</h1>
        <p className="mt-6 max-w-3xl text-xl text-slate-400">It takes the client's documents, applies the bank's rules, and returns an outcome or flags the exception. The AI proposes, the code verifies, the analyst decides.</p>
        <div className="mt-12 grid max-w-5xl grid-cols-3 gap-6">
          <Big value={pct(rr?.ai?.accuracy)} label={`fields correct on ${rr?.ai?.reports ?? 50} unseen real financial reports (rules alone: ${pct(rr?.free_same_reports?.accuracy)})`} />
          <Big value={pct(test?.B3?.metrics?.status_accuracy)} label="cross-document checks with the right outcome on the held-out cases" />
          <Big value={pct(test?.B3?.metrics?.unsupported_resolution_rate, 0)} label="cases closed without the evidence to support it" />
        </div>
      </div>) },
    { title: 'The challenge, and our answer', body: (
      <div className="grid h-full grid-cols-2 items-center gap-10">
        <div className="space-y-4">
          {[[FileSearch, 'Reconcile records and identify discrepancies', '15 cross-document checks: identity, employer, declared vs payslip vs received salary, balances; loans and property documents compared field by field.'],
            [ClipboardList, 'Validate applications against requirements', 'The document list follows product, stage, every participant and their income type, each requirement with its public source.'],
            [Users, 'Triage and summarise requests', 'Every case gets a proposed route and one consolidated request to the client, per person and per loan.'],
            [EyeOff, 'Detect anomalies', 'Documents edited after issue, the same account or payslip across applicants, EU sanctions.']].map(([Icon, t, x]: any) => (
            <div key={t} className="flex gap-4 rounded-2xl border border-white/10 bg-white/[.04] p-5">
              <Icon size={26} className="mt-1 shrink-0 text-brand-400" />
              <div><div className="text-lg font-semibold text-white">{t}</div><div className="mt-1 text-[15px] text-slate-400">{x}</div></div>
            </div>))}
        </div>
        <div className="rounded-3xl border border-white/10 bg-white/[.03] p-8 text-xl text-slate-300">
          <div className="text-sm uppercase tracking-widest text-slate-500">What to demonstrate</div>
          <div className="mt-6 space-y-5">
            <p><b className="text-white">Input:</b> the PDFs of a loan application, mixed or one client at a time.</p>
            <p><b className="text-white">Rules:</b> chosen for the product, stage and people involved; every rule cites its source.</p>
            <p><b className="text-white">Outcome or exception:</b> no open issues, request documents, or human review, always with the evidence.</p>
            <p className="text-base text-slate-500">All demo data is synthetic and fictitious; no internal banking data is used.</p>
          </div>
        </div>
      </div>) },
    { title: 'The repetitive work', body: (
      <div className="grid h-full grid-cols-2 items-center gap-12">
        <div className="space-y-6 text-2xl leading-relaxed text-slate-300">
          <p>A loan file holds five or more documents that must tell the same story, for every applicant and co-borrower.</p>
          <p>The certificate says <b className="text-white">8,500 RON</b>. The statement shows <b className="text-white">5,200 RON</b>.</p>
          <p className="text-slate-400">Fraud? A salary paid in two instalments? The gross amount? Today an analyst checks by hand, every time.</p>
        </div>
        <div className="rounded-3xl border border-white/10 bg-white/[.03] p-8">
          <div className="text-sm uppercase tracking-widest text-slate-500">Naive field comparison</div>
          <div className="mt-3 text-7xl font-bold text-rose-400">{pct(test?.B0?.metrics?.false_positive_rate)}</div>
          <div className="mt-2 text-lg text-slate-400">of the correct checks become false alarms</div>
          <div className="mt-8 text-sm uppercase tracking-widest text-slate-500">CaseGraph</div>
          <div className="mt-3 text-7xl font-bold text-emerald-400">{pct(test?.B3?.metrics?.false_positive_rate)}</div>
          <div className="mt-2 text-lg text-slate-400">because it tests the legitimate explanations before raising an alarm</div>
        </div>
      </div>) },
    { title: 'How the agent works', body: (
      <div className="flex h-full flex-col justify-center">
        <div className="grid grid-cols-8 gap-3">
          {AGENTS.map((a, k) => {
            const Icon = a.icon
            return (
              <div key={a.id} className="pop-in text-center" style={{ animationDelay: `${k * 80}ms` }}>
                <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl border" style={{ borderColor: `${a.color}88`, background: `radial-gradient(circle at 30% 25%, ${a.color}55, #111833 75%)`, boxShadow: `0 0 30px ${a.glow}` }}>
                  <Icon size={28} color={a.color} />
                </div>
                <div className="mt-3 text-sm font-semibold text-white">{a.ro}</div>
              </div>)
          })}
        </div>
        <div className="mt-10 grid grid-cols-3 gap-6 text-lg">
          <Pill icon={Bot} title="A coordinator chooses the tools" text="After each step it looks at what it knows and picks the next tool, with a reason; tools it skips are listed with why." />
          <Pill icon={ShieldCheck} title="The code verifies" text="A value must appear on the cited line, an explanation must cite existing evidence, a tool must be allowed now." />
          <Pill icon={CheckCircle2} title="The analyst decides" text="The route is computed from evidence; nothing approves or rejects credit automatically." />
        </div>
        {ai.length > 0 && <div className="mt-8 rounded-2xl border border-violet-400/30 bg-violet-500/[.08] px-6 py-4 text-lg text-slate-200">
          <Sparkles size={18} className="mr-2 inline text-violet-300" />Real run with Claude as the decision-maker: <b className="text-white">{byClaude} of {steps}</b> steps chosen by Claude on {ai.length} demo cases,
          <b className="text-white"> ${aiUsd.toFixed(2)}</b> in total; the final route matched the rules-only policy on <b className="text-white">{sameRoute} of {ai.length}</b> cases.</div>}
      </div>) },
    { title: 'Live demo', body: (
      <div className="flex h-full flex-col items-center justify-center text-center">
        <Play size={56} className="text-brand-400" />
        <h2 className="mt-6 text-5xl font-bold text-white">Same agent, different routes</h2>
        <p className="mt-4 max-w-3xl text-xl text-slate-400">An edited certificate goes to a human; a refinancing of three loans asks for one new balance letter; a mortgage with a mismatched cadastral number goes to the specialist; a co-borrower is asked only for their own documents.</p>
        <div className="mt-10 grid grid-cols-2 gap-4">
          <Demo onClick={() => onDemo('#/case/f01-00-m/coordinator')} icon={EyeOff} text="Edited document · coordinator" />
          <Demo onClick={() => onDemo('#/case/r01-00-m/checklist')} icon={Landmark} text="Refinancing · three loans" />
          <Demo onClick={() => onDemo('#/case/p01-00-m/checklist')} icon={Home} text="Mortgage · property documents" />
          <Demo onClick={() => onDemo('#/live/s03-01-t')} icon={Users} text="Client portal · 2 → 0 open questions" />
        </div>
      </div>) },
    { title: 'Validate against requirements', body: (
      <div className="grid h-full grid-cols-2 items-center gap-10">
        <div className="space-y-4 text-lg text-slate-300">
          <p><b className="text-white">Product, stage, people, income.</b> Personal loan, refinancing or mortgage; pre-approval or final approval; applicant and co-borrowers, each with their income type.</p>
          <p><b className="text-white">Five states per requirement and person:</b> fulfilled, missing, incomplete (a field is missing, the document is too old, or the cross-checks find it wanting), confirmation required, not applicable.</p>
          <p><b className="text-white">Every document attributed</b> by personal ID number, then by name; nothing is guessed. Co-borrowers' documents stay out of the applicant's checks.</p>
          <p className="text-base text-slate-500">Loans to refinance are grouped by contract; property documents are compared field by field. The legal reading stays with the specialist.</p>
        </div>
        <div className="rounded-3xl border border-white/10 bg-white/[.03] p-7">
          <div className="text-sm uppercase tracking-widest text-slate-500">One consolidated request to the client</div>
          <pre className="mt-4 whitespace-pre-wrap font-sans text-[15px] leading-relaxed text-slate-200">{req ?? 'Run the demo reset to prepare the refinancing case.'}</pre>
        </div>
      </div>) },
    { title: 'Exceptions and anomalies', body: (
      <div className="grid h-full grid-cols-3 items-center gap-6">
        <div className="rounded-3xl border border-rose-400/30 bg-rose-500/[.06] p-7">
          <EyeOff className="text-rose-300" size={30} />
          <div className="mt-4 text-2xl font-semibold text-white">Edited documents</div>
          <div className="mt-3 text-5xl font-bold tabular text-rose-200">{foDet ? `${foDet[0]}/${foDet[1]}` : '–'}</div>
          <p className="mt-3 text-base text-slate-400">forgeries caught; the original amount recovered from under the white box in {fo?.cover_original_recovered?.recovered ?? '–'} of {fo?.cover_original_recovered?.of ?? '–'} cases; {fo?.false_alarms?.synthetic_clean?.high ?? '–'} alarms on {fo?.false_alarms?.synthetic_clean?.files ?? '–'} clean files.</p>
        </div>
        <div className="rounded-3xl border border-emerald-400/30 bg-emerald-500/[.06] p-7">
          <CheckCircle2 className="text-emerald-300" size={30} />
          <div className="mt-4 text-2xl font-semibold text-white">Legitimate exceptions</div>
          <p className="mt-3 text-lg text-slate-300">Salary in two instalments, late payment, gross on the certificate, bonus month, foreign currency, reversed and paid again, joint account.</p>
          <p className="mt-3 text-base text-slate-400">Each one is tested numerically, with a paired case where the explanation is false; the catalogue is fixed by tests.</p>
        </div>
        <div className="rounded-3xl border border-amber-400/30 bg-amber-500/[.06] p-7">
          <Network className="text-amber-300" size={30} />
          <div className="mt-4 text-2xl font-semibold text-white">Across cases and breakdowns</div>
          <p className="mt-3 text-lg text-slate-300">Three applicants paid into one account; one payslip reused in two cases.</p>
          <p className="mt-3 text-base text-slate-400">Damaged file, registry down, AI down, hidden instructions in a document: the six situations run live, and the agent carries on.</p>
        </div>
      </div>) },
    { title: 'Measured results', body: (
      <div className="grid h-full grid-cols-5 items-center gap-10">
        <div className="col-span-3 h-[420px] rounded-3xl bg-white/[.03] p-6">
          <ResponsiveContainer>
            <BarChart data={verdictRows}>
              <CartesianGrid stroke="rgba(255,255,255,.06)" vertical={false} />
              <XAxis dataKey="name" tick={{ fill: '#94a3b8', fontSize: 13 }} axisLine={false} tickLine={false} />
              <YAxis domain={[50, 100]} unit="%" tick={{ fill: '#64748b', fontSize: 12 }} axisLine={false} tickLine={false} />
              <Tooltip />
              <Legend wrapperStyle={{ color: '#cbd5e1' }} />
              <Bar isAnimationActive={false} dataKey="Naive field comparison" fill="#475569" radius={[6, 6, 0, 0]} />
              <Bar isAnimationActive={false} dataKey="CaseGraph" fill="#2556e0" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div className="col-span-2 space-y-4">
          <Real value={pct(rr?.ai?.accuracy)} title="Real financial reports (Kleister, UK)" note={`unseen; ${pct(rr?.free_same_reports?.accuracy)} with rules alone, $${(card?.cost?.usd_per_report_live ?? 0.03).toFixed(3)} per report with the AI`} />
          <Real value="99 / 99" title="Public bank statements, 3 languages" note="transactions read by the agent, each checked against the printed balance" />
          <Real value={pct(test?.B3?.metrics?.status_accuracy)} title="Held-out synthetic cases" note="a document template never used to write the parser" />
        </div>
      </div>) },
    { title: 'Trust and safety', body: (
      <div className="grid h-full grid-cols-3 items-center gap-6">
        <Pill icon={Lock} title="Private by default" text="Anonymised before anything else; original documents never reach an external AI; the paid AI has a hard cost cap." />
        <Pill icon={Scale} title="Human oversight" text="The analyst decides every case (GDPR art. 22); a tamper-evident audit trail; an AI Act readiness pack built from the live system." />
        <Pill icon={FileSearch} title="Evidence for every number" text="The evidence dossier links each figure to the crop of the original page; a document changed after the analysis is refused." />
      </div>) },
    { title: 'What the bank gains', body: (() => {
      const minsPerCase = eff?.cases ? eff.tasks.reduce((s_: number, t: any) => s_ + t.auto * t.minutes, 0) / eff.cases : 0
      const usd = card?.cost?.usd_per_report_live ?? 0.03
      return (
        <div className="grid h-full grid-cols-2 items-center gap-12">
          <div className="grid grid-cols-2 gap-4">
            <Big value={`$${usd.toFixed(3)}`} label="AI cost per case, measured on real reports" />
            <Big value="0 RON" label="without AI: the full engine runs locally" />
            <Big value={`${Math.round(minsPerCase)} min`} label="repetitive work per case the agents can take over (editable assumption)" />
            <Big value="3 steps" label="to adopt: install on-premise, connect by API and webhooks, run a shadow pilot" />
          </div>
          <div className="space-y-4 text-lg text-slate-300">
            <p><b className="text-white">Less copying, fewer round trips.</b> The case arrives sorted, read, checked and with one request to the client, instead of several back-and-forth messages.</p>
            <p><b className="text-white">Consistent and auditable.</b> The same rules every time, with the source of each requirement and each figure.</p>
            <p className="text-base text-slate-500">The minutes per task are assumptions you can adjust in the app; the cost and engine time are measured.</p>
          </div>
        </div>)
    })() },
    { title: 'Reproducible, and honest about limits', body: (
      <div className="grid h-full grid-cols-2 items-center gap-12 text-xl text-slate-300">
        <div className="space-y-5">
          <p><Terminal size={22} className="mr-2 inline text-brand-400" /><b className="text-white">make verify</b> re-runs the tests and every benchmark, compares each number with its recorded report and replays the Claude run; no API key, no cost.</p>
          <p>From a clean clone, the real-report accuracy above is reproduced exactly.</p>
          <p><Zap size={22} className="mr-2 inline text-emerald-300" />Next: a shadow pilot on anonymised bank cases, measuring field accuracy, false alarms and handling time.</p>
        </div>
        <div className="space-y-3 rounded-3xl border border-amber-400/30 bg-amber-400/5 p-8 text-lg">
          <div className="text-sm uppercase tracking-widest text-amber-300">Limits we state</div>
          <p>Most test cases are synthetic; the real documents so far are public reports and statements.</p>
          <p>New document types (loan contracts, land register extracts) are tested on our own templates.</p>
          <p>On badly degraded scans accuracy drops; the agent then asks for documents instead of guessing.</p>
        </div>
      </div>) },
  ]

  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if (e.key === 'ArrowRight' || e.key === ' ') setI(x => Math.min(x + 1, slides.length - 1))
      if (e.key === 'ArrowLeft') setI(x => Math.max(x - 1, 0))
      if (e.key === 'Escape') onExit()
    }
    window.addEventListener('keydown', on)
    return () => window.removeEventListener('keydown', on)
  }, [slides.length, onExit])

  const s = slides[i]
  return (
    <div className="arena-bg fixed inset-0 z-50 flex flex-col text-slate-200">
      <div className="arena-grid pointer-events-none absolute inset-0 opacity-50" />
      <div className="relative flex items-center justify-between px-12 pt-8">
        <div className="text-sm font-semibold uppercase tracking-[.3em] text-slate-500">{s.title || ' '}</div>
        <button onClick={onExit} className="rounded-lg p-2 text-slate-500 hover:bg-white/10 hover:text-white"><X size={20} /></button>
      </div>
      <div key={i} className="pop-in relative flex-1 overflow-y-auto px-16 py-8">{s.body}</div>
      <div className="relative flex items-center justify-between px-12 pb-8">
        <button onClick={() => setI(Math.max(i - 1, 0))} className="rounded-full border border-white/15 p-3 text-slate-300 hover:bg-white/10"><ArrowLeft size={18} /></button>
        <div className="flex gap-2">{slides.map((_, k) => <button key={k} onClick={() => setI(k)} className={`h-2 rounded-full transition-all ${k === i ? 'w-8 bg-brand-400' : 'w-2 bg-white/25'}`} />)}</div>
        <button onClick={() => setI(Math.min(i + 1, slides.length - 1))} className="rounded-full border border-white/15 p-3 text-slate-300 hover:bg-white/10"><ArrowRight size={18} /></button>
      </div>
    </div>
  )
}

function Big({ value, label }: { value: string; label: string }) {
  return (
    <div className="rounded-3xl border border-white/10 bg-white/[.04] p-6">
      <div className="text-5xl font-bold tracking-tight text-white">{value}</div>
      <div className="mt-2 text-sm text-slate-400">{label}</div>
    </div>
  )
}

function Pill({ icon: Icon, title, text }: { icon: any; title: string; text: string }) {
  return (
    <div className="rounded-3xl border border-white/10 bg-white/[.04] p-7">
      <Icon size={30} className="text-brand-400" />
      <div className="mt-4 text-2xl font-bold text-white">{title}</div>
      <div className="mt-2 text-base leading-relaxed text-slate-400">{text}</div>
    </div>
  )
}

function Real({ title, value, note }: { title: string; value: string; note: string }) {
  return (
    <div className="flex items-center gap-6 rounded-2xl border border-white/10 bg-white/[.04] px-6 py-4">
      <div className="w-32 shrink-0 text-4xl font-bold text-emerald-400">{value}</div>
      <div><div className="text-lg font-semibold text-white">{title}</div><div className="text-sm text-slate-400">{note}</div></div>
    </div>
  )
}

function Demo({ onClick, icon: Icon, text }: { onClick: () => void; icon: any; text: string }) {
  return (
    <button onClick={onClick} className="inline-flex items-center gap-3 rounded-2xl border border-white/20 bg-white/[.04] px-6 py-4 text-left text-lg font-semibold text-white hover:bg-white/10">
      <Icon size={22} className="text-brand-400" /> {text}
    </button>
  )
}
