import { useEffect, useMemo, useState } from 'react'
import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Clock, Gauge, Hand, Sparkles, UserCheck, Users, Wallet, FileText } from 'lucide-react'
import { Panel } from '../ui'
import { j } from '../http'
import LearningCard from './LearningCard'

const load = (k: string, d: any) => { try { return JSON.parse(localStorage.getItem(k) ?? 'null') ?? d } catch { return d } }
const save = (k: string, v: any) => { try { localStorage.setItem(k, JSON.stringify(v)) } catch { /* private mode */ } }

export default function EfficiencyView() {
  const [d, setD] = useState<any>(null)
  const [mins, setMins] = useState<Record<string, number>>(() => load('cg.eff.mins', {}))
  const [monthly, setMonthly] = useState<number>(() => load('cg.eff.monthly', 2000))
  const [rate, setRate] = useState<number>(() => load('cg.eff.rate', 60))
  const [aiShare, setAiShare] = useState<number>(() => load('cg.eff.aishare', 50))
  const [fx, setFx] = useState<number>(() => load('cg.eff.fx', 4.6))
  const [card, setCard] = useState<any>(null)
  useEffect(() => { j('/api/efficiency').then(setD); j('/api/model-card').then(setCard).catch(() => null) }, [])
  useEffect(() => { save('cg.eff.mins', mins); save('cg.eff.monthly', monthly); save('cg.eff.rate', rate); save('cg.eff.aishare', aiShare); save('cg.eff.fx', fx) }, [mins, monthly, rate, aiShare, fx])
  const rows = useMemo(() => (d?.tasks ?? []).map((t: any) => {
    const m = mins[t.id] ?? t.minutes
    return { ...t, m, hours: t.auto * m / 60, share: t.volume ? t.auto / t.volume : 0 }
  }), [d, mins])
  if (!d) return <div className="mx-auto max-w-7xl space-y-4 p-8">{[0, 1, 2].map(i => <div key={i} className="h-36 animate-pulse rounded-2xl bg-slate-100" />)}</div>
  const hours = rows.reduce((s: number, r: any) => s + r.hours, 0)
  const perCase = d.cases ? hours / d.cases : 0
  const monthHours = perCase * monthly
  const fte = monthHours / 160
  const aiPerCase = d.cases ? d.ai_cost.spent_usd / Math.max(d.runs, 1) : 0

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-8">
      <div className="flex flex-wrap items-end gap-4">
        <div>
          <h1 className="text-[24px] font-semibold tracking-tight text-slate-900">Cât din munca repetitivă cu documente preiau agenții</h1>
          <p className="mt-1 max-w-3xl text-sm text-slate-500">Volumele sunt numărate din activitatea reală a aplicației ({d.cases} dosare, {d.runs} analize). Minutele manuale pe sarcină pornesc de la ipoteze prudente pentru documente lizibile; nu sunt durate măsurate. Sunt valori pe care le poți ajusta după realitatea din echipa ta; totul se recalculează instant.</p>
        </div>
        <a href={`/api/executive.pdf?monthly=${monthly}&rate=${rate}&fx=${fx}&ai_share=${aiShare / 100}`} target="_blank" rel="noreferrer"
          className="ml-auto inline-flex items-center gap-2 rounded-lg bg-ink-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-ink-800"><FileText size={16} /> Raport pentru conducere (PDF)</a>
      </div>

      <div className="grid gap-3 md:grid-cols-4">
        <Big icon={Clock} label={`Potențial estimat (${d.cases} dosare)`} value={`${hours.toFixed(0)} h`} sub={`${(perCase * 60).toFixed(0)} minute pe dosar`} />
        <Big icon={Users} label={`Echivalent echipă la ${monthly.toLocaleString('ro-RO')} dosare/lună`} value={`${fte.toLocaleString('ro-RO', { maximumFractionDigits: 1 })} norme`} sub="normă = 160 de ore pe lună" />
        <Big icon={Wallet} label="Valoarea timpului economisit / lună" value={`${Math.round(monthHours * rate).toLocaleString('ro-RO')} lei`} sub={`la ${rate} lei pe oră`} />
        <Big icon={Sparkles} label="Cost AI pe dosar" value={`$${(card?.cost?.usd_per_report_live ?? aiPerCase).toFixed(3)}`} sub={(() => {
          const rr = card?.evaluation?.real_reports, same = rr?.free_same_reports, ai = rr?.ai
          const p = (x: number) => `${(x * 100).toFixed(1).replace('.', ',')}%`
          return same && ai ? `corect pe ${ai.reports} rapoarte reale noi: ${p(same.accuracy)} fără AI (gratuit), ${p(ai.accuracy)} cu AI`
            : 'fără AI, modul de bază rămâne funcțional'
        })()} />
      </div>

      <RoiPanel monthly={monthly} setMonthly={setMonthly} rate={rate} setRate={setRate} aiShare={aiShare} setAiShare={setAiShare} fx={fx} setFx={setFx}
        hoursPerCase={perCase} usdPerCase={card?.cost?.usd_per_report_live ?? aiPerCase} measured={card?.cost?.usd_per_report_live != null} />

      <LearningCard canEdit={true} />

      <Panel title="Sarcinile repetitive, una câte una" sub="ce făcea omul înainte, cât din volum face acum sistemul și cum">
        <table className="w-full text-sm">
          <thead className="text-left text-[11px] uppercase tracking-wider text-slate-400">
            <tr><th className="pb-2">Sarcină</th><th className="px-3 text-right">Volum</th><th className="px-3">Automat</th><th className="px-3 text-right">Min. manual / unitate</th><th className="px-3 text-right">Ore preluate</th><th className="pl-3">Cum</th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((r: any) => (
              <tr key={r.id}>
                <td className="py-2.5 pr-3 font-medium text-slate-800">{r.task}</td>
                <td className="whitespace-nowrap px-3 text-right tabular text-slate-600">{r.volume.toLocaleString('ro-RO')} <span className="text-[11px] text-slate-400">{r.unit}</span></td>
                <td className="px-3"><div className="flex items-center gap-2"><div className="h-2 w-24 rounded-full bg-slate-100"><div className="h-2 rounded-full bg-emerald-500" style={{ width: `${r.share * 100}%` }} /></div><span className="text-[12px] tabular text-slate-500">{Math.round(r.share * 100)}%</span></div></td>
                <td className="px-3 text-right"><input type="number" step="0.1" min={0} value={r.m} onChange={e => setMins({ ...mins, [r.id]: Number(e.target.value) })} className="w-16 rounded-lg border border-slate-200 px-2 py-1 text-right text-[12.5px] tabular" /></td>
                <td className="whitespace-nowrap px-3 text-right font-semibold tabular text-emerald-700">{r.hours.toFixed(1)} h</td>
                <td className="max-w-xs pl-3 text-[12px] text-slate-500">{r.how}</td>
              </tr>))}
          </tbody>
        </table>
      </Panel>

      <div className="grid gap-5 lg:grid-cols-2">
        <Panel title="Unde se duc orele economisite" sub="ore preluate pe sarcină">
          <div className="h-72"><ResponsiveContainer><BarChart data={rows} layout="vertical" margin={{ left: 40 }}>
            <XAxis type="number" fontSize={11} /><YAxis type="category" dataKey="task" width={210} fontSize={11} tickFormatter={(t: string) => t.length > 34 ? t.slice(0, 33) + '…' : t} />
            <Tooltip formatter={(v: any) => `${Number(v).toFixed(1)} h`} />
            <Bar isAnimationActive={false} dataKey="hours" radius={[0, 6, 6, 0]}>{rows.map((_: any, i: number) => <Cell key={i} fill={['#2556e0', '#10b981', '#f59e0b', '#06b6d4', '#0ea5e9', '#f43f5e', '#64748b', '#22c55e', '#eab308'][i % 9]} />)}</Bar>
          </BarChart></ResponsiveContainer></div>
        </Panel>
        <Panel title="Unde rămâne omul" sub="munca de judecată, nu de copiere">
          <div className="grid grid-cols-2 gap-3">
            <Small icon={UserCheck} label="Dosare la analist" value={d.human.cases_for_review} sub="neconcordanțe neexplicate sau documente editate" />
            <Small icon={Hand} label="Întrebări deschise" value={d.human.open_questions} sub="verificări care cer un document sau o decizie" />
            <Small icon={Gauge} label="Fără probleme deschise" value={d.routing.clear} sub="dosare pregătite pentru decizie, necesită validarea analistului" />
            <Small icon={Users} label="Mesaje om-la-om cu clienții" value={d.human.messages} sub="unde asistentul a predat discuția" />
          </div>
          <p className="mt-4 text-[12.5px] leading-relaxed text-slate-600">Agenții preiau sortarea, copierea și compararea. Omul primește doar excepțiile, cu dovezile deja decupate din PDF și cu cererea către client deja scrisă. Nicio decizie de credit nu se ia automat.</p>
        </Panel>
      </div>
    </div>
  )
}

