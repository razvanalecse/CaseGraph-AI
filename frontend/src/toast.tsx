import { useEffect, useState } from 'react'
import { AlertTriangle, CheckCircle2, Info, X } from 'lucide-react'

type T = { id: number; text: string; kind: 'ok' | 'warn' | 'info' }
let seq = 0
// Fire-and-forget confirmation from anywhere: toast('Dosar reanalizat')
export const toast = (text: string, kind: T['kind'] = 'ok') => window.dispatchEvent(new CustomEvent('cg-toast', { detail: { id: ++seq, text, kind } }))

export function Toasts() {
  const [items, setItems] = useState<T[]>([])
  useEffect(() => {
    const on = (e: any) => {
      const t: T = e.detail
      setItems(x => [...x.slice(-3), t])
      setTimeout(() => setItems(x => x.filter(y => y.id !== t.id)), 3800)
    }
    window.addEventListener('cg-toast', on)
    return () => window.removeEventListener('cg-toast', on)
  }, [])
  const ICON = { ok: [CheckCircle2, 'text-emerald-500'], warn: [AlertTriangle, 'text-amber-500'], info: [Info, 'text-brand-500'] } as const
  return (
    <div className="pointer-events-none fixed bottom-5 left-1/2 z-[60] flex -translate-x-1/2 flex-col items-center gap-2 print:hidden">
      {items.map(t => {
        const [Icon, tone] = ICON[t.kind]
        return (
          <div key={t.id} className="toast-in pointer-events-auto flex items-center gap-2.5 rounded-xl border border-slate-200 bg-white/95 py-2.5 pl-3.5 pr-2 text-[13px] font-medium text-slate-800 shadow-xl backdrop-blur">
            <Icon size={16} className={tone} />{t.text}
            <button onClick={() => setItems(x => x.filter(y => y.id !== t.id))} className="ml-1 rounded-md p-1 text-slate-400 hover:bg-slate-100"><X size={13} /></button>
          </div>)
      })}
    </div>
  )
}
