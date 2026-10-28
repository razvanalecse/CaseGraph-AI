import { useEffect, useRef, useState } from 'react'
import { Bell, Calculator, Check, CheckCheck, ChevronDown, Clock, FileText, HelpCircle, Landmark, Loader2, LogOut, MessageCircle, PartyPopper, ShieldCheck, Sparkles, Upload } from 'lucide-react'
import { j, post } from '../http'
import ClientChat from './ClientChat'

const STEPS = ['Documente primite', 'Verificare automată', 'Clarificări', 'Revizuire analist']
const FAQ = [
  ['Cât durează verificarea?', 'Verificarea automată a unui document durează câteva secunde după ce îl încarci. Dacă e nevoie de un analist, de obicei primești răspuns în cel mult o zi lucrătoare.'],
  ['Ce format trebuie să aibă documentele?', 'PDF de cel mult 15 MB, fără parolă. Cel mai bine e PDF-ul generat direct de bancă sau de angajator; dacă ai doar hârtia, scaneaz-o cu telefonul ca PDF.'],
  ['Cine vede documentele mele?', 'Doar analiștii băncii care lucrează la dosarul tău. Fiecare acces e înregistrat, iar tu poți cere oricând ștergerea datelor, conform GDPR.'],
  ['Înseamnă „verificări încheiate” că am primit creditul?', 'Nu. Verificarea doar confirmă că documentele sunt complete și coerente. Decizia de credit o ia banca, separat.'],
]

