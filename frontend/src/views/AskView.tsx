import { englishText, portfolioQuery } from '../i18n/translate'
import { useEffect, useRef, useState } from 'react'
import { ArrowRight, CornerDownLeft, Loader2, MessageSquareText, Search, Sparkles, TriangleAlert } from 'lucide-react'
import { j } from '../http'
import { RoutingBadge } from '../ui'

const money = (v: number | null) => v == null ? '–' : `${v.toLocaleString('en-GB', { maximumFractionDigits: 0 })} lei`

// Questions about the portfolio in plain Romanian, answered from the extracted data, with the reading shown.
export default function AskView({ onOpen }: { onOpen: (id: string) => void }) {
  const initial = decodeURIComponent((window.location.hash.split('?q=')[1] ?? '').replace(/\+/g, ' '))
  const [q, setQ] = useState(initial)
  const [a, setA] = useState<any>(null)
  const [examples, setExamples] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const box = useRef<HTMLInputElement>(null)
  const run = async (text: string) => {
    if (!text.trim()) return
    setQ(englishText(text)); setBusy(true)
    try { setA(await j(`/api/ask?q=${encodeURIComponent(portfolioQuery(text))}`)) } finally { setBusy(false) }
    window.history.replaceState(null, '', `#/ask?q=${encodeURIComponent(text)}`)
  }
  useEffect(() => { j('/api/ask').then((d: any) => setExamples(d.examples)); if (initial) run(initial); box.current?.focus() }, [])

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-8">
      <div>
        <h1 className="text-[24px] font-semibold tracking-tight text-slate-900">Întreabă portofoliul</h1>
        <p className="mt-1 max-w-3xl text-sm text-slate-500">Întrebări în română despre toate dosarele, cu răspuns din datele deja extrase din documente. Fără AI plătit și fără ghicit: vezi mereu cum a fost înțeleasă întrebarea.</p>
      </div>

      <form onSubmit={e => { e.preventDefault(); run(q) }} className="ask-box relative rounded-2xl border border-slate-200 bg-white p-2 shadow-sm focus-within:border-brand-400 focus-within:ring-4 focus-within:ring-brand-100">
        <div className="flex items-center gap-3 px-3">
          <MessageSquareText size={20} className="shrink-0 text-brand-600" />
          <input ref={box} value={q} onChange={e => setQ(e.target.value)} placeholder="ex.: câte dosare au salariul sub 5.000 lei și extrasul incomplet?"
            className="w-full bg-transparent py-3 text-[16px] text-slate-900 outline-none focus-visible:outline-none placeholder:text-slate-400" />
          <button className="inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700">
            {busy ? <Loader2 size={16} className="animate-spin" /> : <Search size={16} />} Întreabă</button>
        </div>
      </form>

      <div className="flex flex-wrap gap-2">
        {examples.map(x => <button key={x} onClick={() => run(x)} className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-[12.5px] text-slate-600 hover:border-brand-300 hover:text-brand-700">{x}</button>)}
      </div>

      {a && (
        <div className="space-y-4">
          <div className={`answer-in rounded-2xl border p-5 ${a.not_understood ? 'border-amber-200 bg-amber-50' : 'border-slate-200 bg-white'}`}>
            <div className="flex items-start gap-3">
              <div className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${a.not_understood ? 'bg-amber-100 text-amber-700' : 'bg-brand-50 text-brand-600'}`}>
                {a.not_understood ? <TriangleAlert size={18} /> : <Sparkles size={18} />}</div>
              <div className="min-w-0 flex-1">
                <div className="text-[17px] font-semibold leading-snug text-slate-900">{a.answer}</div>
                {(a.understood.length > 0 || a.unknown.length > 0) && (
                  <div className="mt-3 flex flex-wrap items-center gap-1.5 text-[12px]">
                    <span className="text-slate-500">Am înțeles:</span>
                    {a.understood.map((u: string) => <span key={u} className="rounded-md bg-brand-50 px-2 py-0.5 font-medium text-brand-700 ring-1 ring-inset ring-brand-200">{u}</span>)}
                    {a.understood.length === 0 && <span className="text-slate-400">niciun filtru</span>}
                    {a.unknown.length > 0 && <><span className="ml-2 text-slate-500">N-am folosit:</span>{a.unknown.map((u: string) => <span key={u} className="rounded-md bg-slate-100 px-2 py-0.5 text-slate-500 line-through decoration-slate-300">{u}</span>)}</>}
                  </div>)}
              </div>
              {a.ms != null && <span className="shrink-0 text-[11.5px] text-slate-400">{a.ms.toLocaleString('en-GB')} ms</span>}
            </div>
          </div>

          {a.groups?.length > 0 && (
            <div className="rounded-2xl border border-slate-200 bg-white p-5">
              <div className="mb-3 text-[12px] font-semibold uppercase tracking-wider text-slate-500">Pe angajatori</div>
              <div className="space-y-2">{a.groups.map((g: any) => (
                <div key={g.label} className="flex items-center gap-3 text-[13px]"><span className="w-64 truncate text-slate-700">{g.label}</span>
                  <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-brand-500" style={{ width: `${g.count / a.groups[0].count * 100}%` }} /></div>
                  <b className="w-8 text-right tabular text-slate-900">{g.count}</b></div>))}</div>
            </div>)}

          {a.cases.length > 0 && (
            <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
              <table className="w-full text-[13px]">
                <thead className="bg-slate-50 text-left text-[11px] uppercase tracking-wider text-slate-500">
                  <tr><th className="px-4 py-2.5 font-semibold">Dosar</th><th className="font-semibold">Solicitant</th><th className="font-semibold">Angajator</th>
                    <th className="text-right font-semibold">Salariu net</th><th className="pl-4 font-semibold">Verdict</th><th className="font-semibold">Analist</th><th /></tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {a.cases.slice(0, 60).map((c: any) => (
                    <tr key={c.case_id} onClick={() => onOpen(c.case_id)} className="group cursor-pointer hover:bg-slate-50">
                      <td className="px-4 py-2.5 font-mono text-[12.5px] font-semibold text-slate-900">{c.case_id}</td>
                      <td className="text-slate-700">{c.applicant ?? '–'}</td><td className="max-w-[220px] truncate text-slate-500">{c.employer ?? '–'}</td>
                      <td className="text-right tabular text-slate-900">{money(c.net)}</td>
                      <td className="pl-4"><RoutingBadge r={c.routing} /></td>
                      <td className="text-slate-500">{c.assignee ?? '–'}{c.overdue && <span className="ml-1.5 text-[11px] font-medium text-rose-600">peste termen</span>}</td>
                      <td className="pr-4 text-right"><ArrowRight size={14} className="inline text-slate-300 group-hover:text-brand-600" /></td>
                    </tr>))}
                </tbody>
              </table>
              {a.cases.length > 60 && <div className="border-t border-slate-100 px-4 py-2 text-[12px] text-slate-500">Primele 60 din {a.cases.length}.</div>}
            </div>)}
        </div>)}

      {!a && <div className="flex items-center gap-2 text-[12.5px] text-slate-400"><CornerDownLeft size={14} /> Scrie o întrebare și apasă Enter, sau alege un exemplu.</div>}
    </div>
  )
}
