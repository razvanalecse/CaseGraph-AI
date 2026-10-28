import { useEffect, useState } from 'react'
import { englishText } from '../i18n/translate'
import { ArrowRight, CheckCircle2, CircleDot, Download, FileCheck2, FileWarning, Flag, Loader2, Send, ShieldCheck, StickyNote, UserRound, XCircle } from 'lucide-react'
import type { CaseResult } from '../api'
import { RoutingBadge } from '../ui'
import { Panel } from '../ui'
import { j, post, waitJob, RULE_RO, STATUS_RO, STATUS_TONE } from '../http'

const REQ_STATUS: Record<string, [string, string]> = {
  open: ['Așteaptă clientul', 'bg-amber-100 text-amber-800'], received: ['Primit', 'bg-emerald-100 text-emerald-800'],
  cancelled: ['Anulat', 'bg-slate-100 text-slate-500'],
}
const FLAG: Record<string, [string, any, string]> = {
  note: ['Notă', StickyNote, 'text-slate-500'], verified: ['Verificat manual', CheckCircle2, 'text-emerald-600'],
  follow_up: ['De urmărit', Flag, 'text-amber-600'],
}

export default function HistoryTab({ id, result, runId, client, onChanged }: {
  id: string; result: CaseResult; runId: string | null; client: string | null; onChanged: () => void
}) {
  const [runs, setRuns] = useState<any[]>([])
  const [sel, setSel] = useState<string | null>(null)
  const [diff, setDiff] = useState<any>(null)
  const [reqs, setReqs] = useState<any[]>([])
  const [notes, setNotes] = useState<any[]>([])
  const [integrity, setIntegrity] = useState<Record<string, string>>({})
  const [job, setJob] = useState<any>(null)
  const [msg, setMsg] = useState<string | null>(null)

  const load = async () => {
    const rs = await j<any[]>(`/api/cases/${id}/runs`)
    setRuns(rs)
    const last = rs[rs.length - 1]?.run_id ?? null
    setSel(s => (s && rs.some(r => r.run_id === s)) ? s : last)
    setReqs(await j(`/api/cases/${id}/requests`))
    setNotes(await j(`/api/cases/${id}/notes`))
    const out: Record<string, string> = {}
    await Promise.all(result.documents.map(async d => { out[d.doc_id] = (await j(`/api/cases/${id}/documents/${d.doc_id}/integrity`).catch(() => ({ status: 'missing' }))).status }))
    setIntegrity(out)
  }
  useEffect(() => { load() }, [id, runId])
  useEffect(() => { if (sel) j(`/api/cases/${id}/diff?b=${sel}`).then(setDiff).catch(() => setDiff(null)) }, [id, sel])

  const reanalyze = async () => {
    setMsg(null)
    const { job_id } = await post(`/api/cases/${id}/reanalyze`)
    const done = await waitJob(job_id, setJob)
    setJob(null)
    if (done.status === 'failed') setMsg('Reanaliza a eșuat: ' + done.error)
    await load(); onChanged()
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2">
        <button onClick={reanalyze} disabled={!!job} className="inline-flex items-center gap-1.5 rounded-lg bg-ink-900 px-3.5 py-1.5 text-[13px] font-semibold text-white disabled:opacity-60">
          {job ? <Loader2 size={14} className="animate-spin" /> : <CircleDot size={14} />} {job ? `Reanaliză: ${job.status === 'running' ? 'rulează' : 'în coadă'}…` : 'Reanalizează (job)'}
        </button>
        <a href={`/api/cases/${id}/worksheet.md`} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-[13px] font-medium text-slate-700 hover:bg-slate-50"><Download size={14} /> Fișă de lucru (.md)</a>
        <ClientLink id={id} client={client} onLinked={onChanged} />
        {msg && <span className="text-sm text-rose-600">{msg}</span>}
      </div>

      <Panel title="Ce s-a schimbat" sub="fiecare analiză salvată, comparată cu cea dinainte">
        <div className="mb-4 flex flex-wrap items-center gap-2">
          {runs.map((r, i) => (
            <button key={r.run_id} onClick={() => setSel(r.run_id)}
              className={`flex items-center gap-2 rounded-xl border px-3 py-2 text-left text-[12px] ${sel === r.run_id ? 'border-brand-400 bg-brand-50' : 'border-slate-200 bg-white hover:bg-slate-50'}`}>
              <span className="font-semibold text-slate-800">#{i + 1}</span>
              <span className="tabular text-slate-500">{r.created_at.slice(5, 16).replace('T', ' ')}</span>
              <span className={`rounded-full px-1.5 text-[11px] font-semibold ${r.open ? 'bg-amber-100 text-amber-800' : 'bg-emerald-100 text-emerald-800'}`}>{r.open} deschise</span>
            </button>
          ))}
        </div>
        {diff && (diff.run_before ? (
          <div className="grid gap-5 md:grid-cols-[260px_1fr]">
            <div className="rounded-2xl bg-slate-50 p-5">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Întrebări deschise</div>
              <div className="mt-2 flex items-center gap-3 text-[40px] font-bold tabular">
                <span className="text-slate-400">{diff.open_before}</span><ArrowRight className="text-slate-300" />
                <span className={diff.open_after < diff.open_before ? 'text-emerald-600' : diff.open_after > diff.open_before ? 'text-rose-600' : 'text-slate-800'}>{diff.open_after}</span>
              </div>
              <div className="mt-3 flex items-center gap-2 text-xs text-slate-500"><RoutingBadge r={diff.routing_before} /><ArrowRight size={13} /><RoutingBadge r={diff.routing_after} /></div>
              {diff.documents_added.length > 0 && <div className="mt-4 text-[12px] text-slate-600"><b>Documente noi:</b> {diff.documents_added.join(', ')}</div>}
              {diff.documents_removed.length > 0 && <div className="mt-1 text-[12px] text-slate-600"><b>Eliminate:</b> {diff.documents_removed.join(', ')}</div>}
            </div>
            <div className="space-y-2">
              {diff.changes.length === 0 && <div className="py-6 text-sm text-slate-500">Nicio verificare nu și-a schimbat starea.</div>}
              {diff.changes.map((c: any) => (
                <div key={c.rule_id} className={`rounded-xl border p-3 ${c.direction === 'resolved' ? 'border-emerald-200 bg-emerald-50/50' : c.direction === 'opened' ? 'border-rose-200 bg-rose-50/50' : 'border-slate-200'}`}>
                  <div className="flex flex-wrap items-center gap-2 text-[13px]">
                    <span className="font-mono text-[12px] text-slate-500">{c.rule_id}</span><b>{c.title}</b>
                    <span className={STATUS_TONE[c.before] ?? 'text-slate-400'}>{c.before ? STATUS_RO[c.before] : 'nou'}</span><ArrowRight size={13} className="text-slate-400" />
                    <span className={`font-semibold ${STATUS_TONE[c.after]}`}>{STATUS_RO[c.after]}</span>
                  </div>
                  <div className="mt-1 text-[12.5px] text-slate-600">{c.summary}</div>
                  {c.via.length > 0 && <div className="mt-1.5 inline-flex items-center gap-1.5 rounded-full bg-white px-2 py-0.5 text-[11.5px] text-slate-700 ring-1 ring-slate-200"><FileCheck2 size={12} /> clarificat prin {c.via.join(', ')} (citat în dovezi)</div>}
                </div>
              ))}
            </div>
          </div>
        ) : <div className="text-sm text-slate-500">Prima analiză a dosarului. Comparația apare după următoarea.</div>)}
      </Panel>

      <div className="grid gap-5 lg:grid-cols-2">
        <RequestsPanel id={id} result={result} reqs={reqs} client={client} onChange={load} />
        <NotesPanel id={id} result={result} runId={runId} notes={notes} onChange={setNotes} />
      </div>

      <ClientConversation id={id} />

      <Panel title="Integritatea documentelor" sub="amprenta SHA-256 a fișierului, comparată cu cea din analiza curentă">
        <div className="grid gap-2 md:grid-cols-2">
          {result.documents.map(d => {
            const st = integrity[d.doc_id]
            return (
              <div key={d.doc_id} className="flex items-center gap-3 rounded-xl border border-slate-100 px-3 py-2">
                {st === 'modified' ? <FileWarning size={17} className="text-rose-600" /> : <ShieldCheck size={17} className={st === 'ok' ? 'text-emerald-600' : 'text-slate-400'} />}
                <div className="min-w-0 flex-1"><div className="truncate text-[13px] font-medium">{d.filename}</div>
                  <div className="font-mono text-[10.5px] text-slate-400">{(d as any).sha256?.slice(0, 24)}…</div></div>
                <span className={`text-[12px] font-semibold ${st === 'modified' ? 'text-rose-600' : st === 'ok' ? 'text-emerald-600' : 'text-slate-400'}`}>
                  {st === 'ok' ? 'neschimbat' : st === 'modified' ? 'modificat după analiză' : st ?? '…'}</span>
              </div>)
          })}
        </div>
        <p className="mt-3 text-[11.5px] text-slate-400">Dacă un fișier se schimbă după analiză, aplicația refuză să îl mai afișeze ca dovadă până la reanaliză.</p>
      </Panel>
    </div>
  )
}

