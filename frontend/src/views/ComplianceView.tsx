import { useEffect, useState } from 'react'
import { CheckCircle2, CircleDashed, Printer, Scale, XCircle } from 'lucide-react'
import { j } from '../http'

const ST: Record<string, [string, string, any]> = {
  done: ['Acoperit', 'bg-emerald-100 text-emerald-800', CheckCircle2], partial: ['Parțial', 'bg-amber-100 text-amber-800', CircleDashed],
  gap: ['De făcut de bancă', 'bg-rose-100 text-rose-800', XCircle],
}

export default function ComplianceView() {
  const [d, setD] = useState<any>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => { j('/api/compliance').then(setD).catch(e => setErr(e.message)) }, [])
  if (err) return <div className="p-8 text-sm text-rose-600">{err}</div>
  if (!d) return <div className="p-8 text-sm text-slate-500">Se generează…</div>
  const s = d.summary
  const pct = Math.round(100 * (s.done + 0.5 * s.partial) / s.total)
  return (
    <div className="mx-auto max-w-5xl space-y-6 p-8 print:p-0">
      <div className="flex flex-wrap items-start gap-6">
        <div>
          <h1 className="text-[24px] font-semibold tracking-tight text-slate-900">Pachet de pregătire pentru conformitate</h1>
          <p className="mt-1 max-w-2xl text-sm text-slate-500">Generat acum din sistemul care rulează: jurnalul de audit, rolurile, setările și rapoartele de evaluare. Fiecare dovadă e o valoare reală, nu un text de marketing.</p>
          <div className="mt-2 text-[12px] text-slate-400">Generat {d.generated_at.replace('T', ' ')} · {d.system} {d.version}</div>
        </div>
        <div className="ml-auto flex flex-col items-center">
          <div className="relative h-28 w-28">
            <svg viewBox="0 0 36 36" className="h-28 w-28 -rotate-90"><circle cx="18" cy="18" r="15.9" fill="none" stroke="#e2e8f0" strokeWidth="3.2" />
              <circle cx="18" cy="18" r="15.9" fill="none" stroke="url(#g)" strokeWidth="3.2" strokeDasharray={`${pct} 100`} strokeLinecap="round" />
              <defs><linearGradient id="g"><stop offset="0" stopColor="#2556e0" /><stop offset="1" stopColor="#10b981" /></linearGradient></defs></svg>
            <div className="absolute inset-0 flex flex-col items-center justify-center"><div className="text-2xl font-bold text-slate-900">{pct}%</div><div className="text-[10px] text-slate-500">pregătire</div></div>
          </div>
          <button onClick={() => window.print()} className="mt-3 inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-[13px] hover:bg-slate-50 print:hidden"><Printer size={14} /> Salvează PDF</button>
        </div>
      </div>
      <div className="grid grid-cols-3 gap-3">
        {(['done', 'partial', 'gap'] as const).map(k => { const [l, tone, Icon] = ST[k]; return (
          <div key={k} className="flex items-center gap-3 rounded-2xl border border-slate-200 bg-white p-4"><span className={`flex h-9 w-9 items-center justify-center rounded-full ${tone}`}><Icon size={18} /></span>
            <div><div className="text-2xl font-bold text-slate-900">{s[k]}</div><div className="text-[12px] text-slate-500">{l}</div></div></div>) })}
      </div>
      <div className="space-y-3">
        {d.items.map((i: any) => { const [l, tone, Icon] = ST[i.status]; return (
          <div key={i.article} className="break-inside-avoid rounded-2xl border border-slate-200 bg-white p-5">
            <div className="flex flex-wrap items-center gap-2">
              <Scale size={16} className="text-brand-500" /><span className="font-mono text-[12px] text-slate-500">{i.article}</span>
              <b className="text-slate-900">{i.title}</b>
              <span className={`ml-auto inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11.5px] font-semibold ${tone}`}><Icon size={12} />{l}</span>
            </div>
            <div className="mt-2 text-[12.5px] italic text-slate-500">{i.requirement}</div>
            <div className="mt-2 text-[13.5px] text-slate-700">{i.how}</div>
            <ul className="mt-2 space-y-1">{i.evidence.map((e: string, k: number) => <li key={k} className="flex gap-2 text-[12.5px] text-slate-600"><span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-brand-400" />{e}</li>)}</ul>
          </div>) })}
      </div>
      <p className="text-[12px] text-slate-400">{d.disclaimer}</p>
    </div>
  )
}
