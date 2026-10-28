import { useEffect, useState } from 'react'
import { ArrowRight, Bot, CheckCircle2, Clock, ShieldAlert, Sparkles, TriangleAlert } from 'lucide-react'
import { j } from '../http'
import { RULE_LABEL } from '../api'

let _minsPerCase: number | null = null           // manual minutes avoided per case, from the efficiency counters

// The case in ten seconds: where it stands, why, and what happens next, in plain words.
export default function CaseBrief({ r, onTab }: { r: any; onTab: (t: any) => void }) {
  const [mins, setMins] = useState<number | null>(_minsPerCase)
  useEffect(() => {
    if (_minsPerCase != null) return
    j('/api/efficiency').then((d: any) => {
      const total = (d.tasks ?? []).reduce((s: number, t: any) => s + t.auto * t.minutes, 0)
      _minsPerCase = d.cases ? total / d.cases : null
      setMins(_minsPerCase)
    }).catch(() => null)
  }, [])
  const f = r.findings as any[]
  const ok = f.filter(x => x.status === 'consistent').length
  const expl = f.filter(x => x.status === 'explained').length
  const open = f.filter(x => x.status === 'contradicted' || x.status === 'insufficient_evidence')
  const contra = f.filter(x => x.status === 'contradicted')
  const integrityReview = r.report?.integrity?.documents?.find((d: any) => d.balance?.status === 'review' || d.payroll?.status === 'review')
  const fz = r.report?.forensics
  const inj = (r.report?.ai_instructions ?? []) as { file: string; text: string }[]
  const ms = (r.log ?? []).reduce((s: number, l: any) => s + (l.duration_ms ?? 0), 0)
  const firstAsk = r.actions?.[0]?.question_ro

  let tone = 'emerald', Icon: any = CheckCircle2, head = '', body = '', next = '', tab = 'investigation'
  if (fz?.level === 'high') {
    tone = 'rose'; Icon = ShieldAlert; head = 'Integritatea unui document necesită verificare'
    body = (fz.high?.[0] ?? '').replace(/^[^:]+:\s*/, ''); next = 'Compară documentul cu originalul și cere clientului o copie emisă direct de angajator sau bancă.'; tab = 'forensics'
  } else if (integrityReview) {
    tone = 'amber'; Icon = TriangleAlert; head = 'Solduri sau componente salariale de verificat'
    body = `${integrityReview.file}: există o diferență în calculele citite din document.`
    next = 'Verifică rândul sau componenta marcată și compară cu originalul.'; tab = 'forensics'
  } else if (r.routing === 'clear') {
    head = 'Dosarul e coerent și poate merge la decizie'
    body = `Toate cele ${f.length} verificări trec${expl ? `; ${expl} diferențe au explicații dovedite (de exemplu ${RULE_LABEL[f.find(x => x.status === 'explained')?.rule_id] ?? 'plăți decalate'})` : ''}.`
    next = 'Confirmă rezumatul și trece la decizia de credit.'
  } else if (contra.length) {
    tone = 'rose'; Icon = TriangleAlert; head = `${contra.length === 1 ? 'O neconcordanță' : `${contra.length} neconcordanțe`} fără explicație`
    body = contra[0].summary + (contra.length > 1 ? ` (și încă ${contra.length - 1})` : '')
    next = firstAsk ?? 'Analizează constatarea și decide dacă ceri documente.'
  } else {
    tone = 'amber'; Icon = TriangleAlert; head = 'Lipsește o dovadă ca dosarul să fie complet'
    body = (open[0]?.summary ?? 'Dosarul necesită verificarea analistului.') + (open.length > 1 ? ` (${open.length} verificări deschise, aceeași cauză: lipsește un document)` : '')
    next = firstAsk ?? 'Cere documentul care lipsește.'; tab = 'investigation'
  }
  const C: Record<string, string> = { emerald: 'border-l-emerald-500 text-emerald-600', rose: 'border-l-rose-500 text-rose-600', amber: 'border-l-amber-500 text-amber-600' }
  const seg = (n: number, cls: string) => n > 0 && <div className={cls} style={{ flex: n }} />

  return (
    <div className={`rounded-xl border border-slate-200 border-l-4 bg-white p-5 ${C[tone]}`}>
      <div className="grid items-center gap-5 lg:grid-cols-[1fr_auto]">
        <div className="flex gap-4">
          <div className="mt-0.5 shrink-0"><Icon size={22} /></div>
          <div className="min-w-0">
            <div className="text-[12px] font-semibold uppercase tracking-wider text-slate-500">Dosarul pe scurt</div>
            <div className="mt-0.5 text-[17px] font-semibold text-slate-900">{head}</div>
            {body && <div className="mt-1 line-clamp-2 text-[13px] text-slate-600">{body}</div>}
            <button onClick={() => onTab(tab)} className="mt-2 flex items-start gap-1.5 text-left text-[13px] text-slate-700 hover:underline">
              <ArrowRight size={14} className="mt-[3px] shrink-0 text-slate-900" /><span><b className="font-semibold text-slate-900">Pasul următor:</b> {next}</span></button>
            {inj.length > 0 && (
              <div className="mt-3 flex items-start gap-2 rounded-lg bg-violet-50 px-3 py-2 text-[12.5px] text-violet-900 ring-1 ring-inset ring-violet-200">
                <Bot size={15} className="mt-[1px] shrink-0 text-violet-600" />
                <span><b className="font-semibold">Paza AI:</b> {inj[0].file} conține text care dă instrucțiuni unui AI („<span data-original>{inj[0].text.slice(0, 80)}</span>…”).
                  Textul a fost ignorat și nu ajunge la AI; verdictul vine din verificările de conținut.</span>
              </div>)}
          </div>
        </div>
        <div className="w-full space-y-2.5 lg:w-[300px]">
          <div className="flex h-2.5 overflow-hidden rounded-full bg-slate-100">
            {seg(ok, 'bg-emerald-500')}{seg(expl, 'bg-sky-500')}{seg(open.length - contra.length, 'bg-amber-400')}{seg(contra.length, 'bg-rose-500')}
          </div>
          <div className="flex flex-wrap gap-x-3 gap-y-1 text-[11.5px] text-slate-600">
            <span><b className="text-emerald-700">{ok}</b> în regulă</span><span><b className="text-sky-700">{expl}</b> explicate</span>
            <span><b className="text-amber-700">{open.length}</b> deschise</span>
          </div>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11.5px] text-slate-500">
            <span className="inline-flex items-center gap-1 whitespace-nowrap"><Sparkles size={12} /> verificat în {ms < 1000 ? `${ms.toLocaleString('en-GB', { maximumFractionDigits: 1 })} ms` : `${(ms / 1000).toFixed(1)} s`}</span>
            {mins != null && <span className="inline-flex items-center gap-1 whitespace-nowrap"><Clock size={12} /> ~{Math.round(mins)} min potențial preluate (estimare)</span>}
          </div>
        </div>
      </div>
    </div>
  )
}
