import { useEffect, useRef, useState } from 'react'
import { ArrowRight, CheckCircle2, Clock, FileArchive, FileText, Layers, Loader2, Sparkles, Upload, UserRound, Wand2 } from 'lucide-react'
import { j } from '../http'
import { RoutingBadge } from '../ui'
import { toast } from '../toast'

const TYPE_TONE: Record<string, string> = {
  id_record: 'bg-sky-50 text-sky-700 ring-sky-200', employment_contract: 'bg-violet-50 text-violet-700 ring-violet-200',
  salary_certificate: 'bg-emerald-50 text-emerald-700 ring-emerald-200', payslip: 'bg-amber-50 text-amber-800 ring-amber-200',
  bank_statement: 'bg-rose-50 text-rose-700 ring-rose-200', unknown: 'bg-slate-100 text-slate-600 ring-slate-200',
}

async function postForm(url: string, fd: FormData) {
  const csrf = document.cookie.split('; ').find(c => c.startsWith('cg_csrf='))?.slice(8)
  const r = await fetch(url, { method: 'POST', body: fd, headers: csrf ? { 'X-CSRF-Token': decodeURIComponent(csrf) } : {} })
  const d = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(d.detail ?? `eroare ${r.status}`)
  return d
}

// A mixed pile in, ready-to-work cases out: the morning back-office job, done by the agents.
export default function PileView({ onOpen }: { onOpen: (id: string) => void }) {
  const [files, setFiles] = useState<File[]>([])
  const [names, setNames] = useState<string[]>([])
  const [stage, setStage] = useState<'idle' | 'reading' | 'sorted' | 'filing' | 'done'>('idle')
  const [rep, setRep] = useState<any>(null)
  const [cases, setCases] = useState<any[] | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [drag, setDrag] = useState(false)
  const [minsPerCase, setMins] = useState<number | null>(null)
  const [t0, setT0] = useState(0)
  const input = useRef<HTMLInputElement>(null)
  useEffect(() => { j('/api/efficiency').then((d: any) => setMins(d.cases ? d.tasks.reduce((s: number, t: any) => s + t.auto * t.minutes, 0) / d.cases : null)).catch(() => null) }, [])

  const sort = async (fs: File[]) => {
    setErr(null); setCases(null); setRep(null); setFiles(fs); setStage('reading'); setT0(performance.now())
    // show the pile's file names right away (zip contents come back from the server)
    const isZip = fs.length === 1 && fs[0].name.toLowerCase().endsWith('.zip')
    setNames(isZip ? [] : fs.map(f => f.name))
    const fd = new FormData(); fs.forEach(f => fd.append('files', f))
    try {
      const d = await postForm('/api/intake/pile', fd)
      if (isZip) setNames(d.groups.flatMap((g: any) => g.documents.map((x: any) => x.file)).concat(d.loose.map((x: any) => x.file)))
      await new Promise(r => setTimeout(r, 650))                 // let the pile be seen before it sorts
      setRep(d); setStage('sorted')
    } catch (e: any) { setErr(e.message); setStage('idle') }
  }
  const demo = async () => {
    const b = await fetch('/api/intake/pile/demo.zip').then(r => r.blob())
    sort([new File([b], 'teanc_demo_30_documente.zip', { type: 'application/zip' })])
  }
  const file = async () => {
    setStage('filing'); setT0(performance.now())
    const fd = new FormData(); files.forEach(f => fd.append('files', f)); fd.append('apply', 'true')
    try {
      const d = await postForm('/api/intake/pile', fd)
      setCases(d.cases); setStage('done'); toast(`${d.cases.length} dosare create și analizate`)
    } catch (e: any) { setErr(e.message); setStage('sorted') }
  }
  const secs = rep ? (rep.read_ms / 1000).toLocaleString('en-GB', { maximumFractionDigits: 1 }) : ''

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-8">
      <div className="flex flex-wrap items-end gap-4">
        <div>
          <h1 className="text-[24px] font-semibold tracking-tight text-slate-900">Teanc de documente</h1>
          <p className="mt-1 max-w-3xl text-sm text-slate-500">Arhiva de dimineață, cu documente amestecate de la mai mulți clienți. Agenții citesc fiecare fișier, îl recunosc, îl pun la clientul lui după CNP, IBAN sau nume și creează dosarele gata analizate. Nimic nu e ghicit: fișierele fără legătură clară rămân deoparte.</p>
        </div>
        {stage !== 'idle' && <button onClick={() => { setStage('idle'); setRep(null); setCases(null); setFiles([]); setNames([]) }} className="ml-auto rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 hover:bg-slate-50">Alt teanc</button>}
      </div>
      {err && <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{err}</div>}

      {stage === 'idle' && (
        <div className="grid gap-4 lg:grid-cols-[1.5fr_1fr]">
          <div onClick={() => input.current?.click()} onDragOver={e => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
            onDrop={e => { e.preventDefault(); setDrag(false); sort(Array.from(e.dataTransfer.files)) }}
            className={`flex cursor-pointer flex-col items-center justify-center gap-3 rounded-2xl border-2 border-dashed p-12 text-center transition ${drag ? 'border-brand-400 bg-brand-50' : 'border-slate-300 bg-white hover:border-slate-400'}`}>
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-brand-50 text-brand-600"><FileArchive size={26} /></div>
            <div className="text-[16px] font-semibold text-slate-900">Trage aici arhiva ZIP sau toate PDF-urile odată</div>
            <div className="text-[13px] text-slate-500">până la 120 de fișiere, de la oricâți clienți, în orice ordine și cu orice nume</div>
            <input ref={input} type="file" multiple accept=".zip,application/zip,application/pdf" className="hidden" onChange={e => { if (e.target.files?.length) sort(Array.from(e.target.files)); e.target.value = '' }} />
          </div>
          <div className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-6">
            <div>
              <div className="flex items-center gap-2 text-[13px] font-semibold text-slate-900"><Sparkles size={15} className="text-brand-600" /> Încearcă pe un teanc demo</div>
              <p className="mt-2 text-[13px] leading-relaxed text-slate-500">30 de documente fictive de la 6 solicitanți, amestecate și redenumite ca la un scaner („scan_…_017.pdf”). Printre ele: o adeverință editată sub o casetă albă și un dosar cu date care nu se potrivesc.</p>
            </div>
            <button onClick={demo} className="mt-5 inline-flex items-center justify-center gap-2 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700"><Wand2 size={16} /> Sortează teancul demo</button>
          </div>
        </div>)}

      {stage === 'reading' && (
        <div className="rounded-2xl border border-slate-200 bg-white p-6">
          <div className="flex items-center gap-2 text-[14px] font-semibold text-slate-900"><Loader2 size={16} className="animate-spin text-brand-600" /> Agenții citesc teancul…</div>
          <div className="mt-5 flex flex-wrap gap-2">
            {(names.length ? names : Array.from({ length: 30 }, (_, i) => `document ${i + 1}`)).map((n, i) => (
              <div key={i} className="pile-chip flex items-center gap-1.5 rounded-md border border-slate-200 bg-slate-50 px-2 py-1 text-[11.5px] text-slate-500" style={{ animationDelay: `${i * 25}ms` }}>
                <FileText size={12} />{n}</div>))}
          </div>
        </div>)}

      {rep && (stage === 'sorted' || stage === 'filing' || stage === 'done') && <>
        <div className="grid gap-3 sm:grid-cols-4">
          {[[Layers, `${rep.files}`, 'fișiere în teanc'], [UserRound, `${rep.groups.length}`, 'solicitanți găsiți'], [Clock, `${secs} s`, 'pentru citire și sortare'],
            [CheckCircle2, minsPerCase ? `~${Math.round(minsPerCase * rep.groups.length / 60 * 10) / 10} h` : '–', 'muncă manuală evitată']].map(([Icon, v, l]: any) => (
            <div key={l} className="kpi-card rounded-xl border border-slate-200 bg-white p-4">
              <div className="flex items-center gap-2 text-[12px] font-medium text-slate-500"><Icon size={15} className="text-brand-600" />{l}</div>
              <div className="mt-2 text-[26px] font-semibold leading-none tabular text-slate-900">{v}</div>
            </div>))}
        </div>

        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {rep.groups.map((g: any, gi: number) => {
            const c = cases?.[gi]
            return (
              <div key={gi} className="pile-group rounded-2xl border border-slate-200 bg-white p-4" style={{ animationDelay: `${gi * 90}ms` }}>
                <div className="flex items-start gap-3">
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-brand-500 to-brand-700 text-[12px] font-semibold text-white">{g.applicant.split(' ').map((w: string) => w[0]).join('').slice(0, 2)}</div>
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-[14px] font-semibold text-slate-900">{g.applicant}</div>
                    <div className="text-[11.5px] text-slate-500">{g.documents.length} documente · legate prin {g.linked_by}{g.cnp_masked ? ` · CNP ${g.cnp_masked}` : ''}</div>
                  </div>
                </div>
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {g.documents.map((d: any, di: number) => (
                    <span key={di} title={d.file} className={`pile-chip inline-flex items-center rounded-md px-2 py-0.5 text-[11.5px] font-medium ring-1 ring-inset ${TYPE_TONE[d.type] ?? TYPE_TONE.unknown}`} style={{ animationDelay: `${gi * 90 + di * 45 + 150}ms` }}>{d.type_ro}</span>))}
                </div>
                {(g.missing.length > 0 || g.duplicates.length > 0 || g.conflict) && (
                  <div className="mt-2.5 space-y-1 text-[12px]">
                    {g.missing.length > 0 && <div className="text-amber-700">Lipsește: {g.missing.join(', ')}</div>}
                    {g.duplicates.length > 0 && <div className="text-slate-500">Duplicat: {g.duplicates.join(', ')}</div>}
                    {g.conflict && <div className="text-rose-700">Două CNP-uri valide în același grup: verifică manual</div>}
                  </div>)}
                <div className="mt-3 flex items-center gap-2 border-t border-slate-100 pt-3 text-[12px] text-slate-500">
                  {!c && <span>data dosarului: {g.case_date.split('-').reverse().join('.')}</span>}
                  {c && <>
                    <RoutingBadge r={c.routing} />
                    <span className="truncate">{c.open ? `${c.open} întrebări deschise` : 'fără întrebări deschise'}{c.requests ? ` · ${c.requests} cereri către client` : ''}{c.forensics === 'high' ? ' · document editat' : ''}</span>
                    <button onClick={() => onOpen(c.case_id)} className="ml-auto inline-flex items-center gap-1 font-medium text-brand-600 hover:underline">{c.case_id} <ArrowRight size={13} /></button>
                  </>}
                </div>
              </div>)
          })}
        </div>
        {rep.loose.length > 0 && <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-[13px] text-amber-900"><b>{rep.loose.length} fișiere fără legătură clară</b> (fără CNP, IBAN sau nume): {rep.loose.map((x: any) => x.file).join(', ')}. Rămân pentru analist.</div>}

        <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-slate-200 bg-white p-5">
          {stage === 'done'
            ? <><CheckCircle2 size={22} className="text-emerald-600" /><div><div className="text-[14px] font-semibold text-slate-900">{cases?.length} dosare create, anonimizate, analizate și puse în coadă în {((performance.now() - t0) / 1000).toLocaleString('en-GB', { maximumFractionDigits: 1 })} s</div>
                <div className="text-[12.5px] text-slate-500">Cererile către clienți sunt scrise, documentele editate sunt semnalate, iar analistul primește doar ce cere judecată.</div></div>
                <a href="#/queue" className="ml-auto inline-flex items-center gap-1.5 rounded-lg bg-ink-900 px-4 py-2 text-sm font-semibold text-white">Vezi coada de lucru <ArrowRight size={15} /></a></>
            : <><div className="text-[13.5px] text-slate-700"><b className="text-slate-900">{rep.groups.length} dosare</b> pregătite din {rep.files} fișiere. La creare, documentele se anonimizează, se analizează și se repartizează.</div>
                <button onClick={file} disabled={stage === 'filing'} className="ml-auto inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60">
                  {stage === 'filing' ? <Loader2 size={16} className="animate-spin" /> : <Upload size={16} />} {stage === 'filing' ? 'Se creează dosarele…' : `Creează și analizează cele ${rep.groups.length} dosare`}</button></>}
        </div>
      </>}
    </div>
  )
}
