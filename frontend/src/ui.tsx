import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { ROUTING_LABEL, ROUTING_STYLE, ROUTING_DOT, STATUS_LABEL, STATUS_STYLE, type Routing, type Status } from './api'

export function StatusBadge({ s }: { s: Status }) {
  return <span className={`inline-flex items-center whitespace-nowrap rounded-md px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${STATUS_STYLE[s]}`}>{STATUS_LABEL[s]}</span>
}

export function RoutingBadge({ r }: { r: Routing | null }) {
  if (!r) return <span className="text-xs text-slate-400">neinvestigat</span>
  return <span className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-md px-2 py-0.5 text-[12px] font-medium ring-1 ring-inset ${ROUTING_STYLE[r]}`}><span className={`h-1.5 w-1.5 rounded-full ${ROUTING_DOT[r]}`} />{ROUTING_LABEL[r]}</span>
}

export function Card({ title, right, children, className = '' }: { title?: ReactNode; right?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-2xl border border-slate-200/80 bg-white shadow-[0_1px_2px_rgba(16,24,40,.04)] ${className}`}>
      {title && (
        <header className="flex items-center justify-between border-b border-slate-100 px-5 py-3">
          <h3 className="text-[13.5px] font-semibold text-slate-900">{title}</h3>
          {right}
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  )
}

export function Button({ children, onClick, kind = 'primary', disabled, small }: {
  children: ReactNode; onClick?: () => void; kind?: 'primary' | 'secondary' | 'ghost' | 'danger'; disabled?: boolean; small?: boolean
}) {
  const k = {
    primary: 'bg-ink-900 text-white hover:bg-ink-800',
    secondary: 'bg-white text-slate-700 ring-1 ring-slate-300 hover:bg-slate-50',
    ghost: 'text-slate-600 hover:bg-slate-100',
    danger: 'bg-rose-600 text-white hover:bg-rose-700',
  }[kind]
  return (
    <button onClick={onClick} disabled={disabled}
      className={`inline-flex items-center gap-1.5 rounded-lg font-medium transition disabled:cursor-not-allowed disabled:opacity-50 ${small ? 'px-2 py-1 text-xs' : 'px-3 py-1.5 text-sm'} ${k}`}>
      {children}
    </button>
  )
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</div>
      <div className="mt-1 text-2xl font-semibold text-slate-900">{value}</div>
      {hint && <div className="mt-0.5 text-xs text-slate-500">{hint}</div>}
    </div>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="rounded-lg border border-dashed border-slate-300 p-6 text-center text-sm text-slate-500">{children}</div>
}

export const fmtMoney = (v: string | number) =>
  Number(v).toLocaleString('ro-RO', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

export function Panel({ title, sub, right, children, className = '' }: { title: string; sub?: string; right?: React.ReactNode; children: React.ReactNode; className?: string }) {
  return (
    <section className={`rounded-2xl border border-slate-200/80 bg-white p-5 shadow-[0_1px_2px_rgba(16,24,40,.04)] ${className}`}>
      <div className="mb-3 flex items-start justify-between">
        <div>
          <h3 className="text-[14px] font-semibold text-slate-900">{title}</h3>
          {sub && <p className="text-[12px] text-slate-500">{sub}</p>}
        </div>
        {right}
      </div>
      {children}
    </section>
  )
}

// Page placeholder while data loads: the shape of a page (title, KPI row, two panels), shimmering.
export function PageSkeleton({ error }: { error?: string | null }) {
  if (error) return <div className="m-8 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">{error}</div>
  return (
    <div className="mx-auto max-w-7xl space-y-5 p-8" aria-busy="true" aria-label="Se încarcă">
      <div className="skeleton h-8 w-72 rounded-lg" /><div className="skeleton h-4 w-[28rem] max-w-full rounded" />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">{[0, 1, 2, 3].map(i => <div key={i} className="skeleton h-24 rounded-xl" />)}</div>
      <div className="grid gap-4 lg:grid-cols-[1.4fr_1fr]"><div className="skeleton h-72 rounded-xl" /><div className="skeleton h-72 rounded-xl" /></div>
    </div>
  )
}

// A number that counts up when it first appears (keeps any suffix like "%" or " ms").
export function CountUp({ value, ms = 900 }: { value: string | number; ms?: number }) {
  const str = String(value)
  const m = str.match(/^(\D*)([\d.,]+)(.*)$/)
  const target = m ? Number(m[2].replace(/\./g, '').replace(',', '.')) : NaN
  const [v, setV] = useState(0)
  useEffect(() => {
    if (!Number.isFinite(target) || document.documentElement.dataset.motion === 'reduced') { setV(target); return }
    let raf = 0; const t0 = performance.now()
    const tick = (t: number) => { const k = Math.min(1, (t - t0) / ms); setV(target * (1 - Math.pow(1 - k, 3))); if (k < 1) raf = requestAnimationFrame(tick) }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [target, ms])
  if (!m || !Number.isFinite(target)) return <>{str}</>
  const dec = (m[2].split(/[,]/)[1] ?? '').length
  return <>{m[1]}{v.toLocaleString('ro-RO', { minimumFractionDigits: dec, maximumFractionDigits: dec })}{m[3]}</>
}

// Tiny trend line for KPI cards.
export function Sparkline({ data, color = 'currentColor', height = 28 }: { data: number[]; color?: string; height?: number }) {
  if (data.length < 2) return null
  const w = 100, max = Math.max(...data), min = Math.min(...data), span = max - min || 1
  const pts = data.map((d, i) => [i / (data.length - 1) * w, height - 2 - (d - min) / span * (height - 4)])
  const line = pts.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`).join(' ')
  const id = `sg${Math.round(Math.random() * 1e6)}`
  return (
    <svg viewBox={`0 0 ${w} ${height}`} preserveAspectRatio="none" className="h-7 w-full" aria-hidden>
      <defs><linearGradient id={id} x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor={color} stopOpacity=".22" /><stop offset="1" stopColor={color} stopOpacity="0" /></linearGradient></defs>
      <path d={`${line} L${w},${height} L0,${height} Z`} fill={`url(#${id})`} />
      <path d={line} fill="none" stroke={color} strokeWidth="1.6" vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
    </svg>
  )
}
