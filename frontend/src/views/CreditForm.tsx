import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { CheckCircle2, Download, FileJson, FileText, Loader2, X } from 'lucide-react'
import { j } from '../http'
import { toast } from '../toast'

const STATUS: Record<string, string> = {
  verificat: 'bg-emerald-50 text-emerald-700 ring-emerald-200', 'de confirmat': 'bg-amber-50 text-amber-800 ring-amber-200',
  calculat: 'bg-brand-50 text-brand-700 ring-brand-200', lipsă: 'bg-slate-100 text-slate-500 ring-slate-200',
}
const money = (v: string, cur?: string) => `${Number(v).toLocaleString('ro-RO', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ${cur ?? 'RON'}`
const show = (f: any) => f.value == null ? '—' : f.kind === 'money' ? money(f.value, f.currency) : f.kind === 'date' && /^\d{4}-\d{2}-\d{2}$/.test(f.value) ? f.value.split('-').reverse().join('.') : String(f.value)

// The bank's credit application, filled from the verified case: what used to be retyped by hand.
export default function CreditForm({ id, open, onClose }: { id: string; open: boolean; onClose: () => void }) {
  const [p, setP] = useState({ amount: 50000, months: 60, rate: 9.5 })
  const [f, setF] = useState<any>(null)
  const [err, setErr] = useState<string | null>(null)
  const qs = `amount=${p.amount}&months=${p.months}&rate=${p.rate}`
  useEffect(() => {
    if (!open) return
    const t = setTimeout(() => j(`/api/cases/${id}/credit-form?${qs}`).then(setF).catch(e => setErr(e.message)), 200)
    return () => clearTimeout(t)
  }, [id, open, qs])
  useEffect(() => {
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    if (open) document.addEventListener('keydown', esc)
    return () => document.removeEventListener('keydown', esc)
  }, [open, onClose])
  if (!open) return null
  const num = (label: string, k: keyof typeof p, step = 1, suffix = '') => (
    <label className="text-[11.5px] text-slate-500">{label}
      <div className="mt-1 flex items-center rounded-lg border border-slate-200 bg-white px-2"><input type="number" step={step} value={p[k]} onChange={e => setP({ ...p, [k]: Number(e.target.value) || 0 })} className="w-full py-1.5 text-[13px] font-semibold tabular text-slate-900 outline-none" /><span className="text-[11px] text-slate-400">{suffix}</span></div></label>)
  return createPortal(
    <div className="fixed inset-0 z-[70] flex justify-end bg-slate-900/30 backdrop-blur-[2px]" onClick={onClose}>
      <div className="drawer-in flex h-full w-full max-w-[640px] flex-col border-l border-slate-200 bg-white shadow-2xl" onClick={e => e.stopPropagation()}>
        <div className="flex items-start gap-3 border-b border-slate-200 px-6 py-4">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-50 text-brand-600"><FileText size={20} /></div>
          <div className="min-w-0 flex-1">
            <div className="text-[16px] font-semibold text-slate-900">Fișă de credit precompletată</div>
            <div className="text-[12.5px] text-slate-500">Dosar {id} · fiecare câmp are sursa în documente; nimic tastat de mână</div>
          </div>
          <button onClick={onClose} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100"><X size={18} /></button>
        </div>
        <div className="grid grid-cols-3 gap-3 border-b border-slate-100 bg-slate-50 px-6 py-3">
          {num('Suma solicitată', 'amount', 1000, 'lei')}{num('Perioada', 'months', 6, 'luni')}{num('Dobânda anuală', 'rate', 0.1, '%')}
        </div>
        {err && <div className="m-6 rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{err}</div>}
        {!f && !err && <div className="flex flex-1 items-center justify-center text-slate-400"><Loader2 className="animate-spin" /></div>}
        {f && <>
          <div className="flex flex-wrap gap-2 px-6 pt-4">
            {Object.entries(f.stats).filter(([, n]) => (n as number) > 0).map(([k, n]: any) => <span key={k} className={`rounded-md px-2 py-1 text-[12px] font-medium ring-1 ring-inset ${STATUS[k]}`}>{n} {k}</span>)}
            <span className="ml-auto self-center text-[12px] text-slate-400">{f.fields_total} câmpuri</span>
          </div>
          <div className="flex-1 space-y-5 overflow-y-auto px-6 py-4">
            {f.sections.map((s: any) => (
              <div key={s.title}>
                <div className="mb-1.5 text-[12px] font-semibold uppercase tracking-wider text-slate-500">{s.title}</div>
                <div className="divide-y divide-slate-100 rounded-xl border border-slate-200">
                  {s.fields.map((x: any) => (
                    <div key={x.id} className="grid grid-cols-[1fr_auto] items-center gap-x-3 px-3.5 py-2.5" title={x.source ? `Sursa: ${x.source}` : undefined}>
                      <div className="min-w-0">
                        <div className="text-[11.5px] text-slate-500">{x.label}</div>
                        <div className={`truncate text-[13.5px] font-semibold ${x.flag ? 'text-rose-600' : 'text-slate-900'}`}>{show(x)}</div>
                        {x.source && <div className="truncate text-[11px] text-slate-400">{x.source}</div>}
                      </div>
                      <span className={`inline-flex items-center gap-1 whitespace-nowrap rounded-md px-1.5 py-0.5 text-[11px] font-medium ring-1 ring-inset ${STATUS[x.status]}`}>{x.status === 'verificat' && <CheckCircle2 size={11} />}{x.status}</span>
                    </div>))}
                </div>
              </div>))}
          </div>
          <div className="flex flex-wrap items-center gap-2 border-t border-slate-200 px-6 py-3">
            <span className="text-[12px] text-slate-500">„De confirmat” = îl verifică analistul</span>
            <a href={`/api/cases/${id}/credit-form/core.json?${qs}`} onClick={() => toast('Export pentru sistemul central descărcat')} className="ml-auto inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-2 text-[13px] font-medium text-slate-700 hover:bg-slate-50"><FileJson size={15} /> JSON sistem central</a>
            <a href={`/api/cases/${id}/credit-form.pdf?${qs}`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-3.5 py-2 text-[13px] font-semibold text-white hover:bg-brand-700"><Download size={15} /> PDF</a>
          </div>
        </>}
      </div>
    </div>,
    document.body,
  )
}
