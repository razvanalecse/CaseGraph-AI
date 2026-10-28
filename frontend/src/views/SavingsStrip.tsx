import { useEffect, useRef, useState } from 'react'
import { ArrowRight, Clock, FileCheck2, MailCheck, Wallet } from 'lucide-react'
import { j } from '../http'

function useCount(target: number, ms = 1400) {
  const [v, setV] = useState(0)
  const raf = useRef(0)
  useEffect(() => {
    const t0 = performance.now()
    const tick = (t: number) => {
      const k = Math.min(1, (t - t0) / ms)
      setV(target * (1 - Math.pow(1 - k, 3)))
      if (k < 1) raf.current = requestAnimationFrame(tick)
    }
    raf.current = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf.current)
  }, [target, ms])
  return v
}

// What the system has taken over so far, counted from the stored activity (same numbers as the efficiency page).
export default function SavingsStrip({ go }: { go: () => void }) {
  const [d, setD] = useState<any>(null)
  useEffect(() => { j('/api/efficiency').then(setD).catch(() => null) }, [])
  const rate = (() => { try { return JSON.parse(localStorage.getItem('cg.eff.rate') ?? '60') } catch { return 60 } })()
  const t = (id: string) => d?.tasks?.find((x: any) => x.id === id)
  const hours = d ? d.tasks.reduce((s: number, x: any) => s + x.auto * x.minutes, 0) / 60 : 0
  const h = useCount(hours), lei = useCount(hours * rate), fields = useCount(t('extract')?.auto ?? 0), req = useCount(t('request')?.auto ?? 0)
  if (!d) return <div className="h-[104px] animate-pulse rounded-2xl bg-slate-100" />
  const item = (Icon: any, value: string, label: string) => (
    <div className="flex items-center gap-3">
      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-emerald-50"><Icon size={17} className="text-emerald-700" /></div>
      <div><div className="text-[20px] font-semibold tabular text-slate-900">{value}</div><div className="text-[11.5px] text-slate-500">{label}</div></div>
    </div>)
  return (
    <button onClick={go} className="group block w-full rounded-xl border border-slate-200 bg-white p-5 text-left hover:border-slate-300">
      <div className="mb-4 flex items-center gap-2 text-[12px] font-semibold uppercase tracking-wider text-slate-500">
        Muncă preluată de sistem · {d.cases} dosare <span className="ml-auto inline-flex items-center gap-1 normal-case tracking-normal text-brand-600 group-hover:underline">calculatorul de economii <ArrowRight size={13} /></span>
      </div>
      <div className="grid grid-cols-2 gap-4">
        {item(Clock, `${Math.round(h).toLocaleString('ro-RO')} h`, 'de muncă manuală evitate')}
        {item(Wallet, `${Math.round(lei).toLocaleString('ro-RO')} lei`, `valoarea timpului, la ${rate} lei/oră`)}
        {item(FileCheck2, Math.round(fields).toLocaleString('ro-RO'), 'câmpuri copiate din PDF fără tastare')}
        {item(MailCheck, Math.round(req).toLocaleString('ro-RO'), 'cereri către clienți scrise automat')}
      </div>
    </button>
  )
}
