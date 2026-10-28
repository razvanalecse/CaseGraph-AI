import { useEffect, useState } from 'react'
import { Keyboard, X } from 'lucide-react'

const KEYS: [string, string, string][] = [
  ['g d', 'Dashboard', '#/'], ['g c', 'Dosare', '#/cases'], ['g q', 'Coada de lucru', '#/queue'], ['g r', 'Rețeaua de dosare', '#/network'],
  ['g e', 'Eficiență și economii', '#/efficiency'], ['g m', 'Fișa modelului', '#/model'], ['n', 'Dosar nou', '#/intake'], ['g t', 'Teanc de documente', '#/pile'], ['g v', 'Manual vs. agenți', '#/race'], ['g a', 'Întreabă portofoliul', '#/ask'],
]

// Keyboard navigation: "g" then a letter, "n" for a new case, "?" for this list. Ignored while typing.
export default function Shortcuts({ go }: { go: (hash: string) => void }) {
  const [help, setHelp] = useState(false)
  useEffect(() => {
    let lead = '', t: any
    const on = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement
      if (e.metaKey || e.ctrlKey || e.altKey || el.closest('input, textarea, select, [contenteditable="true"]')) return
      if (e.key === '?') { setHelp(h => !h); return }
      if (e.key === 'Escape') { setHelp(false); return }
      const combo = lead ? `${lead} ${e.key}` : e.key
      const hit = KEYS.find(k => k[0] === combo)
      if (hit) { e.preventDefault(); lead = ''; go(hit[2]); return }
      lead = e.key === 'g' ? 'g' : ''
      clearTimeout(t); t = setTimeout(() => { lead = '' }, 900)
    }
    window.addEventListener('keydown', on)
    return () => window.removeEventListener('keydown', on)
  }, [go])
  if (!help) return null
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-6 backdrop-blur-sm" onClick={() => setHelp(false)}>
      <div className="w-full max-w-sm rounded-xl border border-slate-200 bg-white p-5 shadow-2xl" onClick={e => e.stopPropagation()}>
        <div className="flex items-center gap-2"><Keyboard size={17} className="text-brand-600" /><div className="text-[15px] font-semibold text-slate-900">Scurtături de tastatură</div>
          <button onClick={() => setHelp(false)} className="ml-auto rounded-lg p-1 text-slate-400 hover:bg-slate-100"><X size={15} /></button></div>
        <div className="mt-4 divide-y divide-slate-100">
          {[...KEYS, ['⌘ K', 'Căutare', ''], ['?', 'Această listă', '']].map(([k, l]) => (
            <div key={k} className="flex items-center justify-between py-2 text-[13px]"><span className="text-slate-700">{l}</span>
              <span className="flex gap-1">{k.split(' ').map((x, i) => <kbd key={i} className="min-w-6 rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-center font-mono text-[11.5px] text-slate-600">{x}</kbd>)}</span></div>))}
        </div>
      </div>
    </div>
  )
}
