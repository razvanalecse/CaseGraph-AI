import { useState } from 'react'
import { ImageIcon, Maximize2, X } from 'lucide-react'
import { DOC_LABEL, type CaseResult, type Finding, fieldLabel } from '../api'
import { fmtMoney } from '../ui'

type Item = { key: string; label: string; value: string; doc: string; page: number; bbox: [number, number, number, number]; role: 'checked' | 'support' }

export function evidenceItems(r: CaseResult, f: Finding): Item[] {
  const claims = new Map(r.claims.map(c => [c.claim_id, c]))
  const txs = new Map(r.transactions.map(t => [t.tx_id, t]))
  const out: Item[] = []
  const add = (id: string, role: Item['role']) => {
    if (out.some(o => o.key === id)) return
    const c = claims.get(id)
    if (c && c.sources[0] && c.sources[0].page > 0) {
      out.push({ key: id, role, doc: c.doc_id, page: c.sources[0].page, bbox: c.sources[0].bbox,
        label: `${DOC_LABEL[c.doc_type] ?? c.doc_type} · ${fieldLabel(c.key)}`, value: `${c.value}${c.currency ? ' ' + c.currency : ''}` })
      return
    }
    const t = txs.get(id)
    if (t?.source && t.source.page > 0) {
      out.push({ key: id, role, doc: t.doc_id, page: t.source.page, bbox: t.source.bbox,
        label: `Extras · tranzacție ${t.booked_on}`, value: `${Number(t.amount) > 0 ? '+' : ''}${fmtMoney(t.amount)} ${t.currency}` })
    }
  }
  f.rule_result.claim_ids.forEach(i => add(i, 'checked'))
  f.rule_result.tx_ids.forEach(i => add(i, 'checked'))
  f.hypotheses.filter(h => h.status === 'supported').forEach(h => h.supporting.forEach(i => add(i, 'support')))
  return out.slice(0, 8)
}

const cropUrl = (id: string, it: Item) =>
  `/api/cases/${id}/documents/${it.doc}/crop.png?page=${it.page}&x0=${it.bbox[0]}&y0=${it.bbox[1]}&x1=${it.bbox[2]}&y1=${it.bbox[3]}`

export default function EvidenceStrip({ id, result, finding }: { id: string; result: CaseResult; finding: Finding }) {
  const items = evidenceItems(result, finding)
  const [zoom, setZoom] = useState<Item | null>(null)
  if (!items.length) return null
  return (
    <div className="mt-3">
      <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500"><ImageIcon size={13} /> Dovezi din documente</div>
      <div className="flex gap-2 overflow-x-auto pb-1 scroll-thin">
        {items.map(it => (
          <button key={it.key} onClick={() => setZoom(it)}
            className={`group w-56 shrink-0 overflow-hidden rounded-xl border bg-white text-left transition hover:shadow-md ${it.role === 'support' ? 'border-emerald-300' : 'border-slate-200'}`}>
            <div className="relative h-24 overflow-hidden bg-slate-50">
              <img src={cropUrl(id, it)} className="h-full w-full bg-white object-contain object-center" alt="Dovada nu poate fi afișată: documentul lipsește sau a fost modificat după analiză" loading="lazy"
                onError={e => { const t = e.currentTarget; t.style.display = 'none'; t.parentElement?.insertAdjacentHTML('beforeend', '<div class="flex h-full items-center justify-center p-2 text-center text-[11px] text-rose-600">Document changed after analysis. Reanalyse.</div>') }} />
              <Maximize2 size={13} className="absolute right-1.5 top-1.5 text-slate-400 opacity-0 group-hover:opacity-100" />
            </div>
            <div className="border-t border-slate-100 px-2.5 py-1.5">
              <div className="truncate text-[10.5px] text-slate-500">{it.label}</div>
              <div className="truncate text-[13px] font-semibold tabular text-slate-900" data-original>{it.value}</div>
              {it.role === 'support' && <div className="text-[10px] font-medium text-emerald-600">susține explicația</div>}
            </div>
          </button>
        ))}
      </div>
      {zoom && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink-950/70 p-8 backdrop-blur-sm" onClick={() => setZoom(null)}>
          <div className="pop-in max-w-4xl rounded-2xl bg-white p-4 shadow-2xl" onClick={e => e.stopPropagation()}>
            <div className="mb-2 flex items-center justify-between">
              <div><div className="text-[12px] text-slate-500">{zoom.label} · pagina {zoom.page}</div><div className="text-lg font-bold tabular" data-original>{zoom.value}</div></div>
              <button onClick={() => setZoom(null)} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100"><X size={18} /></button>
            </div>
            <img src={cropUrl(id, zoom).replace('pad=28', '') + '&pad=60'} className="max-h-[70vh] rounded-lg border border-slate-200" alt="" />
            <p className="mt-2 text-[11.5px] text-slate-500">Zona evidențiată este exact locul de unde sistemul a citit valoarea (proveniență la nivel de pagină și coordonate).</p>
          </div>
        </div>
      )}
    </div>
  )
}
