import { useEffect, useMemo, useState } from 'react'
import { englishText } from '../i18n/translate'
import { ArrowDownUp, Download, FilePlus2, Hand, Link2, Loader2, RefreshCw, Search, ShieldAlert, UserRound, X } from 'lucide-react'
import { RoutingBadge } from '../ui'
import { j, post } from '../http'

const FAMILY: Record<string, string> = {
  s01: 'Consistent', s02: 'Salariu diferit', s03: 'Plăți multiple', s04: 'Brut vs net', s05: 'Plată decalată',
  s06: 'Nume angajator', s07: 'Date angajare', s08: 'Tranzacții lipsă', s09: 'Document expirat', s10: 'Identitate ambiguă',
  s11: 'Monedă', s12: 'Combinat', s13: 'Plătitor prescurtat', n01: 'Rețea', f01: 'Document editat',
}
const LINK: Record<string, string> = { person: 'aceeași persoană', account: 'cont comun', employer: 'angajator comun', document: 'document identic' }
type Row = Record<string, any>
const ago = (t?: string) => {
  if (!t) return '–'
  const m = Math.round((Date.now() - new Date(t).getTime()) / 60000)
  return m < 1 ? 'acum' : m < 60 ? `acum ${m} min` : m < 1440 ? `acum ${Math.round(m / 60)} h` : `acum ${Math.round(m / 1440)} zile`
}

