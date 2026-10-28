import { useEffect, useRef, useState } from 'react'
import { Bot, Copy, FileDown, FileSearch, Mail, Send, Sparkles, X } from 'lucide-react'
import { api } from '../api'
import { englishText } from '../i18n/translate'

type Msg = { role: 'user' | 'ai'; text: string; meta?: string; warn?: string | null; cites?: string[] }
const SUGGEST = ['De ce nu e închis dosarul?', 'Ce document trebuie cerut și de ce?', 'Explică diferența de salariu', 'Ce dovezi susțin explicația pentru R07?']

export function CopilotDrawer({ id, open, onClose }: { id: string; open: boolean; onClose: () => void }) {
  const [msgs, setMsgs] = useState<Msg[]>([])
  const [q, setQ] = useState('')
  const [busy, setBusy] = useState(false)
  const [llm, setLlm] = useState(false)
  const end = useRef<HTMLDivElement>(null)
  useEffect(() => { end.current?.scrollIntoView({ behavior: 'smooth' }) }, [msgs])

  const ask = async (text: string) => {
    if (!text.trim()) return
    setMsgs(m => [...m, { role: 'user', text }]); setQ(''); setBusy(true)
    try {
      const r = await api.ask(id, text, llm)
      setMsgs(m => [...m, { role: 'ai', text: r.answer, meta: r.source === 'llm' ? 'agent LLM · citări verificate' : 'din reguli (LLM oprit)',
        warn: r.warning ?? r.note, cites: r.verified_citations }])
    } catch (e) { setMsgs(m => [...m, { role: 'ai', text: String(e), meta: 'eroare' }]) } finally { setBusy(false) }
  }

  return (
    <div className={`fixed inset-y-0 right-0 z-40 flex w-[420px] flex-col border-l border-slate-200 bg-white transition-transform duration-300 ${open ? 'translate-x-0 shadow-2xl' : 'invisible translate-x-full'}`}>
      <div className="flex items-center gap-3 bg-ink-950 px-5 py-4 text-white">
        <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-500 to-violet-500"><Bot size={18} /></div>
        <div className="flex-1">
          <div className="text-[14px] font-semibold">Asistentul analistului</div>
          <div className="text-[11px] text-slate-400">Răspunde doar din datele dosarului, cu dovezi citate</div>
        </div>
        <button onClick={onClose} className="rounded-lg p-1.5 text-slate-400 hover:bg-white/10 hover:text-white"><X size={17} /></button>
      </div>
      <div className="flex-1 space-y-3 overflow-y-auto bg-slate-50 p-4">
        {msgs.length === 0 && (
          <div className="space-y-2">
            <div className="text-[12px] text-slate-500">Întrebări sugerate:</div>
            {SUGGEST.map(s => (
              <button key={s} onClick={() => ask(s)} className="block w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-left text-[13px] text-slate-700 hover:border-brand-400 hover:text-brand-600">
                <Sparkles size={13} className="mr-1.5 inline text-brand-500" />{s}
              </button>
            ))}
          </div>
        )}
        {msgs.map((m, i) => (
          <div key={i} className={`pop-in max-w-[92%] rounded-2xl px-3.5 py-2.5 text-[13px] leading-relaxed ${m.role === 'user' ? 'ml-auto bg-ink-900 text-white' : 'border border-slate-200 bg-white text-slate-700'}`}>
            <div className="whitespace-pre-wrap">{m.text}</div>
            {m.cites && m.cites.length > 0 && <div className="mt-1.5 font-mono text-[10.5px] text-emerald-600">verificat: {m.cites.join(', ')}</div>}
            {m.meta && <div className="mt-1 text-[10.5px] text-slate-400">{m.meta}</div>}
            {m.warn && <div className="mt-1 text-[11px] text-amber-600">{m.warn}</div>}
          </div>
        ))}
        {busy && <div className="w-24 rounded-2xl border border-slate-200 bg-white px-3 py-2"><div className="shimmer h-3 rounded bg-slate-100" /></div>}
        <div ref={end} />
      </div>
      <div className="border-t border-slate-200 p-3">
        <label className="mb-2 flex items-center gap-2 text-[11.5px] text-slate-500">
          <input type="checkbox" checked={llm} onChange={e => setLlm(e.target.checked)} /> folosește agentul LLM (câțiva cenți pe întrebare)
        </label>
        <form onSubmit={e => { e.preventDefault(); ask(q) }} className="flex gap-2">
          <input value={q} onChange={e => setQ(e.target.value)} placeholder="Întreabă despre dosar…" className="flex-1 rounded-xl border border-slate-300 px-3 py-2 text-[13px] outline-none focus:border-brand-500" />
          <button disabled={busy} className="rounded-xl bg-ink-900 px-3 text-white hover:bg-ink-800 disabled:opacity-50"><Send size={16} /></button>
        </form>
      </div>
    </div>
  )
}

export function LetterModal({ id, open, onClose }: { id: string; open: boolean; onClose: () => void }) {
  const [l, setL] = useState<Awaited<ReturnType<typeof api.letter>> | null>(null)
  const [copied, setCopied] = useState(false)
  useEffect(() => { if (open) api.letter(id).then(setL) }, [open, id])
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink-950/60 p-6 backdrop-blur-sm" onClick={onClose}>
      <div className="pop-in w-full max-w-2xl rounded-2xl bg-white shadow-2xl" onClick={e => e.stopPropagation()}>
        <div className="flex items-center gap-3 border-b border-slate-100 px-6 py-4">
          <Mail size={18} className="text-brand-600" />
          <div className="flex-1"><div className="text-[15px] font-semibold">Cerere de documente către client</div>
            <div className="text-[12px] text-slate-500">Generată din clasamentul planificatorului; se trimite doar de operator</div></div>
          <button onClick={onClose} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100"><X size={17} /></button>
        </div>
        <div className="p-6">
          {!l ? <div className="text-sm text-slate-500">Se generează…</div> : l.note ? <div className="text-sm text-emerald-700">{l.note}</div> : (
            <>
              <div className="mb-2 text-[12px] text-slate-500">Subiect: <b className="text-slate-800">{l.subject}</b></div>
              <pre className="max-h-96 overflow-y-auto whitespace-pre-wrap rounded-xl border border-slate-200 bg-slate-50 p-4 font-sans text-[13px] leading-relaxed text-slate-700">{l.body}</pre>
              <div className="mt-4 flex justify-end gap-2">
                <button onClick={() => { navigator.clipboard.writeText(englishText(`${l.subject}\n\n${l.body}`)); setCopied(true) }}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-ink-900 px-3.5 py-2 text-[13px] font-semibold text-white hover:bg-ink-800">
                  <Copy size={14} /> {copied ? 'Copiat' : 'Copiază textul'}
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}

export function AuditButton({ id }: { id: string }) {
  return (
    <a href={`/api/cases/${id}/audit.pdf`} target="_blank" rel="noreferrer"
      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-[13px] font-medium text-slate-600 hover:bg-slate-50">
      <FileDown size={14} /> Raport PDF
    </a>
  )
}

export function EvidenceButton({ id }: { id: string }) {
  return (
    <a href={`/api/cases/${id}/evidence.pdf`} target="_blank" rel="noreferrer" title="Fiecare cifră are un link spre bucata decupată din documentul original"
      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-[13px] font-medium text-slate-600 hover:bg-slate-50">
      <FileSearch size={14} /> Dosar cu dovezi
    </a>
  )
}
