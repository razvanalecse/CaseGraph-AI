import { useEffect, useState } from 'react'
import { Building2, CheckCircle2, CircleDashed, Coins, Rocket, ShieldCheck } from 'lucide-react'
import { j } from '../http'

type Sec = { requirement: string; value: string; ok: boolean; where: string; todo: string | null }
type Data = {
  integration: { step: number; title: string; what: string; how: string[]; time: string }[]
  security: Sec[]
  cost: { engine: { analyses: number; median_ms: number | null; p90_ms: number | null }; usd_per_case_ai: number | null; spent_usd: number
    free_mode: string; ai_accuracy: number | null; free_accuracy: number | null }
  pilot: { weeks: string; phase: string; do: string; measure: string }[]
  bank_provides: string[]
}

const fmt = (n: number) => Math.round(n).toLocaleString('ro-RO')
const pct = (x: number | null) => x == null ? '–' : `${(x * 100).toFixed(1).replace('.', ',')}%`

export default function AdoptionView() {
  const [d, setD] = useState<Data | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [volume, setVolume] = useState(2000)
  const [aiShare, setAiShare] = useState(50)
  const [fx, setFx] = useState(4.6)
  useEffect(() => { j<Data>('/api/adoption').then(setD).catch(e => setErr(e.message)) }, [])
  if (err) return <div className="rounded-xl bg-rose-50 p-4 text-sm text-rose-700">{err}</div>
  if (!d) return <div className="p-6 text-sm text-slate-500">Se încarcă…</div>

  const usd = d.cost.usd_per_case_ai ?? 0.03
  const aiMonth = volume * (aiShare / 100) * usd * fx
  const engineMin = d.cost.engine.median_ms ? volume * d.cost.engine.median_ms / 60000 : null
  const done = d.security.filter(s => s.ok).length
  const card = 'rounded-2xl border border-slate-200 bg-white p-5'
  const h = (Icon: any, t: string) => <h2 className="mb-3 flex items-center gap-2 text-[15px] font-semibold text-slate-900"><Icon size={17} className="text-brand-600" />{t}</h2>
  const num = (label: string, v: number, set: (n: number) => void, step = 1) => (
    <label className="flex flex-col gap-1 text-[12px] text-slate-500">{label}
      <input type="number" value={v} step={step} min={0} onChange={e => set(Math.max(0, Number(e.target.value) || 0))}
        className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-[14px] text-slate-900" /></label>)

  return (
    <div className="space-y-5">
      <div className="flex items-start gap-4 rounded-2xl bg-gradient-to-r from-slate-800 to-slate-900 p-5 text-white">
        <Building2 size={30} className="shrink-0" />
        <div className="min-w-0">
          <div className="text-lg font-semibold">Cum adoptă banca CaseGraph AI</div>
          <div className="text-sm opacity-80">Integrare în trei pași, cerințele de securitate verificate pe instanța care rulează acum, costul măsurat pe dosar și un pilot ale cărui criterii le măsoară chiar sistemul.</div>
        </div>
      </div>

      <div className={card}>
        {h(Rocket, 'Integrare în trei pași')}
        <div className="grid gap-4 md:grid-cols-3">
          {d.integration.map(s => (
            <div key={s.step} className="rounded-xl bg-slate-50 p-4">
              <div className="flex items-center gap-2"><span className="flex h-6 w-6 items-center justify-center rounded-full bg-brand-600 text-[12px] font-bold text-white">{s.step}</span>
                <span className="text-[14px] font-semibold text-slate-900">{s.title}</span></div>
              <p className="mt-2 text-[13px] text-slate-600">{s.what}</p>
              <ul className="mt-2 space-y-1">{s.how.map((x, i) => <li key={i} className="break-words rounded bg-white px-2 py-1 font-mono text-[11.5px] text-slate-700">{x}</li>)}</ul>
              <div className="mt-2 text-[12px] font-medium text-slate-500">Durată: {s.time}</div>
            </div>))}
        </div>
      </div>

      <div className={card}>
        <div className="flex flex-wrap items-baseline justify-between gap-2">{h(ShieldCheck, 'Cerințe de securitate')}
          <span className="text-[12.5px] text-slate-500">{done} din {d.security.length} îndeplinite pe această instanță</span></div>
        <div className="divide-y divide-slate-100">
          {d.security.map(s => (
            <div key={s.requirement} className="flex flex-wrap items-start gap-x-3 gap-y-1 py-2.5">
              {s.ok ? <CheckCircle2 size={16} className="mt-0.5 shrink-0 text-emerald-600" /> : <CircleDashed size={16} className="mt-0.5 shrink-0 text-amber-600" />}
              <div className="min-w-0 flex-1">
                <div className="text-[13.5px] font-medium text-slate-900">{s.requirement}</div>
                <div className="text-[12.5px] text-slate-600">{s.value} <span className="text-slate-400">· {s.where}</span></div>
                {s.todo && <div className="text-[12.5px] font-medium text-amber-700">De făcut: {s.todo}</div>}
              </div>
            </div>))}
        </div>
      </div>

      <div className={card}>
        {h(Coins, 'Cost pe dosar')}
        <div className="grid gap-4 md:grid-cols-[1fr_1.3fr]">
          <div className="space-y-2 text-[13px] text-slate-600">
            <div><span className="font-medium text-slate-900">Motorul, fără AI: 0 lei.</span> Timp median {d.cost.engine.median_ms != null ? `${d.cost.engine.median_ms} ms` : '–'} pe dosar, măsurat pe {d.cost.engine.analyses} analize. {d.cost.free_mode}</div>
            <div><span className="font-medium text-slate-900">Cu agentul AI: ${usd.toFixed(3)} pe dosar</span>, măsurat într-o rulare live pe 50 de rapoarte reale (acuratețe {pct(d.cost.ai_accuracy)}, față de {pct(d.cost.free_accuracy)} gratuit).</div>
            <div className="text-[12px] text-slate-400">Cheltuit până acum în dezvoltare: ${d.cost.spent_usd.toFixed(2)}.</div>
          </div>
          <div className="rounded-xl bg-slate-50 p-4">
            <div className="grid grid-cols-3 gap-3">
              {num('Dosare pe lună', volume, setVolume, 100)}
              {num('% dosare cu AI', aiShare, n => setAiShare(Math.min(100, n)), 10)}
              {num('Curs lei / $', fx, setFx, 0.1)}
            </div>
            <div className="mt-4 grid grid-cols-2 gap-3">
              <div><div className="text-[12px] text-slate-500">Cost AI pe lună</div><div className="text-xl font-semibold text-slate-900">{fmt(aiMonth)} lei</div></div>
              <div><div className="text-[12px] text-slate-500">Timp de calcul pe lună</div><div className="text-xl font-semibold text-slate-900">{engineMin != null ? `${engineMin.toFixed(1).replace('.', ',')} min` : '–'}</div></div>
            </div>
            <div className="mt-2 text-[11.5px] text-slate-400">Volumul, procentul și cursul sunt ipotezele tale; costul pe dosar și timpul sunt măsurate. Economia de timp a analiștilor e pe pagina Eficiență și economii.</div>
          </div>
        </div>
      </div>

      <div className={card}>
        {h(Rocket, 'Plan de pilot, 6 săptămâni')}
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-left text-[13px]">
            <thead><tr className="border-b border-slate-200 text-[12px] text-slate-500"><th className="py-2 pr-3">Săpt.</th><th className="pr-3">Etapa</th><th className="pr-3">Ce se face</th><th>Ce măsurăm</th></tr></thead>
            <tbody>{d.pilot.map(p => <tr key={p.phase} className="border-b border-slate-100 align-top">
              <td className="py-2 pr-3 font-medium text-slate-900">{p.weeks}</td><td className="pr-3 font-medium text-slate-900">{p.phase}</td>
              <td className="pr-3 text-slate-600">{p.do}</td><td className="text-slate-600">{p.measure}</td></tr>)}</tbody>
          </table>
        </div>
        <div className="mt-4 text-[13px] font-medium text-slate-900">Ce aduce banca</div>
        <ul className="mt-1 list-disc space-y-0.5 pl-5 text-[13px] text-slate-600">{d.bank_provides.map((x, i) => <li key={i}>{x}</li>)}</ul>
      </div>
    </div>
  )
}
