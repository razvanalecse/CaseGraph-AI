import { toast } from '../toast'
import { useEffect, useRef, useState } from 'react'
import { Check, LogOut, Monitor, Moon, Settings2, Sun } from 'lucide-react'
import { loadPrefs, savePrefs, type Prefs } from '../prefs'

const ACCENTS: { id: Prefs['accent']; label: string; color: string }[] = [
  { id: 'blue', label: 'Albastru', color: '#2556e0' }, { id: 'teal', label: 'Verde-petrol', color: '#0d8478' },
  { id: 'indigo', label: 'Indigo', color: '#4f46e5' }, { id: 'graphite', label: 'Grafit', color: '#434b59' },
]

function Seg<T extends string>({ value, options, onChange }: { value: T; options: { id: T; label: string; icon?: any }[]; onChange: (v: T) => void }) {
  return (
    <div className="flex rounded-lg bg-slate-100 p-0.5">
      {options.map(o => (
        <button key={o.id} onClick={() => onChange(o.id)}
          className={`flex flex-1 items-center justify-center gap-1.5 rounded-md px-2 py-1.5 text-[12px] font-medium transition ${value === o.id ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-800'}`}>
          {o.icon && <o.icon size={13} />}{o.label}
        </button>))}
    </div>
  )
}

// Avatar button with the user's interface preferences (kept in this browser) and sign-out.
export default function PrefsMenu({ user, role, onLogout }: { user: any; role: string; onLogout?: () => void }) {
  const [open, setOpen] = useState(false)
  const [p, setP] = useState<Prefs>(loadPrefs)
  const box = useRef<HTMLDivElement>(null)
  const set = (patch: Partial<Prefs>) => { const n = { ...p, ...patch }; setP(n); savePrefs(n); toast('Preferință salvată', 'info') }
  useEffect(() => {
    if (!open) return
    const out = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false) }
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', out); document.addEventListener('keydown', esc)
    return () => { document.removeEventListener('mousedown', out); document.removeEventListener('keydown', esc) }
  }, [open])
  const initials = (user.name ?? user.username).split(' ').map((w: string) => w[0]).join('').slice(0, 2).toUpperCase()
  const row = (label: string, el: React.ReactNode) => <div><div className="mb-1.5 text-[11.5px] font-medium text-slate-500">{label}</div>{el}</div>
  return (
    <div className="relative" ref={box}>
      <button onClick={() => setOpen(o => !o)} title="Profil și preferințe" className="flex items-center gap-2.5 rounded-lg py-1 pl-1 pr-2 hover:bg-slate-100">
        <span className="flex h-8 w-8 items-center justify-center rounded-full bg-gradient-to-br from-brand-500 to-brand-700 text-[12px] font-semibold text-white">{initials}</span>
        <span className="hidden text-left leading-tight xl:block"><span className="block text-[12.5px] font-semibold text-slate-900">{user.name}</span><span className="block text-[11px] text-slate-500">{role}</span></span>
      </button>
      {open && (
        <div className="absolute right-0 top-12 z-50 w-80 rounded-xl border border-slate-200 bg-white p-4 shadow-xl">
          <div className="flex items-center gap-3 border-b border-slate-100 pb-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-full bg-gradient-to-br from-brand-500 to-brand-700 text-[13px] font-semibold text-white">{initials}</span>
            <div className="min-w-0"><div className="truncate text-[13.5px] font-semibold text-slate-900">{user.name}</div><div className="text-[12px] text-slate-500">{role} · {user.username}</div></div>
          </div>
          <div className="mt-3 flex items-center gap-1.5 text-[12px] font-semibold uppercase tracking-wider text-slate-400"><Settings2 size={13} /> Preferințe de afișare</div>
          <div className="mt-3 space-y-3.5">
            {row('Temă', <Seg value={p.theme} onChange={v => set({ theme: v })} options={[{ id: 'light', label: 'Luminoasă', icon: Sun }, { id: 'dark', label: 'Întunecată', icon: Moon }, { id: 'auto', label: 'Automată', icon: Monitor }]} />)}
            {row('Culoare de accent', (
              <div className="flex gap-2">{ACCENTS.map(a => (
                <button key={a.id} onClick={() => set({ accent: a.id })} title={a.label}
                  className={`flex h-8 flex-1 items-center justify-center rounded-lg ring-1 transition ${p.accent === a.id ? 'ring-2 ring-slate-900' : 'ring-slate-200 hover:ring-slate-300'}`}>
                  <span className="flex h-5 w-5 items-center justify-center rounded-full" style={{ background: a.color }}>{p.accent === a.id && <Check size={12} className="text-white" />}</span>
                </button>))}</div>))}
            {row('Densitate', <Seg value={p.density} onChange={v => set({ density: v })} options={[{ id: 'comfortable', label: 'Confortabilă' }, { id: 'compact', label: 'Compactă' }]} />)}
            {row('Bara laterală', <Seg value={p.sidebar} onChange={v => set({ sidebar: v })} options={[{ id: 'full', label: 'Completă' }, { id: 'icons', label: 'Doar pictograme' }]} />)}
            {row('Pagina de start', <Seg value={p.start} onChange={v => set({ start: v })} options={[{ id: 'dash', label: 'Dashboard' }, { id: 'cases', label: 'Dosare' }, { id: 'queue', label: 'Coadă' }]} />)}
            {row('Animații', <Seg value={p.motion} onChange={v => set({ motion: v })} options={[{ id: 'on', label: 'Pornite' }, { id: 'reduced', label: 'Reduse' }]} />)}
          </div>
          <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3">
            <span className="text-[11.5px] text-slate-400">Salvate în acest browser · <kbd className="rounded border border-slate-200 px-1 font-mono">?</kbd> scurtături</span>
            {onLogout && <button onClick={onLogout} className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[12.5px] font-medium text-slate-600 hover:bg-slate-100"><LogOut size={14} /> Ieșire din cont</button>}
          </div>
        </div>)}
    </div>
  )
}
