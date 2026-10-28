import { useEffect, useState } from 'react'
import { CheckCircle2, Copy, KeyRound, Mailbox, Plug, Send, ShieldCheck, Webhook, XCircle } from 'lucide-react'
import { Panel, PageSkeleton } from '../ui'
import { j, post } from '../http'

export default function IntegrationsView() {
  const [d, setD] = useState<any>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const [fresh, setFresh] = useState<any>(null)
  const [kname, setKname] = useState('core-banking')
  const [krole, setKrole] = useState('operator')
  const [url, setUrl] = useState('inbox')
  const [ev, setEv] = useState<string[]>(['case.analyzed', 'case.routing_changed', 'document.received'])
  const load = () => j('/api/integrations/overview').then(setD).catch(e => setMsg(e.message))
  useEffect(() => { load(); const t = setInterval(load, 3000); return () => clearInterval(t) }, [])
  const act = async (fn: () => Promise<any>) => { setMsg(null); try { const r = await fn(); await load(); return r } catch (e: any) { setMsg(e.message) } }
  if (!d) return <PageSkeleton error={msg} />
  return (
    <div className="mx-auto max-w-7xl space-y-6 p-8">
      <div>
        <h1 className="mt-1 text-[24px] font-semibold tracking-tight text-slate-900">Integrări cu sistemele băncii</h1>
        <p className="mt-1 max-w-3xl text-sm text-slate-500">Sistemele interne (core banking, CRM, flux de credit) folosesc API-ul cu o cheie proprie și primesc notificări semnate când un dosar își schimbă starea. Documentația completă a API-ului: <a className="text-brand-600 underline" href="/docs" target="_blank">/docs</a>.</p></div>
      {msg && <div className="rounded-xl bg-rose-50 p-3 text-sm text-rose-700">{msg}</div>}
      {fresh && (
        <div className="rounded-2xl border-2 border-emerald-300 bg-emerald-50 p-4">
          <div className="text-sm font-semibold text-emerald-900">{fresh.key ? 'Cheie creată. Copiaz-o acum: nu va mai fi afișată.' : 'Webhook creat. Secretul de semnare e afișat o singură dată.'}</div>
          <div className="mt-2 flex items-center gap-2"><code className="flex-1 truncate rounded-lg bg-white px-3 py-2 font-mono text-[13px]">{fresh.key ?? fresh.secret}</code>
            <button onClick={() => navigator.clipboard?.writeText(fresh.key ?? fresh.secret)} className="rounded-lg border border-emerald-300 bg-white p-2"><Copy size={15} /></button>
            <button onClick={() => setFresh(null)} className="text-sm text-emerald-800">Am salvat-o</button></div>
          {fresh.key && <pre className="mt-2 overflow-x-auto rounded-lg bg-ink-900 p-3 text-[12px] text-slate-200">{`curl -H "X-API-Key: ${fresh.key}" ${location.origin}/api/cases`}</pre>}
        </div>)}
      <div className="grid gap-5 lg:grid-cols-2">
        <Panel title="Chei de API" sub="stocate doar ca hash; fiecare acțiune apare în audit ca api:<nume>">
          <div className="mb-3 flex gap-2">
            <input value={kname} onChange={e => setKname(e.target.value)} className="flex-1 rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm" placeholder="nume sistem" />
            <select value={krole} onChange={e => setKrole(e.target.value)} className="rounded-lg border border-slate-300 px-2 text-sm"><option value="operator">operator</option><option value="supervisor">supervizor</option></select>
            <button onClick={async () => { const r = await act(() => post('/api/integrations/keys', { name: kname, role: krole })); if (r) setFresh(r) }} className="inline-flex items-center gap-1.5 rounded-lg bg-ink-900 px-3 py-1.5 text-sm font-semibold text-white"><KeyRound size={14} /> Creează</button>
          </div>
          {d.keys.length === 0 && <div className="text-sm text-slate-400">Nicio cheie.</div>}
          {d.keys.map((k: any) => (
            <div key={k.key_id} className="flex items-center gap-3 border-t border-slate-100 py-2 text-[13px]">
              <KeyRound size={15} className={k.revoked ? 'text-slate-300' : 'text-brand-500'} />
              <div className="flex-1"><b className={k.revoked ? 'text-slate-400 line-through' : ''}>{k.name}</b> <span className="font-mono text-[11.5px] text-slate-400">{k.prefix}…</span>
                <div className="text-[11px] text-slate-400">{k.role} · creată {k.created_at.slice(0, 16).replace('T', ' ')} · {k.last_used ? `folosită ${k.last_used.slice(11, 19)}` : 'nefolosită'}</div></div>
              {!k.revoked && <button onClick={() => act(() => post(`/api/integrations/keys/${k.key_id}/revoke`))} className="text-[12px] text-rose-600 hover:underline">Revocă</button>}
            </div>))}
        </Panel>
        <Panel title="Webhook-uri" sub="POST JSON semnat HMAC-SHA256, reîncercat de 2 ori">
          <div className="mb-2 flex gap-2">
            <input value={url} onChange={e => setUrl(e.target.value)} className="flex-1 rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm" placeholder="https://… sau inbox" />
            <button onClick={async () => { const r = await act(() => post('/api/integrations/webhooks', { url, events: ev })); if (r) setFresh(r) }} className="inline-flex items-center gap-1.5 rounded-lg bg-ink-900 px-3 py-1.5 text-sm font-semibold text-white"><Webhook size={14} /> Adaugă</button>
          </div>
          <div className="mb-3 flex flex-wrap gap-1.5">{Object.entries(d.events).filter(([k]) => k !== 'ping').map(([k, l]: any) => (
            <button key={k} onClick={() => setEv(ev.includes(k) ? ev.filter(x => x !== k) : [...ev, k])} className={`rounded-full px-2.5 py-1 text-[11.5px] ${ev.includes(k) ? 'bg-brand-500 text-white' : 'bg-slate-100 text-slate-600'}`}>{l}</button>))}</div>
          <p className="mb-2 text-[11.5px] text-slate-400">„inbox” folosește receptorul intern, care verifică semnătura la fel ca sistemul băncii.</p>
          {d.webhooks.map((h: any) => (
            <div key={h.hook_id} className="flex items-center gap-3 border-t border-slate-100 py-2 text-[12.5px]">
              <Plug size={15} className={h.active ? 'text-emerald-500' : 'text-slate-300'} />
              <div className="min-w-0 flex-1"><div className="truncate font-mono text-[11.5px]">{h.url}</div>
                <div className="text-[11px] text-slate-400">{h.events.join(', ')} · livrate {h.succeeded}/{h.delivered}</div></div>
              <button onClick={() => act(() => post(`/api/integrations/webhooks/${h.hook_id}/test`))} className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2 py-1 text-[11.5px]"><Send size={12} /> Test</button>
              <button onClick={() => act(() => post(`/api/integrations/webhooks/${h.hook_id}/active?active=${!h.active}`))} className="text-[11.5px] text-slate-500">{h.active ? 'Pauză' : 'Pornește'}</button>
            </div>))}
        </Panel>
      </div>
      <div className="grid gap-5 lg:grid-cols-2">
        <Panel title="Livrări" sub="fiecare încercare, cu codul de răspuns și durata">
          <div className="max-h-80 overflow-y-auto">
            {d.deliveries.length === 0 && <div className="text-sm text-slate-400">Nicio livrare încă. Analizează un dosar sau apasă „Test”.</div>}
            {d.deliveries.map((x: any) => (
              <div key={x.id} className="flex items-center gap-2 border-t border-slate-100 py-1.5 text-[12px]">
                {x.ok ? <CheckCircle2 size={14} className="text-emerald-500" /> : <XCircle size={14} className="text-rose-500" />}
                <span className="font-mono text-slate-500">{x.at.slice(11, 19)}</span><b className="text-slate-700">{x.event}</b>
                <span className="text-slate-400">încercarea {x.attempt}</span><span className="ml-auto tabular text-slate-500">{x.status ?? x.error?.slice(0, 30)} · {x.duration_ms} ms</span>
              </div>))}
          </div>
        </Panel>
        <Panel title="Receptor intern" sub="ce a primit „sistemul băncii” și dacă semnătura e validă">
          <div className="max-h-80 overflow-y-auto">
            {d.inbox.length === 0 && <div className="flex items-center gap-2 text-sm text-slate-400"><Mailbox size={16} /> Nimic primit încă.</div>}
            {d.inbox.map((x: any) => (
              <div key={x.id} className="border-t border-slate-100 py-2 text-[12px]">
                <div className="flex items-center gap-2">{x.signature_ok ? <ShieldCheck size={14} className="text-emerald-500" /> : <XCircle size={14} className="text-rose-500" />}
                  <b>{x.event}</b><span className="text-slate-400">{x.received_at.slice(11, 19)}</span><span className={`ml-auto text-[11px] ${x.signature_ok ? 'text-emerald-600' : 'text-rose-600'}`}>{x.signature_ok ? 'semnătură validă' : 'semnătură invalidă'}</span></div>
                <code className="mt-1 block truncate text-[11px] text-slate-500">{JSON.stringify(x.body.data)}</code>
              </div>))}
          </div>
        </Panel>
      </div>
    </div>
  )
}