export default function CommandCenter({ onOpen, user }: { status?: any; onOpen: (id: string) => void; user?: any }) {
  const [rows, setRows] = useState<Row[]>([])
  const [q, setQ] = useState(() => { try { return localStorage.getItem('cg.cases.q') ?? '' } catch { return '' } })
  const [tab, setTab] = useState(() => { try { return localStorage.getItem('cg.cases.tab') ?? 'all' } catch { return 'all' } })
  const [sort, setSort] = useState<{ k: string; dir: 1 | -1 }>({ k: 'priority', dir: 1 })
  const [sel, setSel] = useState<Set<string>>(new Set())
  const [busy, setBusy] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const load = () => j<Row[]>('/api/cases/overview').then(setRows).catch(e => setMsg(e.message))
  useEffect(() => { load() }, [])
  useEffect(() => { try { localStorage.setItem('cg.cases.q', q); localStorage.setItem('cg.cases.tab', tab) } catch { /* private mode */ } }, [q, tab])

  const me = user?.username
  const TABS: [string, string, (r: Row) => boolean][] = [
    ['all', 'Toate', () => true], ['mine', 'Ale mele', r => r.assignee === me], ['new', 'Neanalizate', r => !r.routing],
    ['human_review', 'La analist', r => r.routing === 'human_review'], ['request_evidence', 'Cer documente', r => r.routing === 'request_evidence'],
    ['clear', 'Fără probleme', r => r.routing === 'clear'], ['forensic', 'Documente editate', r => r.forensics === 'high'],
    ['linked', 'Legate în rețea', r => r.linked.length > 0], ['overdue', 'Peste termen', r => r.overdue],
    ['portal', 'Cu client în portal', r => !!r.client],
  ]
  const prio = (r: Row) => (r.overdue ? 0 : 10) + (r.forensics === 'high' ? 0 : 3) + (({ human_review: 0, request_evidence: 1, clear: 4 } as any)[r.routing ?? ''] ?? 2)
  const shown = useMemo(() => {
    const f = TABS.find(t => t[0] === tab)?.[2] ?? (() => true)
    const needle = q.trim().toLowerCase()
    const list = rows.filter(r => f(r) && (!needle || [r.case_id, r.description, FAMILY[r.family] ?? '', r.assignee ?? '', r.client ?? '', r.linked.map((l: string) => LINK[l]).join(' ')]
      .flatMap(text => [text, englishText(text)]).join(' ').toLowerCase().includes(needle)))
    const key = (r: Row): any => sort.k === 'priority' ? prio(r) * 1e6 + (r.due_at ? new Date(r.due_at).getTime() / 1e6 : 9e6)
      : sort.k === 'open' ? (r.open ?? -1) : sort.k === 'due' ? (r.due_at ?? 'z') : sort.k === 'last' ? (r.last_run ?? '') : r.case_id
    return [...list].sort((a, b) => (key(a) > key(b) ? 1 : key(a) < key(b) ? -1 : 0) * sort.dir)
  }, [rows, tab, q, sort, me])
  const counts = useMemo(() => Object.fromEntries(TABS.map(([k, , f]) => [k, rows.filter(f).length])), [rows, me])
  const toggle = (id: string) => setSel(s => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n })
  const allSel = shown.length > 0 && shown.every(r => sel.has(r.case_id))

  const bulk = async (kind: 'analyse' | 'claim') => {
    const ids = [...sel]
    for (let i = 0; i < ids.length; i++) {
      setBusy(`${kind === 'analyse' ? 'Analizez' : 'Preiau'} ${i + 1}/${ids.length}…`)
      try {
        if (kind === 'analyse') await post(`/api/cases/${ids[i]}/investigate`, { system: 'B3', use_llm: false })
        else await post('/api/queue/claim', { case_id: ids[i] })
      } catch (e: any) { setMsg(`${ids[i]}: ${e.message}`) }
    }
    setBusy(null); setSel(new Set()); load()
  }
  const exportCsv = () => {
    const pick = sel.size ? shown.filter(r => sel.has(r.case_id)) : shown
    const cols = ['case_id', 'description', 'routing', 'open', 'forensics', 'linked', 'assignee', 'due_at', 'client', 'last_run']
    const csv = [cols.join(';'), ...pick.map(r => cols.map(c => `"${String(Array.isArray(r[c]) ? r[c].join(',') : r[c] ?? '').replaceAll('"', '""')}"`).join(';'))].join('\n')
    const a = document.createElement('a')
    a.href = URL.createObjectURL(new Blob(['﻿' + csv], { type: 'text/csv;charset=utf-8' }))
    a.download = `dosare_${new Date().toISOString().slice(0, 10)}.csv`; a.click()
  }
  const Th = ({ k, children, className = '' }: { k?: string; children: any; className?: string }) => (
    <th className={`whitespace-nowrap px-3 pb-2 pt-3 ${className}`}>{k ? <button onClick={() => setSort(s => ({ k, dir: s.k === k ? (-s.dir as 1 | -1) : 1 }))} className={`inline-flex items-center gap-1 uppercase ${sort.k === k ? 'text-slate-800' : ''}`}>{children}<ArrowDownUp size={11} /></button> : children}</th>)

  return (
    <div className="mx-auto max-w-[1400px] space-y-5 p-8">
      <div className="flex flex-wrap items-end gap-3">
        <div>
          <h1 className="text-[24px] font-semibold tracking-tight text-slate-900">Dosare</h1>
          <p className="text-sm text-slate-500">{rows.length} dosare · ordonate implicit după prioritate: peste termen, documente editate, la analist, apoi termenul SLA.</p>
        </div>
        <div className="ml-auto flex gap-2">
          <a href="#/intake" className="inline-flex items-center gap-1.5 rounded-xl bg-ink-900 px-4 py-2 text-sm font-semibold text-white"><FilePlus2 size={15} /> Dosar nou</a>
          <button onClick={load} className="rounded-xl border border-slate-200 bg-white p-2 hover:bg-slate-50" title="Reîncarcă"><RefreshCw size={16} /></button>
        </div>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {TABS.map(([k, label]) => (
          <button key={k} onClick={() => { setTab(k); setSel(new Set()) }} className={`rounded-full px-3 py-1.5 text-[12.5px] font-medium transition ${tab === k ? 'bg-ink-900 text-white shadow' : 'bg-white text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50'}`}>
            {label} <span className={`ml-1 tabular ${tab === k ? 'text-white/70' : 'text-slate-400'}`}>{counts[k] ?? 0}</span></button>))}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <div className="relative flex-1"><Search size={15} className="absolute left-3 top-2.5 text-slate-400" />
          <input value={q} onChange={e => setQ(e.target.value)} placeholder="Caută după dosar, descriere, scenariu, analist, client sau tip de legătură" className="w-full rounded-xl border border-slate-200 bg-white py-2 pl-9 pr-8 text-sm" />
          {q && <button onClick={() => setQ('')} className="absolute right-2 top-2 text-slate-400"><X size={15} /></button>}</div>
        {sel.size > 0 && <>
          <span className="text-sm text-slate-600">{sel.size} selectate</span>
          <button onClick={() => bulk('analyse')} disabled={!!busy} className="inline-flex items-center gap-1.5 rounded-lg bg-brand-500 px-3 py-2 text-sm font-semibold text-white"><RefreshCw size={14} /> Reanalizează</button>
          <button onClick={() => bulk('claim')} disabled={!!busy} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"><Hand size={14} /> Preia</button>
        </>}
        <button onClick={exportCsv} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"><Download size={14} /> CSV{sel.size ? ` (${sel.size})` : ''}</button>
        {busy && <span className="flex items-center gap-1.5 text-sm text-slate-600"><Loader2 size={14} className="animate-spin" />{busy}</span>}
      </div>
      {msg && <div className="rounded-xl bg-rose-50 p-3 text-sm text-rose-700">{msg}</div>}

      <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-100 bg-slate-50/60 text-left text-[11px] uppercase tracking-wider text-slate-500">
            <tr>
              <th className="w-10 pb-2 pl-4 pt-3"><input type="checkbox" checked={allSel} onChange={() => setSel(allSel ? new Set() : new Set(shown.map(r => r.case_id)))} /></th>
              <Th k="id">Dosar</Th><Th>Verdict</Th><Th k="open" className="text-center">Deschise</Th><Th>Semnale</Th>
              <Th>Analist</Th><Th k="due">Termen</Th><Th k="last" className="hidden 2xl:table-cell">Ultima analiză</Th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {shown.map(r => (
              <tr key={r.case_id} className={`group cursor-pointer hover:bg-slate-50 ${sel.has(r.case_id) ? 'bg-brand-50/40' : ''}`} onClick={() => onOpen(r.case_id)}>
                <td className="py-2.5 pl-4" onClick={e => { e.stopPropagation(); toggle(r.case_id) }}><input type="checkbox" checked={sel.has(r.case_id)} readOnly /></td>
                <td className="max-w-[340px] py-2.5 pl-3 pr-3">
                  <div className="flex items-center gap-2"><span className="font-mono text-[12.5px] font-semibold text-slate-900">{r.case_id}</span>
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10.5px] text-slate-500">{r.source === 'upload' ? 'încărcat' : r.source === 'real' ? 'real' : FAMILY[r.family] ?? r.family}</span></div>
                  <div className="truncate text-[12px] text-slate-500" title={r.description}>{r.description}</div>
                </td>
                <td className="whitespace-nowrap px-3"><RoutingBadge r={r.routing} /></td>
                <td className={`px-3 text-center font-semibold tabular ${r.open ? 'text-amber-600' : 'text-slate-400'}`}>{r.open ?? '–'}</td>
                <td className="px-3">
                  <div className="flex flex-wrap gap-1">
                    {r.forensics === 'high' && <span className="inline-flex items-center gap-1 rounded-full bg-rose-100 px-2 py-0.5 text-[10.5px] font-semibold text-rose-700"><ShieldAlert size={11} />editat</span>}
                    {r.linked.map((l: string) => <span key={l} className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-0.5 text-[10.5px] font-semibold text-amber-800"><Link2 size={11} />{LINK[l]}</span>)}
                    {r.client && <span className="inline-flex items-center gap-1 rounded-full bg-sky-100 px-2 py-0.5 text-[10.5px] text-sky-800"><UserRound size={11} />portal{r.open_requests ? ` · ${r.open_requests} cerere` : ''}</span>}
                  </div>
                </td>
                <td className="whitespace-nowrap px-3 text-[12.5px] text-slate-600">{r.assignee ?? <span className="text-slate-300">–</span>}</td>
                <td className={`whitespace-nowrap px-3 text-[12px] tabular ${r.overdue ? 'font-semibold text-rose-600' : 'text-slate-500'}`}>{r.due_at ? `${r.due_at.slice(8, 10)}.${r.due_at.slice(5, 7)} ${r.due_at.slice(11, 16)}` : '–'}{r.overdue ? ' · depășit' : ''}</td>
                <td className="hidden whitespace-nowrap px-3 text-[12px] text-slate-500 2xl:table-cell">{ago(r.last_run)}</td>
              </tr>))}
            {shown.length === 0 && <tr><td colSpan={9} className="py-12 text-center text-slate-400">Niciun dosar pentru acest filtru. Schimbă filtrul sau caută altceva.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  )
}
