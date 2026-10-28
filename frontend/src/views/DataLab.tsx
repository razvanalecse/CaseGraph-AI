import { PageSkeleton } from '../ui'
import { useEffect, useState } from 'react'
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { CheckCircle2, Database, FileStack, Files, Layers, ShieldCheck, XCircle } from 'lucide-react'
import { api } from '../api'
import { Kpi, Panel } from './Dashboard'

const KIND_STYLE: Record<string, string> = {
  'sintetic': 'bg-brand-50 text-brand-700', 'sintetic held-out': 'bg-violet-50 text-violet-700',
  'scanat (imagine)': 'bg-amber-50 text-amber-800', 'layout real': 'bg-emerald-50 text-emerald-700',
  'extern · 4 limbi': 'bg-sky-50 text-sky-700', 'real': 'bg-rose-50 text-rose-700', 'real public': 'bg-teal-50 text-teal-700',
}
export const FAMILY_RO: Record<string, string> = {
  s01: 'Totul consistent', s02: 'Salariu declarat diferit', s03: 'Salariu în două tranșe', s04: 'Brut în loc de net',
  s05: 'Plată decalată', s06: 'Nume angajator scris diferit', s07: 'Date de angajare diferite', s08: 'Tranzacții lipsă',
  s09: 'Adeverință expirată', s10: 'Identitate fără CNP', s11: 'Salariu în valută', s12: 'Probleme combinate',
  s13: 'Plătitor prescurtat', s14: 'Eroare de calcul pe fluturaș', s15: 'Salariu cash / alt cont', s16: 'Cont comun',
  s17: 'Lună cu primă', s18: 'Contract încetat', s19: 'Buletin expirat', s20: 'Plată stornată',
  s21: 'Document duplicat', s22: 'Fluturașul altei persoane',
}
const pct = (v?: number) => v == null ? '–' : `${(v * 100).toFixed(1)}%`

