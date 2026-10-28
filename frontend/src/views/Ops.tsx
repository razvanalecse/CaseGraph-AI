import { toast } from '../toast'
import { actionRo } from '../actions'
import { useEffect, useState } from 'react'
import { AlertTriangle, CheckCircle2, Clock, Link2, Save, ShieldAlert, UserPlus } from 'lucide-react'
import { Panel, PageSkeleton } from '../ui'
import { PrivacyPanel, TwoFactorPanel } from './AccountSecurity'
import { RoutingBadge } from '../ui'

const j = async (url: string, init?: RequestInit) => {
  const r = await fetch(url, { ...init, headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) } })
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? r.statusText)
  return r.json()
}
const Header = ({ eyebrow, title, sub }: { eyebrow: string; title: string; sub: string }) => (
  <div data-section={eyebrow}>
    <h1 className="text-[24px] font-semibold tracking-tight text-slate-900">{title}</h1><p className="mt-1 text-sm text-slate-500">{sub}</p></div>
)

export function QueueView({ user, onOpen }: { user: any; onOpen: (id: string) => void }) {
  const [q, setQ] = useState<any[]>([])
  const [mine, setMine] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const load = () => j('/api/queue').then(setQ).catch(e => setErr(String(e)))
  useEffect(() => { load() }, [])
  const assign = async (case_id: string, assignee: string | null) => {
    try { setQ(await j('/api/queue/assign', { method: 'POST', body: JSON.stringify({ case_id, assignee }) })) } catch (e) { setErr(String(e)) }
  }
  const rows = mine ? q.filter(r => r.assignee === user.username) : q
  const overdue = q.filter(r => r.overdue).length
  const canAssign = user.role !== 'operator'
  return (
    <div className="mx-auto max-w-7xl space-y-6 p-8">
      <Header eyebrow="Operațiuni" title="Coada de lucru" sub="Dosarele deschise, cu termen calculat din SLA-ul fiecărui tip de verdict (configurabil în Setări)." />
      {err && <div className="rounded-xl bg-rose-50 p-3 text-sm text-rose-700">{err}</div>}
      <div className="grid grid-cols-3 gap-4">
        <Stat icon={Clock} label="Dosare în coadă" value={q.length} />
        <Stat icon={AlertTriangle} label="Depășite SLA" value={overdue} tone={overdue ? 'text-rose-600' : 'text-emerald-600'} />
        <Stat icon={CheckCircle2} label="Asignate mie" value={q.filter(r => r.assignee === user.username).length} />
      </div>
      <Panel title="Dosare deschise" sub="ordonate după termen" right={<label className="flex items-center gap-2 text-sm text-slate-600"><input type="checkbox" checked={mine} onChange={e => setMine(e.target.checked)} /> doar ale mele</label>}>
        <table className="w-full text-sm">
          <thead className="text-left text-[11px] uppercase tracking-wider text-slate-400"><tr><th className="pb-2">Dosar</th><th>Verdict</th><th>Prioritate</th><th>Termen</th><th>Asignat</th><th /></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map(r => (
              <tr key={r.case_id} className={r.overdue ? 'bg-rose-50/50' : ''}>
                <td className="py-2"><div className="font-mono text-[12.5px] font-semibold">{r.case_id}</div><div className="max-w-md truncate text-[11.5px] text-slate-500">{r.description}</div></td>
                <td><RoutingBadge r={r.routing} /></td>
                <td className={r.priority === 'ridicată' ? 'font-semibold text-rose-600' : 'text-slate-600'}>{r.priority}</td>
                <td className={`tabular ${r.overdue ? 'font-semibold text-rose-600' : 'text-slate-600'}`}>{r.due_at?.replace('T', ' ')}{r.overdue && ' · depășit'}</td>
                <td>{canAssign ? (
                  <select value={r.assignee ?? ''} onChange={e => assign(r.case_id, e.target.value || null)} className="rounded-lg border border-slate-200 px-2 py-1 text-xs">
                    <option value="">neasignat</option><option value="operator">operator</option><option value="supervizor">supervizor</option>
                  </select>) : <span className="text-xs text-slate-600">{r.assignee ?? 'neasignat'}</span>}</td>
                <td className="text-right"><button onClick={() => onOpen(r.case_id)} className="rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium hover:bg-slate-50">Deschide</button></td>
              </tr>
            ))}
            {rows.length === 0 && <tr><td colSpan={6} className="py-8 text-center text-slate-400">Nicio sarcină deschisă.</td></tr>}
          </tbody>
        </table>
      </Panel>
    </div>
  )
}

