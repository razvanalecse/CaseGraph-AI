import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api'
import { Card, Stat, PageSkeleton } from '../ui'

const SYS_LABEL: Record<string, string> = {
  B0: 'B0 · basic comparison', B2: 'B2 · rules', B3: 'B3 · CaseGraph (without LLM)', B3_llm: 'B3 + LLM agents',
  A1a_no_verifier: 'A1a · without verifier', A1b_llm_no_critic: 'A1b · agents without critic', A2_name_only: 'A2 · names only',
  A3_no_investigation: 'A3 · without investigation', A5_llm_no_investigator: 'A5 · without investigator', B1: 'B1 · single LLM',
}
const SPLIT_LABEL: Record<string, string> = {
  bench_test_scan_light: 'Scanări · calitate bună', bench_test_scan_medium: 'Scanări · calitate medie',
  bench_test_scan_heavy: 'Scanări · calitate slabă', bench_test_scan_llm: 'Scanări medii, cu agenți LLM',
  bench_realforms: 'Formular public real (Porsche)',
  bench_real: 'DOSARE REALE (adnotate)', bench_test: 'Test (template D, nevăzut)', bench_val: 'Validare', bench_dev: 'Dezvoltare', bench_test_llm: 'Test, cu agenți LLM',
}
const pct = (v: number) => (v == null || Number.isNaN(v) ? '–' : `${(v * 100).toFixed(1)}%`)