export default function DataLab() {
  const [ds, setDs] = useState<any[] | null>(null)
  const [bench, setBench] = useState<Record<string, any> | null>(null)
  useEffect(() => { fetch('/api/datasets').then(r => r.json()).then(setDs); api.benchmark().then(setBench) }, [])
  if (!ds) return <PageSkeleton />

  const live = ds.filter(d => d.available)
  const totals = live.reduce((a, d) => ({ cases: a.cases + d.cases, docs: a.docs + d.documents, pages: a.pages + d.pages }), { cases: 0, docs: 0, pages: 0 })
  const curve = [['Curat', 'test', 'bench_test'], ['Scan bun', 'scan_light', 'bench_test_scan_light'], ['Scan mediu', 'scan_medium', 'bench_test_scan_medium'], ['Scan slab', 'scan_heavy', 'bench_test_scan_heavy']]
    .map(([label, id, bk]) => {
      const d = ds.find(x => x.id === id)
      const b = bench?.[bk]?.systems
      return {
        name: label,
        'Extragere (valori corecte)': d?.extraction ? +(d.extraction.accuracy * 100).toFixed(1) : null,
        'B3 · verdict corect': b?.B3 ? +(b.B3.metrics.status_accuracy * 100).toFixed(1) : null,
        'B0 · verdict corect': b?.B0 ? +(b.B0.metrics.status_accuracy * 100).toFixed(1) : null,
      }
    })
  const fam = bench?.bench_test?.systems
  const famRows = fam?.B3?.per_family ? Object.keys(fam.B3.per_family) : []

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-8">
      <div>
        <h1 className="text-[24px] font-semibold tracking-tight text-slate-900">Laborator de date</h1>
        <p className="mt-1 max-w-3xl text-sm text-slate-500">Toate seturile pe care e testat sistemul, de la dosare sintetice curate la scanări degradate și formulare reale. Cifrele vin din rapoartele de evaluare, regenerate automat.</p>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Kpi icon={Database} label="Seturi de date" value={`${live.length}`} sub={`${ds.length - live.length} în așteptare (date reale)`} accent="#2556e0" />
        <Kpi icon={Layers} label="Dosare" value={totals.cases.toLocaleString('en-GB')} sub="cu ground truth complet" accent="#0ea5e9" />
        <Kpi icon={Files} label="Documente PDF" value={totals.docs.toLocaleString('en-GB')} sub="text, scanate și formulare reale" accent="#10b981" />
        <Kpi icon={FileStack} label="Pagini" value={totals.pages.toLocaleString('en-GB')} sub="citite automat, cu proveniență" accent="#f59e0b" />
      </div>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {ds.map(d => (
          <div key={d.id} className={`overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-[0_1px_2px_rgba(16,24,40,.04)] ${d.available ? '' : 'opacity-70'}`}>
            <div className="flex gap-4 p-4">
              <div className="h-28 w-20 shrink-0 overflow-hidden rounded-lg border border-slate-200 bg-slate-50">
                {d.available ? <img src={`/api/datasets/${d.id}/thumb.png`} className="h-full w-full object-cover object-top" alt="" /> : <div className="flex h-full items-center justify-center text-[10px] text-slate-400">gol</div>}
              </div>
              <div className="min-w-0">
                <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${KIND_STYLE[d.kind] ?? 'bg-slate-100 text-slate-600'}`}>{d.kind}</span>
                <div className="mt-1.5 text-[14px] font-semibold leading-snug text-slate-900">{d.name}</div>
                <div className="mt-1 text-[11.5px] text-slate-500">{d.cases ? `${d.cases} dosare · ` : ''}{d.documents} documente · {d.pages} pagini</div>
                <div className="text-[11px] text-slate-400">Licență: {d.license}</div>
              </div>
            </div>
            <p className="px-4 text-[12px] leading-relaxed text-slate-600">{d.desc}</p>
            {d.extraction?.rules_accuracy != null && (
              <div className="mx-4 mt-2 rounded-lg bg-teal-50 px-3 py-2 text-[11.5px] text-teal-800">
                Doar reguli: <b>{pct(d.extraction.rules_accuracy)}</b> → reguli + agent LLM: <b>{pct(d.extraction.agent_accuracy)}</b> ({d.extraction.fields} câmpuri reale)
                {d.kleister_runs?.length > 0 && (
                  <div className="mt-1.5 space-y-0.5 border-t border-teal-200 pt-1.5">
                    {d.kleister_runs.map((k: any) => <div key={k.label} className="flex justify-between"><span>{k.label}</span><span className="tabular"><b>{pct(k.accuracy)}</b> · {k.wrong} greșite</span></div>)}
                    {d.kleister_pooled && <div className="flex justify-between font-semibold"><span>versiunea finală · {d.kleister_pooled.total} câmpuri</span><span className="tabular">{pct(d.kleister_pooled.accuracy)} (IÎ 95%: {pct(d.kleister_pooled.ci95[0])}–{pct(d.kleister_pooled.ci95[1])})</span></div>}
                    {d.kleister_free && <div className="flex justify-between font-semibold"><span>{d.kleister_free.label}{d.kleister_free.before != null && <span className="font-normal"> · înainte {pct(d.kleister_free.before)}</span>}</span><span className="tabular">{pct(d.kleister_free.accuracy)} (IÎ 95%: {pct(d.kleister_free.ci95[0])}–{pct(d.kleister_free.ci95[1])})</span></div>}
                    <div className="text-[10.5px] text-teal-700">Fiecare versiune testată pe alte rapoarte nevăzute; ±5 puncte e variație de eșantion.</div>
                  </div>
                )}
              </div>
            )}
            <div className="mt-3 grid grid-cols-3 border-t border-slate-100 text-center">
              <Metric label="valori corecte" value={d.extraction?.accuracy != null ? pct(d.extraction.accuracy) : d.extraction?.agent_tx ? `${d.extraction.agent_tx[0]}/${d.extraction.agent_tx[1]} tx` : '–'} />
              <Metric label="valori greșite" value={d.extraction?.wrong != null ? String(d.extraction.wrong) : '–'} good={d.extraction?.wrong === 0} />
              <Metric label="verdict B3" value={pct(d.verdict?.B3)} />
            </div>
          </div>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-5">
        <Panel title="Curba de robustețe" sub="Același set de test, de la PDF curat la fotografie de telefon" className="lg:col-span-3">
          <div className="h-72">
            <ResponsiveContainer>
              <LineChart data={curve} margin={{ top: 10, right: 20 }}>
                <CartesianGrid stroke="#f1f5f9" vertical={false} />
                <XAxis dataKey="name" tick={{ fontSize: 12, fill: '#64748b' }} axisLine={false} tickLine={false} />
                <YAxis domain={[60, 100]} unit="%" tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} width={45} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Line isAnimationActive={false} type="monotone" dataKey="B3 · verdict corect" stroke="#2556e0" strokeWidth={3} dot={{ r: 5 }} connectNulls />
                <Line isAnimationActive={false} type="monotone" dataKey="Extragere (valori corecte)" stroke="#10b981" strokeWidth={2} dot={{ r: 4 }} connectNulls />
                <Line isAnimationActive={false} type="monotone" dataKey="B0 · verdict corect" stroke="#94a3b8" strokeWidth={2} strokeDasharray="5 4" dot={{ r: 4 }} connectNulls />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <p className="text-[11.5px] text-slate-500">Scanările sunt citite cu OCR local, cu îndreptare automată a paginii. Valorile nesigure sunt aruncate, nu ghicite; checksum-urile CNP/IBAN/CUI prind cifrele citite greșit.</p>
        </Panel>
        <Panel title="Garanția de siguranță" sub="Câte dosare au fost închise greșit" className="lg:col-span-2">
          <div className="space-y-2.5">
            {ds.filter(d => d.unsupported).map(d => (
              <div key={d.id} className="flex items-center gap-3 text-[13px]">
                <ShieldCheck size={16} className={d.unsupported.B3 === 0 ? 'text-emerald-500' : 'text-amber-500'} />
                <span className="flex-1 text-slate-600">{d.name}</span>
                <span className={`font-semibold tabular ${d.unsupported.B3 === 0 ? 'text-emerald-600' : 'text-amber-600'}`}>{pct(d.unsupported.B3)}</span>
                <span className="w-16 text-right text-[11px] tabular text-slate-400">B0 {pct(d.unsupported.B0)}</span>
              </div>
            ))}
          </div>
          <p className="mt-3 text-[11.5px] text-slate-500">„Închis greșit” înseamnă statut consistent sau explicat acolo unde, de fapt, exista o problemă sau lipseau dovezi. Aceasta e eroarea cea mai scumpă pentru o bancă. Mai mic e mai bine.</p>
        </Panel>
      </div>

      {famRows.length > 0 && (
        <Panel title="Scorecard pe tipuri de caz, inclusiv excepții" sub={`Setul de test nevăzut · ${bench?.bench_test?.n_cases} dosare · verdict corect pe toate verificările`}>
          <div className="grid gap-2 md:grid-cols-2 xl:grid-cols-3">
            {famRows.map(f => {
              const b3 = fam.B3.per_family[f], b0 = fam.B0?.per_family?.[f]
              const ok = b3.accuracy === 1
              return (
                <div key={f} className="flex items-center gap-3 rounded-xl border border-slate-100 px-3 py-2">
                  {ok ? <CheckCircle2 size={18} className="text-emerald-500" /> : <XCircle size={18} className="text-amber-500" />}
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-[13px] font-medium text-slate-800">{FAMILY_RO[f] ?? f}</div>
                    <div className="text-[11px] text-slate-400">{b3.cases} dosare · {b3.findings} verificări</div>
                  </div>
                  <div className="text-right">
                    <div className={`text-[13px] font-bold tabular ${ok ? 'text-emerald-600' : 'text-amber-600'}`}>{pct(b3.accuracy)}</div>
                    {b0 && <div className="text-[10.5px] tabular text-slate-400">B0 {pct(b0.accuracy)}</div>}
                  </div>
                </div>
              )
            })}
          </div>
          <p className="mt-3 text-[11.5px] text-slate-500">„Plătitor prescurtat” cere agentul investigator (LLM); fără el, sistemul cere documente în loc să ghicească.</p>
        </Panel>
      )}
    </div>
  )
}

function Metric({ label, value, good }: { label: string; value: string; good?: boolean }) {
  return (
    <div className="py-2.5">
      <div className={`text-[15px] font-bold tabular ${good ? 'text-emerald-600' : 'text-slate-900'}`}>{value}</div>
      <div className="text-[10px] uppercase tracking-wider text-slate-400">{label}</div>
    </div>
  )
}