function Big({ icon: Icon, label, value, sub }: { icon: any; label: string; value: string; sub: any }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <div className="flex items-center gap-2 text-[12px] font-medium text-slate-500"><Icon size={15} className="text-brand-600" />{label}</div>
      <div className="mt-2 text-[26px] font-semibold leading-none tabular text-slate-900">{value}</div>
      <div className="mt-1.5 text-[11.5px] text-slate-500">{sub}</div>
    </div>
  )
}

function Small({ icon: Icon, label, value, sub }: { icon: any; label: string; value: number; sub: string }) {
  return (
    <div className="rounded-2xl border border-slate-200 p-3">
      <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500"><Icon size={13} />{label}</div>
      <div className="mt-1 text-2xl font-bold tabular text-slate-900">{value}</div>
      <div className="text-[11px] text-slate-400">{sub}</div>
    </div>
  )
}


function RoiPanel(p: { monthly: number; setMonthly: (v: number) => void; rate: number; setRate: (v: number) => void; aiShare: number; setAiShare: (v: number) => void
  fx: number; setFx: (v: number) => void; hoursPerCase: number; usdPerCase: number; measured: boolean }) {
  const lei = (v: number) => `${Math.round(v).toLocaleString('ro-RO')} lei`
  const hours = p.hoursPerCase * p.monthly
  const value = hours * p.rate
  const aiCost = p.monthly * (p.aiShare / 100) * p.usdPerCase * p.fx
  const net = value - aiCost
  const ratio = aiCost > 0 ? value / aiCost : null
  const field = (label: string, v: number, set: (v: number) => void, suffix: string, step = 1) => (
    <label className="block text-[12px] text-slate-500">{label}
      <div className="mt-1 flex items-center rounded-lg border border-slate-200 bg-white px-2.5"><input type="number" step={step} min={0} value={v} onChange={e => set(Number(e.target.value) || 0)}
        className="w-full py-1.5 text-[14px] font-semibold tabular text-slate-900 outline-none" /><span className="whitespace-nowrap text-[12px] text-slate-400">{suffix}</span></div></label>)
  return (
    <Panel title="Calculator de economii" sub="ipotezele tale, cifrele noastre măsurate: timpul pe dosar vine din activitatea aplicației, costul AI din rularea reală">
      <div className="grid gap-6 lg:grid-cols-[1fr_1.4fr]">
        <div className="grid grid-cols-2 gap-3">
          {field('Dosare pe lună', p.monthly, p.setMonthly, 'dosare')}
          {field('Cost orar al analistului', p.rate, p.setRate, 'lei / oră')}
          {field('Dosare citite și cu AI plătit', p.aiShare, p.setAiShare, '%')}
          {field('Curs USD', p.fx, p.setFx, 'lei / $', 0.01)}
          <div className="col-span-2 rounded-lg bg-slate-50 px-3 py-2 text-[11.5px] leading-relaxed text-slate-500">
            Timp economisit pe dosar: <b>{Math.round(p.hoursPerCase * 60)} min</b> (din tabelul de mai jos). Cost AI pe dosar: <b>${p.usdPerCase.toFixed(3)}</b>{p.measured ? ' (măsurat pe 50 de rapoarte reale)' : ''}.
            Restul verificărilor (reguli, criminalistică, rețea, cash-flow) nu costă nimic.</div>
        </div>
        <div className="grid grid-cols-2 gap-3">
          {[['Ore economisite pe lună', `${Math.round(hours).toLocaleString('ro-RO')} h`, `≈ ${(hours / 160).toFixed(1)} normă întreagă`],
            ['Valoarea timpului economisit', lei(value), 'pe lună'],
            ['Cost AI', lei(aiCost), `pe lună · ${(p.monthly ? aiCost / p.monthly : 0).toLocaleString('ro-RO', { maximumFractionDigits: 2 })} lei / dosar în medie`],
            ['Câștig net', lei(net), `pe lună · ${lei(net * 12)} pe an`]].map(([l, v, sub], k) => (
            <div key={l} className={`rounded-xl p-4 ${k === 3 ? 'bg-emerald-600 text-white' : 'bg-slate-50'}`}>
              <div className={`text-[11px] font-semibold uppercase tracking-wider ${k === 3 ? 'text-emerald-100' : 'text-slate-500'}`}>{l}</div>
              <div className={`mt-1 text-2xl font-bold tabular ${k === 3 ? 'text-white' : 'text-slate-900'}`}>{v}</div>
              <div className={`text-[12px] ${k === 3 ? 'text-emerald-100' : 'text-slate-500'}`}>{sub}</div></div>))}
          {ratio != null && <div className="col-span-2 text-[12.5px] text-slate-600">Fiecare leu cheltuit pe AI aduce aproximativ <b className="text-slate-900">{Math.round(ratio).toLocaleString('ro-RO')} lei</b> în timp economisit.</div>}
        </div>
      </div>
    </Panel>
  )
}