export default function ClientPortal({ user, onLogout }: { user: any; onLogout: () => void }) {
  useEffect(() => {                              // the client portal is always light, whatever the staff preferences on this browser
    const el = document.documentElement, prev = el.dataset.theme, acc = el.dataset.accent
    el.dataset.theme = 'light'; el.dataset.accent = 'blue'
    return () => { if (prev) el.dataset.theme = prev; if (acc) el.dataset.accent = acc }
  }, [])
  const [cases, setCases] = useState<any[] | null>(null)
  const [sel, setSel] = useState<string | null>(null)
  const [notif, setNotif] = useState<any>({ unread: 0, items: [] })
  const [bell, setBell] = useState(false)
  const [chatKey, setChatKey] = useState(0)
  const [chatTab, setChatTab] = useState<'bot' | 'human'>('bot')
  const load = async () => {
    const cs = await j<any[]>('/api/portal/cases')
    setCases(cs); setSel(s => s ?? cs[0]?.case_id ?? null)
    setNotif(await j('/api/notifications'))
  }
  useEffect(() => { load() }, [])
  const c = cases?.find(x => x.case_id === sel)
  useEffect(() => { if (!c?.running) return; const t = setInterval(load, 1200); return () => clearInterval(t) }, [c?.running])
  const first = (user.name ?? user.username).split(' ')[0]
  const openReqs = c?.requests.filter((r: any) => r.status === 'open') ?? []
  const hour = new Date().getHours()
  const hello = hour < 12 ? 'Bună dimineața' : hour < 18 ? 'Bună ziua' : 'Bună seara'

  return (
    <div className="min-h-full bg-gradient-to-b from-brand-50/70 via-white to-white">
      <header className="sticky top-0 z-20 border-b border-slate-200/70 bg-white/80 backdrop-blur">
        <div className="mx-auto flex max-w-5xl items-center gap-3 px-5 py-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-500 to-violet-500"><ShieldCheck size={18} className="text-white" /></div>
          <div className="font-bold text-slate-900">CaseGraph <span className="font-normal text-slate-400">/ portalul tău</span></div>
          <div className="relative ml-auto">
            <button onClick={() => { setBell(!bell); if (notif.unread) post('/api/notifications/read').then(load) }} className="relative rounded-full p-2 hover:bg-slate-100">
              <Bell size={18} className="text-slate-600" />
              {notif.unread > 0 && <span className="absolute right-1 top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-rose-500 px-1 text-[10px] font-bold text-white">{notif.unread}</span>}
            </button>
            {bell && (
              <div className="absolute right-0 z-30 mt-2 w-80 rounded-2xl border border-slate-200 bg-white p-2 shadow-xl">
                {notif.items.length === 0 && <div className="p-3 text-sm text-slate-400">Nicio notificare.</div>}
                {notif.items.map((n: any) => <div key={n.id} className="rounded-xl p-2.5 text-[13px] text-slate-700 hover:bg-slate-50">{n.text}<div className="mt-0.5 text-[11px] text-slate-400">{n.created_at.slice(0, 16).replace('T', ' ')}</div></div>)}
              </div>)}
          </div>
          <div className="hidden text-right text-[12.5px] sm:block"><div className="font-semibold text-slate-800">{user.name}</div><div className="text-slate-400">cont personal</div></div>
          <button onClick={onLogout} title="Ieșire" className="rounded-lg p-2 text-slate-500 hover:bg-slate-100"><LogOut size={16} /></button>
        </div>
      </header>

      <main className="mx-auto max-w-5xl space-y-6 px-5 py-8 pb-32">
        <div className="flex flex-wrap items-end gap-3">
          <div><h1 className="text-3xl font-bold tracking-tight text-slate-900">{hello}, {first}!</h1>
            <p className="mt-1 text-slate-500">Aici vezi cum merge dosarul tău și ce mai e de făcut. Te ajutăm la fiecare pas.</p></div>
          {cases && cases.length > 1 && <div className="ml-auto flex gap-2">{cases.map(x => <button key={x.case_id} onClick={() => setSel(x.case_id)} className={`rounded-full px-3 py-1 text-sm ${sel === x.case_id ? 'bg-ink-900 text-white' : 'bg-white ring-1 ring-slate-200'}`}>{x.case_id}</button>)}</div>}
        </div>

        {cases && cases.length === 0 && <div className="rounded-3xl border border-slate-200 bg-white p-10 text-center text-slate-500">Nu ai niciun dosar deschis.</div>}

        {c && <>
          <section className={`relative overflow-hidden rounded-[28px] p-7 text-white shadow-xl ${c.done ? 'bg-gradient-to-br from-emerald-500 to-teal-700' : openReqs.length ? 'bg-gradient-to-br from-amber-500 to-orange-600' : 'bg-gradient-to-br from-brand-500 to-violet-700'}`}>
            {c.done && <Confetti />}
            <div className="relative flex flex-wrap items-center gap-6">
              <Ring pct={c.progress_pct} running={c.running} />
              <div className="min-w-[240px] flex-1">
                <div className="inline-flex items-center gap-2 rounded-full bg-white/20 px-3 py-1 text-[11px] font-semibold uppercase tracking-wider">
                  {c.running ? <Loader2 size={12} className="animate-spin" /> : c.done ? <PartyPopper size={12} /> : <Sparkles size={12} />} {STEPS[c.stage - 1]}</div>
                <h2 className="mt-3 text-[28px] font-semibold leading-tight">{c.done ? 'Gata! Documentele tale sunt în regulă.' : c.headline}</h2>
                <p className="mt-1.5 max-w-xl text-white/85">{c.text}</p>
                {openReqs.length > 0 && <a href="#todo" className="mt-4 inline-flex items-center gap-2 rounded-xl bg-white px-4 py-2 text-sm font-semibold text-orange-700 shadow"><Upload size={15} /> Trimite {openReqs.length === 1 ? 'documentul' : `cele ${openReqs.length} documente`}</a>}
              </div>
              {c.analyst && (
                <div className="rounded-2xl bg-white/15 p-4 backdrop-blur">
                  <div className="text-[11px] uppercase tracking-wider text-white/70">Analistul tău</div>
                  <div className="mt-2 flex items-center gap-3"><div className="flex h-10 w-10 items-center justify-center rounded-full bg-white text-sm font-bold text-brand-700">{c.analyst.name.split(' ').map((w: string) => w[0]).join('').slice(0, 2)}</div>
                    <div><div className="font-semibold">{c.analyst.name}</div><button onClick={() => { setChatTab('human'); setChatKey(k => k + 1) }} className="text-[12px] text-white/85 underline">Scrie-i un mesaj</button></div></div>
                </div>)}
            </div>
          </section>

          <div className="grid grid-cols-4 gap-2">
            {STEPS.map((s, i) => {
              const done = i + 1 < c.stage || (i + 1 === c.stage && c.done)
              return (
                <div key={s} className="flex flex-col items-center gap-1.5 text-center">
                  <div className={`flex h-9 w-9 items-center justify-center rounded-full text-[13px] font-bold transition ${done ? 'bg-emerald-500 text-white' : i + 1 === c.stage ? 'bg-brand-500 text-white ring-4 ring-brand-100' : 'bg-slate-200 text-slate-500'}`}>{done ? <Check size={16} /> : i + 1}</div>
                  <span className={`text-[12px] ${i + 1 <= c.stage ? 'font-medium text-slate-800' : 'text-slate-400'}`}>{s}</span>
                </div>)
            })}
          </div>

          {c.progress && c.progress.open_after < c.progress.open_before && (
            <div className="flex items-center gap-4 rounded-2xl border border-emerald-200 bg-emerald-50 p-5">
              <CheckCheck className="text-emerald-600" />
              <div className="flex-1 text-[14px] text-emerald-900"><b>Mulțumim! Documentele tale au lămurit {c.progress.open_before - c.progress.open_after} {c.progress.open_before - c.progress.open_after === 1 ? 'întrebare' : 'întrebări'}.</b></div>
              <div className="text-2xl font-bold tabular text-emerald-700">{c.progress.open_before} → {c.progress.open_after}</div>
            </div>)}

          <div className="grid gap-6 md:grid-cols-[1fr_300px]">
            <section id="todo" className="space-y-4">
              <h3 className="text-lg font-semibold text-slate-900">Ce ai de făcut</h3>
              {openReqs.length === 0 && <div className="rounded-2xl border border-slate-200 bg-white p-6 text-slate-600"><CheckCheck className="mb-2 text-emerald-500" />Nu ai nimic de trimis acum. Te anunțăm aici și prin notificare dacă mai e nevoie de ceva.</div>}
              {openReqs.map((r: any, i: number) => <RequestCard key={r.req_id} n={i + 1} caseId={c.case_id} req={r} onDone={load} />)}

              <h3 className="pt-2 text-lg font-semibold text-slate-900">Ce s-a întâmplat până acum</h3>
              <div className="rounded-2xl border border-slate-200 bg-white p-5">
                <ol className="relative space-y-4 border-l-2 border-slate-100 pl-5">
                  {c.timeline.map((t: any, i: number) => (
                    <li key={i} className="relative">
                      <span className={`absolute -left-[27px] top-1 h-3 w-3 rounded-full ${i === c.timeline.length - 1 ? 'bg-brand-500 ring-4 ring-brand-100' : 'bg-emerald-400'}`} />
                      <div className="text-[13.5px] text-slate-800">{t.text}</div>
                      <div className="text-[11.5px] text-slate-400">{new Date(t.at).toLocaleString('en-GB', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })}</div>
                    </li>))}
                </ol>
              </div>

              <LoanSimulator />

              <h3 className="pt-2 text-lg font-semibold text-slate-900">Întrebări frecvente</h3>
              <div className="divide-y divide-slate-100 rounded-2xl border border-slate-200 bg-white">
                {FAQ.map(([q, a]) => <details key={q} className="group p-4"><summary className="flex cursor-pointer list-none items-center gap-2 text-[14px] font-medium text-slate-800"><HelpCircle size={16} className="text-brand-500" />{q}<ChevronDown size={16} className="ml-auto text-slate-400 transition group-open:rotate-180" /></summary><p className="mt-2 pl-6 text-[13.5px] leading-relaxed text-slate-600">{a}</p></details>)}
              </div>
            </section>

            <aside className="space-y-4">
              <div className="rounded-2xl border border-slate-200 bg-white p-5">
                <h3 className="mb-3 font-semibold text-slate-900">Documentele tale</h3>
                {c.documents.map((d: any) => <div key={d.filename} className="flex items-center gap-3 py-1.5 text-[13px]"><div className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-50"><FileText size={15} className="text-emerald-600" /></div><span className="flex-1 text-slate-700">{d.name}</span><Check size={15} className="text-emerald-500" /></div>)}
                {openReqs.map((r: any) => <div key={r.req_id} className="flex items-center gap-3 py-1.5 text-[13px]"><div className="flex h-8 w-8 items-center justify-center rounded-lg bg-amber-50"><Clock size={15} className="text-amber-600" /></div><span className="flex-1 text-slate-700">{r.doc_name ? r.doc_name[0].toUpperCase() + r.doc_name.slice(1) : 'Document cerut'}</span><span className="text-[11px] font-semibold text-amber-600">lipsă</span></div>)}
              </div>
              <div className="rounded-2xl border border-brand-100 bg-brand-50/60 p-5">
                <div className="flex items-center gap-2 font-semibold text-slate-900"><MessageCircle size={16} className="text-brand-500" /> Ai o întrebare?</div>
                <p className="mt-1 text-[13px] text-slate-600">Asistentul îți răspunde imediat, iar analistul tău îți scrie direct în aceeași fereastră.</p>
                <button onClick={() => { setChatTab('bot'); setChatKey(k => k + 1) }} className="mt-3 w-full rounded-xl bg-brand-500 py-2 text-sm font-semibold text-white">Deschide asistentul</button>
              </div>
              <div className="flex items-start gap-2 rounded-2xl bg-slate-50 p-4 text-[12px] leading-relaxed text-slate-500"><ShieldCheck size={16} className="mt-0.5 shrink-0 text-slate-400" />Datele tale sunt protejate și văzute doar de analiștii dosarului. Verificarea automată pregătește dosarul; decizia de credit o ia banca.</div>
            </aside>
          </div>
        </>}
      </main>
      {c && <ClientChat key={`${c.case_id}-${chatKey}`} caseId={c.case_id} onUploaded={load} initialTab={chatTab} autoOpen={chatKey > 0} />}
    </div>
  )
}

function Ring({ pct, running }: { pct: number; running: boolean }) {
  return (
    <div className="relative h-28 w-28 shrink-0">
      <svg viewBox="0 0 36 36" className="h-28 w-28 -rotate-90"><circle cx="18" cy="18" r="15.9" fill="none" stroke="rgba(255,255,255,.25)" strokeWidth="3.2" />
        <circle cx="18" cy="18" r="15.9" fill="none" stroke="white" strokeWidth="3.2" strokeDasharray={`${pct} 100`} strokeLinecap="round" style={{ transition: 'stroke-dasharray 1s ease' }} /></svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">{running ? <Loader2 className="animate-spin" /> : <div className="text-2xl font-bold">{pct}%</div>}<div className="text-[10px] uppercase tracking-wider text-white/80">gata</div></div>
    </div>
  )
}

function RequestCard({ n, caseId, req, onDone }: { n: number; caseId: string; req: any; onDone: () => void }) {
  const input = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [drag, setDrag] = useState(false)
  const [guide, setGuide] = useState(true)
  const send = async () => {
    if (!file) return
    setBusy(true); setErr(null)
    const fd = new FormData(); fd.append('file', file); fd.append('req_id', req.req_id)
    try { await post(`/api/portal/cases/${caseId}/upload`, fd); onDone() } catch (e: any) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <div className="overflow-hidden rounded-3xl border-2 border-amber-200 bg-white shadow-sm">
      <div className="flex items-center gap-3 bg-amber-50 px-5 py-3">
        <div className="flex h-8 w-8 items-center justify-center rounded-full bg-amber-500 text-sm font-bold text-white">{n}</div>
        <div className="flex-1"><div className="font-semibold text-slate-900">Trimite {req.doc_name ?? 'documentul cerut'}</div><div className="text-[11.5px] text-amber-700">cerut pe {new Date(req.created_at).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' })}</div></div>
      </div>
      <div className="p-5">
        <p className="text-[14px] text-slate-700">{req.message}</p>
        {req.how && <>
          <button onClick={() => setGuide(!guide)} className="mt-3 inline-flex items-center gap-1 text-[13px] font-medium text-brand-600"><Landmark size={14} /> Cum îl obții {guide ? '▴' : '▾'}</button>
          {guide && <ol className="mt-2 space-y-1.5">{req.how.map((s: string, i: number) => <li key={i} className="flex gap-2 text-[13px] text-slate-600"><span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-brand-50 text-[11px] font-bold text-brand-600">{i + 1}</span>{s}</li>)}</ol>}
          {guide && req.tip && <div className="mt-2 rounded-xl bg-sky-50 px-3 py-2 text-[12.5px] text-sky-900">💡 {req.tip}</div>}
        </>}
        <div onClick={() => input.current?.click()} onDragOver={e => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
          onDrop={e => { e.preventDefault(); setDrag(false); setFile(e.dataTransfer.files[0] ?? null) }}
          className={`mt-4 flex cursor-pointer flex-col items-center rounded-2xl border-2 border-dashed p-6 text-center transition ${drag ? 'border-brand-400 bg-brand-50' : file ? 'border-emerald-300 bg-emerald-50' : 'border-slate-200 hover:bg-slate-50'}`}>
          {file ? <><FileText size={24} className="mb-1 text-emerald-600" /><span className="font-medium text-slate-800">{file.name}</span><span className="text-[12px] text-slate-500">{(file.size / 1024).toFixed(0)} KB · apasă ca să alegi alt fișier</span></>
            : <><Upload size={24} className="mb-1 text-slate-400" /><span className="text-[14px] font-medium text-slate-700">Trage PDF-ul aici sau apasă ca să-l alegi</span><span className="text-[12px] text-slate-400">PDF, maximum 15 MB</span></>}
          <input ref={input} type="file" accept="application/pdf" className="hidden" onChange={e => setFile(e.target.files?.[0] ?? null)} />
        </div>
        {err && <div className="mt-2 rounded-xl bg-rose-50 p-2.5 text-sm text-rose-700">{err}</div>}
        <button onClick={send} disabled={!file || busy} className="mt-4 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-ink-900 py-3 text-sm font-semibold text-white transition hover:bg-ink-800 disabled:opacity-40">
          {busy ? <Loader2 size={16} className="animate-spin" /> : <Upload size={16} />} {busy ? 'Se trimite…' : 'Trimite documentul'}</button>
      </div>
    </div>
  )
}

function LoanSimulator() {
  const [amount, setAmount] = useState(50000)
  const [years, setYears] = useState(5)
  const [rate, setRate] = useState(9.5)
  const r = rate / 100 / 12, n = years * 12
  const rata = r ? amount * r / (1 - Math.pow(1 + r, -n)) : amount / n
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5">
      <div className="flex items-center gap-2 font-semibold text-slate-900"><Calculator size={16} className="text-brand-500" /> Calculează-ți rata</div>
      <div className="mt-4 space-y-4">
        <Slider label="Suma" value={amount} min={5000} max={300000} step={1000} fmt={v => `${v.toLocaleString('en-GB')} lei`} onChange={setAmount} />
        <Slider label="Perioada" value={years} min={1} max={30} step={1} fmt={v => `${v} ${v === 1 ? 'an' : 'ani'}`} onChange={setYears} />
        <Slider label="Dobânda anuală" value={rate} min={3} max={20} step={0.1} fmt={v => `${v.toFixed(1)}%`} onChange={setRate} />
      </div>
      <div className="mt-4 flex items-end justify-between rounded-2xl bg-gradient-to-r from-brand-50 to-violet-50 p-4">
        <div><div className="text-[12px] text-slate-500">Rata lunară estimată</div><div className="text-3xl font-bold tabular text-brand-700">{Math.round(rata).toLocaleString('en-GB')} lei</div></div>
        <div className="text-right text-[12px] text-slate-500">total de rambursat<br /><b className="text-slate-700">{Math.round(rata * n).toLocaleString('en-GB')} lei</b></div>
      </div>
      <p className="mt-2 text-[11px] text-slate-400">Calcul orientativ, cu dobândă fixă și fără comisioane. Nu reprezintă o ofertă.</p>
    </div>
  )
}

function Slider({ label, value, min, max, step, fmt, onChange }: { label: string; value: number; min: number; max: number; step: number; fmt: (v: number) => string; onChange: (v: number) => void }) {
  return (
    <label className="block">
      <div className="flex justify-between text-[13px]"><span className="text-slate-600">{label}</span><b className="tabular text-slate-900">{fmt(value)}</b></div>
      <input type="range" min={min} max={max} step={step} value={value} onChange={e => onChange(Number(e.target.value))} className="mt-1 w-full accent-brand-500" />
    </label>
  )
}

function Confetti() {
  const colors = ['#fde047', '#f472b6', '#60a5fa', '#34d399', '#ffffff', '#c084fc']
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden">
      {Array.from({ length: 36 }).map((_, i) => (
        <span key={i} className="absolute block h-2.5 w-1.5 rounded-sm" style={{
          left: `${(i * 37) % 100}%`, top: '-10px', background: colors[i % colors.length],
          animation: `confetti ${2.2 + (i % 5) * 0.35}s ${(i % 7) * 0.25}s ease-in infinite`, transform: `rotate(${i * 31}deg)`,
        }} />))}
    </div>
  )
}
