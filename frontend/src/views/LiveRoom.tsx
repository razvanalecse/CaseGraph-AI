import { PageSkeleton } from '../ui'
import { actionRo } from '../actions'
import { useEffect, useRef, useState } from 'react'
import { ArrowLeft, Check, CheckCheck, FileText, Fingerprint, Link2, Loader2, Maximize2, Play, RotateCcw, Send, ShieldCheck, Upload, UserRound } from 'lucide-react'
import { j, post, waitJob, RULE_RO } from '../http'

const STAGES = ['Dosar incomplet', 'Cerere precisă', 'Document primit', 'Reanaliză automată', 'Verificări clarificate']
const OPEN = ['insufficient_evidence', 'contradicted']
const PAUSE = 1400                                     // presentation pause between steps; real timings are shown separately
const sleep = (ms: number) => new Promise(r => setTimeout(r, ms))
const fmt = (v: number) => v.toLocaleString('en-GB', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

export default function LiveRoom({ id, onBack }: { id: string; onBack: () => void }) {
  const [d, setD] = useState<any>(null)
  const [stage, setStage] = useState(0)
  const [running, setRunning] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [packet, setPacket] = useState<'right' | 'left' | null>(null)
  const [view, setView] = useState<'now' | 'before'>('now')
  const [zoom, setZoom] = useState<any>(null)
  const root = useRef<HTMLDivElement>(null)

  const load = async () => { const x = await j(`/api/live/${id}`); setD(x); return x }
  useEffect(() => { load().then(x => setStage(inferStage(x))).catch(e => setErr(e.message)) }, [id])
  useEffect(() => { if (!running) return; const t = setInterval(load, 900); return () => clearInterval(t) }, [running])

  const step = async (fn: () => Promise<any>, next: number, dir?: 'right' | 'left') => {
    setErr(null)
    try {
      if (dir) { setPacket(dir); setTimeout(() => setPacket(null), 1100) }
      const out = await fn(); setStage(next); await load(); return out
    } catch (e: any) { setErr(e.message); throw e }
  }
  const restart = () => step(() => post(`/api/live/${id}/restart`), 1)
  const request = (x = d) => {
    const a = x.result.actions.find((a: any) => a.customer_contact)
    return step(() => post(`/api/cases/${id}/requests`, { kind: a.kind, message: a.question_ro, rule_ids: a.rule_id.split(',') }), 2, 'right')
  }
  const deliver = async (x = d) => {
    const req = x.requests.find((r: any) => r.status === 'open')
    const out = await step(() => post(`/api/live/${id}/simulate-client`, { extra_name: x.extra_documents[0], req_id: req?.req_id }), 3, 'left')
    setStage(4)
    await waitJob(out.job_id)
    setStage(5); await load()
  }
  const guided = async () => {
    setRunning(true)
    try {
      const a = await restart(); await sleep(PAUSE)
      await request(a); await sleep(PAUSE)
      const b = await load(); await deliver(b)
    } catch { /* error shown */ } finally { setRunning(false) }
  }
  const fullscreen = () => root.current?.requestFullscreen?.()

  if (!d) return <PageSkeleton error={err} />
  const r = d.result
  const shown = view === 'before' && d.first ? d.first : r
  const open = shown ? shown.findings.filter((f: any) => OPEN.includes(f.status)) : []
  const r07 = shown?.findings.find((f: any) => f.rule_id === 'R07')
  const net = Number(r07?.rule_result.detail.net ?? 0)
  const txs = (r07?.rule_result.tx_ids ?? []).map((t: string) => shown.transactions.find((x: any) => x.tx_id === t)).filter(Boolean)
  const paid = txs.reduce((s: number, t: any) => s + Number(t.amount), 0)
  const lastRun = d.runs[d.runs.length - 1]
  const reqOpen = d.requests.find((q: any) => q.status === 'open')

  return (
    <div ref={root} className="relative min-h-full overflow-y-auto p-6 text-slate-700">
      
      <div className="relative mx-auto max-w-[1400px] space-y-5">
        <div className="flex flex-wrap items-center gap-3">
          <button onClick={onBack} className="flex items-center gap-1.5 text-[13px] text-slate-500 hover:text-slate-900"><ArrowLeft size={15} /> Dosar</button>
          <div className="text-[12px] font-semibold uppercase tracking-wider text-slate-500">Sesiune cu clientul</div>
          <div className="font-mono text-sm text-slate-500">{id}</div>
          <div className="ml-auto flex gap-2">
            <button onClick={guided} disabled={running || !d.simulatable} className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-brand-500 to-violet-500 px-4 py-2 text-sm font-semibold text-white shadow-sm disabled:opacity-50">
              {running ? <Loader2 size={15} className="animate-spin" /> : <Play size={15} />} Pornește demo-ul ghidat</button>
            <button onClick={() => restart().catch(() => {})} disabled={running} className="rounded-xl border border-slate-200 px-3 py-2 text-sm text-slate-600 hover:bg-slate-100" title="Repornește dosarul demo"><RotateCcw size={15} /></button>
            <button onClick={fullscreen} className="rounded-xl border border-slate-200 px-3 py-2 text-sm text-slate-600 hover:bg-slate-100" title="Ecran complet"><Maximize2 size={15} /></button>
          </div>
        </div>
        {err && <div className="rounded-xl bg-rose-50 p-3 text-sm text-rose-700">{err}</div>}

        <div className="grid grid-cols-5 gap-2">
          {STAGES.map((s, i) => (
            <div key={s} className={`flex items-center gap-2 rounded-xl border px-3 py-2 text-[12.5px] transition ${i + 1 < stage ? 'border-emerald-200 bg-emerald-50 text-emerald-600' : i + 1 === stage ? 'border-brand-300 bg-brand-50 text-brand-800 shadow-sm' : 'border-slate-200 text-slate-500'}`}>
              <span className={`flex h-5 w-5 items-center justify-center rounded-full text-[10px] font-bold ${i + 1 < stage ? 'bg-emerald-500 text-white' : i + 1 === stage ? 'bg-brand-500 text-white' : 'bg-slate-100'}`}>{i + 1 < stage ? <Check size={11} /> : i + 1}</span>{s}
            </div>))}
        </div>

        <div className="grid grid-cols-[1fr_72px_1fr] items-stretch">
          {/* analyst */}
          <div className="rounded-3xl border border-slate-200 bg-white p-6 backdrop-blur">
            <Persona icon={UserRound} name="Analist" sub="perspectiva băncii" tone="from-brand-500 to-violet-500" />
            <div className="mt-5 flex items-center gap-5 rounded-2xl border border-slate-200 bg-slate-50 p-5">
              <div><div className="text-[11px] uppercase tracking-wider text-slate-500">Întrebări deschise</div>
                <div className={`text-[64px] font-bold leading-none tabular ${open.length ? 'text-amber-600' : 'text-emerald-600'}`}>{String(open.length).padStart(2, '0')}</div></div>
              <div className="ml-auto flex h-20 w-20 items-center justify-center rounded-full border border-slate-200">
                {d.job && ['queued', 'running'].includes(d.job.status) ? <Loader2 size={30} className="animate-spin text-brand-600" /> : open.length ? <span className="text-3xl">?</span> : <CheckCheck size={34} className="text-emerald-600" />}
              </div>
            </div>
            <div className="mt-4 space-y-2">
              {(shown?.findings ?? []).filter((f: any) => ['R07', 'R11', 'R05', 'R13'].includes(f.rule_id) || OPEN.includes(f.status)).slice(0, 5).map((f: any) => (
                <div key={f.rule_id} className="flex items-center gap-3 text-[13px]">
                  {OPEN.includes(f.status) ? <span className="h-2 w-2 rounded-full bg-amber-400" /> : <Check size={14} className="text-emerald-600" />}
                  <span className="text-slate-600">{RULE_RO[f.rule_id]}</span>
                  <span className={`ml-auto text-[11.5px] ${OPEN.includes(f.status) ? 'text-amber-600' : 'text-emerald-600'}`}>{OPEN.includes(f.status) ? 'deschisă' : 'verificat'}</span>
                </div>))}
            </div>
            <div className="mt-5 flex gap-2">
              <button onClick={() => request().catch(() => {})} disabled={running || !r || !!reqOpen || !r.actions.some((a: any) => a.customer_contact)} className="inline-flex flex-1 items-center justify-center gap-2 rounded-xl border border-slate-200 py-2.5 text-[13px] hover:bg-slate-100 disabled:opacity-40"><Send size={14} /> Cere documentul</button>
            </div>
            {r?.actions.find((a: any) => a.customer_contact) && <p className="mt-3 rounded-xl bg-slate-50 p-3 text-[12.5px] leading-relaxed text-slate-500">{r.actions.find((a: any) => a.customer_contact).question_ro}</p>}
          </div>

          {/* link */}
          <div className="relative flex items-center justify-center">
            <div className="absolute inset-y-1/2 left-0 right-0 h-px bg-gradient-to-r from-brand-500/50 to-emerald-500/50" />
            <div className="relative flex h-12 w-12 items-center justify-center rounded-full border border-slate-200 bg-white"><ShieldCheck size={20} className="text-brand-600" /></div>
            {packet && <div className={`absolute top-1/2 h-3 w-3 -translate-y-1/2 rounded-full ${packet === 'right' ? 'bg-brand-400 animate-[packetR_1s_ease-in-out]' : 'bg-emerald-400 animate-[packetL_1s_ease-in-out]'} shadow-sm`} />}
          </div>

          {/* client */}
          <div className="rounded-3xl border border-slate-200 bg-white p-6 backdrop-blur">
            <Persona icon={UserRound} name={d.client_user ? `Client (${d.client_user})` : 'Client'} sub="ce vede clientul în portal" tone="from-emerald-500 to-teal-600" />
            <div className="mt-5 rounded-2xl border border-slate-200 bg-slate-50 p-5">
              <div className="text-[11px] uppercase tracking-wider text-slate-500">{['', 'Documente primite', 'Verificare automată', 'Clarificări', 'Revizuire analist'][d.client.stage]}</div>
              <div className="mt-2 text-xl font-semibold text-slate-900">{d.client.headline}</div>
              <div className="mt-1 text-[13px] text-slate-500">{d.client.text}</div>
            </div>
            {reqOpen ? (
              <div className="pop-in mt-4 rounded-2xl border border-amber-200 bg-amber-50 p-4">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-amber-600">Cerere primită</div>
                <div className="mt-1 text-[13px] text-amber-100">{reqOpen.message}</div>
                <button onClick={() => deliver().catch(() => {})} disabled={running || !d.simulatable} className="mt-3 inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-3 py-2 text-[13px] font-semibold text-white disabled:opacity-40"><Upload size={14} /> Clientul trimite {d.extra_documents[0]}</button>
                <div className="mt-2 text-[11px] text-amber-200/60">Simulare demo pe dosar sintetic; în jurnal apare ca simulare.</div>
              </div>
            ) : d.client.progress && d.client.progress.open_after < d.client.progress.open_before ? (
              <div className="pop-in mt-4 flex items-center gap-3 rounded-2xl border border-emerald-200 bg-emerald-50 p-4 text-emerald-800">
                <CheckCheck /> <span className="flex-1 text-[13.5px]">Documentele tale au clarificat dosarul.</span>
                <span className="text-2xl font-bold tabular">{d.client.progress.open_before} → {d.client.progress.open_after}</span>
              </div>
            ) : null}
            <div className="mt-4 space-y-1">
              {d.client.documents.map((x: any) => <div key={x.filename} className="flex items-center gap-2 text-[12.5px] text-slate-500"><FileText size={13} />{x.name}<Check size={12} className="ml-auto text-emerald-600" /></div>)}
            </div>
          </div>
        </div>

        <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_380px]">
          <div className="rounded-3xl border border-slate-200 bg-white p-6">
            <div className="flex items-center">
              <div><div className="text-[12px] font-semibold uppercase tracking-wider text-slate-500">Dovezi, nu presupuneri</div>
                <div className="mt-1 text-lg font-semibold text-slate-900">Salariul de pe fluturaș, regăsit în extras</div></div>
              {d.first && d.runs.length > 1 && (
                <div className="ml-auto flex rounded-xl border border-slate-200 p-0.5 text-[12.5px]">
                  {(['before', 'now'] as const).map(v => <button key={v} onClick={() => setView(v)} className={`rounded-lg px-3 py-1 ${view === v ? 'bg-slate-100 text-slate-900' : 'text-slate-500'}`}>{v === 'before' ? 'Înainte' : 'Acum'}</button>)}
                </div>)}
            </div>
            {r07 ? (
              <div className="mt-5 grid grid-cols-[1fr_40px_1fr_150px] items-center gap-3">
                <Amount label="Net pe fluturaș" value={net} />
                <div className="text-center text-2xl text-slate-500">{Math.abs(net - paid) < 0.01 ? '=' : '≠'}</div>
                <Amount label={`Plăți de la angajator în extras (${txs.length})`} value={paid} />
                <div><div className="text-[11px] uppercase tracking-wider text-slate-500">Diferență</div>
                  <div className={`text-2xl font-bold tabular ${Math.abs(net - paid) < 0.01 ? 'text-emerald-600' : 'text-amber-600'}`}>{fmt(net - paid)}</div></div>
              </div>) : <div className="mt-4 text-sm text-slate-500">Dosarul nu a fost analizat.</div>}
            {txs.length > 0 && (
              <div className="mt-4 flex flex-wrap gap-2">
                {txs.map((t: any) => (
                  <button key={t.tx_id} onClick={() => setZoom(t)} className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-left text-[12.5px] hover:border-brand-400/50">
                    <div className="font-semibold tabular text-slate-900">+{fmt(Number(t.amount))} {t.currency}</div>
                    <div className="text-[11px] text-slate-500">{t.booked_on} · vezi în PDF</div>
                  </button>))}
              </div>)}
            {zoom?.source && (
              <div className="mt-4 rounded-2xl border border-slate-200 bg-white p-2">
                <img alt="fragment din extras" className="mx-auto max-h-56" src={`/api/cases/${id}/documents/${zoom.source.doc_id}/crop.png?page=${zoom.source.page}&x0=${zoom.source.bbox[0]}&y0=${zoom.source.bbox[1]}&x1=${zoom.source.bbox[2]}&y1=${zoom.source.bbox[3]}&pad=40`} />
                <div className="text-center text-[11px] text-slate-500">{zoom.doc_id}.pdf · pagina {zoom.source.page} · amprenta fișierului verificată la afișare</div>
              </div>)}
            <div className="mt-5 grid grid-cols-3 gap-3 border-t border-slate-200 pt-4 text-[12px] text-slate-500">
              <div><div className="uppercase tracking-wider">Procesare reală, ultima analiză</div><div className="mt-1 text-xl font-semibold tabular text-slate-900">{lastRun ? `${Math.round(lastRun.duration_ms)} ms` : '–'}</div></div>
              <div><div className="uppercase tracking-wider">Analize salvate</div><div className="mt-1 text-xl font-semibold tabular text-slate-900">{d.runs.length}</div></div>
              <div><div className="uppercase tracking-wider">Pauze de prezentare</div><div className="mt-1 text-xl font-semibold tabular text-slate-900">{PAUSE / 1000}s / pas</div></div>
            </div>
          </div>

          <div className="rounded-3xl border border-slate-200 bg-white p-5">
            <div className="flex items-center gap-2 text-[12px] font-semibold uppercase tracking-wider text-slate-500"><Fingerprint size={14} /> Jurnal de audit, live</div>
            <div className="mt-3 space-y-1.5">
              {d.audit.length === 0 && <div className="text-[12.5px] text-slate-500">Nicio acțiune încă.</div>}
              {d.audit.map((e: any) => (
                <div key={e.seq} className="pop-in flex items-center gap-2 rounded-lg bg-slate-50 px-2.5 py-1.5 text-[11.5px]">
                  <Link2 size={11} className="text-slate-500" />
                  <span className="tabular text-slate-500">{e.at.slice(11, 19)}</span>
                  <span className="truncate text-slate-700">{e.username === 'system' ? 'sistem' : e.username} · {actionRo(e.action)}</span>
                  <span className="ml-auto font-mono text-[10px] text-slate-500">{e.hash.slice(0, 8)}</span>
                </div>))}
            </div>
            <p className="mt-3 text-[11px] leading-relaxed text-slate-500">Fiecare pas e înlănțuit criptografic de cel anterior. „Clarificat” se referă la verificările automate, nu la o decizie de credit.</p>
          </div>
        </div>
      </div>
    </div>
  )
}

function inferStage(x: any): number {
  if (!x.result) return 0
  if (x.requests.some((r: any) => r.status === 'open')) return 2
  if (x.runs.length > 1 && x.diff && x.diff.open_after < (x.diff.open_before ?? 99)) return 5
  return 1
}

function Persona({ icon: Icon, name, sub, tone }: { icon: any; name: string; sub: string; tone: string }) {
  return (
    <div className="flex items-center gap-3">
      <div className={`flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br ${tone}`}><Icon size={18} className="text-slate-900" /></div>
      <div><div className="font-semibold text-slate-900">{name}</div><div className="text-[11px] uppercase tracking-wider text-slate-500">{sub}</div></div>
    </div>
  )
}

function Amount({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4">
      <div className="text-[11px] uppercase tracking-wider text-slate-500">{label}</div>
      <div className="mt-1 text-[30px] font-bold tabular text-slate-900">{fmt(value)} <span className="text-sm font-normal text-slate-500">RON</span></div>
    </div>
  )
}