export function AuditView() {
  const [d, setD] = useState<any>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => { j('/api/audit?limit=400').then(setD).catch(e => setErr(String(e))) }, [])
  if (err) return <div className="p-8 text-sm text-rose-600">{err}</div>
  if (!d) return <PageSkeleton />
  return (
    <div className="mx-auto max-w-7xl space-y-6 p-8">
      <Header eyebrow="Conformitate" title="Jurnal de audit" sub="Fiecare acțiune este înlănțuită criptografic de cea anterioară (SHA-256); orice modificare ulterioară a istoricului este detectată." />
      <div className={`flex items-center gap-3 rounded-2xl border p-4 ${d.chain.ok ? 'border-emerald-200 bg-emerald-50 text-emerald-800' : 'border-rose-200 bg-rose-50 text-rose-800'}`}>
        {d.chain.ok ? <Link2 size={20} /> : <ShieldAlert size={20} />}
        <div className="text-sm">{d.chain.ok ? <>Lanț intact · <b>{d.chain.entries}</b> înregistrări · capăt <span className="font-mono">{d.chain.head}…</span></> :
          <>Lanț rupt la înregistrarea <b>#{d.chain.broken_at}</b>: istoricul a fost modificat.</>}</div>
      </div>
      <Panel title="Ultimele acțiuni">
        <table className="w-full text-[12.5px]">
          <thead className="text-left text-[11px] uppercase tracking-wider text-slate-400"><tr><th className="pb-2">#</th><th>Moment</th><th>Utilizator</th><th>Acțiune</th><th>Dosar</th><th>Hash</th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {d.entries.map((e: any) => (
              <tr key={e.seq}><td className="py-1.5 tabular text-slate-400">{e.seq}</td><td className="tabular text-slate-500">{`${e.at.slice(8, 10)}.${e.at.slice(5, 7)}.${e.at.slice(0, 4)} ${e.at.slice(11, 19)}`}</td>
                <td className="font-medium">{e.username === 'system' ? 'sistem' : e.username}</td><td title={e.action}>{actionRo(e.action)}</td><td className="font-mono">{e.case_id ?? ''}</td>
                <td className="font-mono text-[11px] text-slate-400">{e.hash.slice(0, 12)}…</td></tr>
            ))}
          </tbody>
        </table>
      </Panel>
    </div>
  )
}

export function SettingsView() {
  const [s, setS] = useState<Record<string, any> | null>(null)
  const [users, setUsers] = useState<any[]>([])
  const [msg, setMsg] = useState<string | null>(null)
  const [nu, setNu] = useState({ username: '', name: '', password: '', role: 'operator' })
  useEffect(() => { j('/api/settings').then(setS); j('/api/users').then(setUsers).catch(() => setUsers([])) }, [])
  const save = async (key: string, value: number) => {
    try { setS(await j('/api/settings', { method: 'PUT', body: JSON.stringify({ key, value }) })); setMsg('Salvat și aplicat imediat; modificarea apare în jurnalul de audit.'); toast('Setare salvată și aplicată') }
    catch (e) { setMsg(String(e)) }
  }
  const addUser = async () => {
    try { setUsers(await j('/api/users', { method: 'POST', body: JSON.stringify(nu) })); setNu({ username: '', name: '', password: '', role: 'operator' }) }
    catch (e) { setMsg(String(e)) }
  }
  if (!s) return <PageSkeleton />
  return (
    <div className="mx-auto max-w-5xl space-y-6 p-8">
      <Header eyebrow="Administrare" title="Setări și utilizatori" sub="Pragurile regulilor, SLA-urile și plafonul de cost se aplică imediat, fără repornire." />
      {msg && <div className="rounded-xl bg-brand-50 p-3 text-sm text-brand-800">{msg}</div>}
      <Panel title="Reguli, SLA și cost">
        <div className="divide-y divide-slate-100">
          {Object.entries(s).map(([k, v]: any) => <SettingRow key={k} k={k} v={v} onSave={save} />)}
        </div>
      </Panel>
      <TwoFactorPanel />
      <PrivacyPanel />
      <Panel title="Utilizatori">
        <table className="mb-4 w-full text-sm">
          <tbody className="divide-y divide-slate-100">
            {users.map(u => <tr key={u.username}><td className="py-1.5 font-mono">{u.username}</td><td>{u.name}</td><td><span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs">{u.role}</span></td></tr>)}
          </tbody>
        </table>
        <div className="flex flex-wrap items-end gap-2">
          {(['username', 'name', 'password'] as const).map(f => (
            <input key={f} type={f === 'password' ? 'password' : 'text'} placeholder={{ username: 'utilizator', name: 'nume complet', password: 'parolă' }[f]} value={nu[f]}
              onChange={e => setNu({ ...nu, [f]: e.target.value })} className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm" />
          ))}
          <select value={nu.role} onChange={e => setNu({ ...nu, role: e.target.value })} className="rounded-lg border border-slate-300 px-2 py-1.5 text-sm">
            <option value="operator">operator</option><option value="supervisor">supervizor</option><option value="admin">admin</option><option value="client">client (portal)</option>
          </select>
          <button onClick={addUser} className="inline-flex items-center gap-1.5 rounded-lg bg-ink-900 px-3 py-1.5 text-sm font-semibold text-white"><UserPlus size={14} /> Adaugă</button>
        </div>
      </Panel>
    </div>
  )
}

function SettingRow({ k, v, onSave }: { k: string; v: any; onSave: (k: string, val: number) => void }) {
  const [val, setVal] = useState(String(v.value))
  return (
    <div className="flex items-center gap-4 py-2.5">
      <div className="flex-1"><div className="text-sm text-slate-800">{v.label}</div>
        <div className="font-mono text-[11px] text-slate-400">{k}{v.updated_by ? ` · modificat de ${v.updated_by}` : ''}</div></div>
      <input value={val} onChange={e => setVal(e.target.value)} className="w-28 rounded-lg border border-slate-300 px-2 py-1 text-right text-sm tabular" />
      <button onClick={() => onSave(k, Number(val))} disabled={String(v.value) === val} className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 disabled:opacity-30"><Save size={16} /></button>
    </div>
  )
}

function Stat({ icon: Icon, label, value, tone = 'text-slate-900' }: { icon: any; label: string; value: number; tone?: string }) {
  return (
    <div className="rounded-2xl border border-slate-200/80 bg-white p-4">
      <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-wider text-slate-500"><Icon size={15} />{label}</div>
      <div className={`mt-2 text-[28px] font-bold tabular ${tone}`}>{value}</div>
    </div>
  )
}
