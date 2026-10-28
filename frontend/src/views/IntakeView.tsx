import { useEffect, useRef, useState } from 'react'
import { AlertTriangle, Check, CheckCircle2, FileText, FolderOpen, Loader2, Plus, ScanLine, ShieldAlert, Sparkles, Trash2, Upload, X } from 'lucide-react'
import { j, post } from '../http'

const REQUIRED = ['Fișa de identificare', 'Contractul de muncă', 'Adeverința de venit', 'Fluturașul de salariu', 'Extrasul de cont']
const STEPS = ['Încărcare', 'Anonimizare', 'Analiză', 'Criminalistică', 'Cereri și asignare']
const ROUTE: Record<string, [string, string]> = {
  clear: ['Fără probleme deschise', 'text-emerald-700 bg-emerald-50'], request_evidence: ['Cere documente', 'text-amber-800 bg-amber-50'],
  human_review: ['Revizuire umană', 'text-rose-700 bg-rose-50'],
}

export default function IntakeView({ onOpen }: { onOpen: (id: string) => void }) {
  const [files, setFiles] = useState<File[]>([])
  const [rep, setRep] = useState<any>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [drag, setDrag] = useState(false)
  const [samples, setSamples] = useState<any[]>([])
  const [clients, setClients] = useState<any[]>([])
  const [isAdmin, setIsAdmin] = useState(false)
  useEffect(() => { fetch('/api/auth/me').then(r => r.ok ? r.json() : null).then(u => setIsAdmin(!u || u.role === 'admin' || u.auth === false)).catch(() => null) }, [])
  const [meta, setMeta] = useState({ description: '', date: new Date().toISOString().slice(0, 10), client: '', anon: true, mine: true, ask: true })
  const [run, setRun] = useState<{ step: number; case_id?: string; result?: any; notes: string[] } | null>(null)
  const input = useRef<HTMLInputElement>(null)
  useEffect(() => { j('/api/intake/samples').then(setSamples).catch(() => {}); j('/api/clients').then(setClients).catch(() => {}) }, [])

  const analyse = async (fs: File[]) => {
    const pdfs = fs.filter(f => f.name.toLowerCase().endsWith('.pdf'))
    setFiles(pdfs); setRun(null); setErr(null)
    if (!pdfs.length) { setRep(null); return }
    setBusy('Citesc documentele…')
    const fd = new FormData(); pdfs.forEach(f => fd.append('files', f))
    try { setRep(await post('/api/intake/preview', fd)) } catch (e: any) { setErr(e.message) } finally { setBusy(null) }
  }
  const add = (fs: File[]) => {                         // add to the set, the same name replaces the old file
    const names = new Set(fs.map(f => f.name))
    analyse([...files.filter(f => !names.has(f.name)), ...fs])
  }
  const remove = (name: string) => analyse(files.filter(f => f.name !== name))
  const loadSample = async (s: any) => {
    setBusy('Încarc setul de exemplu…')
    const fs = await Promise.all(s.files.map(async (n: string) => new File([await (await fetch(`/api/intake/samples/${s.key}/${n}`)).blob()], n, { type: 'application/pdf' })))
    setMeta(m => ({ ...m, description: s.label }))
    analyse(fs)
  }

  const create = async () => {
    setErr(null)
    const notes: string[] = []
    setRun({ step: 0, notes })
    const fd = new FormData()
    files.forEach(f => fd.append('files', f))
    fd.append('anonymize', String(meta.anon)); fd.append('case_date', meta.date)
    if (meta.description) fd.append('description', meta.description)
    if (meta.client) fd.append('client', meta.client)
    try {
      setRun({ step: meta.anon ? 1 : 2, notes })
      const created = await post('/api/cases', fd)
      const id = created.case_id
      const repl = created.anonymization?.replaced
      if (repl) notes.push(`${Object.values(repl).reduce((a: number, b: any) => a + b, 0)} date personale înlocuite cu pseudonime`)
      if (created.anonymization?.client) notes.push(`legat de contul de client ${created.anonymization.client}`)
      setRun({ step: 2, case_id: id, notes })
      const res = (await post(`/api/cases/${id}/investigate`, { system: 'B3', use_llm: false })).result
      setRun({ step: 3, case_id: id, result: res, notes })
      const fo = res.report?.forensics
      if (fo?.level === 'high') notes.push('document editat după emitere: dosarul merge la analist')
      setRun({ step: 4, case_id: id, result: res, notes })
      if (meta.mine && res.routing !== 'clear') { await post('/api/queue/claim', { case_id: id }).catch(() => null); notes.push('asignat ție') }
      const ask = res.actions.find((a: any) => a.customer_contact)
      if (meta.ask && meta.client && ask) {
        await post(`/api/cases/${id}/requests`, { kind: ask.kind, message: ask.question_ro, rule_ids: ask.rule_id.split(',') })
        notes.push('cererea a ajuns în portalul clientului')
      }
      setRun({ step: 5, case_id: id, result: res, notes: [...notes] })
    } catch (e: any) { setErr(e.message); setRun(null) }
  }
  const present = new Set(rep?.present ?? [])

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-8">
      <div className="flex flex-wrap items-end gap-4">
        <div>
          <h1 className="text-[24px] font-semibold tracking-tight text-slate-900">Verificare la primire</h1>
          <p className="mt-1 max-w-3xl text-sm text-slate-500">Trage aici PDF-urile primite de la client. Înainte să creezi dosarul vezi ce document e fiecare, ce lipsește, dacă identitatea se potrivește și dacă vreun fișier pare editat. La acest pas fișierele se citesc temporar și nu se salvează.</p>
        </div>
        {samples.length > 0 && (
          <div className="ml-auto flex flex-wrap items-center gap-2 text-[12.5px]">
            <span className="text-slate-400">Exemple:</span>
            {samples.map(s => <button key={s.key} onClick={() => loadSample(s)} className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-white px-3 py-1 hover:bg-slate-50"><FolderOpen size={13} />{s.label}</button>)}
          </div>)}
      </div>

      <div onClick={() => input.current?.click()} onDragOver={e => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
        onDrop={e => { e.preventDefault(); setDrag(false); add(Array.from(e.dataTransfer.files)) }}
        className={`flex cursor-pointer items-center justify-center gap-4 rounded-3xl border-2 border-dashed p-7 text-center transition ${drag ? 'border-brand-400 bg-brand-50' : 'border-slate-300 bg-white hover:bg-slate-50'}`}>
        {busy ? <Loader2 size={30} className="animate-spin text-brand-500" /> : files.length ? <Plus size={30} className="text-slate-400" /> : <Upload size={30} className="text-slate-400" />}
        <div className="text-left">
          <div className="text-base font-semibold text-slate-800">{busy ?? (files.length ? `${files.length} fișiere în dosar · trage altele ca să le adaugi` : 'Trage PDF-urile aici sau apasă ca să le alegi')}</div>
          <div className="text-[12.5px] text-slate-500">până la 20 de fișiere, 15 MB fiecare; scanările sunt citite cu OCR local</div>
        </div>
        <input ref={input} type="file" multiple accept="application/pdf" className="hidden" onChange={e => { add(Array.from(e.target.files ?? [])); e.target.value = '' }} />
      </div>
      {err && <div className="rounded-xl bg-rose-50 p-3 text-sm text-rose-700">{err}</div>}

      {!files.length && !run && !busy && (
        <div className="grid gap-3 md:grid-cols-3">
          {[[ScanLine, '1 · Recunoaștere', 'Fiecare PDF e clasificat (adeverință, fluturaș, extras…) și citit, inclusiv scanările, cu pagina și poziția fiecărei valori.'],
            [ShieldAlert, '2 · Verificare înainte de creare', 'Vezi pe loc ce lipsește, dacă identitatea se potrivește între documente și dacă vreun fișier pare editat.'],
            [Sparkles, '3 · Dosar gata de lucru', 'Creezi dosarul cu un clic: se anonimizează, se analizează, se scriu cererile către client și se repartizează unui analist.']].map(([Icon, t, d]: any) => (
            <div key={t} className="rounded-2xl border border-slate-200 bg-white p-4">
              <Icon size={18} className="text-brand-600" />
              <div className="mt-2 text-[13.5px] font-semibold text-slate-900">{t}</div>
              <div className="mt-1 text-[12.5px] leading-relaxed text-slate-500">{d}</div>
            </div>))}
          <div className="text-[12px] text-slate-400 md:col-span-3">Documentele obligatorii pentru un dosar de credit: {REQUIRED.join(', ')}. Încearcă unul dintre exemplele de mai sus dacă nu ai fișiere la îndemână.</div>
        </div>)}

      {run && (
        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <div className="grid grid-cols-5 gap-2">
            {STEPS.map((s, i) => (
              <div key={s} className={`flex items-center gap-2 rounded-xl px-3 py-2 text-[12.5px] ${i < run.step ? 'bg-emerald-50 text-emerald-800' : i === run.step ? 'bg-brand-50 font-semibold text-brand-700' : 'bg-slate-50 text-slate-400'}`}>
                {i < run.step ? <Check size={14} /> : i === run.step ? <Loader2 size={14} className="animate-spin" /> : <span className="h-3.5 w-3.5 rounded-full border border-current" />}{s}
              </div>))}
          </div>
          {run.step === 5 && run.result && (
            <div className="pop-in mt-4 flex flex-wrap items-center gap-4">
              <span className={`rounded-full px-3 py-1 text-sm font-semibold ${ROUTE[run.result.routing][1]}`}>{ROUTE[run.result.routing][0]}</span>
              <span className="text-sm text-slate-600">Dosar <b className="font-mono">{run.case_id}</b> · {run.result.findings.filter((f: any) => ['insufficient_evidence', 'contradicted'].includes(f.status)).length} întrebări deschise{run.notes.length ? ' · ' + run.notes.join(' · ') : ''}</span>
              <button onClick={() => onOpen(run.case_id!)} className="ml-auto rounded-xl bg-ink-900 px-4 py-2 text-sm font-semibold text-white">Deschide dosarul</button>
              <button onClick={() => { setFiles([]); setRep(null); setRun(null) }} className="rounded-xl border border-slate-200 px-4 py-2 text-sm">Dosar nou</button>
            </div>)}
        </div>)}

      {rep && !run && <>
        <div className={`flex flex-wrap items-start gap-4 rounded-2xl p-5 ${rep.ready ? 'bg-emerald-50 text-emerald-900' : 'bg-amber-50 text-amber-900'}`}>
          {rep.ready ? <CheckCircle2 size={28} /> : <AlertTriangle size={28} />}
          <div className="min-w-[260px] flex-1">
            <div className="text-lg font-semibold">{rep.ready ? 'Dosarul e complet și coerent' : `${rep.problems.length} lucruri de știut înainte de analiză`}</div>
            {!rep.ready && <ul className="mt-1 space-y-0.5 text-[13px]">{rep.problems.map((p: string, i: number) => <li key={i}>• {p}</li>)}</ul>}
            {rep.ready && <div className="text-[13px] opacity-80">Toate documentele obligatorii sunt prezente, identitatea se potrivește și niciun fișier nu are semne de editare.</div>}
          </div>
          <div className="grid w-full max-w-md grid-cols-2 gap-2 text-[12.5px] text-slate-700">
            <input value={meta.description} onChange={e => setMeta({ ...meta, description: e.target.value })} placeholder="denumire dosar (ex.: Credit nevoi personale)" className="col-span-2 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5" />
            <label className="flex items-center gap-2">Data <input type="date" value={meta.date} onChange={e => setMeta({ ...meta, date: e.target.value })} className="flex-1 rounded-lg border border-slate-300 bg-white px-2 py-1" /></label>
            <select value={meta.client} onChange={e => setMeta({ ...meta, client: e.target.value })} className="rounded-lg border border-slate-300 bg-white px-2 py-1.5">
              <option value="">fără cont în portal</option>{clients.map(c => <option key={c.username} value={c.username}>{c.name} ({c.username})</option>)}
            </select>
            <label className="flex items-center gap-2" title={isAdmin ? 'Fără anonimizare, dosarul nu va putea fi trimis niciodată la AI-ul extern' : 'Doar administratorul poate încărca un dosar fără anonimizare'}>
              <input type="checkbox" checked={meta.anon} disabled={!isAdmin} onChange={e => setMeta({ ...meta, anon: e.target.checked })} /> anonimizează local{!isAdmin && <span className="text-[11px] text-slate-400">(obligatoriu)</span>}{isAdmin && !meta.anon && <span className="text-[11px] font-medium text-amber-700">· fără AI extern pe acest dosar</span>}</label>
            <label className="flex items-center gap-2"><input type="checkbox" checked={meta.mine} onChange={e => setMeta({ ...meta, mine: e.target.checked })} /> asignează-mi mie</label>
            <label className={`col-span-2 flex items-center gap-2 ${meta.client ? '' : 'opacity-40'}`}><input type="checkbox" disabled={!meta.client} checked={meta.ask} onChange={e => setMeta({ ...meta, ask: e.target.checked })} /> trimite automat clientului cererea pentru documentele lipsă</label>
            <button onClick={create} disabled={!!busy} className="col-span-2 inline-flex items-center justify-center gap-2 rounded-xl bg-ink-900 px-4 py-2.5 text-sm font-semibold text-white shadow disabled:opacity-50"><Sparkles size={15} /> Creează dosarul și analizează</button>
          </div>
        </div>

        <div className="grid gap-5 lg:grid-cols-[1fr_320px]">
          <div className="grid gap-3 md:grid-cols-2">
            {rep.documents.map((d: any) => (
              <div key={d.file + d.sha256} className={`pop-in flex gap-3 rounded-2xl border bg-white p-3 ${d.forensics === 'high' ? 'border-rose-300' : d.doc_type === 'unknown' || d.duplicate_of ? 'border-amber-300' : 'border-slate-200'}`}>
                <div className="w-20 shrink-0">
                  {d.thumb ? <img src={d.thumb} alt="" className="w-20 rounded border border-slate-200 shadow-sm" /> : <div className="flex h-28 items-center justify-center rounded bg-slate-100"><FileText className="text-slate-400" /></div>}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-start gap-2">
                    <div className="min-w-0 flex-1">
                      <div className="text-[14px] font-semibold text-slate-900">{d.doc_label}</div>
                      <div className="truncate text-[11.5px] text-slate-500">{d.file} · {d.pages ?? '?'} pag. · {d.size_kb} KB</div>
                    </div>
                    {d.forensics === 'high' && <span className="inline-flex items-center gap-1 rounded-full bg-rose-600 px-2 py-0.5 text-[10.5px] font-semibold text-white"><ShieldAlert size={11} /> editat</span>}
                    {d.ocr_pages?.length > 0 && <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-[10.5px] text-slate-600"><ScanLine size={11} /> OCR</span>}
                    <button onClick={() => remove(d.file)} title="Scoate din dosar" className="rounded p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600"><Trash2 size={14} /></button>
                  </div>
                  {d.duplicate_of && <div className="mt-1.5 rounded-lg bg-amber-50 px-2 py-1 text-[12px] text-amber-800">Identic cu {d.duplicate_of}</div>}
                  {d.error && <div className="mt-1.5 text-[12px] text-rose-600">{d.error}</div>}
                  <div className="mt-2 space-y-0.5">
                    {d.fields.slice(0, 6).map((f: any, i: number) => (
                      <div key={i} className="flex items-center gap-2 text-[12px]">
                        <span className="w-28 shrink-0 text-slate-500">{f.label}</span>
                        <span className="flex-1 truncate font-medium text-slate-800">{f.value}{f.currency ? ` ${f.currency}` : ''}</span>
                        {f.valid === true && <Check size={13} className="text-emerald-500" />}
                        {f.valid === false && <X size={13} className="text-rose-500" />}
                      </div>))}
                    {d.transactions > 0 && <div className="text-[12px] text-slate-500">{d.transactions} tranzacții citite</div>}
                  </div>
                  {d.forensic_signals?.length > 0 && <div className="mt-1.5 rounded-lg bg-rose-50 p-1.5 text-[11.5px] text-rose-700">{d.forensic_signals[0]}</div>}
                </div>
              </div>))}
          </div>
          <div className="space-y-4">
            <div className="rounded-2xl border border-slate-200 bg-white p-4">
              <div className="mb-2 flex items-center text-[13px] font-semibold text-slate-800">Documente obligatorii <span className="ml-auto text-[12px] font-normal text-slate-500">{REQUIRED.filter(r => present.has(r)).length}/{REQUIRED.length}</span></div>
              <div className="mb-2 h-1.5 rounded-full bg-slate-100"><div className="h-1.5 rounded-full bg-emerald-500 transition-all" style={{ width: `${REQUIRED.filter(r => present.has(r)).length / REQUIRED.length * 100}%` }} /></div>
              {REQUIRED.map(r => (
                <div key={r} className="flex items-center gap-2 py-1 text-[13px]">
                  {present.has(r) ? <CheckCircle2 size={16} className="text-emerald-500" /> : <X size={16} className="text-rose-500" />}
                  <span className={present.has(r) ? 'text-slate-700' : 'font-medium text-rose-700'}>{r}</span>
                </div>))}
            </div>
            <div className="rounded-2xl border border-slate-200 bg-white p-4">
              <div className="mb-2 text-[13px] font-semibold text-slate-800">Potrivire între documente</div>
              {rep.consistency.map((c: any) => (
                <div key={c.key} className="border-t border-slate-100 py-2 first:border-0">
                  <div className="flex items-center gap-2 text-[13px]">{c.agree ? <CheckCircle2 size={15} className="text-emerald-500" /> : <AlertTriangle size={15} className="text-amber-500" />}<b className="text-slate-700">{c.label}</b></div>
                  {c.values.map((v: any, i: number) => <div key={i} className="ml-6 text-[12px] text-slate-500"><span className="font-medium text-slate-700">{v.value}</span> · {v.files.join(', ')}</div>)}
                </div>))}
            </div>
          </div>
        </div>
      </>}
    </div>
  )
}
