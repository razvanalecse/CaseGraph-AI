import { toast } from '../toast'
import { useEffect, useMemo, useState } from 'react'
import { AlarmClock, Hand, Link2, Shuffle, ShieldAlert, Undo2, UserRound, Users, Download } from 'lucide-react'
import { RoutingBadge } from '../ui'
import { j, post } from '../http'

type Row = Record<string, any>
const COLS: [string, string, string, (r: Row) => boolean][] = [
  ['overdue', 'Peste termen', 'border-rose-300 bg-rose-50/60', r => r.overdue],
  ['free', 'Neasignate', 'border-slate-200 bg-slate-50', r => !r.overdue && !r.assignee && !r.open_requests],
  ['work', 'În lucru', 'border-brand-200 bg-brand-50/50', r => !r.overdue && !!r.assignee && !r.open_requests],
  ['client', 'Așteaptă clientul', 'border-sky-200 bg-sky-50/60', r => !r.overdue && r.open_requests > 0],
]

function left(due: string | null, now: number) {
  if (!due) return { text: '–', tone: 'text-slate-400', pct: 0 }
  const ms = new Date(due).getTime() - now
  const h = Math.floor(Math.abs(ms) / 3.6e6), m = Math.floor((Math.abs(ms) % 3.6e6) / 6e4)
  const text = ms < 0 ? `overdue by ${h} h ${m} min` : h >= 24 ? `${Math.floor(h / 24)} d ${h % 24} h` : `${h} h ${String(m).padStart(2, '0')} min`
  const tone = ms < 0 ? 'text-rose-600' : ms < 4 * 3.6e6 ? 'text-amber-600' : 'text-emerald-700'
  return { text: ms < 0 ? text : `${text} remaining`, tone, pct: Math.max(0, Math.min(1, ms / (24 * 3.6e6))) }
}