export default function Benchmark() {
  const [b, setB] = useState<Record<string, any> | null>(null)
  const [split, setSplit] = useState('bench_test')
  useEffect(() => { api.benchmark().then(setB) }, [])
  if (!b) return <PageSkeleton />

  const rep = b[split]
  const systems = rep ? Object.entries(rep.systems as Record<string, any>) : []
  const chart = systems.map(([k, v]) => ({
    name: (SYS_LABEL[k] ?? k).split(' · ').slice(-1)[0], 'Correct status': +(v.metrics.status_accuracy * 100).toFixed(1),
    'False alarms': +(v.metrics.false_positive_rate * 100).toFixed(1),
  }))
  const ext = b.external_bankstatemently_agent as any[] | undefined
  const act = b.actions_test?.summary

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Benchmark și impact</h1>
        <p className="text-sm text-slate-500">Toate cifrele sunt citite din fișierele generate de scripturile de evaluare (<code>reports/</code>), nu scrise de mână.</p>
      </div>
      <div className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
        <b>Limită importantă:</b> dosarele sunt sintetice, generate de noi, iar regulile sunt scrise de aceeași echipă. Scorurile arată că logica funcționează pe
        cazurile proiectate, nu că funcționează pe documente reale. Validarea pe documente reale anonimizate e pasul următor.
      </div>

      <Card title="Constatări corecte, pe sisteme" right={
        <select value={split} onChange={e => setSplit(e.target.value)} className="rounded border border-slate-300 px-2 py-1 text-sm">
          {Object.keys(SPLIT_LABEL).filter(k => b[k]).map(k => <option key={k} value={k}>{SPLIT_LABEL[k]}</option>)}
        </select>}>
        {rep && <p className="mb-3 text-xs text-slate-500">{rep.n_cases} dosare × 15 verificări. Mai mare e mai bine la „statut corect”; mai mic e mai bine la „alarme false” și „închise greșit”.</p>}
        <div className="h-64">
          <ResponsiveContainer>
            <BarChart data={chart}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="name" tick={{ fontSize: 11 }} />
              <YAxis unit="%" tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend />
              <Bar isAnimationActive={false} dataKey="Correct status" fill="#2556e0" radius={[4, 4, 0, 0]} maxBarSize={56} />
              <Bar isAnimationActive={false} dataKey="False alarms" fill="#f59e0b" radius={[4, 4, 0, 0]} maxBarSize={56} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <table className="mt-4 w-full text-sm">
          <thead className="text-left text-xs text-slate-500">
            <tr><th className="pb-1">Sistem</th><th>Statut corect</th><th>Alarme false</th><th>Probleme prinse</th><th>Explicații corecte</th><th>Închise greșit</th><th>ms/dosar</th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {systems.map(([k, v]) => (
              <tr key={k}>
                <td className="py-1.5">{SYS_LABEL[k] ?? k}</td>
                <td>{pct(v.metrics.status_accuracy)}{v.ci95?.status_accuracy && <span className="text-[11px] text-slate-400"> ({pct(v.ci95.status_accuracy[0])}–{pct(v.ci95.status_accuracy[1])})</span>}</td>
                <td>{pct(v.metrics.false_positive_rate)}</td>
                <td>{pct(v.metrics.flag_recall)}</td>
                <td>{pct(v.metrics.correct_reconciliation)}</td>
                <td>{pct(v.metrics.unsupported_resolution_rate)}</td>
                <td className="text-xs">{v.metrics.ms_per_case?.toFixed(1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      {rep && <Analysis systems={rep.systems} />}

      <div className="grid gap-4 md:grid-cols-2">
        <Card title="Agentul de extragere pe extrase externe (Bankstatemently)">
          {ext ? (
            <>
              <table className="w-full text-sm">
                <thead className="text-left text-xs text-slate-500"><tr><th>Extras</th><th>Tranzacții</th><th>Solduri</th></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {ext.map(r => (
                    <tr key={r.id}><td className="py-1">{r.id} · {r.country}/{r.language}</td><td>{r.tx_found}/{r.tx_expected}</td>
                      <td>{r.balance_check ? (r.balance_check.reconciles ? `se reconciliază (${r.balance_check.convention === 'liability' ? 'card' : 'cont'})` : 'nu') : 'mai multe conturi'}</td></tr>
                  ))}
                </tbody>
              </table>
              <p className="mt-2 text-xs text-slate-500">Parserul determinist: 0 din 99 tranzacții pe aceleași documente. Și aceste extrase sunt sintetice, dar făcute de altcineva, în 4 limbi. Cost total: {b.llm_spend ? `$${b.llm_spend.usd.toFixed(2)} cumulat` : '–'}.</p>
            </>
          ) : <p className="text-sm text-slate-500">Nu a rulat încă.</p>}
        </Card>
        <Card title="Câte cereri de documente sunt necesare (H4)">
          {act ? (
            <div className="grid grid-cols-3 gap-3">
              <Stat label="Clasament VoI" value={act.mean_requests_voi} />
              <Stat label="Ordine fixă" value={act.mean_requests_fixed_order} />
              <Stat label="Ordine aleatoare" value={act.mean_requests_random} />
              <p className="col-span-3 text-xs text-slate-500">Media cererilor până la acoperirea tuturor întrebărilor deschise ({act.cases_with_open_findings} dosare). Mai mic e mai bine.
                Rezultat onest: clasamentul VoI nu e mai bun decât ordinea fixă pe aceste date ({act.voi_worse} dosare mai slab, {act.ties} egal), pentru că preferă întâi verificări interne ieftine.</p>
            </div>
          ) : <p className="text-sm text-slate-500">Nu a rulat încă.</p>}
        </Card>
      </div>

      <Roi rep={b.bench_test} />
    </div>
  )
}

function Roi({ rep }: { rep: any }) {
  const b0 = rep?.systems?.B0?.metrics, b3 = rep?.systems?.B3?.metrics
  const [v, setV] = useState({ cases: 2000, minutesPerFlag: 12, costPerMinute: 1.5, contactCost: 25, apiCost: 0.05 })
  if (!b0 || !b3) return null
  const findings = 15
  const flags0 = b0.false_positive_rate * findings, flags3 = b3.false_positive_rate * findings
  const saved = v.cases * ((flags0 - flags3) * v.minutesPerFlag * v.costPerMinute + (flags0 - flags3) * 0.3 * v.contactCost) - v.cases * v.apiCost
  const field = (k: keyof typeof v, label: string) => (
    <label className="text-xs text-slate-600">{label}
      <input type="number" value={v[k]} onChange={e => setV({ ...v, [k]: Number(e.target.value) })} className="mt-0.5 w-full rounded border border-slate-300 px-2 py-1 text-sm" />
    </label>
  )
  return (
    <Card title="Simulator ROI (ipoteze editabile, nu date Raiffeisen)">
      <div className="grid gap-3 md:grid-cols-5">
        {field('cases', 'Dosare / lună')}
        {field('minutesPerFlag', 'Minute per alarmă verificată')}
        {field('costPerMinute', 'Cost per minut operator (lei)')}
        {field('contactCost', 'Cost contact client (lei)')}
        {field('apiCost', 'Cost API per dosar (lei)')}
      </div>
      <div className="mt-4 grid gap-3 md:grid-cols-3">
        <Stat label="Alarme false / dosar, B0" value={flags0.toFixed(2)} hint="măsurat pe setul de test" />
        <Stat label="Alarme false / dosar, CaseGraph" value={flags3.toFixed(2)} hint="măsurat pe setul de test" />
        <Stat label="Economie estimată / lună" value={`${Math.round(saved).toLocaleString('en-GB')} lei`} hint="presupune că 30% din alarme duc la contactarea clientului" />
      </div>
      <p className="mt-2 text-xs text-slate-500">Rata de alarme false vine din benchmark-ul sintetic; pe documente reale va fi alta. Toate celelalte valori sunt ipoteze pe care le poți schimba.</p>
    </Card>
  )
}


const RADAR_KEYS: [string, string, (m: any) => number][] = [
  ['Verdict corect', 'status_accuracy', m => m.status_accuracy],
  ['Precizie alarme', 'flag_precision', m => m.flag_precision || 0],
  ['Probleme prinse', 'flag_recall', m => m.flag_recall || 0],
  ['Fără alarme false', 'fpr', m => 1 - (m.false_positive_rate || 0)],
  ['Explicații corecte', 'recon', m => Number.isNaN(m.correct_reconciliation) ? 0 : m.correct_reconciliation || 0],
  ['Dovezi citate', 'cite', m => m.required_evidence_cited || 0],
]
const SYS_COLOR: Record<string, string> = { B0: '#94a3b8', B2: '#f59e0b', B3: '#2556e0', B3_llm: '#0ea5e9', A1b_llm_no_critic: '#10b981' }
const ST = ['consistent', 'explained', 'insufficient_evidence', 'contradicted']
const ST_RO: Record<string, string> = { consistent: 'Consistent', explained: 'Explicat', insufficient_evidence: 'Insuficient', contradicted: 'Contrazis' }

function Analysis({ systems }: { systems: Record<string, any> }) {
  const names = Object.keys(systems).filter(n => SYS_COLOR[n])
  const radar = RADAR_KEYS.map(([label, , f]) => ({ metric: label, ...Object.fromEntries(names.map(n => [n, +(f(systems[n].metrics) * 100).toFixed(1)])) }))
  const confSys = systems.B3 ? 'B3' : names[0]
  const conf = systems[confSys]?.confusion as Record<string, Record<string, number>> | undefined
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title="Profilul sistemelor (mai mare = mai bine pe fiecare axă)">
        <div className="h-80">
          <ResponsiveContainer>
            <RadarChart data={radar} outerRadius="72%">
              <PolarGrid stroke="#e2e8f0" />
              <PolarAngleAxis dataKey="metric" tick={{ fontSize: 11, fill: '#475569' }} />
              <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
              {names.map(n => <Radar key={n} isAnimationActive={false} name={SYS_LABEL[n] ?? n} dataKey={n} stroke={SYS_COLOR[n]} fill={SYS_COLOR[n]} fillOpacity={n === 'B3' ? 0.25 : 0.06} strokeWidth={n === 'B3' ? 2.5 : 1.5} />)}
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Tooltip />
            </RadarChart>
          </ResponsiveContainer>
        </div>
      </Card>
      {conf && (
        <Card title={`Confusion matrix · ${SYS_LABEL[confSys] ?? confSys}`}>
          <p className="mb-3 text-[12px] text-slate-500">Rows = expected status; columns = predicted status. Diagonal entries are correct predictions.</p>
          <table className="w-full text-[12px]">
            <thead><tr><th />{ST.map(c => <th key={c} className="pb-2 text-center text-[10.5px] font-semibold uppercase tracking-wider text-slate-400">{ST_RO[c]}</th>)}</tr></thead>
            <tbody>
              {ST.map(r => {
                const row = conf[r] ?? {}
                const tot = Object.values(row).reduce((a, b) => a + b, 0) || 1
                return (
                  <tr key={r}>
                    <td className="pr-2 text-right text-[11.5px] font-medium text-slate-600">{ST_RO[r]}</td>
                    {ST.map(c => {
                      const v = row[c] ?? 0
                      const diag = r === c
                      const a = v / tot
                      return (
                        <td key={c} className="p-1">
                          <div className="flex h-12 flex-col items-center justify-center rounded-lg"
                            style={{ background: v ? (diag ? `rgba(16,185,129,${0.15 + 0.7 * a})` : `rgba(244,63,94,${0.12 + 0.6 * a})`) : '#f8fafc' }}>
                            <div className={`text-[14px] font-bold tabular ${a > .5 ? 'text-white' : diag ? 'text-emerald-700' : v ? 'text-rose-700' : 'text-slate-300'}`}>{v || '·'}</div>
                          </div>
                        </td>
                      )
                    })}
                  </tr>
                )
              })}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  )
}
