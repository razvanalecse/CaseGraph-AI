import { useMemo } from 'react'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, ReferenceDot, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { CaseResult } from '../api'
import { Panel } from '../ui'
import { fmtMoney } from '../ui'

export default function FinanceTab({ result }: { result: CaseResult }) {
  const claim = (doc: string, key: string) => result.claims.find(c => c.doc_type === doc && c.key === key)
  const net = Number(claim('payslip', 'net')?.value ?? 0)
  const gross = Number(claim('payslip', 'gross')?.value ?? 0)
  const declared = Number(claim('salary_certificate', 'declared_income')?.value ?? 0)
  const cur = claim('payslip', 'net')?.currency ?? 'RON'
  const r07 = result.findings.find(f => f.rule_id === 'R07')
  const salaryIds = new Set([...(r07?.rule_result.tx_ids ?? []), ...(r07?.hypotheses.filter(h => h.status === 'supported').flatMap(h => h.supporting) ?? [])])
  const salaryTx = result.transactions.filter(t => salaryIds.has(t.tx_id) && Number(t.amount) > 0)
  const received = salaryTx.reduce((s, t) => s + Number(t.amount), 0)

  const recon = [
    { name: 'Declarat în adeverință', value: declared, fill: '#2556e0' },
    { name: 'Brut pe fluturaș', value: gross, fill: '#94a3b8' },
    { name: 'Net pe fluturaș', value: net, fill: '#0ea5e9' },
    { name: 'Încasat de la angajator', value: received, fill: '#10b981' },
  ].filter(d => d.value > 0)

  // the statement the rules use: the one with the widest period
  const primary = useMemo(() => {
    const st = result.documents.filter(d => d.doc_type === 'bank_statement').map(d => {
      const a = result.claims.find(c => c.doc_id === d.doc_id && c.key === 'period_start')?.value
      const b = result.claims.find(c => c.doc_id === d.doc_id && c.key === 'period_end')?.value
      return { id: d.doc_id, span: a && b ? Date.parse(b) - Date.parse(a) : -1 }
    })
    return st.sort((x, y) => y.span - x.span)[0]?.id
  }, [result])
  const series = useMemo(() => {
    const open = Number(result.claims.find(c => c.doc_id === primary && c.key === 'opening_balance')?.value ?? 0)
    const txs = result.transactions.filter(t => t.doc_id === primary).slice().sort((a, b) => a.booked_on.localeCompare(b.booked_on))
    let bal = open
    return txs.map(t => { bal += Number(t.amount); return { date: t.booked_on.slice(5), full: t.booked_on, balance: Math.round(bal * 100) / 100, amount: Number(t.amount), salary: salaryIds.has(t.tx_id), desc: t.description } })
  }, [result, primary])
  const flows = useMemo(() => {
    const m: Record<string, { week: string; credit: number; debit: number }> = {}
    result.transactions.filter(t => t.doc_id === primary).forEach(t => {
      const d = new Date(t.booked_on); const wk = `${d.getMonth() + 1}/${Math.ceil(d.getDate() / 7)}`
      m[wk] ??= { week: `L${d.getMonth() + 1}·S${Math.ceil(d.getDate() / 7)}`, credit: 0, debit: 0 }
      const a = Number(t.amount); if (a > 0) m[wk].credit += a; else m[wk].debit += -a
    })
    return Object.values(m)
  }, [result, primary])

  if (!result.transactions.length && !net) return <div className="text-sm text-slate-500">Nu există date financiare extrase.</div>
  const gap = declared && net ? declared - net : 0

  return (
    <div className="space-y-4">
      <div className="grid gap-4 md:grid-cols-4">
        <Fact label="Declarat (adeverință)" value={declared ? `${fmtMoney(declared)} ${claim('salary_certificate', 'declared_income')?.currency ?? ''}` : '–'} />
        <Fact label="Net pe fluturaș" value={net ? `${fmtMoney(net)} ${cur}` : '–'} />
        <Fact label="Încasat de la angajator" value={received ? `${fmtMoney(received)} ${cur}` : 'neidentificat'} hint={salaryTx.length > 1 ? `${salaryTx.length} transferuri` : undefined} />
        <Fact label="Diferență declarat − net" value={declared && net ? `${gap > 0 ? '+' : ''}${fmtMoney(gap)}` : '–'} tone={Math.abs(gap) > 1 ? 'warn' : 'ok'} />
      </div>
      <div className="grid gap-4 lg:grid-cols-5">
        <Panel title="Reconcilierea salariului" sub="Aceeași lună, trei surse independente" className="lg:col-span-2">
          <div className="h-64">
            <ResponsiveContainer>
              <BarChart data={recon} margin={{ top: 10 }}>
                <CartesianGrid vertical={false} stroke="#f1f5f9" />
                <XAxis dataKey="name" tick={{ fontSize: 10.5, fill: '#64748b' }} interval={0} axisLine={false} tickLine={false} />
                <YAxis tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} width={50} />
                <Tooltip formatter={(v: any) => fmtMoney(v)} cursor={{ fill: '#f8fafc' }} />
                <Bar isAnimationActive={false} dataKey="value" radius={[8, 8, 0, 0]} barSize={46}>{recon.map(d => <Cell key={d.name} fill={d.fill} />)}</Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          {salaryTx.length > 0 && (
            <ul className="mt-2 space-y-1 text-[12px]">
              {salaryTx.map(t => <li key={t.tx_id} className="flex justify-between"><span className="truncate text-slate-500">{t.booked_on} · {t.description}</span><b className="tabular text-emerald-600">+{fmtMoney(t.amount)}</b></li>)}
            </ul>
          )}
        </Panel>
        <Panel title="Evoluția soldului" sub="Încasările de salariu identificate sunt marcate" className="lg:col-span-3">
          <div className="h-72">
            <ResponsiveContainer>
              <AreaChart data={series} margin={{ top: 10, right: 10 }}>
                <defs><linearGradient id="bal" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#2556e0" stopOpacity={.35} /><stop offset="1" stopColor="#2556e0" stopOpacity={0} /></linearGradient></defs>
                <CartesianGrid vertical={false} stroke="#f1f5f9" />
                <XAxis dataKey="date" tick={{ fontSize: 10.5, fill: '#94a3b8' }} axisLine={false} tickLine={false} minTickGap={20} />
                <YAxis tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} width={55} />
                <Tooltip content={({ payload }) => payload?.[0] ? (
                  <div className="rounded-lg border border-slate-200 bg-white p-2 text-[11.5px] shadow">
                    <div className="font-semibold">{(payload[0].payload as any).full}</div>
                    <div className="max-w-56 truncate text-slate-500">{(payload[0].payload as any).desc}</div>
                    <div>Sumă <b>{fmtMoney((payload[0].payload as any).amount)}</b> · sold <b>{fmtMoney((payload[0].payload as any).balance)}</b></div>
                  </div>) : null} />
                <Area isAnimationActive={false} type="monotone" dataKey="balance" stroke="#2556e0" strokeWidth={2} fill="url(#bal)" />
                {series.filter(s => s.salary).map((s, i) => <ReferenceDot key={i} x={s.date} y={s.balance} r={6} fill="#10b981" stroke="#fff" strokeWidth={2} />)}
                {series.filter(s => s.salary).map((s, i) => <ReferenceLine key={`l${i}`} x={s.date} stroke="#10b981" strokeDasharray="3 3" />)}
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Panel>
      </div>
      <Panel title="Fluxuri pe săptămână" sub="Intrări vs ieșiri din extras">
        <div className="h-52">
          <ResponsiveContainer>
            <BarChart data={flows}>
              <CartesianGrid vertical={false} stroke="#f1f5f9" />
              <XAxis dataKey="week" tick={{ fontSize: 10.5, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
              <YAxis tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} width={55} />
              <Tooltip formatter={(v: any) => fmtMoney(v)} cursor={{ fill: '#f8fafc' }} />
              <Bar isAnimationActive={false} dataKey="credit" name="Intrări" fill="#10b981" radius={[5, 5, 0, 0]} />
              <Bar isAnimationActive={false} dataKey="debit" name="Ieșiri" fill="#f43f5e" radius={[5, 5, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Panel>
    </div>
  )
}

function Fact({ label, value, hint, tone }: { label: string; value: string; hint?: string; tone?: 'ok' | 'warn' }) {
  return (
    <div className="rounded-2xl border border-slate-200/80 bg-white p-4">
      <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">{label}</div>
      <div className={`mt-1.5 text-xl font-bold tabular ${tone === 'warn' ? 'text-amber-600' : 'text-slate-900'}`}>{value}</div>
      {hint && <div className="text-[11px] text-slate-400">{hint}</div>}
    </div>
  )
}
