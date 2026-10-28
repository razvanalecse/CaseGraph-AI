import { toast } from '../toast'
import { useEffect, useState } from 'react'
import { ArrowLeft, ArrowRight, Check, Loader2, PlayCircle, RotateCcw, X } from 'lucide-react'
import { post } from '../http'

// A five-minute guided scenario: the same story every time, one screen per step.
const STEPS: { title: string; hash: string; say: string; do: string }[] = [
  { title: 'Ziua începe', hash: '#/', say: 'Dimineața, analistul vede ce e urgent: dosare peste termen, ce așteaptă clientul, munca deja preluată de agenți.',
    do: 'Arată bannerul de sus și indicatorii; apoi apasă „Teanc de documente”.' },
  { title: 'Un teanc amestecat devine dosare', hash: '#/pile', say: '30 de PDF-uri de la 6 clienți, în orice ordine. Agenții le recunosc, le grupează după CNP și creează dosarele gata analizate.',
    do: 'Apasă „Sortează teancul demo”, apoi „Creează și analizează cele 6 dosare”.' },
  { title: 'Agenții lucrează pe dosar', hash: '#/case/s03-01-t/investigation', say: 'Fiecare valoare are pagina și poziția din document; diferențele legitime sunt explicate, nu raportate ca alarme.',
    do: 'Arată „Dosarul pe scurt”, apoi butonul „Fișă de credit”: 26 de câmpuri completate, cu sursa fiecăruia.' },
  { title: 'Documentul editat după emitere', hash: '#/case/f01-00-m/forensics', say: 'O casetă albă peste salariu și o altă sumă scrisă deasupra: textul ascuns e recuperat, iar dosarul nu poate rămâne „fără probleme”.',
    do: 'Arată textul recuperat și zona marcată pe pagină.' },
  { title: 'Manual vs. agenți', hash: '#/race', say: 'Un scenariu manual editabil de 13 minute, alături de timpul măsurat al motorului. Estimarea umană este o ipoteză, nu un benchmark.',
    do: 'Ajustează timpii după echipa ta și apasă „Pornește comparația” și lasă finalul pe ecran.' },
  { title: 'Întrebări despre tot portofoliul', hash: '#/ask?q=c%C3%A2te%20dosare%20cer%20documente%20%C8%99i%20au%20extrasul%20incomplet%3F', say: 'Șeful întreabă în română, aplicația răspunde din datele tuturor dosarelor și arată cum a înțeles întrebarea.',
    do: 'Apasă pe un exemplu, apoi „top angajatori la dosarele la analist”.' },
  { title: 'Agentul învață din corecturi', hash: '#/cases', say: 'Un angajator are un șablon nou de adeverință. Analistul corectează o dată venitul, iar toate adeverințele de acest fel se citesc apoi singure.',
    do: 'Deschide dosarul „Șablon nou de adeverință: Ionescu Maria” → Documente → „Adaugă un câmp”: Venit declarat 7.430 lei. Apoi deschide dosarul lui Popa Dan.' },
  { title: 'Cât economisim și cât de sigur e', hash: '#/efficiency', say: 'Orele de muncă preluate, costul AI pe dosar și, în Fișa modelului, acuratețea măsurată pe documente reale.',
    do: 'Ajustează volumul lunar, apoi apasă „Raport pentru conducere (PDF)”.' },
]

export default function DemoGuide({ go, canReset }: { go: (hash: string) => void; canReset: boolean }) {
  const [open, setOpen] = useState(false)
  const [i, setI] = useState(0)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)
  useEffect(() => {
    const on = () => { setOpen(true); setI(0); go(STEPS[0].hash) }
    window.addEventListener('cg-guide', on)
    return () => window.removeEventListener('cg-guide', on)
  }, [go])
  if (!open) return null
  const step = STEPS[i]
  const to = (n: number) => { setI(n); go(STEPS[n].hash); setMsg(null) }
  const reset = async () => {
    if (!window.confirm('Readuci datele demo la starea de început? Termenele, repartizările și dosarul clientului demo se resetează; analizele rămân.')) return
    setBusy(true)
    try { const r = await post('/api/demo/reset'); setMsg(`Gata: ${r.cases} dosare cu termene noi, ${r.assigned} repartizate.`); toast('Demo-ul a fost resetat'); to(0) }
    catch (e: any) { setMsg(e.message) } finally { setBusy(false) }
  }
  return (
    <div className="fixed bottom-5 right-5 z-50 w-[380px] rounded-2xl border border-slate-200 bg-white shadow-2xl print:hidden">
      <div className="flex items-center gap-2 border-b border-slate-100 px-4 py-3">
        <PlayCircle size={16} className="text-brand-600" />
        <div className="text-[13px] font-semibold text-slate-900">Ghid demo · pasul {i + 1} din {STEPS.length}</div>
        <button onClick={() => setOpen(false)} className="ml-auto rounded-lg p-1 text-slate-400 hover:bg-slate-100" title="Închide"><X size={15} /></button>
      </div>
      <div className="flex gap-1 px-4 pt-3">{STEPS.map((_, k) => <button key={k} onClick={() => to(k)} className={`h-1.5 flex-1 rounded-full ${k <= i ? 'bg-brand-500' : 'bg-slate-200'}`} />)}</div>
      <div className="px-4 py-3">
        <div className="text-[15px] font-semibold text-slate-900">{step.title}</div>
        <p className="mt-1 text-[13px] leading-relaxed text-slate-600">{step.say}</p>
        <div className="mt-2 flex items-start gap-2 rounded-lg bg-brand-50 px-3 py-2 text-[12.5px] text-brand-900"><Check size={14} className="mt-0.5 shrink-0" />{step.do}</div>
        {msg && <div className="mt-2 rounded-lg bg-emerald-50 px-3 py-2 text-[12px] text-emerald-800">{msg}</div>}
      </div>
      <div className="flex items-center gap-2 border-t border-slate-100 px-4 py-3">
        {canReset && <button onClick={reset} disabled={busy} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-2.5 py-1.5 text-[12px] text-slate-600 hover:bg-slate-50">
          {busy ? <Loader2 size={13} className="animate-spin" /> : <RotateCcw size={13} />} Resetează demo-ul</button>}
        <button onClick={() => to(i - 1)} disabled={i === 0} className="ml-auto rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 disabled:opacity-30"><ArrowLeft size={16} /></button>
        {i < STEPS.length - 1
          ? <button onClick={() => to(i + 1)} className="inline-flex items-center gap-1 rounded-lg bg-ink-900 px-3 py-1.5 text-[12.5px] font-semibold text-white">Următorul <ArrowRight size={14} /></button>
          : <button onClick={() => { go('#/model'); setOpen(false) }} className="inline-flex items-center gap-1 rounded-lg bg-brand-600 px-3 py-1.5 text-[12.5px] font-semibold text-white">Fișa modelului <ArrowRight size={14} /></button>}
      </div>
    </div>
  )
}
