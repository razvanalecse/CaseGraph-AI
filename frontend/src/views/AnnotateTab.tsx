import { useEffect, useState } from 'react'
import { api, DOC_LABEL, HYP_LABEL, RULE_LABEL, STATUS_LABEL, type CaseResult, type Status } from '../api'
import { Button, Card } from '../ui'

type ClaimRow = { doc_file: string; doc_type: string; key: string; value: string; currency?: string | null; basis?: string | null; keep: boolean; source: string }
type TxRow = { doc_file: string; booked_on: string; amount: string; currency: string; counterparty: string; description: string; keep: boolean }
type FindingRow = { rule_id: string; status: Status; acceptable_hypotheses: string[]; required_evidence: string }
const STATUSES: Status[] = ['consistent', 'explained', 'contradicted', 'insufficient_evidence']
const KINDS = Object.keys(HYP_LABEL)

export default function AnnotateTab({ id, result }: { id: string; result: CaseResult }) {
  const fileOf = (docId: string) => result.documents.find(d => d.doc_id === docId)?.filename ?? `${docId}.pdf`
  const [blind, setBlind] = useState(false)
  const [claims, setClaims] = useState<ClaimRow[]>([])
  const [txs, setTxs] = useState<TxRow[]>([])
  const [findings, setFindings] = useState<FindingRow[]>([])
  const [msg, setMsg] = useState<string | null>(null)

  useEffect(() => {
    api.getTruth(id).then(t => {
      if (t.claims?.length) {
        setClaims(t.claims.map((c: any) => ({ ...c, keep: true, source: 'adnotare salvată' })))
        setTxs((t.transactions ?? []).map((x: any) => ({ ...x, keep: true })))
        setFindings((t.findings ?? []).map((f: any) => ({ ...f, required_evidence: (f.required_evidence ?? []).join(', ') })))
        return
      }
      reset(false)
    })
  }, [id])

  const reset = (isBlind: boolean) => {
    setBlind(isBlind)
    setClaims(result.claims.filter(c => c.state !== 'hypothetical').map(c => ({
      doc_file: fileOf(c.doc_id), doc_type: c.doc_type, key: c.key, value: isBlind ? '' : c.value,
      currency: c.currency, basis: c.basis, keep: true, source: c.extractor })))
    setTxs(result.transactions.map(t => ({ doc_file: fileOf(t.doc_id), booked_on: t.booked_on, amount: t.amount, currency: t.currency,
      counterparty: t.counterparty, description: t.description, keep: true })))
    setFindings(result.findings.map(f => ({
      rule_id: f.rule_id, status: isBlind ? 'consistent' : f.status,
      acceptable_hypotheses: isBlind ? [] : f.hypotheses.filter(h => h.status === 'supported').map(h => h.kind),
      required_evidence: isBlind || f.status === 'consistent' ? '' : f.evidence.join(', ') })))
  }

  const save = async () => {
    setMsg(null)
    try {
      const r = await api.saveTruth(id, {
        claims: claims.filter(c => c.keep && c.value !== '').map(({ keep, source, ...c }) => c),
        transactions: txs.filter(t => t.keep).map(({ keep, ...t }) => t),
        findings: findings.map(f => ({ ...f, required_evidence: f.required_evidence.split(',').map(s => s.trim()).filter(Boolean) })),
      })
      setMsg(`Salvat în ${r.saved_to}. Dosarul intră acum în benchmark-ul pe date reale.`)
    } catch (e) { setMsg(String(e)) }
  }
  const upd = <T,>(arr: T[], set: (v: T[]) => void, i: number, patch: Partial<T>) => set(arr.map((x, j) => j === i ? { ...x, ...patch } : x))

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-brand-200 bg-brand-50 p-3 text-sm text-brand-900">
        Adnotarea creează <b>ground truth real</b>: ce scrie efectiv în documente și care e răspunsul corect pentru fiecare verificare.
        Dacă pornești de la valorile sistemului, riști să le accepți din inerție. Pentru cel mai corect test folosește modul „orb”.
        <div className="mt-2 flex gap-2">
          <Button small kind={blind ? 'secondary' : 'primary'} onClick={() => reset(false)}>Pornește de la valorile sistemului</Button>
          <Button small kind={blind ? 'primary' : 'secondary'} onClick={() => reset(true)}>Mod orb (completez eu)</Button>
        </div>
      </div>

      <Card title={`Valori din documente (${claims.filter(c => c.keep).length})`} right={
        <Button small kind="secondary" onClick={() => setClaims([...claims, { doc_file: result.documents[0]?.filename ?? '', doc_type: result.documents[0]?.doc_type ?? 'unknown', key: '', value: '', keep: true, source: 'adăugat manual' }])}>+ câmp lipsă</Button>}>
        <div className="max-h-[480px] overflow-y-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-slate-500"><tr><th>Document</th><th>Câmp</th><th>Valoare corectă (format canonic)</th><th>Sursă</th><th>Păstrează</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {claims.map((c, i) => (
                <tr key={i} className={c.keep ? '' : 'opacity-40'}>
                  <td className="py-1 text-xs">
                    <select value={c.doc_file} onChange={e => { const d = result.documents.find(x => x.filename === e.target.value); upd(claims, setClaims, i, { doc_file: e.target.value, doc_type: d?.doc_type ?? 'unknown' }) }}
                      className="rounded border border-slate-200 text-xs">{result.documents.map(d => <option key={d.filename} value={d.filename}>{DOC_LABEL[d.doc_type]}</option>)}</select>
                  </td>
                  <td><input value={c.key} onChange={e => upd(claims, setClaims, i, { key: e.target.value })} className="w-36 rounded border border-slate-200 px-1.5 py-0.5 font-mono text-xs" /></td>
                  <td><input value={c.value} onChange={e => upd(claims, setClaims, i, { value: e.target.value })} placeholder="ex.: 2026-09-30, 8500.00, 1890101123456"
                    className="w-64 rounded border border-slate-200 px-1.5 py-0.5 text-xs" /></td>
                  <td className="text-[11px] text-slate-400">{c.source}</td>
                  <td><input type="checkbox" checked={c.keep} onChange={e => upd(claims, setClaims, i, { keep: e.target.checked })} title="debifează dacă valoarea nu apare în document" /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-2 text-xs text-slate-500">Format: date AAAA-LL-ZZ, luni AAAA-LL, sume cu punct zecimal (8500.00), identificatori doar cifre.</p>
      </Card>

      {txs.length > 0 && (
        <Card title={`Tranzacții (${txs.filter(t => t.keep).length} din ${txs.length})`}>
          <div className="max-h-72 overflow-y-auto">
            <table className="w-full text-xs">
              <tbody className="divide-y divide-slate-100">
                {txs.map((t, i) => (
                  <tr key={i} className={t.keep ? '' : 'opacity-40'}>
                    <td className="py-1"><input value={t.booked_on} onChange={e => upd(txs, setTxs, i, { booked_on: e.target.value })} className="w-24 rounded border border-slate-200 px-1" /></td>
                    <td><input value={t.amount} onChange={e => upd(txs, setTxs, i, { amount: e.target.value })} className="w-24 rounded border border-slate-200 px-1 text-right" /></td>
                    <td className="max-w-md truncate px-2 text-slate-500">{t.description}</td>
                    <td><input type="checkbox" checked={t.keep} onChange={e => upd(txs, setTxs, i, { keep: e.target.checked })} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <Card title="Răspunsul corect pentru fiecare verificare">
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-slate-500"><tr><th>Verificare</th><th>Statut corect</th><th>Explicații acceptabile</th><th>Dovezi necesare (chei)</th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {findings.map((f, i) => (
              <tr key={f.rule_id}>
                <td className="py-1.5">{RULE_LABEL[f.rule_id]}</td>
                <td><select value={f.status} onChange={e => upd(findings, setFindings, i, { status: e.target.value as Status })} className="rounded border border-slate-200 text-xs">
                  {STATUSES.map(s => <option key={s} value={s}>{STATUS_LABEL[s]}</option>)}</select></td>
                <td>{f.status === 'consistent' ? <span className="text-xs text-slate-300">–</span> : (
                  <select multiple value={f.acceptable_hypotheses} onChange={e => upd(findings, setFindings, i, { acceptable_hypotheses: Array.from(e.target.selectedOptions).map(o => o.value) })}
                    className="h-16 rounded border border-slate-200 text-xs">{KINDS.map(k => <option key={k} value={k}>{HYP_LABEL[k]}</option>)}</select>)}</td>
                <td><input value={f.required_evidence} onChange={e => upd(findings, setFindings, i, { required_evidence: e.target.value })} disabled={f.status === 'consistent'}
                  className="w-72 rounded border border-slate-200 px-1.5 py-0.5 font-mono text-[11px] disabled:bg-slate-50" /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      <div className="flex items-center gap-3">
        <Button onClick={save}>Salvează ground truth</Button>
        {msg && <span className="text-sm text-slate-600">{msg}</span>}
      </div>
    </div>
  )
}