export default function QueueBoard({ user, onOpen }: { user: any; onOpen: (id: string) => void }) {
  const [q, setQ] = useState<Row[]>([])
  const [info, setInfo] = useState<Record<string, Row>>({})
  const [staff, setStaff] = useState<Row[]>([])
  const [mine, setMine] = useState(false)
  const [now, setNow] = useState(Date.now())
  const [msg, setMsg] = useState<string | null>(null)
  const [drag, setDrag] = useState<string | null>(null)
  const sup = user.role !== 'operator'
  const load = async () => {
    const [queue, ov, st] = await Promise.all([j<Row[]>('/api/queue'), j<Row[]>('/api/cases/overview'), j<Row[]>('/api/staff')])
    setQ(queue); setInfo(Object.fromEntries(ov.map(r => [r.case_id, r]))); setStaff(st)
  }
  useEffect(() => { load().catch(e => setMsg(e.message)); const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t) }, [])
  const act = async (fn: () => Promise<any>, ok?: string) => { setMsg(null); try { await fn(); if (ok) setMsg(ok); await load() } catch (e: any) { setMsg(e.message) } }
  const rows = useMemo<Row[]>(() => q.map((x): Row => ({ ...info[x.case_id], ...x, open_requests: info[x.case_id]?.open_requests ?? 0 }))
    .filter(r => !mine || r.assignee === user.username), [q, info, mine])
  const assignTo = (case_id: string, who: string | null) => act(() => who ? post('/api/queue/assign', { case_id, assignee: who }) : post('/api/queue/release', { case_id }))
  const maxLoad = Math.max(1, ...staff.map(s => s.load))

  return (
    <div className="mx-auto max-w-[1500px] space-y-5 p-8">
      <div className="flex flex-wrap items-end gap-3">
        <div>
          <h1 className="text-[24px] font-semibold tracking-tight text-slate-900">Coada de lucru</h1>
          <p className="mt-1 text-sm text-slate-500">{rows.length} dosare deschise · termenul vine din SLA-ul verdictului (Setări). {sup ? 'Trage un dosar pe un analist ca să i-l asignezi.' : 'Preia dosarul următor sau eliberează-l înapoi în coadă.'}</p>
        </div>
        <div className="ml-auto flex flex-wrap gap-2">
          <label className="flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"><input type="checkbox" checked={mine} onChange={e => setMine(e.target.checked)} /> doar ale mele</label>
          <button onClick={() => act(async () => { const r = await post('/api/queue/claim', {}); onOpen(r.case_id) })} className="inline-flex items-center gap-1.5 rounded-xl bg-ink-900 px-4 py-2 text-sm font-semibold text-white"><Hand size={15} /> Preia următorul</button>
          <button onClick={() => {
            const cols = ['case_id', 'routing', 'assignee', 'due_at', 'overdue', 'open', 'description']
            const csv = [cols.join(';'), ...rows.map((r: any) => cols.map(c => `"${String(r[c] ?? '').replaceAll('"', '""')}"`).join(';'))].join('\n')
            const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob(['\ufeff' + csv], { type: 'text/csv' }))
            a.download = `coada_${new Date().toISOString().slice(0, 10)}.csv`; a.click(); toast('Coada a fost exportată în CSV')
          }} className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 hover:bg-slate-50"><Download size={15} /> CSV</button>
          {sup && <button onClick={() => act(async () => { const r = await post('/api/queue/auto-assign'); setMsg(`${r.assigned.length} dosare distribuite după încărcare.`); toast(`${r.assigned.length} dosare distribuite echipei`) })} className="inline-flex items-center gap-1.5 rounded-xl bg-brand-500 px-4 py-2 text-sm font-semibold text-white"><Shuffle size={15} /> Distribuie automat</button>}
        </div>
      </div>
      {msg && <div className="rounded-xl bg-brand-50 p-3 text-sm text-brand-900">{msg}</div>}

      <div className="rounded-2xl border border-slate-200 bg-white p-4">
        <div className="mb-3 flex items-center gap-2 text-[12px] font-semibold uppercase tracking-wider text-slate-500"><Users size={14} /> Încărcarea echipei</div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {staff.map(s => (
            <div key={s.username} onDragOver={e => sup && e.preventDefault()} onDrop={() => { if (drag && sup) assignTo(drag, s.username); setDrag(null) }}
              className={`rounded-xl border p-3 transition ${drag && sup ? 'border-dashed border-brand-400 bg-brand-50' : 'border-slate-200'}`}>
              <div className="flex items-center gap-2"><div className="flex h-8 w-8 items-center justify-center rounded-full bg-brand-100 text-[12px] font-bold text-brand-700">{s.name.slice(0, 2).toUpperCase()}</div>
                <div className="min-w-0 flex-1"><div className="truncate text-[13px] font-semibold">{s.name}</div><div className="text-[11px] text-slate-400">{s.role === 'operator' ? 'Operator' : 'Supervizor'}</div></div>
                <div className="text-right"><div className="text-lg font-bold tabular">{s.load}</div>{s.overdue > 0 && <div className="text-[10.5px] font-semibold text-rose-600">{s.overdue} depășite</div>}</div></div>
              <div className="mt-2 h-1.5 rounded-full bg-slate-100"><div className={`h-1.5 rounded-full ${s.overdue ? 'bg-rose-500' : 'bg-brand-500'}`} style={{ width: `${s.load / maxLoad * 100}%` }} /></div>
            </div>))}
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-4">
        {COLS.map(([key, title, tone, f]) => {
          const list = rows.filter(f)
          return (
            <div key={key} onDragOver={e => key === 'free' && e.preventDefault()} onDrop={() => { if (drag && key === 'free') assignTo(drag, null); setDrag(null) }}
              className={`flex min-h-[300px] flex-col rounded-2xl border p-3 ${tone}`}>
              <div className="mb-2 flex items-center justify-between px-1"><span className="text-[13px] font-semibold text-slate-800">{title}</span><span className="rounded-full bg-white px-2 text-[12px] font-semibold tabular text-slate-600 shadow-sm">{list.length}</span></div>
              <div className="space-y-2 overflow-y-auto" style={{ maxHeight: 640 }}>
                {list.map(r => {
                  const t = left(r.due_at, now)
                  const isMine = r.assignee === user.username
                  return (
                    <div key={r.case_id} draggable={sup} onDragStart={() => setDrag(r.case_id)} onDragEnd={() => setDrag(null)}
                      className={`group rounded-xl border bg-white p-3 shadow-sm transition hover:shadow-md ${sup ? 'cursor-grab' : ''} ${isMine ? 'border-brand-300' : 'border-slate-200'}`}>
                      <div className="flex items-center gap-2">
                        <button onClick={() => onOpen(r.case_id)} className="font-mono text-[12.5px] font-semibold text-slate-900 hover:text-brand-600">{r.case_id}</button>
                        <span className="ml-auto"><RoutingBadge r={r.routing} /></span>
                      </div>
                      <div className="mt-1 line-clamp-2 text-[12px] text-slate-500">{r.description}</div>
                      <div className="mt-2 flex flex-wrap gap-1">
                        {r.open > 0 && <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10.5px] font-semibold text-amber-800">{r.open} deschise</span>}
                        {r.forensics === 'high' && <span className="inline-flex items-center gap-1 rounded-full bg-rose-100 px-2 py-0.5 text-[10.5px] font-semibold text-rose-700"><ShieldAlert size={10} />editat</span>}
                        {r.linked?.length > 0 && <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-0.5 text-[10.5px] text-amber-800"><Link2 size={10} />rețea</span>}
                        {r.open_requests > 0 && <span className="rounded-full bg-sky-100 px-2 py-0.5 text-[10.5px] text-sky-800">cerere trimisă</span>}
                        {r.priority === 'ridicată' && <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10.5px] text-slate-600">prioritate ridicată</span>}
                      </div>
                      <div className="mt-2 flex items-center gap-2 text-[11.5px]">
                        <AlarmClock size={12} className={t.tone} /><span className={`font-medium tabular ${t.tone}`}>{t.text}</span>
                        <span className="ml-auto flex items-center gap-1 text-slate-500"><UserRound size={11} />{r.assignee ?? 'neasignat'}</span>
                      </div>
                      <div className="mt-1.5 h-1 rounded-full bg-slate-100"><div className={`h-1 rounded-full ${t.tone.includes('rose') ? 'bg-rose-500' : t.tone.includes('amber') ? 'bg-amber-400' : 'bg-emerald-500'}`} style={{ width: `${t.pct * 100}%` }} /></div>
                      <div className="mt-2 flex gap-1.5 opacity-80 group-hover:opacity-100">
                        {!r.assignee && <button onClick={() => act(async () => { await post('/api/queue/claim', { case_id: r.case_id }); toast(`Ai preluat dosarul ${r.case_id}`) })} className="inline-flex items-center gap-1 rounded-lg bg-ink-900 px-2 py-1 text-[11.5px] font-semibold text-white"><Hand size={11} /> Preia</button>}
                        {(isMine || (sup && r.assignee)) && <button onClick={() => assignTo(r.case_id, null)} className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2 py-1 text-[11.5px]"><Undo2 size={11} /> Eliberează</button>}
                        <button onClick={() => onOpen(r.case_id)} className="ml-auto rounded-lg px-2 py-1 text-[11.5px] font-medium text-brand-600 hover:bg-brand-50">Deschide →</button>
                      </div>
                    </div>)
                })}
                {list.length === 0 && <div className="py-8 text-center text-[12.5px] text-slate-400">{key === 'free' && sup && drag ? 'Lasă aici ca să eliberezi' : 'Nimic aici'}</div>}
              </div>
            </div>)
        })}
      </div>
    </div>
  )
}
