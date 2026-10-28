import { useEffect, useRef, useState } from 'react'
import { Bell, FileCheck2, Info, MessageSquare, ShieldAlert, Send } from 'lucide-react'

const KIND: Record<string, [any, string]> = {
  document: [FileCheck2, 'bg-emerald-50 text-emerald-600'], document_received: [FileCheck2, 'bg-emerald-50 text-emerald-600'],
  forensics: [ShieldAlert, 'bg-rose-50 text-rose-600'], message: [MessageSquare, 'bg-brand-50 text-brand-600'],
  client_message: [MessageSquare, 'bg-brand-50 text-brand-600'], client_contact: [MessageSquare, 'bg-brand-50 text-brand-600'],
  request: [Send, 'bg-amber-50 text-amber-600'], reminder: [Send, 'bg-amber-50 text-amber-600'], reanalysis: [FileCheck2, 'bg-sky-50 text-sky-600'],
  recheck: [Info, 'bg-amber-50 text-amber-600'], daily_report: [Info, 'bg-slate-100 text-slate-600'], info: [Info, 'bg-slate-100 text-slate-500'],
}
const ago = (t: string) => {
  const m = Math.round((Date.now() - new Date(t).getTime()) / 60000)
  return m < 1 ? 'acum' : m < 60 ? `acum ${m} min` : m < 1440 ? `acum ${Math.round(m / 60)} h` : new Date(t).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
}
import { j, post } from '../http'

export function NotificationBell({ onOpen }: { onOpen: (id: string) => void }) {
  const [n, setN] = useState<any>({ unread: 0, items: [] })
  const [open, setOpen] = useState(false)
  const load = () => j('/api/notifications').then(setN).catch(() => {})
  useEffect(() => { load(); const t = setInterval(load, 8000); return () => clearInterval(t) }, [])
  const toggle = () => { setOpen(!open); if (!open && n.unread) post('/api/notifications/read').then(load) }
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {                              // close on a click outside or Escape
    if (!open) return
    const out = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false) }
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', out); document.addEventListener('keydown', esc)
    return () => { document.removeEventListener('mousedown', out); document.removeEventListener('keydown', esc) }
  }, [open])
  return (
    <div className="relative" ref={box}>
      <button onClick={toggle} title="Notificări" className="relative rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-800">
        <Bell size={17} />
        {n.unread > 0 && <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-rose-500 px-1 text-[9.5px] font-bold text-white">{n.unread}</span>}
      </button>
      {open && (
        <div className="absolute right-0 top-11 z-50 w-96 rounded-xl border border-slate-200 bg-white p-2 shadow-xl">
          <div className="flex items-center justify-between px-2 py-1.5"><span className="text-[13px] font-semibold text-slate-900">Notificări</span>{n.items.length > 0 && <span className="text-[11.5px] text-slate-400">{n.items.length} recente</span>}</div>
          {n.items.length === 0 && <div className="flex flex-col items-center gap-1 px-3 py-8 text-center"><Bell size={20} className="text-slate-300" /><div className="text-[13px] font-medium text-slate-600">Nicio notificare nouă</div><div className="text-[12px] text-slate-400">Aici apar documentele primite, mesajele clienților și dosarele care cer atenție.</div></div>}
          <div className="max-h-80 overflow-y-auto">
            {n.items.map((x: any) => {
              const [Icon, tone] = KIND[x.kind] ?? KIND.info
              return (
              <button key={x.id} onClick={() => { if (x.case_id) onOpen(x.case_id); setOpen(false) }} className="flex w-full gap-3 rounded-lg p-2.5 text-left hover:bg-slate-50">
                <span className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full ${tone}`}><Icon size={14} /></span>
                <span className="min-w-0 flex-1">
                  <span className="block text-[12.5px] leading-snug text-slate-700">{x.text}</span>
                  <span className="mt-1 flex items-center gap-2 text-[11px] text-slate-400">{x.case_id && <span className="rounded bg-slate-100 px-1.5 font-mono text-slate-600">{x.case_id}</span>}{ago(x.created_at)}</span>
                </span>
              </button>)})}
          </div>
        </div>)}
    </div>
  )
}