function ClientLink({ id, client, onLinked }: { id: string; client: string | null; onLinked: () => void }) {
  const [u, setU] = useState('')
  const [err, setErr] = useState<string | null>(null)
  if (client) return <span className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-50 px-3 py-1.5 text-[13px] text-emerald-800"><UserRound size={14} /> Client în portal: <b>{client}</b></span>
  return (
    <span className="inline-flex items-center gap-1.5">
      <input value={u} onChange={e => setU(e.target.value)} placeholder="cont client" className="w-32 rounded-lg border border-slate-200 px-2 py-1.5 text-[13px]" />
      <button onClick={() => post(`/api/cases/${id}/client`, { username: u }).then(onLinked).catch(e => setErr(String(e.message)))} className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-[13px] hover:bg-slate-50">Leagă clientul</button>
      {err && <span className="text-xs text-rose-600">{err}</span>}
    </span>
  )
}

function RequestsPanel({ id, result, reqs, client, onChange }: { id: string; result: CaseResult; reqs: any[]; client: string | null; onChange: () => void }) {
  const suggestions = result.actions.filter(a => a.customer_contact)
  const [pick, setPick] = useState(0)
  const [text, setText] = useState(suggestions[0]?.question_en || englishText(suggestions[0]?.question_ro ?? ''))
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => { setText(suggestions[pick]?.question_en || englishText(suggestions[pick]?.question_ro ?? '')) }, [pick, result])
  const send = async () => {
    setErr(null)
    const a = suggestions[pick]
    try { await post(`/api/cases/${id}/requests`, { kind: a?.kind ?? 'custom', message: text, rule_ids: a ? a.rule_id.split(',') : [] }); onChange() }
    catch (e: any) { setErr(e.message) }
  }
  return (
    <Panel title="Cereri către client" sub={client ? `apar în portalul lui ${client}` : 'dosarul nu are cont de client: cererea rămâne internă'}>
      {suggestions.length > 0 && (
        <div className="mb-4 space-y-2 rounded-xl bg-slate-50 p-3">
          <div className="flex flex-wrap gap-1.5">
            {suggestions.map((a, i) => <button key={a.action_id} onClick={() => setPick(i)} className={`rounded-full px-2.5 py-1 text-[11.5px] ${pick === i ? 'bg-ink-900 text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200'}`}>
              {a.kind.replace('request_', '').replaceAll('_', ' ')} · utilitate {a.utility.toFixed(2)}</button>)}
          </div>
          <textarea value={text} onChange={e => setText(e.target.value)} rows={3} className="w-full rounded-lg border border-slate-200 bg-white p-2 text-[13px]" />
          <div className="flex items-center justify-between">
            <span className="text-[11px] text-slate-400">Textul se poate edita înainte de trimitere. Nu se trimite e-mail.</span>
            <button onClick={send} disabled={!text.trim()} className="inline-flex items-center gap-1.5 rounded-lg bg-brand-500 px-3 py-1.5 text-[13px] font-semibold text-white disabled:opacity-50"><Send size={13} /> Trimite cererea</button>
          </div>
          {err && <div className="text-xs text-rose-600">{err}</div>}
        </div>
      )}
      <div className="space-y-2">
        {reqs.length === 0 && <div className="text-sm text-slate-400">Nicio cerere trimisă.</div>}
        {reqs.map(q => (
          <div key={q.req_id} className="rounded-xl border border-slate-100 p-3 text-[12.5px]">
            <div className="flex items-center gap-2">
              <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${REQ_STATUS[q.status]?.[1]}`}>{REQ_STATUS[q.status]?.[0] ?? q.status}</span>
              <span className="tabular text-slate-400">{q.created_at.slice(0, 16).replace('T', ' ')} · {q.created_by}</span>
              {q.status === 'open' && <button onClick={() => post(`/api/cases/${id}/requests/${q.req_id}/cancel`).then(onChange)} className="ml-auto text-slate-400 hover:text-rose-600" title="Anulează"><XCircle size={15} /></button>}
            </div>
            <div className="mt-1 text-slate-700">{q.message}</div>
            {q.fulfilled_doc && <div className="mt-1 text-[11.5px] text-emerald-700">Răspuns: {q.fulfilled_doc}{q.run_after ? ' · reanalizat automat' : ' · reanaliză în curs'}</div>}
          </div>
        ))}
      </div>
    </Panel>
  )
}

function NotesPanel({ id, result, runId, notes, onChange }: { id: string; result: CaseResult; runId: string | null; notes: any[]; onChange: (n: any[]) => void }) {
  const [rule, setRule] = useState<string>(result.findings.find(f => f.status !== 'consistent')?.rule_id ?? '')
  const [flag, setFlag] = useState('note')
  const [text, setText] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const add = async () => {
    setErr(null)
    try { onChange(await post(`/api/cases/${id}/notes`, { rule_id: rule || null, flag, text })); setText('') } catch (e: any) { setErr(e.message) }
  }
  return (
    <Panel title="Notițele analistului" sub="salvate pe server, legate de analiza pe care au fost scrise, incluse în fișă și în audit">
      <div className="mb-3 space-y-2 rounded-xl bg-slate-50 p-3">
        <div className="flex gap-2">
          <select value={rule} onChange={e => setRule(e.target.value)} className="flex-1 rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-[12.5px]">
            <option value="">Notă generală</option>
            {result.findings.map(f => <option key={f.rule_id} value={f.rule_id}>{f.rule_id} · {RULE_RO[f.rule_id]} ({STATUS_RO[f.status]})</option>)}
          </select>
          <select value={flag} onChange={e => setFlag(e.target.value)} className="rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-[12.5px]">
            {Object.entries(FLAG).map(([k, [l]]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </div>
        <textarea value={text} onChange={e => setText(e.target.value)} rows={2} placeholder="ce ai verificat și unde" className="w-full rounded-lg border border-slate-200 bg-white p-2 text-[13px]" />
        <div className="flex justify-end"><button onClick={add} className="rounded-lg bg-ink-900 px-3 py-1.5 text-[13px] font-semibold text-white">Salvează nota</button></div>
        {err && <div className="text-xs text-rose-600">{err}</div>}
      </div>
      <div className="space-y-2">
        {notes.length === 0 && <div className="text-sm text-slate-400">Nicio notă.</div>}
        {notes.map(n => { const [l, Icon, tone] = FLAG[n.flag] ?? FLAG.note; return (
          <div key={n.note_id} className="rounded-xl border border-slate-100 p-3 text-[12.5px]">
            <div className="flex items-center gap-2 text-[11.5px] text-slate-500">
              <Icon size={13} className={tone} /><b className="text-slate-700">{l}</b>{n.rule_id && <span className="font-mono">{n.rule_id}</span>}
              <span>· {n.username} · {n.created_at.slice(0, 16).replace('T', ' ')}</span>
              {n.run_id !== runId && <span className="ml-auto rounded-full bg-amber-100 px-2 text-[10.5px] font-semibold text-amber-800">scrisă pe o analiză anterioară</span>}
            </div>
            {n.text && <div className="mt-1 text-slate-700">{n.text}</div>}
          </div>) })}
      </div>
    </Panel>
  )
}

function ClientConversation({ id }: { id: string }) {
  const [msgs, setMsgs] = useState<any[]>([])
  const [text, setText] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const load = () => j(`/api/cases/${id}/chat`).then(setMsgs).catch(() => setMsgs([]))
  useEffect(() => { load(); const t = setInterval(load, 6000); return () => clearInterval(t) }, [id])
  const send = async () => { setErr(null); try { setMsgs(await post(`/api/cases/${id}/messages`, { text })); setText('') } catch (e: any) { setErr(e.message) } }
  const STYLE: Record<string, string> = { client: 'bg-ink-900 text-white', client_direct: 'bg-ink-900 text-white', assistant: 'bg-slate-100 text-slate-700', operator: 'bg-emerald-50 text-emerald-950 ring-1 ring-emerald-100' }
  const WHO: Record<string, string> = { client: 'client → asistent', client_direct: 'client → analist', assistant: 'asistent automat', operator: 'analist' }
  return (
    <Panel title="Mesaje cu clientul" sub="conversația clientului cu asistentul din portal și mesajele directe cu analistul; răspunsul tău ajunge în portalul clientului">
      <div className="max-h-96 space-y-2 overflow-y-auto">
        {msgs.length === 0 && <div className="text-sm text-slate-400">Niciun mesaj încă.</div>}
        {msgs.map(m => (
          <div key={m.id} className={`flex ${m.role === 'operator' || m.role === 'assistant' ? 'justify-end' : ''}`}>
            <div className={`max-w-[75%] whitespace-pre-line rounded-2xl px-3 py-2 text-[12.5px] ${STYLE[m.role] ?? ''}`}>
              <div className="mb-0.5 text-[10.5px] font-semibold opacity-70">{WHO[m.role] ?? m.role}{m.role === 'operator' ? ` · ${m.username.split('|').pop()}` : ''} · {m.at.slice(11, 16)}</div>
              {m.text}
            </div>
          </div>))}
      </div>
      <div className="mt-3 flex gap-2">
        <input value={text} onChange={e => setText(e.target.value)} onKeyDown={e => e.key === 'Enter' && text.trim() && send()} placeholder="Răspunde clientului…" className="flex-1 rounded-xl border border-slate-200 px-3 py-2 text-[13px]" />
        <button onClick={send} disabled={!text.trim()} className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-[13px] font-semibold text-white disabled:opacity-40"><Send size={14} /> Trimite</button>
      </div>
      {err && <div className="mt-1 text-xs text-rose-600">{err}</div>}
    </Panel>
  )
}
