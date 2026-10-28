import { useEffect, useMemo, useRef, useState } from 'react'
import { Search, CornerDownLeft } from 'lucide-react'
import { api, type CaseRow } from '../api'
import { englishText } from '../i18n/translate'

type Item = { label: string; hint: string; go: () => void }

export default function CommandPalette({ go }: { go: (hash: string) => void }) {
  const [open, setOpen] = useState(false)
  const [q, setQ] = useState('')
  const [cases, setCases] = useState<CaseRow[]>([])
  const [sel, setSel] = useState(0)
  const input = useRef<HTMLInputElement>(null)
  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setOpen(o => !o) }
      if (e.key === 'Escape') setOpen(false)
    }
    window.addEventListener('keydown', on)
    return () => window.removeEventListener('keydown', on)
  }, [])
  useEffect(() => { if (open) { api.cases().then(setCases); setQ(''); setSel(0); setTimeout(() => input.current?.focus(), 30) } }, [open])

  const items: Item[] = useMemo(() => {
    const pages: Item[] = [
      { label: 'Dashboard', hint: 'pagină', go: () => go('#/') }, { label: 'Dosare', hint: 'pagină', go: () => go('#/cases') },
      { label: 'Agenți AI', hint: 'pagină', go: () => go('#/agents') }, { label: 'Laborator de date', hint: 'pagină', go: () => go('#/data') },
      { label: 'Benchmark și impact', hint: 'pagină', go: () => go('#/bench') }, { label: 'Mod prezentare', hint: 'slide-uri', go: () => go('#/pitch') },
      { label: 'Întreabă portofoliul', hint: 'întrebări în română despre toate dosarele', go: () => go('#/ask') },
      { label: 'Teanc de documente', hint: 'ZIP amestecat → dosare gata analizate', go: () => go('#/pile') },
      { label: 'Manual vs. agenți', hint: 'același dosar, în paralel', go: () => go('#/race') },
      { label: 'Fișa modelului', hint: 'pagină', go: () => go('#/model') }, { label: 'Coada de lucru', hint: 'pagină', go: () => go('#/queue') },
      { label: 'Eficiență și economii', hint: 'pagină', go: () => go('#/efficiency') },
    ]
    const cs: Item[] = cases.map(c => ({ label: c.case_id, hint: c.description, go: () => go(`#/case/${c.case_id}`) }))
    const all = [...pages, ...cs]
    const f = q.toLowerCase()
    const found = (f ? all.filter(i => [i.label, i.hint, englishText(i.label), englishText(i.hint)].some(text => text.toLowerCase().includes(f))) : all).slice(0, 9)
    // a question (several words, or digits and words) goes first to the portfolio search
    const question = q.trim().split(/\s+/).length >= 2 || /\?$/.test(q.trim())
    return question ? [{ label: `Întreabă: „${q.trim()}”`, hint: 'răspuns din datele tuturor dosarelor', go: () => go(`#/ask?q=${encodeURIComponent(q.trim())}`) }, ...found].slice(0, 9) : found
  }, [cases, q, go])

  if (!open) return null
  return (
    <div className="fixed inset-0 z-[60] flex items-start justify-center bg-ink-950/50 pt-[14vh] backdrop-blur-sm" onClick={() => setOpen(false)}>
      <div className="pop-in w-full max-w-xl overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl" onClick={e => e.stopPropagation()}>
        <div className="flex items-center gap-3 border-b border-slate-100 px-4 py-3">
          <Search size={18} className="text-slate-400" />
          <input ref={input} value={q} onChange={e => { setQ(e.target.value); setSel(0) }} placeholder="Caută un dosar, o pagină sau pune o întrebare…"
            onKeyDown={e => {
              if (e.key === 'ArrowDown') setSel(s => Math.min(s + 1, items.length - 1))
              if (e.key === 'ArrowUp') setSel(s => Math.max(s - 1, 0))
              if (e.key === 'Enter' && items[sel]) { items[sel].go(); setOpen(false) }
            }}
            className="flex-1 text-[15px] outline-none" />
          <kbd className="rounded border border-slate-200 px-1.5 text-[11px] text-slate-400">esc</kbd>
        </div>
        <ul className="max-h-96 overflow-y-auto py-1">
          {items.map((it, k) => (
            <li key={it.label + k} onMouseEnter={() => setSel(k)} onClick={() => { it.go(); setOpen(false) }}
              className={`flex cursor-pointer items-center gap-3 px-4 py-2.5 ${k === sel ? 'bg-slate-50' : ''}`}>
              <div className="min-w-0 flex-1">
                <div className="font-mono text-[13px] font-semibold text-slate-800">{it.label}</div>
                <div className="truncate text-[12px] text-slate-500">{it.hint}</div>
              </div>
              {k === sel && <CornerDownLeft size={14} className="text-slate-400" />}
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
