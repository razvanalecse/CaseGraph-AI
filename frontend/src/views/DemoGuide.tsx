import { englishText } from '../i18n/translate'
import { toast } from '../toast'
import { useEffect, useState } from 'react'
import { ArrowLeft, ArrowRight, Check, Loader2, PlayCircle, RotateCcw, X } from 'lucide-react'
import { post } from '../http'

// A five-minute guided scenario: the same story every time, one screen per step.
const STEPS: { title: string; hash: string; say: string; do: string }[] = [
  { title: 'Ziua începe', hash: '#/', say: 'Fiecare dosar intră cu o propunere de traseu și cu motivul ei. Decizia rămâne la analist.',
    do: 'Arată dosarele peste termen și coada de lucru.' },
  { title: 'Agentul coordonator', hash: '#/case/f01-00-m/coordinator', say: 'Agentul vede adeverința editată la pasul 2, sare peste gradul de îndatorare și spune de ce, apoi trimite la revizuire umană.',
    do: 'Apasă „Rulează coordonatorul”; arată „De ce” la un pas și lista uneltelor sărite.' },
  { title: 'Fiecare cifră are dovada', hash: '#/case/f01-00-m/forensics', say: 'Sub casetă era 9.126, deasupra scrie 11.407. În dosarul cu dovezi, orice cifră duce la decupajul din documentul original.',
    do: 'Arată textul recuperat, apoi butonul „Dosar cu dovezi” și un link E1.' },
  { title: 'Refinanțare: trei credite', hash: '#/case/r01-00-m/coordinator', say: 'Alt dosar, alt traseu: verifică creditele și sare peste imobil. Un sold are 59 de zile, un credit are două IBAN-uri diferite.',
    do: 'Apasă „Rulează coordonatorul”, apoi tabul „Documente necesare” și tabelul „Credite de refinanțat”.' },
  { title: 'Credit ipotecar: imobilul', hash: '#/case/p01-00-m/checklist', say: 'Numărul cadastral diferă între antecontract și cartea funciară, certificatul energetic e pe altă adresă, imobilul are o ipotecă. Interpretarea juridică rămâne la notar.',
    do: 'Coboară la secțiunea „Imobilul” și la cererea consolidată.' },
  { title: 'Titular și codebitor', hash: '#/case/c01-00-m/checklist', say: 'Documentele fiecărei persoane sunt atribuite după CNP și nu se amestecă. Clientul primește o singură cerere, fără coduri interne.',
    do: 'Arată „Al cui e fiecare document”, apoi „Trimite în portalul clientului”.' },
  { title: 'Clientul în portal', hash: '#/live/s03-01-t', say: 'Cererea ajunge la client, documentul vine înapoi, reanaliza rulează: întrebările deschise scad de la 2 la 0.',
    do: 'Apasă „Pornește demo-ul ghidat” și lasă finalul pe ecran.' },
  { title: 'Și dacă se strică ceva?', hash: '#/resilience', say: 'Fișier stricat, ANAF căzut, AI căzut, text cu instrucțiuni ascunse: sistemul merge mai departe. Orice cifră de azi se reface cu make verify.',
    do: 'Apasă „Rulează toate” și arată „6 din 6 trec”.' },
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
    if (!window.confirm(englishText('Readuci datele demo la starea de început? Termenele, repartizările și dosarul clientului demo se resetează, iar dosarele din scenariu se analizează din nou.'))) return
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
