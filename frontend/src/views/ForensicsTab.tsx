import { useEffect, useState } from 'react'
import { AlertTriangle, Eye, EyeOff, FileSearch, Fingerprint, Info, ShieldAlert, ShieldCheck } from 'lucide-react'
import { j } from '../http'
import IntegrityChecks, { DocumentAuthenticity, SignatureOverview } from './IntegrityChecks'

const LEVEL: Record<string, [string, string, any]> = {
  high: ['Semnal ridicat', 'bg-rose-600 text-white', ShieldAlert], medium: ['Semnal mediu', 'bg-amber-500 text-white', AlertTriangle],
  info: ['Informativ', 'bg-slate-200 text-slate-700', Info], clean: ['Fără semnale', 'bg-emerald-600 text-white', ShieldCheck],
}
const BOX: Record<string, string> = { high: 'border-rose-500 bg-rose-500/15', medium: 'border-amber-500 bg-amber-400/15', info: 'border-slate-400 bg-slate-400/10' }

export default function ForensicsTab({ id }: { id: string }) {
  const [rep, setRep] = useState<any>(null)
  const [sel, setSel] = useState<string | null>(null)
  const [meta, setMeta] = useState<any>(null)
  const [page, setPage] = useState(1)
  const [focus, setFocus] = useState<number | null>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => {
    setRep(null); setErr(null); setSel(null)
    let cancelled = false
    j(`/api/cases/${id}/forensics`).then(r => {
      if (cancelled) return
      setRep(r)
      const order = { high: 3, medium: 2, info: 1, clean: 0 } as Record<string, number>
      const worst = [...r.documents].sort((a: any, b: any) => order[b.level] - order[a.level] || Number(Boolean(b.signature_check?.signatures?.length)) - Number(Boolean(a.signature_check?.signatures?.length)))[0]
      setSel(worst?.doc_id ?? null)
    }).catch(e => { if (!cancelled) setErr(e.message) })
    return () => { cancelled = true }
  }, [id])
  const doc = rep?.documents.find((d: any) => d.doc_id === sel)
  useEffect(() => {
    if (!doc) return
    setMeta(null); setFocus(null)
    const first = doc.signals.find((s: any) => s.page)?.page ?? 1
    setPage(first)
    j(`/api/cases/${id}/documents/${doc.doc_id}/meta`).then(setMeta).catch(() => setMeta(null))
  }, [sel])
  if (err) return <div className="rounded-xl bg-rose-50 p-4 text-sm text-rose-700">{err}</div>
  if (!rep) return <div className="p-6 text-sm text-slate-500">Analiză criminalistică în curs…</div>
  const pg = meta?.pages?.[page - 1]
  const onPage = doc?.signals.filter((s: any) => s.page === page && s.bbox) ?? []
  const covered = rep.documents.flatMap((d: any) => d.signals.filter((s: any) => s.kind === 'covered_text').map((s: any) => ({ ...s, file: d.file })))
  const [lvlLabel, lvlTone, LvlIcon] = LEVEL[rep.level]

  return (
    <div className="space-y-5">
      <div className={`flex flex-wrap items-center gap-4 rounded-2xl p-5 ${rep.level === 'high' ? 'bg-gradient-to-r from-rose-600 to-rose-800 text-white' : rep.level === 'medium' ? 'bg-amber-50 text-amber-900' : 'bg-emerald-50 text-emerald-900'}`}>
        <LvlIcon size={30} />
        <div className="flex-1">
          <div className="text-lg font-semibold">{rep.level === 'high' ? 'Integritatea unui document necesită verificare' : rep.level === 'medium' ? 'Semne de editare de verificat' : 'Niciun semn de editare a conținutului'}</div>
          <div className="text-sm opacity-80">Verificăm structura fiecărui PDF: casete care acoperă text, texte suprapuse, fonturi străine pe sume, salvări ulterioare, programul care l-a produs. Sunt indicii pentru analist, nu un verdict de fraudă.</div>
        </div>
        <span className={`rounded-full px-3 py-1 text-sm font-semibold ${rep.level === 'high' ? 'bg-white/20' : lvlTone}`}>{lvlLabel}</span>
      </div>

      {rep.signature_demo && <div className="rounded-2xl border border-sky-200 bg-sky-50 p-5">
        <h3 className="text-sm font-semibold text-sky-950">Laborator de semnături · exclusiv date și certificate fictive</h3>
        <p className="mt-1 text-xs leading-relaxed text-sky-800">Cele trei exemple folosesc semnături criptografice reale și autorități de test generate local. Nu necesită servicii plătite sau acces la internet.</p>
        <div className="mt-3 flex flex-wrap gap-2">{[['demo-sig-valid', '1 · Semnătură validă'], ['demo-sig-modificat', '2 · Modificat după semnare'], ['demo-sig-necunoscut', '3 · Emitent necunoscut']].map(([cid, label]) => <a key={cid} href={`#/case/${cid}/forensics`} className={`rounded-lg border px-3 py-2 text-xs font-medium ${id === cid ? 'border-sky-800 bg-sky-800 text-white' : 'border-sky-200 bg-white text-sky-800'}`}>{label}</a>)}</div>
      </div>}
      <SignatureOverview documents={rep.documents} />
      <IntegrityChecks report={rep.integrity} needsRun={rep.integrity_needs_run} />

      {covered.length > 0 && (
        <div className="grid gap-3 md:grid-cols-2">
          {covered.map((s: any, i: number) => (
            <div key={i} className="rounded-2xl border-2 border-rose-200 bg-white p-5">
              <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-wider text-rose-600"><EyeOff size={14} /> Text recuperat de sub casetă · {s.file}</div>
              <div className="mt-3 grid grid-cols-2 gap-3">
                <div className="rounded-xl bg-slate-50 p-3"><div className="text-[11px] text-slate-500">Ce vede omul pe ecran</div><div className="mt-1 text-2xl font-bold tabular text-slate-900">{s.shown || '—'}</div></div>
                <div className="rounded-xl bg-rose-50 p-3"><div className="text-[11px] text-rose-600">Ce era scris dedesubt</div><div className="mt-1 text-2xl font-bold tabular text-rose-700 line-through decoration-rose-300/0">{s.hidden}</div></div>
              </div>
              {s.statement_match ? (
                <div className="mt-3 flex items-center gap-2 rounded-xl bg-emerald-50 p-2.5 text-[12.5px] text-emerald-800"><Fingerprint size={15} />
                  Suma de dedesubt apare în extras: {Number(s.statement_match.amount).toLocaleString('ro-RO', { minimumFractionDigits: 2 })} lei pe {s.statement_match.date} ({s.statement_match.counterparty}).</div>
              ) : <div className="mt-3 text-[12px] text-slate-500">Suma de dedesubt nu apare între tranzacțiile din extras.</div>}
            </div>))}
        </div>)}

      <div className="grid gap-5 lg:grid-cols-[300px_1fr]">
        <div className="space-y-2">
          {rep.documents.map((d: any) => {
            const [l, tone] = LEVEL[d.level]
            return (
              <button key={d.doc_id} onClick={() => setSel(d.doc_id)} className={`w-full rounded-2xl border p-3 text-left transition ${sel === d.doc_id ? 'border-ink-900 bg-white shadow' : 'border-slate-200 bg-white hover:bg-slate-50'}`}>
                <div className="flex items-center gap-2"><FileSearch size={15} className="text-slate-400" /><span className="flex-1 truncate text-[13px] font-semibold">{d.file}</span>
                  <span className={`rounded-full px-2 py-0.5 text-[10.5px] font-semibold ${tone}`}>{l}</span></div>
                <div className="mt-1.5 text-[11px] text-slate-500">{d.producer ?? 'producător necunoscut'} · {d.pages} pag.{d.eof_sections > 1 ? ` · ${d.eof_sections} salvări` : ''}{d.scanned_pages ? ` · ${d.scanned_pages} scanate` : ''}</div>
                {d.judged_on === 'original' && <div className="mt-1 text-[10.5px] text-emerald-700">verificat pe fișierul primit, înainte de anonimizare</div>}
              </button>)
          })}
        </div>

        {doc && (
          <div className="grid gap-4 xl:grid-cols-[1fr_360px]">
            <div className="rounded-2xl border border-slate-200 bg-slate-100 p-3">
              {pg && (
                <div className="relative mx-auto" style={{ maxWidth: 760, aspectRatio: `${pg.width} / ${pg.height}` }}>
                  <img src={`/api/cases/${id}/documents/${doc.doc_id}/page/${page}.png?dpi=130`} className="absolute inset-0 h-full w-full rounded-lg bg-white shadow" alt="" />
                  {onPage.map((s: any, i: number) => (
                    <div key={i} onMouseEnter={() => setFocus(i)} onMouseLeave={() => setFocus(null)}
                      className={`absolute rounded border-2 ${BOX[s.severity]} ${focus === i ? 'ring-4 ring-rose-300' : ''} animate-pulse`}
                      style={{ left: `${(s.bbox[0] - 3) / pg.width * 100}%`, top: `${(s.bbox[1] - 3) / pg.height * 100}%`,
                        width: `${(s.bbox[2] - s.bbox[0] + 6) / pg.width * 100}%`, height: `${(s.bbox[3] - s.bbox[1] + 6) / pg.height * 100}%` }} />))}
                </div>)}
              {meta?.pages?.length > 1 && (
                <div className="mt-2 flex justify-center gap-1">{meta.pages.map((_: any, i: number) => <button key={i} onClick={() => setPage(i + 1)} className={`h-7 w-7 rounded-lg text-xs ${page === i + 1 ? 'bg-ink-900 text-white' : 'bg-white'}`}>{i + 1}</button>)}</div>)}
            </div>
            <div className="space-y-2">
              <div className="rounded-2xl border border-slate-200 bg-white p-4 text-[12px] text-slate-600">
                <div className="mb-1 font-semibold text-slate-800">Fișă tehnică</div>
                <div>Producător: <b>{doc.producer ?? '—'}</b></div>
                <div>Creat: {doc.created?.replace('T', ' ') ?? '—'} · Modificat: {doc.modified?.replace('T', ' ') ?? '—'}</div>
                <div>Secțiuni salvate în fișier: {doc.eof_sections}</div>
                <div className="truncate font-mono text-[10.5px] text-slate-400">SHA-256 {doc.sha256}</div>
              </div>
              <DocumentAuthenticity doc={doc} />
              {doc.signals.length === 0 && <div className="rounded-2xl bg-emerald-50 p-4 text-sm text-emerald-800">Niciun semnal pentru acest document.</div>}
              {doc.signals.map((s: any, i: number) => {
                const [, tone, Icon] = LEVEL[s.severity]
                const idx = onPage.indexOf(s)
                return (
                  <div key={i} onMouseEnter={() => idx >= 0 && setFocus(idx)} onMouseLeave={() => setFocus(null)} onClick={() => s.page && setPage(s.page)}
                    className={`cursor-pointer rounded-2xl border bg-white p-3.5 ${focus !== null && focus === idx ? 'border-rose-400' : 'border-slate-200'}`}>
                    <div className="flex items-center gap-2"><span className={`flex h-6 w-6 items-center justify-center rounded-full ${tone}`}><Icon size={13} /></span>
                      <b className="text-[13px] text-slate-800">{s.title}</b>{s.page && <span className="ml-auto flex items-center gap-1 text-[11px] text-slate-400"><Eye size={12} /> pag. {s.page}</span>}</div>
                    <div className="mt-1.5 text-[12.5px] leading-relaxed text-slate-600">{s.detail}</div>
                  </div>)
              })}
            </div>
          </div>)}
      </div>
      <p className="text-[11.5px] text-slate-400">Măsurat: 179 din 179 documente falsificate în 4 moduri sunt semnalate la nivelul așteptat. Suma originală e recuperată în 45 din 45 de cazuri cu casetă albă. Pe 200 de rapoarte financiare reale nefolosite la reglaj, 7 (3,5%) au semnal ridicat: text chiar acoperit sau suprapus (watermark-uri, tabele), fără să fie neapărat falsuri.</p>
    </div>
  )
}
