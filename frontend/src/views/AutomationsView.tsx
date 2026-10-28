import { useEffect, useRef, useState } from 'react'
import { AlarmClockCheck, CalendarClock, FileDown, Inbox, Loader2, Mail, Play, RefreshCw, Send, Upload } from 'lucide-react'
import { Panel, PageSkeleton } from '../ui'
import { j, post } from '../http'

const ACTION: Record<string, string> = { request: 'cerere nouă', reminder: 'memento client', reanalyze: 'reanaliză' }

export default function AutomationsView({ onOpen, user }: { onOpen: (id: string) => void; user: any }) {
  const [o, setO] = useState<any>(null)
  const [rc, setRc] = useState<any>(null)
  const [mail, setMail] = useState<any>(null)
  const [rep, setRep] = useState<any>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const emlRef = useRef<HTMLInputElement>(null)
  const sup = user.role !== 'operator'
  const load = () => j('/api/automations').then(setO)
  useEffect(() => { load(); j('/api/automations/report').then(setRep) }, [])
  const run = async (key: string, fn: () => Promise<any>) => { setBusy(key); setMsg(null); try { await fn() } catch (e: any) { setMsg(e.message) } finally { setBusy(null); load() } }
  if (!o) return <PageSkeleton />

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-8">
      <div className="flex flex-wrap items-end gap-3">
        <div>
          <h1 className="text-[24px] font-semibold tracking-tight text-slate-900">Automatizări</h1>
          <p className="mt-1 max-w-3xl text-sm text-slate-500">Munca de rutină din fiecare zi, preluată de agenți fără AI plătit: reverificarea dosarelor care îmbătrânesc, îndosarierea e-mailurilor cu documente și raportul de dimineață pentru șef. Fiecare rulare intră în jurnalul de audit.</p>
        </div>
        <div className={`ml-auto flex items-center gap-2 rounded-2xl border px-4 py-2.5 text-[13px] ${o.enabled ? 'border-emerald-200 bg-emerald-50 text-emerald-900' : 'border-slate-200 bg-white text-slate-600'}`}>
          <CalendarClock size={16} /> {o.enabled ? `Programat zilnic la ${String(o.daily_hour).padStart(2, '0')}:00` : 'Programarea zilnică e oprită'} <span className="text-slate-400">· se schimbă din Setări</span>
        </div>
      </div>
      {msg && <div className="rounded-xl bg-rose-50 p-3 text-sm text-rose-700">{msg}</div>}

      <Panel title="1 · Reverificare periodică" sub="adeverințe expirate, acte de identitate expirate, extrase vechi, clienți care nu răspund, documente noi neanalizate" right={<AlarmClockCheck size={16} className="text-slate-400" />}>
        <div className="flex flex-wrap gap-2">
          <button onClick={() => run('rc', async () => setRc(await post('/api/automations/recheck?apply=false')))} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm">{busy === 'rc' ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />} Simulează</button>
          {sup && <button onClick={() => run('rca', async () => setRc(await post('/api/automations/recheck?apply=true')))} className="inline-flex items-center gap-1.5 rounded-lg bg-ink-900 px-3 py-2 text-sm font-semibold text-white">{busy === 'rca' ? <Loader2 size={14} className="animate-spin" /> : <Send size={14} />} Aplică: trimite cererile și memento-urile</button>}
        </div>
        {rc && <>
          <div className="mt-3 rounded-xl bg-slate-50 p-3 text-[13px] text-slate-700"><b>{rc.summary}</b> · {rc.checked} dosare deschise verificate la data de {rc.date}</div>
          <div className="mt-3 max-h-96 space-y-2 overflow-y-auto">
            {rc.items.slice(0, 40).map((it: any) => (
              <div key={it.case_id} className="rounded-xl border border-slate-100 p-3">
                <div className="flex items-center gap-2"><button onClick={() => onOpen(it.case_id)} className="font-mono text-[12.5px] font-semibold text-brand-600 hover:underline">{it.case_id}</button><span className="truncate text-[12px] text-slate-500">{it.description}</span>{it.assignee && <span className="ml-auto text-[11px] text-slate-400">{it.assignee}</span>}</div>
                <div className="mt-1.5 space-y-1">{it.actions.map((a: any, i: number) => (
                  <div key={i} className="flex flex-wrap items-center gap-2 text-[12.5px]"><span className="rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-800">{ACTION[a.type]}</span><span className="text-slate-700">{a.why}</span>{a.skipped && <span className="text-[11px] text-slate-400">({a.skipped})</span>}{a.to_portal && <span className="text-[11px] text-sky-600">→ portalul clientului</span>}</div>))}</div>
              </div>))}
          </div>
        </>}
      </Panel>

      <Panel title="2 · E-mailuri cu documente" sub="fiecare atașament e pus în dosarul lui după ID-ul din subiect, CNP sau IBAN; întrebările devin mesaje în dosar" right={<Mail size={16} className="text-slate-400" />}>
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-lg bg-slate-100 px-3 py-2 text-sm text-slate-700"><Inbox size={14} /> {o.inbox.length} e-mailuri în așteptare</span>
          <button onClick={() => run('demo', async () => { await post('/api/automations/email/demo') })} className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm">Generează e-mailuri demo</button>
          <button onClick={() => emlRef.current?.click()} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"><Upload size={14} /> Încarcă un .eml</button>
          <input ref={emlRef} type="file" accept=".eml,message/rfc822" className="hidden" onChange={e => { const f = e.target.files?.[0]; if (f) { const fd = new FormData(); fd.append('file', f); run('up', () => post('/api/automations/email/upload', fd)) } e.target.value = '' }} />
          <button onClick={() => run('mail', async () => setMail(await post('/api/automations/email/run?apply=true')))} disabled={!o.inbox.length} className="inline-flex items-center gap-1.5 rounded-lg bg-ink-900 px-3 py-2 text-sm font-semibold text-white disabled:opacity-40">{busy === 'mail' ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />} Procesează inbox-ul</button>
        </div>
        {mail && <>
          <div className="mt-3 rounded-xl bg-slate-50 p-3 text-[13px] font-semibold text-slate-700">{mail.summary}</div>
          <table className="mt-2 w-full text-[12.5px]">
            <thead className="text-left text-[11px] uppercase tracking-wider text-slate-400"><tr><th className="py-1.5">De la</th><th>Subiect</th><th>Atașamente</th><th>Dosar</th><th>Cum</th><th>Rezultat</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{mail.emails.map((e: any) => (
              <tr key={e.file}><td className="py-2 pr-2">{e.from}</td><td className="pr-2">{e.subject}</td><td className="pr-2 text-slate-500">{e.documents.map((d: any) => d.type).join(', ') || '–'}</td>
                <td>{e.case_id ? <button onClick={() => onOpen(e.case_id)} className="font-mono text-brand-600 hover:underline">{e.case_id}</button> : <span className="text-amber-600">neidentificat</span>}</td>
                <td className="text-slate-500">{e.matched_by ?? '–'}</td><td className="text-slate-600">{e.filed?.length ? e.filed.join('; ') : e.message ?? e.status}</td></tr>))}</tbody>
          </table>
        </>}
      </Panel>

      <Panel title="3 · Raportul zilei" sub="ce a intrat, ce s-a închis, ce întârzie și unde se blochează echipa" right={<div className="flex gap-2">
        <button onClick={() => j('/api/automations/report').then(setRep)} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100"><RefreshCw size={14} /></button>
        <a href="/api/automations/report.pdf" target="_blank" className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-[12.5px]"><FileDown size={13} /> PDF</a>
        {sup && <button onClick={() => run('send', async () => { await post('/api/automations/report/send'); setMsg('Raportul a fost trimis supervizorilor (notificare) și prin webhook-ul „Raportul zilei”.') })} className="inline-flex items-center gap-1 rounded-lg bg-ink-900 px-2.5 py-1 text-[12.5px] font-semibold text-white"><Send size={13} /> Trimite echipei</button>}
      </div>}>
        {rep && <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-7">
            {[['Dosare noi', rep.headline.new_cases], ['Analize', rep.headline.analyses], ['Fără probleme', rep.headline.cleared], ['La analist', rep.headline.to_review],
              ['Cereri trimise', rep.headline.requests_sent], ['Documente primite', rep.headline.documents_received], ['Peste termen', rep.queue.overdue]].map(([l, v]: any) => (
              <div key={l} className="rounded-xl bg-slate-50 p-3"><div className="text-[10.5px] uppercase tracking-wider text-slate-500">{l}</div><div className="mt-1 text-xl font-bold tabular text-slate-900">{v}</div></div>))}
          </div>
          <div className="mt-4 grid gap-4 md:grid-cols-3">
            <div><div className="mb-1 text-[12px] font-semibold uppercase tracking-wider text-slate-500">Încărcarea echipei</div>{Object.entries(rep.queue.load).map(([a, n]: any) => <div key={a} className="flex justify-between py-0.5 text-[13px]"><span>{a}</span><b className="tabular">{n}</b></div>)}</div>
            <div><div className="mb-1 text-[12px] font-semibold uppercase tracking-wider text-slate-500">Unde se blochează</div>{(rep.bottlenecks.length ? rep.bottlenecks : ['nimic deosebit']).map((b: string) => <div key={b} className="py-0.5 text-[13px] text-slate-700">• {b}</div>)}</div>
            <div><div className="mb-1 text-[12px] font-semibold uppercase tracking-wider text-slate-500">Semnale</div>
              <div className="text-[13px] text-slate-700">Dosare cu documente editate: <b>{rep.signals.edited_documents}</b></div>
              <div className="text-[13px] text-slate-700">Legături în rețea neverificate: <b>{rep.signals.network_unreviewed}</b></div>
              {rep.signals.alerts.map((a: string) => <div key={a} className="text-[13px] text-amber-700">• {a}</div>)}</div>
          </div>
        </>}
      </Panel>

      <Panel title="Istoricul rulărilor" sub="manual sau din planificatorul zilnic">
        <div className="max-h-72 space-y-1 overflow-y-auto">
          {o.runs.length === 0 && <div className="text-sm text-slate-400">Nicio rulare încă.</div>}
          {o.runs.map((r: any) => <div key={r.id} className="flex items-center gap-3 border-b border-slate-50 py-1.5 text-[12.5px]"><span className="tabular text-slate-400">{r.at.slice(5, 16).replace('T', ' ')}</span><b className="w-28">{({ recheck: 'Reverificare', email: 'E-mail', daily_report: 'Raport zilnic' } as any)[r.name] ?? r.name}</b><span className="flex-1 text-slate-700">{r.summary}</span><span className="text-slate-400">{r.by}</span></div>)}
        </div>
      </Panel>
    </div>
  )
}
