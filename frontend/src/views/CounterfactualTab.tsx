import { useState } from 'react'
import { api, DOC_LABEL, RULE_LABEL, type CaseResult, type Diff, type Routing, fieldLabel } from '../api'
import { Button, Card, RoutingBadge, StatusBadge } from '../ui'

const EDITABLE = ['declared_income', 'net', 'gross', 'employment_start', 'issue_date', 'reference_month', 'pay_month',
  'opening_balance', 'closing_balance', 'employer_cui', 'fx_rate', 'period_start', 'period_end']

export default function CounterfactualTab({ id, result }: { id: string; result: CaseResult }) {
  const [over, setOver] = useState<Record<string, string>>({})
  const [txs, setTxs] = useState<{ booked_on: string; amount: string; description: string }[]>([])
  const [exclude, setExclude] = useState<string[]>([])
  const [out, setOut] = useState<{ diffs: Diff[]; routing_before: Routing; routing_after: Routing } | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const claims = result.claims.filter(c => EDITABLE.includes(c.key) && c.state !== 'hypothetical')

  const run = async () => {
    setErr(null)
    try {
      const o = Object.fromEntries(Object.entries(over).filter(([, v]) => v !== ''))
      setOut(await api.counterfactual(id, { overrides: o, add_transactions: txs.filter(t => t.amount && t.booked_on), exclude_docs: exclude }))
    } catch (e) { setErr(String(e)) }
  }
  const revert = () => { setOver({}); setTxs([]); setExclude([]); setOut(null) }
  const n = Object.values(over).filter(Boolean).length + txs.length + exclude.length

  return (
    <div className="space-y-4">
      <div className="hyp-stripes rounded-xl border border-amber-300 p-3 text-sm text-amber-900">
        <b>IPOTETIC.</b> Modificările de aici rulează pe o copie a dosarului și sunt marcate „hypothetical”. Nu ajung niciodată în dosarul real, în revizuiri sau în raport.
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Modifică valori extrase">
          <div className="max-h-96 space-y-1.5 overflow-y-auto">
            {claims.map(c => (
              <div key={c.claim_id} className="flex items-center gap-2 text-sm">
                <span className="w-48 shrink-0 truncate text-xs text-slate-500" title={c.claim_id}>{DOC_LABEL[c.doc_type]} · {fieldLabel(c.key)}</span>
                <span className="w-28 shrink-0 font-mono text-xs">{c.value}</span>
                <input value={over[c.claim_id] ?? ''} onChange={e => setOver({ ...over, [c.claim_id]: e.target.value })}
                  placeholder="valoare ipotetică" className="w-36 rounded border border-slate-300 px-2 py-0.5 text-xs" />
              </div>
            ))}
          </div>
        </Card>
        <div className="space-y-4">
          <Card title="Adaugă tranzacții ipotetice" right={<Button small kind="secondary" onClick={() => setTxs([...txs, { booked_on: '', amount: '', description: 'TRANSFER SALARIU' }])}>+ tranzacție</Button>}>
            {txs.length === 0 && <p className="text-xs text-slate-500">Ex.: „Ce-ar fi dacă ar exista încă un transfer de salariu de 3.300 lei?”</p>}
            {txs.map((t, i) => (
              <div key={i} className="mb-1.5 flex gap-2">
                <input type="date" value={t.booked_on} onChange={e => setTxs(txs.map((x, j) => j === i ? { ...x, booked_on: e.target.value } : x))} className="rounded border border-slate-300 px-2 py-0.5 text-xs" />
                <input value={t.amount} placeholder="sumă (+ credit)" onChange={e => setTxs(txs.map((x, j) => j === i ? { ...x, amount: e.target.value } : x))} className="w-28 rounded border border-slate-300 px-2 py-0.5 text-xs" />
                <input value={t.description} onChange={e => setTxs(txs.map((x, j) => j === i ? { ...x, description: e.target.value } : x))} className="flex-1 rounded border border-slate-300 px-2 py-0.5 text-xs" />
              </div>
            ))}
          </Card>
          <Card title="Exclude documente">
            {result.documents.map(d => (
              <label key={d.doc_id} className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={exclude.includes(d.doc_id)} onChange={e => setExclude(e.target.checked ? [...exclude, d.doc_id] : exclude.filter(x => x !== d.doc_id))} />
                {DOC_LABEL[d.doc_type]} <span className="font-mono text-[11px] text-slate-400">{d.doc_id}</span>
              </label>
            ))}
          </Card>
          <div className="flex gap-2">
            <Button onClick={run} disabled={n === 0}>Rulează scenariul ({n} modificări)</Button>
            <Button kind="secondary" onClick={revert}>Anulează tot</Button>
          </div>
          {err && <div className="rounded-lg bg-rose-50 p-2 text-sm text-rose-700">{err}</div>}
        </div>
      </div>

      {out && (
        <Card title="Înainte și după" right={<span className="flex items-center gap-2 text-xs"><RoutingBadge r={out.routing_before} /> → <RoutingBadge r={out.routing_after} /></span>}>
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-slate-500"><tr><th className="pb-1">Verificare</th><th>Înainte</th><th>După (ipotetic)</th><th>Motiv</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {out.diffs.filter(d => d.changed || d.before !== 'consistent').map(d => (
                <tr key={d.rule_id} className={d.changed ? 'bg-amber-50' : ''}>
                  <td className="py-1.5">{RULE_LABEL[d.rule_id]}</td><td><StatusBadge s={d.before} /></td><td><StatusBadge s={d.after} /></td>
                  <td className="text-xs text-slate-500">{d.after_summary}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {!out.diffs.some(d => d.changed) && <p className="mt-2 text-sm text-slate-500">Nicio constatare nu se schimbă în acest scenariu.</p>}
        </Card>
      )}
    </div>
  )
}
