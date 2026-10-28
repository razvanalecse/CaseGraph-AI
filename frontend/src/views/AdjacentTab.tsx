import { useEffect, useState } from 'react'
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { AlertTriangle, BadgeCheck, Building2, Calculator, CheckCircle2, Landmark, Search, ShieldCheck, ShieldX, TrendingUp, Wallet } from 'lucide-react'
import { Panel } from '../ui'
import { j } from '../http'

const lei = (v: any) => v == null ? '–' : `${Number(v).toLocaleString('en-GB', { maximumFractionDigits: 2 })} lei`

export default function AdjacentTab({ id }: { id: string }) {
  const [p, setP] = useState({ amount: 50000, months: 60, rate: 9.5, currency: 'RON', first_home: false })
  const [d, setD] = useState<any>(null)
  const [err, setErr] = useState<string | null>(null)
  const [q, setQ] = useState('')
  const [hits, setHits] = useState<any>(null)
  useEffect(() => {
    const qs = new URLSearchParams({ amount: String(p.amount), months: String(p.months), rate: String(p.rate), currency: p.currency, first_home: String(p.first_home) })
    const t = setTimeout(() => j(`/api/cases/${id}/adjacent?${qs}`).then(setD).catch(e => setErr(e.message)), 250)
    return () => clearTimeout(t)
  }, [id, p])
  if (err) return <div className="rounded-xl bg-amber-50 p-4 text-sm text-amber-800">{err}</div>
  if (!d) return <div className="p-6 text-sm text-slate-500">Agenții pregătesc analiza…</div>
  const c = d.cashflow, e = d.eligibility, s = d.sanctions, a = d.anaf
  const dsti = e.dsti ?? 0
  const flags = Object.entries(c.risk_flags ?? {})

  return (
    <div className="space-y-5">
      <div className="rounded-2xl bg-gradient-to-r from-ink-900 to-brand-950 p-5 text-white">
        <div className="text-[12px] font-semibold uppercase tracking-wider text-slate-500">Sarcini adiacente, preluate de agenți (fără AI plătit)</div>
        <div className="mt-1 text-lg font-semibold">Cash-flow, grad de îndatorare, sancțiuni internaționale și angajatorul la ANAF, calculate din documentele deja verificate</div>
        <div className="mt-1 text-[12.5px] text-slate-300">Pregătesc cifrele pentru analist. Nu aprobă și nu resping creditul.</div>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Panel title="Analist de cash-flow" sub={`${c.transactions} tranzacții din extras`} right={<Wallet size={16} className="text-slate-400" />}>
          <div className="grid grid-cols-3 gap-3">
            <Mini label="Salariu încasat / lună" value={lei(c.avg_salary_received)} />
            <Mini label="Stabilitate salariu" value={c.salary_stability == null ? '–' : `${Math.round(c.salary_stability * 100)}%`} tone={c.salary_stability != null && c.salary_stability < 0.8 ? 'text-amber-600' : 'text-emerald-700'} />
            <Mini label="Rate existente / lună" value={lei(c.monthly_obligations)} tone={Number(c.monthly_obligations) > 0 ? 'text-amber-600' : 'text-slate-900'} />
          </div>
          {c.salary_months.length > 0 && <div className="mt-3 h-36"><ResponsiveContainer><BarChart data={c.salary_months.map((m: any) => ({ ...m, amount: Number(m.amount) }))}>
            <XAxis dataKey="month" fontSize={11} /><YAxis fontSize={11} /><Tooltip formatter={(v: any) => lei(v)} />
            <Bar isAnimationActive={false} dataKey="amount" name="Salariu încasat" fill="#10b981" radius={[6, 6, 0, 0]} /></BarChart></ResponsiveContainer></div>}
          <div className="mt-3 space-y-1.5">
            {c.obligations.map((o: any) => <div key={o.creditor} className="flex items-center gap-2 rounded-lg bg-amber-50 px-3 py-1.5 text-[12.5px] text-amber-900"><Landmark size={13} /><b>{o.creditor}</b><span className="ml-auto tabular">{lei(o.monthly)} / lună</span></div>)}
            {c.rent && <div className="flex items-center gap-2 rounded-lg bg-slate-50 px-3 py-1.5 text-[12.5px]">Chirie<span className="ml-auto tabular">{lei(c.rent)}</span></div>}
            {flags.length === 0 ? <div className="flex items-center gap-2 text-[12.5px] text-emerald-700"><CheckCircle2 size={14} /> Fără plăți de risc: pariuri, credite rapide, plăți respinse sau popriri.</div>
              : flags.map(([k, v]: any) => <div key={k} className="flex items-center gap-2 rounded-lg bg-rose-50 px-3 py-1.5 text-[12.5px] text-rose-800"><AlertTriangle size={13} /><b>{k}</b><span className="ml-auto">{v.length} tranzacții</span></div>)}
          </div>
          {(c.payment_proofs ?? []).length > 0 && <div className="mt-3 space-y-1.5">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Dovezi de plată din dosar</div>
            {c.payment_proofs.map((pp: any) => (
              <div key={pp.doc_id} className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-100 px-3 py-1.5 text-[12.5px]">
                <BadgeCheck size={13} className="text-sky-600" /><b className="tabular">{lei(pp.amount)}</b>
                <span className="text-slate-500">{pp.date}{pp.type ? ` · ${pp.type}` : ''}{pp.payee ? ` · către ${pp.payee}` : ''}{pp.card ? ' · card' : ''}</span>
                <span className={`ml-auto rounded-full px-2 py-0.5 text-[11px] font-semibold ${pp.in_statement === true ? 'bg-emerald-100 text-emerald-800' : pp.in_statement === false ? 'bg-amber-100 text-amber-800' : 'bg-slate-100 text-slate-600'}`}>
                  {pp.in_statement === true ? 'regăsită în extras ✓' : pp.in_statement === false ? 'nu apare în extras – de verificat' : 'fără extras pentru comparație'}</span>
                {pp.from_statement_account === false && <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-800">plătită din alt cont decât extrasul</span>}
              </div>))}
          </div>}
          <div className="mt-2 text-[11.5px] text-slate-400">Intrări {lei(c.total_in)} · ieșiri {lei(c.total_out)} · numerar retras {lei(c.cash_withdrawn)}</div>
        </Panel>

        <Panel title="Calculator de eligibilitate" sub="grad de îndatorare (DSTI) față de limita BNR" right={<Calculator size={16} className="text-slate-400" />}>
          <div className="grid grid-cols-2 gap-2 text-[12px] md:grid-cols-5">
            <Field label="Sumă" value={p.amount} onChange={v => setP({ ...p, amount: v })} />
            <Field label="Luni" value={p.months} onChange={v => setP({ ...p, months: v })} />
            <Field label="Dobândă %" value={p.rate} step={0.1} onChange={v => setP({ ...p, rate: v })} />
            <label className="text-slate-500">Monedă<select value={p.currency} onChange={ev => setP({ ...p, currency: ev.target.value })} className="mt-0.5 block w-full rounded-lg border border-slate-200 px-2 py-1.5 text-slate-800"><option>RON</option><option>EUR</option></select></label>
            <label className="flex items-end gap-1.5 pb-2 text-slate-600"><input type="checkbox" checked={p.first_home} onChange={ev => setP({ ...p, first_home: ev.target.checked })} /> prima locuință</label>
          </div>
          <div className="mt-4 flex items-center gap-5">
            <div className="relative h-32 w-32 shrink-0">
              <svg viewBox="0 0 36 36" className="h-32 w-32 -rotate-90"><circle cx="18" cy="18" r="15.9" fill="none" stroke="#e2e8f0" strokeWidth="3.4" />
                <circle cx="18" cy="18" r="15.9" fill="none" stroke={e.within_limit ? '#10b981' : '#f43f5e'} strokeWidth="3.4" strokeDasharray={`${Math.min(dsti * 100, 100)} 100`} strokeLinecap="round" />
                <circle cx="18" cy="18" r="15.9" fill="none" stroke="#0f172a" strokeWidth="3.8" strokeDasharray={`0.6 ${e.dsti_limit * 100 - 0.6} 0.6 100`} /></svg>
              <div className="absolute inset-0 flex flex-col items-center justify-center"><div className={`text-2xl font-bold ${e.within_limit ? 'text-emerald-700' : 'text-rose-600'}`}>{(dsti * 100).toFixed(1)}%</div><div className="text-[10px] text-slate-500">limită {Math.round(e.dsti_limit * 100)}%</div></div>
            </div>
            <div className="space-y-1 text-[13px]">
              <div>Venit eligibil: <b>{lei(e.eligible_income)}</b> <span className="text-[11px] text-slate-400">({e.basis})</span></div>
              <div>Rată nouă: <b>{lei(e.new_instalment)}</b> + rate existente <b>{lei(e.existing_instalments)}</b></div>
              <div>Rată maximă posibilă: <b>{lei(e.max_new_instalment)}</b></div>
              <div>Sumă maximă estimată: <b className="text-brand-700">{lei(e.max_principal)}</b> <span className="text-[11px] text-slate-400">la {p.months} luni și {p.rate}%</span></div>
              <div className={`mt-1 inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[12px] font-semibold ${e.within_limit ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'}`}>{e.within_limit ? <CheckCircle2 size={12} /> : <AlertTriangle size={12} />}{e.within_limit ? 'în limita BNR' : 'peste limita BNR'}</div>
            </div>
          </div>
          <p className="mt-3 text-[11px] text-slate-400">Calcul orientativ (anuitate, dobândă fixă). Limitele DSTI: 40% în lei, 20% în valută, +5 puncte pentru prima locuință.</p>
        </Panel>

        <Panel title="Sancțiuni internaționale" sub={`${s.source} · ${s.list_entries.toLocaleString('en-GB')} nume`} right={<ShieldCheck size={16} className="text-slate-400" />}>
          {s.hits.length === 0
            ? <div className="flex items-center gap-2 rounded-xl bg-emerald-50 p-3 text-[13px] text-emerald-800"><ShieldCheck size={16} /> Nicio potrivire pentru: {s.screened.join(', ')}</div>
            : s.hits.map((h: any, i: number) => <div key={i} className="mb-1 flex items-center gap-2 rounded-xl bg-rose-50 p-3 text-[13px] text-rose-800"><ShieldX size={16} /><b>{h.query}</b> ≈ {h.match} <span className="ml-auto text-[11px]">{h.ref} · {h.programme} · {Math.round(h.score * 100)}%</span></div>)}
          <div className="mt-3 flex gap-2">
            <input value={q} onChange={ev => setQ(ev.target.value)} onKeyDown={ev => ev.key === 'Enter' && q.length >= 4 && j(`/api/sanctions/search?q=${encodeURIComponent(q)}`).then(setHits)} placeholder="verifică orice nume (persoană sau firmă)" className="flex-1 rounded-lg border border-slate-200 px-3 py-1.5 text-[13px]" />
            <button onClick={() => q.length >= 4 && j(`/api/sanctions/search?q=${encodeURIComponent(q)}`).then(setHits)} className="inline-flex items-center gap-1 rounded-lg bg-ink-900 px-3 text-[13px] font-semibold text-white"><Search size={13} /> Verifică</button>
          </div>
          {hits && <div className="mt-2 space-y-1">{hits.hits.length === 0 ? <div className="text-[12.5px] text-emerald-700">Nicio potrivire pentru „{hits.screened[0]}”.</div>
            : hits.hits.slice(0, 5).map((h: any, i: number) => <div key={i} className="text-[12.5px] text-rose-700">⚠ {h.match} · {h.type === 'person' ? 'persoană' : 'entitate'} · {h.programme} · {h.ref} · {Math.round(h.score * 100)}%</div>)}</div>}
          <p className="mt-2 text-[11px] text-slate-400">O potrivire e un indiciu pentru conformitate, care confirmă cu date suplimentare (data nașterii, cetățenie).</p>
        </Panel>

        <Panel title="Angajatorul la ANAF" sub="registrul public ANAF (serviciu web gratuit), actualizat zilnic" right={<Building2 size={16} className="text-slate-400" />}>
          {a.found ? <div className="space-y-2 text-[13px]">
            <div className="flex items-center gap-2"><BadgeCheck size={18} className="text-emerald-600" /><b>{a.name}</b><span className="text-slate-400">CUI {a.cui}</span></div>
            <div className="text-slate-600">{a.address}</div>
            <div className="flex flex-wrap gap-1.5 text-[12px]">
              <span className="rounded-full bg-slate-100 px-2 py-0.5">{a.registration}</span>
              <span className={`rounded-full px-2 py-0.5 ${a.inactive ? 'bg-rose-100 text-rose-800' : 'bg-emerald-100 text-emerald-800'}`}>{a.inactive ? 'inactiv fiscal' : 'activ fiscal'}</span>
              <span className="rounded-full bg-slate-100 px-2 py-0.5">{a.vat ? 'plătitor de TVA' : 'neplătitor de TVA'}</span>
              {a.age_years != null && <span className="rounded-full bg-slate-100 px-2 py-0.5">înființată în {a.registered_since?.slice(0, 4)} · {a.age_years} ani</span>}
              {a.legal_form && <span className="rounded-full bg-slate-100 px-2 py-0.5">{a.legal_form.toLowerCase()}</span>}
              {a.name_match != null && <span className={`rounded-full px-2 py-0.5 ${a.name_ok ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'}`}>nume {a.name_ok ? 'identic cu documentele' : `diferit de documente (${Math.round(a.name_match * 100)}%)`}</span>}
            </div>
            {a.flags?.length > 0 && <div className="space-y-1">{a.flags.map((f: string) => <div key={f} className="flex items-center gap-2 rounded-lg bg-rose-50 px-3 py-1.5 text-[12.5px] text-rose-800"><AlertTriangle size={13} />{f}</div>)}</div>}
          </div> : <div className={`flex items-center gap-2 rounded-xl p-3 text-[13px] ${a.status?.startsWith('negăsit') ? 'bg-amber-50 text-amber-900' : 'bg-slate-50 text-slate-600'}`}>
            <AlertTriangle size={16} /> {a.status}{a.cui ? ` (CUI ${a.cui})` : ''}. {a.status?.startsWith('negăsit') ? 'Dosarele demo folosesc firme fictive; pe un dosar real, un CUI negăsit e un semnal important.' : ''}</div>}
          {d.banks?.length > 0 && <div className="mt-3 border-t border-slate-100 pt-3"><div className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-slate-500">Conturi bancare din dosar</div>
            {d.banks.map((b: any) => <div key={b.iban} className="flex items-center gap-2 text-[12.5px]"><Landmark size={13} className="text-slate-400" /><span className="font-mono text-slate-600">{b.iban.slice(0, 8)}…{b.iban.slice(-4)}</span><span className="ml-auto font-medium text-slate-800">{b.bank ?? 'bancă din străinătate'}</span></div>)}</div>}
          <div className="mt-3 flex items-center gap-1.5 text-[11.5px] text-slate-400"><TrendingUp size={12} /> Pe dosare reale, verificarea înlocuiește căutarea manuală pe site-ul ANAF; firmele nou-înființate și angajările anterioare înființării sunt semnalate.</div>
        </Panel>
      </div>
    </div>
  )
}

function Mini({ label, value, tone = 'text-slate-900' }: { label: string; value: string; tone?: string }) {
  return <div className="rounded-xl bg-slate-50 p-2.5"><div className="text-[10.5px] uppercase tracking-wider text-slate-500">{label}</div><div className={`mt-0.5 text-[15px] font-bold tabular ${tone}`}>{value}</div></div>
}

function Field({ label, value, onChange, step = 1 }: { label: string; value: number; onChange: (v: number) => void; step?: number }) {
  return <label className="text-slate-500">{label}<input type="number" step={step} value={value} onChange={ev => onChange(Number(ev.target.value) || 0)} className="mt-0.5 block w-full rounded-lg border border-slate-200 px-2 py-1.5 tabular text-slate-800" /></label>
}
