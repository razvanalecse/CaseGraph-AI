import { clientQuestion, englishText } from '../i18n/translate'
import { useEffect, useRef, useState } from 'react'
import { Bot, Headset, Loader2, MessageCircle, Paperclip, Send, UserRound, X } from 'lucide-react'
import { j, post } from '../http'

type Msg = { role: 'assistant' | 'client'; text: string; actions?: any[] }

export default function ClientChat({ caseId, onUploaded, initialTab = 'bot', autoOpen = false }: { caseId: string; onUploaded: () => void; initialTab?: 'bot' | 'human'; autoOpen?: boolean }) {
  const [open, setOpen] = useState(autoOpen)
  const [msgs, setMsgs] = useState<Msg[]>([])
  const [chips, setChips] = useState<string[]>([])
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [pending, setPending] = useState<string | null>(null)
  const [tab, setTab] = useState<'bot' | 'human'>(initialTab)
  const [thread, setThread] = useState<any[]>([])
  const fileRef = useRef<HTMLInputElement>(null)
  const end = useRef<HTMLDivElement>(null)
  useEffect(() => {
    j(`/api/portal/cases/${caseId}/chat`).then(d => {
      const hist = d.history.filter((m: any) => m.role === 'assistant' || m.role === 'client').map((m: any) => ({ role: m.role, text: m.text, actions: m.actions }))
      setMsgs([{ role: 'assistant', text: d.greeting.text, actions: d.greeting.actions }, ...hist.slice(-20)])
      setChips(d.greeting.chips)
    })
  }, [caseId])
  const loadThread = () => j(`/api/portal/cases/${caseId}/messages`).then(setThread).catch(() => {})
  useEffect(() => { loadThread(); const t = setInterval(loadThread, 5000); return () => clearInterval(t) }, [caseId])
  useEffect(() => { end.current?.scrollIntoView({ behavior: 'smooth' }) }, [msgs, open, thread, tab])
  const sendHuman = async (t: string) => {
    if (!t.trim()) return
    setText('')
    try { setThread(await post(`/api/portal/cases/${caseId}/messages`, { text: t })) } catch (e: any) { alert(englishText(e.message)) }
  }
  const unreadHuman = thread.filter(m => m.role === 'operator').length

  const send = async (t: string) => {
    if (!t.trim() || busy) return
    setMsgs(m => [...m, { role: 'client', text: englishText(t) }]); setText(''); setBusy(true)
    try { const r = await post(`/api/portal/cases/${caseId}/chat`, { text: clientQuestion(t) }); setMsgs(m => [...m, { role: 'assistant', text: r.text, actions: r.actions }]) }
    catch (e: any) { setMsgs(m => [...m, { role: 'assistant', text: 'Nu am putut răspunde acum: ' + e.message }]) }
    finally { setBusy(false) }
  }
  const act = (a: any) => {
    if (a.type === 'contact') { send('Vreau să vorbesc cu un analist'); setTab('human'); return }
    if (a.type === 'upload') { setPending(a.req_id); fileRef.current?.click() }
  }
  const upload = async (f: File | undefined) => {
    if (!f || !pending) return
    setMsgs(m => [...m, { role: 'client', text: `📎 ${f.name}` }]); setBusy(true)
    const fd = new FormData(); fd.append('file', f); fd.append('req_id', pending)
    try {
      await post(`/api/portal/cases/${caseId}/upload`, fd)
      setMsgs(m => [...m, { role: 'assistant', text: `Am primit ${f.name}. Îl verific acum; rezultatul apare pe pagină în câteva secunde.` }])
      onUploaded()
    } catch (e: any) { setMsgs(m => [...m, { role: 'assistant', text: `Nu am putut primi fișierul: ${e.message}` }]) }
    finally { setBusy(false); setPending(null) }
  }

  if (!open) return (
    <button onClick={() => setOpen(true)} aria-label="Asistentul tău" className="fixed bottom-4 right-4 z-30 flex items-center gap-2 rounded-full bg-gradient-to-r from-brand-500 to-violet-500 p-4 text-sm font-semibold text-white shadow-xl sm:bottom-6 sm:right-6 sm:px-5 sm:py-3">
      <MessageCircle size={20} /> <span className="hidden sm:inline">Asistentul tău</span></button>)
  return (
    <div className="fixed bottom-4 right-4 z-30 flex h-[600px] max-h-[calc(100dvh-2rem)] w-[400px] max-w-[calc(100vw-2rem)] flex-col sm:bottom-6 sm:right-6 overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-2xl">
      <div className="flex items-center gap-3 bg-gradient-to-r from-brand-500 to-violet-500 px-4 py-3 text-white">
        <div className="flex h-9 w-9 items-center justify-center rounded-full bg-white/20"><Bot size={18} /></div>
        <div className="flex-1"><div className="text-sm font-semibold">Asistentul tău</div><div className="text-[11px] text-white/80">te ghidează pas cu pas · răspunde din dosarul tău</div></div>
        <button onClick={() => setOpen(false)} className="rounded-lg p-1 hover:bg-white/15"><X size={16} /></button>
      </div>
      <div className="flex border-b border-slate-100 bg-white text-[12.5px]">
        <button onClick={() => setTab('bot')} className={`flex flex-1 items-center justify-center gap-1.5 py-2 ${tab === 'bot' ? 'border-b-2 border-brand-500 font-semibold text-brand-600' : 'text-slate-500'}`}><Bot size={13} /> Asistent</button>
        <button onClick={() => setTab('human')} className={`flex flex-1 items-center justify-center gap-1.5 py-2 ${tab === 'human' ? 'border-b-2 border-brand-500 font-semibold text-brand-600' : 'text-slate-500'}`}><UserRound size={13} /> Analistul tău{unreadHuman > 0 && <span className="rounded-full bg-rose-500 px-1.5 text-[10px] text-white">{unreadHuman}</span>}</button>
      </div>
      {tab === 'human' ? <>
        <div className="flex-1 space-y-3 overflow-y-auto bg-slate-50 p-4">
          {thread.length === 0 && <div className="rounded-2xl bg-white p-3 text-[13px] text-slate-600 shadow-sm">Scrie-i direct analistului care se ocupă de dosarul tău. Primești răspunsul aici și o notificare.</div>}
          {thread.map(m => (
            <div key={m.id} className={`flex ${m.role === 'client_direct' ? 'justify-end' : ''}`}>
              <div className={`max-w-[85%] whitespace-pre-line rounded-2xl px-3.5 py-2.5 text-[13px] ${m.role === 'client_direct' ? 'bg-ink-900 text-white' : 'bg-emerald-50 text-emerald-950 ring-1 ring-emerald-100'}`}>
                {m.role === 'operator' && <div className="mb-0.5 text-[11px] font-semibold text-emerald-700">{m.author} · analist</div>}
                {m.text}<div className={`mt-0.5 text-[10px] ${m.role === 'client_direct' ? 'text-white/60' : 'text-emerald-700/60'}`}>{m.at.slice(11, 16)}</div>
              </div>
            </div>))}
          <div ref={end} />
        </div>
        <form onSubmit={e => { e.preventDefault(); sendHuman(text) }} className="flex items-center gap-2 border-t border-slate-100 p-3">
          <input value={text} onChange={e => setText(e.target.value)} placeholder="Mesaj pentru analist…" className="flex-1 rounded-full border border-slate-200 px-4 py-2 text-[13px] outline-none focus:border-brand-400" />
          <button disabled={!text.trim()} className="flex h-9 w-9 items-center justify-center rounded-full bg-emerald-600 text-white disabled:opacity-40"><Send size={15} /></button>
        </form>
      </> : <>
      <div className="flex-1 space-y-3 overflow-y-auto bg-slate-50 p-4">
        {msgs.map((m, i) => (
          <div key={i} className={`flex ${m.role === 'client' ? 'justify-end' : 'justify-start'}`}>
            <div className={`max-w-[85%] whitespace-pre-line rounded-2xl px-3.5 py-2.5 text-[13px] leading-relaxed ${m.role === 'client' ? 'bg-ink-900 text-white' : 'bg-white text-slate-800 shadow-sm ring-1 ring-slate-100'}`}>
              {m.text}
              {m.actions && m.actions.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {m.actions.map((a: any, k: number) => (
                    <button key={k} onClick={() => act(a)} className={`inline-flex items-center gap-1 rounded-full px-3 py-1 text-[12px] font-semibold ${a.type === 'upload' ? 'bg-brand-500 text-white' : 'bg-slate-100 text-slate-700'}`}>
                      {a.type === 'upload' ? <Paperclip size={12} /> : <Headset size={12} />}{a.label}</button>))}
                </div>)}
            </div>
          </div>))}
        {busy && <div className="flex items-center gap-2 text-[12px] text-slate-400"><Loader2 size={13} className="animate-spin" /> scriu…</div>}
        <div ref={end} />
      </div>
      <div className="flex gap-1.5 overflow-x-auto border-t border-slate-100 px-3 py-2">
        {chips.map(c => <button key={c} onClick={() => send(c)} className="shrink-0 rounded-full bg-slate-100 px-3 py-1 text-[11.5px] text-slate-700 hover:bg-slate-200">{c}</button>)}
      </div>
      <form onSubmit={e => { e.preventDefault(); send(text) }} className="flex items-center gap-2 border-t border-slate-100 p-3">
        <input value={text} onChange={e => setText(e.target.value)} placeholder="Scrie o întrebare…" className="flex-1 rounded-full border border-slate-200 px-4 py-2 text-[13px] outline-none focus:border-brand-400" />
        <button disabled={!text.trim() || busy} className="flex h-9 w-9 items-center justify-center rounded-full bg-brand-500 text-white disabled:opacity-40"><Send size={15} /></button>
      </form>
      </>}
      <input ref={fileRef} type="file" accept="application/pdf" className="hidden" onChange={e => { upload(e.target.files?.[0]); e.target.value = '' }} />
    </div>
  )
}
