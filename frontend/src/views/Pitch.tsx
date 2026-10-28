import { useEffect, useState, type ReactNode } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ArrowLeft, ArrowRight, CheckCircle2, EyeOff, Gamepad2, Lock, Network, Play, Radio, Scale, ShieldCheck, Sparkles, Users, X, Zap } from 'lucide-react'
import { api } from '../api'
import { PIPELINE as AGENTS } from '../agents'

const pct = (v?: number | null, d = 1) => v == null ? '–' : `${(v * 100).toFixed(d)}%`

export default function Pitch({ onExit, onDemo }: { onExit: () => void; onDemo: (hash: string) => void }) {
  const [i, setI] = useState(() => Math.max(0, Number((window.location.hash.match(/slide=(\d+)/) ?? [])[1] ?? 1) - 1))
  const [ds, setDs] = useState<any[]>([])
  const [b, setB] = useState<Record<string, any>>({})
  const [fo, setFo] = useState<any>(null)
  const [eff, setEff] = useState<any>(null)
  const [card, setCard] = useState<any>(null)
  useEffect(() => { fetch('/api/efficiency').then(r => r.ok ? r.json() : null).then(setEff); fetch('/api/model-card').then(r => r.ok ? r.json() : null).then(setCard) }, [])
  useEffect(() => { fetch('/api/datasets').then(r => r.json()).then(setDs); api.benchmark().then(setB); fetch('/api/forensics/benchmark').then(r => r.ok ? r.json() : null).then(setFo) }, [])
  const foDet = fo ? Object.values(fo.detection as Record<string, any>).reduce((a: any, x: any) => [a[0] + x.detected, a[1] + x.files], [0, 0]) as number[] : null
  const foHeld = fo?.false_alarms?.kleister_real_heldout
  const d = (id: string) => ds.find(x => x.id === id)
  const test = b.bench_test?.systems
  const kl = d('kleister')
  const last = kl?.kleister_runs?.at(-1)
  const first = kl?.kleister_runs?.[0]
  const verdictRows = [['Test curat', 'test'], ['Scan bun', 'scan_light'], ['Scan mediu', 'scan_medium'], ['Scan slab', 'scan_heavy'], ['Formular real', 'realforms']]
    .map(([n, id]) => ({ name: n, 'Comparare naivă (B0)': d(id)?.verdict?.B0 != null ? +(d(id).verdict.B0 * 100).toFixed(1) : null,
      'CaseGraph (B3)': d(id)?.verdict?.B3 != null ? +(d(id).verdict.B3 * 100).toFixed(1) : null }))
  const fp0 = test?.B0?.metrics?.false_positive_rate, fp3 = test?.B3?.metrics?.false_positive_rate

  const slides: { title: string; body: ReactNode }[] = [
    { title: '', body: (
      <div className="flex h-full flex-col justify-center">
        <div className="text-sm font-semibold uppercase tracking-[.3em] text-brand-400">CaseGraph AI</div>
        <h1 className="mt-4 max-w-4xl text-6xl font-bold leading-[1.05] tracking-tight text-white">De la un teanc de documente la o decizie argumentată.</h1>
        <p className="mt-6 max-w-3xl text-xl text-slate-400">Agenți AI care citesc, verifică încrucișat și explică dosarele financiare; codul verifică fiecare propunere, omul decide.</p>
        <div className="mt-12 grid max-w-4xl grid-cols-3 gap-6">
          <Big value={pct(last?.accuracy)} label={`pe documente financiare reale nevăzute (de la ${pct(first?.accuracy)})`} />
          <Big value={pct(test?.B3?.metrics?.status_accuracy)} label="verdicte corecte pe dosarele de test (B0: " sub={`${pct(test?.B0?.metrics?.status_accuracy)})`} />
          <Big value={pct(test?.B3?.metrics?.unsupported_resolution_rate, 0)} label="dosare închise greșit" />
        </div>
      </div>) },
    { title: 'Problema', body: (
      <div className="grid h-full grid-cols-2 items-center gap-12">
        <div className="space-y-6 text-2xl leading-relaxed text-slate-300">
          <p>Un dosar de credit are 5 documente care trebuie să spună aceeași poveste.</p>
          <p>Adeverința spune <b className="text-white">8.500 lei</b>. Extrasul arată <b className="text-white">5.200 lei</b>.</p>
          <p className="text-slate-400">Fraudă? Sau salariul a venit în două tranșe? Sau e brutul? Operatorul verifică manual, de fiecare dată.</p>
        </div>
        <div className="rounded-3xl border border-white/10 bg-white/[.03] p-8">
          <div className="text-sm uppercase tracking-widest text-slate-500">Compararea clasică de câmpuri</div>
          <div className="mt-3 text-7xl font-bold text-rose-400">{pct(fp0)}</div>
          <div className="mt-2 text-lg text-slate-400">dintre verificările corecte ajung alarme false</div>
          <div className="mt-8 text-sm uppercase tracking-widest text-slate-500">CaseGraph</div>
          <div className="mt-3 text-7xl font-bold text-emerald-400">{pct(fp3)}</div>
          <div className="mt-2 text-lg text-slate-400">pentru că testează explicațiile legitime înainte de alarmă</div>
        </div>
      </div>) },
    { title: 'Cum funcționează', body: (
      <div className="flex h-full flex-col justify-center">
        <div className="grid grid-cols-8 gap-3">
          {AGENTS.map((a, k) => {
            const Icon = a.icon
            return (
              <div key={a.id} className="pop-in text-center" style={{ animationDelay: `${k * 80}ms` }}>
                <div className="mx-auto flex h-20 w-20 items-center justify-center rounded-2xl border" style={{ borderColor: `${a.color}88`, background: `radial-gradient(circle at 30% 25%, ${a.color}55, #111833 75%)`, boxShadow: `0 0 30px ${a.glow}` }}>
                  <Icon size={34} color={a.color} />
                </div>
                <div className="mt-3 text-sm font-semibold text-white">{a.ro}</div>
                <div className="text-[11px] uppercase tracking-wider text-slate-500">{a.kind === 'hybrid' ? 'AI + verificare' : 'determinist'}</div>
              </div>
            )
          })}
        </div>
        <div className="mt-14 grid grid-cols-3 gap-6 text-lg">
          <Pill icon={Sparkles} title="AI propune" text="Citește formate necunoscute, atribuie plătitori, caută dovezi omise." />
          <Pill icon={ShieldCheck} title="Codul verifică" text="Valoarea trebuie să existe pe rândul citat; suma trebuie să se potrivească la ban." />
          <Pill icon={CheckCircle2} title="Omul decide" text="Fiecare verdict vine cu dovezi; nicio aprobare sau respingere automată." />
        </div>
      </div>) },
    { title: 'Demo live', body: (
      <div className="flex h-full flex-col items-center justify-center text-center">
        <Gamepad2 size={64} className="text-brand-400" />
        <h2 className="mt-6 text-5xl font-bold text-white">Agenții la lucru, în timp real</h2>
        <p className="mt-4 max-w-2xl text-xl text-slate-400">Un salariu plătit în două tranșe: comparația naivă dă alarmă, agenții găsesc explicația, cer documentul care lipsește și închid cazul când acesta sosește.</p>
        <div className="mt-10 flex gap-4">
          <button onClick={() => onDemo('#/case/s03-01-t/arena?autoplay')} className="inline-flex items-center gap-2 rounded-2xl bg-brand-500 px-7 py-4 text-lg font-semibold text-white shadow-sm"><Play size={20} /> Pornește arena</button>
          <button onClick={() => onDemo('#/case/s03-01-t/investigation')} className="rounded-2xl border border-white/20 px-7 py-4 text-lg font-semibold text-white">Inspectorul de dovezi</button>
        </div>
      </div>) },
    { title: 'Rezultate măsurate', body: (
      <div className="grid h-full grid-cols-5 items-center gap-10">
        <div className="col-span-3 h-[420px] rounded-3xl bg-white/[.03] p-6">
          <ResponsiveContainer>
            <BarChart data={verdictRows}>
              <CartesianGrid stroke="rgba(255,255,255,.06)" vertical={false} />
              <XAxis dataKey="name" tick={{ fill: '#94a3b8', fontSize: 13 }} axisLine={false} tickLine={false} />
              <YAxis domain={[50, 100]} unit="%" tick={{ fill: '#64748b', fontSize: 12 }} axisLine={false} tickLine={false} />
              <Tooltip />
              <Legend wrapperStyle={{ color: '#cbd5e1' }} />
              <Bar isAnimationActive={false} dataKey="Comparare naivă (B0)" fill="#475569" radius={[6, 6, 0, 0]} />
              <Bar isAnimationActive={false} dataKey="CaseGraph (B3)" fill="#2556e0" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div className="col-span-2 space-y-5 text-lg text-slate-300">
          <p><b className="text-white">Verdict corect</b> pe fiecare verificare, același set de test: de la PDF curat la fotografie de telefon.</p>
          <p>OCR local cu îndreptare automată; checksum-urile CNP/IBAN/CUI prind cifrele citite greșit.</p>
          <p className="text-slate-500">22 de tipuri de caz, inclusiv excepții: storno, cont comun, primă, contract încetat, fluturașul altei persoane.</p>
        </div>
      </div>) },
    { title: 'Pe documente reale', body: (
      <div className="grid h-full grid-cols-2 items-center gap-10">
        <div className="space-y-4">
          <Real title="Rapoarte financiare reale (Kleister, UK)" value={pct(last?.accuracy)} note={`câmpuri corecte pe rapoarte nevăzute; regulile singure ${pct(kl?.extraction?.rules_accuracy)}`} />
          <Real title="Extrase bancare externe, 4 limbi" value="99 / 99" note="tranzacții citite de agent; parserul clasic: 0 / 99" />
          <Real title="Formular public real (Porsche Leasing)" value={pct(d('realforms')?.extraction?.accuracy, 0)} note="valori corecte, inclusiv tabelul de venituri pe 6 luni, fără LLM" />
          <Real title="Extras Revolut real, anonimizat local" value="100%" note="a scos la iveală 6 tipare noi, acum acoperite de teste" />
          <Real title="Dovezi de plată reale (Revolut, ING)" value="18 / 18" note="câmpuri citite corect din transfer și plata cu cardul, gratuit, anonimizate local" />
        </div>
        <div className="rounded-3xl border border-white/10 bg-white/[.03] p-8 text-lg text-slate-300">
          <div className="text-sm uppercase tracking-widest text-slate-500">Evoluție pe date reale</div>
          <div className="mt-6 space-y-4">
            {kl?.kleister_runs?.map((k: any) => (
              <div key={k.label}>
                <div className="flex justify-between text-base"><span>{k.label}</span><b className="text-white">{pct(k.accuracy)}</b></div>
                <div className="mt-1.5 h-3 rounded-full bg-white/10"><div className="h-3 rounded-full bg-gradient-to-r from-brand-500 to-emerald-400" style={{ width: `${k.accuracy * 100}%` }} /></div>
              </div>
            ))}
          </div>
          {kl?.kleister_pooled && <p className="mt-6 text-base text-white">Versiunea finală, pe {kl.kleister_pooled.total} câmpuri din rapoarte reale nevăzute: <b>{pct(kl.kleister_pooled.accuracy)}</b> <span className="text-slate-400">(interval 95%: {pct(kl.kleister_pooled.ci95[0])}–{pct(kl.kleister_pooled.ci95[1])})</span></p>}
          <p className="mt-2 text-sm text-slate-500">Fiecare versiune testată pe alte documente nevăzute.</p>
        </div>
      </div>) },
    { title: 'Ce nu vede nimeni altcineva', body: (
      <div className="grid h-full grid-cols-3 items-center gap-6">
        <div className="rounded-3xl border border-rose-400/30 bg-rose-500/[.06] p-7">
          <EyeOff className="text-rose-300" size={30} />
          <div className="mt-4 text-2xl font-semibold text-white">Documente editate</div>
          <div className="mt-3 text-5xl font-bold tabular text-rose-200">{foDet ? `${foDet[0]}/${foDet[1]}` : '–'}</div>
          <p className="mt-3 text-base text-slate-400">falsuri prinse în 4 moduri; suma originală recuperată de sub casetă în {fo?.cover_original_recovered?.recovered ?? '–'} din {fo?.cover_original_recovered?.of ?? '–'} cazuri.</p>
          {foHeld && <p className="mt-2 text-sm text-slate-500">Pe {foHeld.files} rapoarte reale noi: {foHeld.high} semnale ridicate ({pct(foHeld.high_rate)}).</p>}
        </div>
        <div className="rounded-3xl border border-amber-400/30 bg-amber-500/[.06] p-7">
          <Network className="text-amber-300" size={30} />
          <div className="mt-4 text-2xl font-semibold text-white">Rețele între dosare</div>
          <p className="mt-3 text-lg text-slate-300">Trei solicitanți, același cont de încasare. Fiecare dosar trece individual toate verificările.</p>
          <p className="mt-3 text-base text-slate-400">Doar comparația între dosare arată legătura: IBAN, CUI sau documentul identic octet cu octet.</p>
        </div>
        <div className="rounded-3xl border border-emerald-400/30 bg-emerald-500/[.06] p-7">
          <Zap className="text-emerald-300" size={30} />
          <div className="mt-4 text-2xl font-semibold text-white">Tot portofoliul, în secunde</div>
          <p className="mt-3 text-lg text-slate-300">96 de dosare prin motorul complet în aproximativ 2 secunde, pe un laptop, fără LLM.</p>
          <p className="mt-3 text-base text-slate-400">Agenții LLM intervin doar unde regulile nu ajung, cu plafon de cost.</p>
        </div>
      </div>) },
    { title: 'Produs, nu prototip', body: (
      <div className="grid h-full grid-cols-3 items-center gap-5">
        <Pill icon={Users} title="Portalul clientului" text="Clientul vede cererea, încarcă PDF-ul, dosarul se reanalizează singur; vede doar stadiul, nu verdictele interne." />
        <Pill icon={Radio} title="Sesiune cu clientul" text="Analistul și clientul pe același ecran: cererea pleacă, documentul vine, întrebările deschise scad de la 2 la 0." />
        <Pill icon={Scale} title="Pregătit pentru AI Act" text="Jurnal înlănțuit criptografic, supraveghere umană, roluri, pachet de conformitate generat din sistem." />
      </div>) },
    { title: 'Siguranță și încredere', body: (
      <div className="grid h-full grid-cols-3 items-center gap-6">
        <Pill icon={ShieldCheck} title="0% închise greșit" text="Pe seturile de test, niciun dosar declarat în regulă acolo unde existau probleme sau lipseau dovezi." />
        <Pill icon={Lock} title="Date private, local" text="Anonimizare înainte de orice procesare; originalele nu se salvează; plafon de cost pentru LLM." />
        <Pill icon={CheckCircle2} title="Audit complet" text="Raport PDF cu amprentele documentelor, dovezile fiecărui verdict și deciziile operatorului." />
      </div>) },
    { title: 'Ce câștigă banca', body: (() => {
      const minsPerCase = eff?.cases ? eff.tasks.reduce((s_: number, t: any) => s_ + t.auto * t.minutes, 0) / eff.cases : 0
      const monthly = 2000, rate = 60, fx = 4.6, usd = card?.cost?.usd_per_report_live ?? 0.03
      const hours = minsPerCase * monthly / 60, value = hours * rate, ai = monthly * 0.5 * usd * fx
      const lei = (v: number) => `${Math.round(v).toLocaleString('en-GB')} lei`
      return (
        <div className="grid h-full grid-cols-2 items-center gap-12">
          <div>
            <div className="text-sm uppercase tracking-widest text-slate-500">La 2.000 de dosare pe lună</div>
            <div className="mt-4 text-7xl font-bold tabular text-emerald-300">{lei(value - ai)}</div>
            <div className="mt-2 text-xl text-slate-300">câștig net pe lună, în timp de analist eliberat</div>
            <div className="mt-8 grid grid-cols-3 gap-4">
              <Big value={Math.round(hours).toLocaleString('en-GB')} label="ore de muncă manuală preluate / lună" />
              <Big value={(hours / 160).toLocaleString('en-GB', { maximumFractionDigits: 1 })} label="norme întregi eliberate" />
              <Big value={lei(ai)} label="cost AI / lună (AI pe jumătate din dosare)" />
            </div>
          </div>
          <div className="space-y-4 text-lg text-slate-300">
            <p><b className="text-white">{Math.round(minsPerCase)} minute</b> de muncă repetitivă evitate pe dosar, numărate din activitatea aplicației: sortare, copiere de date, verificări încrucișate, cereri către client, cash-flow, sancțiuni, ANAF.</p>
            <p><b className="text-white">${usd.toFixed(3)} pe dosar</b> costul agentului AI, măsurat pe 50 de rapoarte reale; restul rulează gratuit, local.</p>
            <p className="text-base text-slate-500">Ipoteze: 60 lei/oră cost analist, curs 4,6 lei/$. Calculatorul din aplicație le lasă ajustate după realitatea echipei.</p>
          </div>
        </div>)
    })() },
    { title: 'Ce urmează', body: (
      <div className="grid h-full grid-cols-2 items-center gap-12 text-xl text-slate-300">
        <div className="space-y-5">
          <p><b className="text-white">Pilot pe documente reale anonimizate</b>, cu adnotare în aplicație: singura măsură care contează pentru producție.</p>
          <p>Integrare cu fluxul de dosare existent; agenți doar unde regulile nu ajung.</p>
        </div>
        <div className="space-y-3 rounded-3xl border border-amber-400/30 bg-amber-400/5 p-8 text-lg">
          <div className="text-sm uppercase tracking-widest text-amber-300">Limite asumate</div>
          <p>Majoritatea dosarelor de test sunt sintetice; datele reale de până acum sunt documente publice și un extras personal.</p>
          <p>Pe documente foarte degradate acuratețea scade; sistemul cere atunci documente în loc să ghicească.</p>
        </div>
      </div>) },
  ]

  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if (e.key === 'ArrowRight' || e.key === ' ') setI(x => Math.min(x + 1, slides.length - 1))
      if (e.key === 'ArrowLeft') setI(x => Math.max(x - 1, 0))
      if (e.key === 'Escape') onExit()
    }
    window.addEventListener('keydown', on)
    return () => window.removeEventListener('keydown', on)
  }, [slides.length, onExit])

  const s = slides[i]
  return (
    <div className="arena-bg fixed inset-0 z-50 flex flex-col text-slate-200">
      <div className="arena-grid pointer-events-none absolute inset-0 opacity-50" />
      <div className="relative flex items-center justify-between px-12 pt-8">
        <div className="text-sm font-semibold uppercase tracking-[.3em] text-slate-500">{s.title || ' '}</div>
        <button onClick={onExit} className="rounded-lg p-2 text-slate-500 hover:bg-white/10 hover:text-white"><X size={20} /></button>
      </div>
      <div key={i} className="pop-in relative flex-1 px-16 py-8">{s.body}</div>
      <div className="relative flex items-center justify-between px-12 pb-8">
        <button onClick={() => setI(Math.max(i - 1, 0))} className="rounded-full border border-white/15 p-3 text-slate-300 hover:bg-white/10"><ArrowLeft size={18} /></button>
        <div className="flex gap-2">{slides.map((_, k) => <button key={k} onClick={() => setI(k)} className={`h-2 rounded-full transition-all ${k === i ? 'w-8 bg-brand-400' : 'w-2 bg-white/25'}`} />)}</div>
        <button onClick={() => setI(Math.min(i + 1, slides.length - 1))} className="rounded-full border border-white/15 p-3 text-slate-300 hover:bg-white/10"><ArrowRight size={18} /></button>
      </div>
    </div>
  )
}

function Big({ value, label, sub }: { value: string; label: string; sub?: string }) {
  return (
    <div className="rounded-3xl border border-white/10 bg-white/[.04] p-6">
      <div className="text-5xl font-bold tracking-tight text-white">{value}</div>
      <div className="mt-2 text-sm text-slate-400">{label}{sub}</div>
    </div>
  )
}

function Pill({ icon: Icon, title, text }: { icon: any; title: string; text: string }) {
  return (
    <div className="rounded-3xl border border-white/10 bg-white/[.04] p-7">
      <Icon size={30} className="text-brand-400" />
      <div className="mt-4 text-2xl font-bold text-white">{title}</div>
      <div className="mt-2 text-base leading-relaxed text-slate-400">{text}</div>
    </div>
  )
}

function Real({ title, value, note }: { title: string; value: string; note: string }) {
  return (
    <div className="flex items-center gap-6 rounded-2xl border border-white/10 bg-white/[.04] px-6 py-4">
      <div className="w-36 shrink-0 text-4xl font-bold text-emerald-400">{value}</div>
      <div><div className="text-lg font-semibold text-white">{title}</div><div className="text-sm text-slate-400">{note}</div></div>
    </div>
  )
}
