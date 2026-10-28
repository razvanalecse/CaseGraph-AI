import { useEffect, useMemo, useState } from 'react'
import { Check, GraduationCap, Loader2, Pencil, Plus, X } from 'lucide-react'
import { post } from '../http'
import { toast } from '../toast'
import { api, DOC_LABEL, pageUrl, type CaseDetail, type Claim, fieldLabel } from '../api'
import { Card, Empty, fmtMoney } from '../ui'

const ADDABLE: Record<string, string[]> = {
  salary_certificate: ['declared_income', 'issue_date', 'employment_start', 'reference_month', 'employer_cui', 'person_name'],
  payslip: ['net', 'gross', 'tax', 'cas', 'cass', 'pay_month'], bank_statement: ['opening_balance', 'closing_balance', 'period_start', 'period_end', 'iban'],
  employment_contract: ['gross_salary', 'employment_start', 'signing_date', 'employer_cui'], id_record: ['cnp', 'birth_date', 'id_valid_until', 'iban'],
}

export default function DocumentsTab({ id, detail, onChanged }: { id: string; detail: CaseDetail; onChanged?: () => void }) {
  const [edit, setEdit] = useState<{ key: string; value: string; isNew?: boolean } | null>(null)
  const [saving, setSaving] = useState(false)
  const [learned, setLearned] = useState<any>(null)
  const docs = detail.documents.map(n => n.replace(/\.pdf$/, ''))
  const [doc, setDoc] = useState(docs[0])
  const [page, setPage] = useState(1)
  const [meta, setMeta] = useState<{ width: number; height: number }[]>([])
  const [sel, setSel] = useState<string | null>(null)
  const r = detail.result
  useEffect(() => { if (doc) api.meta(id, doc).then(m => setMeta(m.pages)); setPage(1) }, [id, doc])

  const claims = useMemo(() => (r?.claims ?? []).filter(c => c.doc_id === doc), [r, doc])
  const txs = useMemo(() => (r?.transactions ?? []).filter(t => t.doc_id === doc), [r, doc])
  const docType = r?.documents.find(d => d.doc_id === doc)?.doc_type
  const size = meta[page - 1]
  const save = async () => {
    if (!edit || !edit.value.trim()) return
    setSaving(true)
    try {
      const out = await post(`/api/cases/${id}/corrections`, { doc_id: doc, key: edit.key, value: edit.value })
      await api.investigate(id, false)
      setLearned(out); setEdit(null); onChanged?.()
      toast(out.learned ? `Învățat: „${out.anchor}” se citește de acum automat` : 'Corectură salvată pentru acest document')
    } catch (e: any) { toast(e.message, 'warn') } finally { setSaving(false) }
  }
  const missing = (ADDABLE[docType ?? ''] ?? []).filter(k => !claims.some(c => c.key === k))
  const boxes = [
    ...claims.filter(c => c.sources[0]?.page === page).map(c => ({ id: c.claim_id, bbox: c.sources[0].bbox, llm: c.extractor === 'llm' })),
    ...txs.filter(t => t.source?.page === page).map(t => ({ id: t.tx_id, bbox: t.source!.bbox, llm: false })),
  ]

  return (
    <div className="grid gap-4 lg:grid-cols-5">
      <div className="space-y-2 lg:col-span-1">
        {docs.map(d => {
          const t = r?.documents.find(x => x.doc_id === d)?.doc_type
          return (
            <button key={d} onClick={() => setDoc(d)}
              className={`w-full rounded-lg border px-3 py-2 text-left text-sm ${d === doc ? 'border-brand-300 bg-brand-50' : 'border-slate-200 bg-white hover:bg-slate-50'}`}>
              <div className="font-medium">{t ? DOC_LABEL[t] : d}</div>
              <div className="font-mono text-[11px] text-slate-400">{d}</div>
            </button>
          )
        })}
      </div>
      <div className="lg:col-span-2">
        <Card title={`Pagina ${page}${size ? ` din ${meta.length}` : ''}`} right={meta.length > 1 && (
          <div className="flex gap-1">{meta.map((_, i) => <button key={i} onClick={() => setPage(i + 1)} className={`rounded px-2 text-xs ${page === i + 1 ? 'bg-brand-600 text-white' : 'bg-slate-100'}`}>{i + 1}</button>)}</div>)}>
          <div className="relative">
            <img src={pageUrl(id, doc, page)} className="w-full rounded border border-slate-200" alt="pagina documentului" />
            {size && boxes.map(b => (
              <div key={b.id} onClick={() => setSel(b.id)} title={b.id}
                className={`absolute cursor-pointer rounded-sm ring-2 ${sel === b.id ? 'bg-brand-400/30 ring-brand-600' : b.llm ? 'bg-violet-300/15 ring-violet-400/60' : 'bg-amber-200/20 ring-amber-400/60'}`}
                style={{ left: `${b.bbox[0] / size.width * 100}%`, top: `${b.bbox[1] / size.height * 100}%`,
                  width: `${(b.bbox[2] - b.bbox[0]) / size.width * 100}%`, height: `${(b.bbox[3] - b.bbox[1]) / size.height * 100}%` }} />
            ))}
          </div>
          <p className="mt-2 text-xs text-slate-500">Chenarele arată de unde a fost citită fiecare valoare. Violet = citit de agentul LLM și verificat pe rând.</p>
        </Card>
      </div>
      <div className="space-y-4 lg:col-span-2">
        <Card title={`Valori extrase · ${docType ? DOC_LABEL[docType] : ''}`}>
          {!r ? <Empty>Investighează dosarul ca să vezi valorile extrase.</Empty> : claims.length === 0 ? <Empty>Nicio valoare extrasă din acest document.</Empty> : (
            <table className="w-full text-sm">
              <tbody className="divide-y divide-slate-100">
                {claims.map((c: Claim) => (
                  <tr key={c.claim_id} onClick={() => { setSel(c.claim_id); setPage(c.sources[0].page) }}
                    className={`cursor-pointer ${sel === c.claim_id ? 'bg-brand-50' : 'hover:bg-slate-50'}`}>
                    <td className="py-1.5 text-xs text-slate-500" title={c.key}>{fieldLabel(c.key)}</td>
                    <td className="font-medium">{edit?.key === c.key && !edit.isNew
                      ? <span className="flex items-center gap-1" onClick={e => e.stopPropagation()}><input autoFocus value={edit.value} onChange={e => setEdit({ ...edit, value: e.target.value })} onKeyDown={e => { if (e.key === 'Enter') save(); if (e.key === 'Escape') setEdit(null) }} className="w-full rounded border border-brand-300 px-1.5 py-0.5 text-sm" />
                          <button onClick={save} className="rounded p-1 text-emerald-600 hover:bg-emerald-50">{saving ? <Loader2 size={14} className="animate-spin" /> : <Check size={14} />}</button><button onClick={() => setEdit(null)} className="rounded p-1 text-slate-400 hover:bg-slate-100"><X size={14} /></button></span>
                      : <><span data-original>{c.value}</span>{c.currency ? ` ${c.currency}` : ''}{c.basis && c.basis !== 'unknown' ? ` (${c.basis})` : ''}</>}</td>
                    <td className="whitespace-nowrap text-right text-[11px] text-slate-400">
                      <span className={c.extractor === 'learned' ? 'font-medium text-emerald-700' : c.extractor === 'operator' ? 'font-medium text-amber-700' : ''}>{({ llm: 'agent', learned: 'învățat', operator: 'corectat' } as any)[c.extractor] ?? 'parser'}</span> · p.{c.sources[0].page}
                      <button title="Corectează valoarea" onClick={e => { e.stopPropagation(); setEdit({ key: c.key, value: c.value }) }} className="ml-1.5 rounded p-0.5 text-slate-300 hover:bg-slate-100 hover:text-slate-600"><Pencil size={12} /></button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {r && missing.length > 0 && (
            <div className="mt-3 border-t border-slate-100 pt-3">
              {edit?.isNew
                ? <div className="flex items-center gap-1.5">
                    <select value={edit.key} onChange={e => setEdit({ ...edit, key: e.target.value })} className="rounded border border-slate-200 px-1.5 py-1 text-[12.5px]">{missing.map(k => <option key={k} value={k}>{fieldLabel(k)}</option>)}</select>
                    <input autoFocus placeholder="valoarea din document" value={edit.value} onChange={e => setEdit({ ...edit, value: e.target.value })} onKeyDown={e => { if (e.key === 'Enter') save() }} className="min-w-0 flex-1 rounded border border-brand-300 px-1.5 py-1 text-[12.5px]" />
                    <button onClick={save} className="rounded-md bg-brand-600 px-2 py-1 text-[12px] font-semibold text-white">{saving ? '…' : 'Salvează'}</button>
                    <button onClick={() => setEdit(null)} className="rounded p-1 text-slate-400 hover:bg-slate-100"><X size={14} /></button></div>
                : <button onClick={() => setEdit({ key: missing[0], value: '', isNew: true })} className="inline-flex items-center gap-1 text-[12.5px] font-medium text-brand-600 hover:underline"><Plus size={13} /> Adaugă un câmp care n-a fost citit</button>}
            </div>)}
          {learned && (
            <div className="answer-in mt-3 flex gap-2.5 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-[12.5px] text-emerald-900">
              <GraduationCap size={16} className="mt-0.5 shrink-0 text-emerald-600" />
              <div>{learned.learned
                ? <><b>Învățat.</b> La documentele de tip „{DOC_LABEL[learned.doc_type] ?? learned.doc_type}”, valoarea scrisă după „{learned.anchor}” este {fieldLabel(learned.key).toLowerCase()}. Data viitoare se citește automat, fără corectură.</>
                : <><b>Corectură salvată</b> pentru acest document. Valoarea nu apare tipărită după o etichetă, așa că nu am putut învăța o regulă generală.</>}</div>
            </div>)}
        </Card>
        {txs.length > 0 && (
          <Card title={`Tranzacții (${txs.length})`}>
            <div className="max-h-80 overflow-y-auto">
              <table className="w-full text-xs">
                <tbody className="divide-y divide-slate-100">
                  {txs.map(t => (
                    <tr key={t.tx_id} onClick={() => { setSel(t.tx_id); if (t.source) setPage(t.source.page) }}
                      className={`cursor-pointer ${sel === t.tx_id ? 'bg-brand-50' : 'hover:bg-slate-50'}`}>
                      <td className="py-1 whitespace-nowrap">{t.booked_on}</td>
                      <td className="max-w-48 truncate px-2 text-slate-600" title={t.description}>{t.description}</td>
                      <td className={`text-right font-medium ${Number(t.amount) > 0 ? 'text-emerald-700' : 'text-slate-700'}`}>{fmtMoney(t.amount)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        )}
      </div>
    </div>
  )
}
