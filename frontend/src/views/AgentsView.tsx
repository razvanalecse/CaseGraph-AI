import { useEffect, useState } from 'react'
import { ArrowRight, Cpu, Power, ShieldCheck, Sparkles, TrendingUp, Wallet, X } from 'lucide-react'
import { api } from '../api'
import { AGENT_BY_ID } from '../agents'
import { Panel, PageSkeleton } from '../ui'

const pct = (v?: number | null) => v == null ? '–' : `${(v * 100).toFixed(1)}%`

export default function AgentsView({ onOpen }: { onOpen?: (id: string) => void }) {
  const [d, setD] = useState<any>(null)
  const [sel, setSel] = useState<string | null>(null)
  const [pulse, setPulse] = useState(0)
  useEffect(() => { api.agents().then(setD) }, [])
  useEffect(() => { const t = setInterval(() => setPulse(p => (p + 1) % 8), 700); return () => clearInterval(t) }, [])
  if (!d) return <PageSkeleton />
  const t = d.totals
  const spent = d.ledger.usd ?? 0
  const a = d.agents.find((x: any) => x.id === sel)

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-8">
      <div className="flex flex-wrap items-end gap-4">
        <div>
          <h1 className="text-[24px] font-semibold tracking-tight text-slate-900">Echipa de agenți</h1>
          <p className="mt-1 max-w-3xl text-sm text-slate-500">Opt roluri, fiecare cu o responsabilitate unică. Agenții AI propun; codul determinist verifică fiecare propunere înainte să ajungă în dosar; omul decide. Clic pe un agent pentru ce a făcut recent.</p>
        </div>
        <div className={`ml-auto flex items-center gap-3 rounded-2xl border px-4 py-3 ${d.llm_blocked ? 'border-slate-200 bg-white' : 'border-emerald-200 bg-emerald-50'}`}>
          <Power size={18} className={d.llm_blocked ? 'text-slate-500' : 'text-emerald-600'} />
          <div className="text-[12.5px]">
            <div className={`font-semibold ${d.llm_blocked ? 'text-slate-900' : 'text-emerald-900'}`}>{d.llm_blocked ? 'Mod gratuit: AI plătit oprit' : 'AI plătit activ'}</div>
            <div className="text-slate-500">{d.llm_blocked ? `plafonul de buget ($${d.budget_usd.toFixed(2)}) e atins; regulile, criminalistica și sarcinile adiacente funcționează integral` : `${d.llm_mode} · cheltuit $${spent.toFixed(2)} din plafonul de $${d.budget_usd.toFixed(2)}`}</div>
          </div>
        </div>
      </div>

      <div className="arena-bg relative overflow-hidden rounded-3xl p-6">
        <div className="arena-grid pointer-events-none absolute inset-0 opacity-40" />
        <div className="relative mb-2 text-[11px] font-semibold uppercase tracking-[.2em] text-brand-300">Fluxul de verificare a dosarului</div>
        <div className="relative flex items-center justify-between gap-1 overflow-x-auto pb-2">
          {d.agents.slice(0, 8).map((x: any, i: number) => {
            const meta = AGENT_BY_ID[x.id]; const Icon = meta.icon
            const paused = x.kind === 'hybrid' && d.llm_blocked
            return (
              <div key={x.id} className="flex items-center">
                <button onClick={() => setSel(x.id)} className="group flex w-[118px] flex-col items-center text-center">
                  <div className={`relative flex h-16 w-16 items-center justify-center rounded-2xl border transition ${sel === x.id ? 'scale-110' : 'group-hover:scale-105'}`}
                    style={{ borderColor: `${meta.color}99`, background: `radial-gradient(circle at 30% 25%, ${meta.color}66, #111833 75%)`, boxShadow: pulse === i ? `0 0 34px ${meta.glow}` : `0 0 12px ${meta.glow}` }}>
                    <Icon size={28} color={meta.color} strokeWidth={1.7} />
                    {x.kind === 'hybrid' && <span className={`absolute -right-1.5 -top-1.5 rounded-full px-1.5 text-[9px] font-bold ${paused ? 'bg-slate-500 text-white' : 'bg-violet-500 text-white'}`}>{paused ? 'gratuit' : 'AI'}</span>}
                  </div>
                  <div className="mt-2 text-[12px] font-semibold text-white">{meta.ro}</div>
                  <div className="text-[10.5px] tabular text-slate-400">{x.avg_ms != null ? `${x.avg_ms} ms` : '–'}</div>
                </button>
                {i < 7 && <ArrowRight size={16} className={`mx-0.5 shrink-0 transition ${pulse === i ? 'text-brand-300' : 'text-slate-600'}`} />}
              </div>)
          })}
        </div>
        <div className="relative mt-5 mb-2 text-[11px] font-semibold uppercase tracking-[.2em] text-emerald-300">Agenți pentru sarcini adiacente · fără AI plătit</div>
        <div className="relative grid grid-cols-2 gap-3 md:grid-cols-4">
          {d.agents.slice(8).map((x: any) => {
            const meta = AGENT_BY_ID[x.id]; if (!meta) return null; const Icon = meta.icon
            return (
              <button key={x.id} onClick={() => setSel(x.id)} className="flex items-center gap-3 rounded-2xl border border-white/10 bg-white/[.04] p-3 text-left hover:bg-white/[.08]">
                <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border" style={{ borderColor: `${meta.color}99`, background: `radial-gradient(circle at 30% 25%, ${meta.color}55, #111833 75%)`, boxShadow: `0 0 14px ${meta.glow}` }}><Icon size={20} color={meta.color} /></div>
                <div><div className="text-[13px] font-semibold text-white">{x.ro}</div><div className="line-clamp-2 text-[11px] text-slate-400">{x.role}</div></div>
              </button>)
          })}
        </div>
        <div className="relative mt-3 text-center text-[11.5px] text-slate-400">Timp mediu de decizie pe dosar: <b className="text-white">{d.total_ms} ms</b> (după citirea PDF-urilor; fără apeluri AI)</div>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Tile icon={Cpu} label="Agenți" value={`${d.agents.length}`} sub={`8 în fluxul de verificare (${d.agents.filter((x: any) => x.kind === 'hybrid').length} cu AI) · ${d.agents.length - 8} pentru sarcini adiacente`} />
        <Tile icon={Sparkles} label="Ipoteze testate" value={`${(t.hyp_supported ?? 0) + (t.hyp_refuted ?? 0) + (t.hyp_unresolved ?? 0)}`} sub={`${t.hyp_supported ?? 0} susținute · ${t.hyp_refuted ?? 0} infirmate · ${t.hyp_unresolved ?? 0} deschise`} />
        <Tile icon={ShieldCheck} label="Valori nesigure blocate" value={`${t.dropped ?? 0}`} sub="ambigue sau neplauzibile: aruncate, nu ghicite" />
        <Tile icon={Wallet} label="Cost AI cumulat" value={`$${spent.toFixed(2)}`} sub={`${d.ledger.calls ?? 0} apeluri · plafon $${d.budget_usd.toFixed(2)}`} />
      </div>

      <Panel title="Contribuția măsurată a fiecărui agent" sub="cât pierde sistemul când scoți agentul; cifre din testele pe date ținute deoparte">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          {d.agents.filter((x: any) => x.impact).map((x: any) => {
            const meta = AGENT_BY_ID[x.id], im = x.impact
            return (
              <button key={x.id} onClick={() => setSel(x.id)} className="rounded-2xl border border-slate-200 p-4 text-left hover:border-slate-300 hover:shadow-sm">
                <div className="flex items-center gap-2 text-[13px] font-semibold" style={{ color: meta.color }}><meta.icon size={15} />{meta.ro}</div>
                <div className="mt-1 text-[11.5px] text-slate-500">{im.text}</div>
                <div className="mt-3 flex items-end gap-2">
                  <div className="text-[26px] font-bold tabular text-slate-900">{pct(im.with)}</div>
                  <div className="pb-1 text-[12px] text-slate-400">cu agent</div>
                </div>
                <div className="mt-1 h-2 rounded-full bg-slate-100"><div className="h-2 rounded-full bg-emerald-500" style={{ width: pct(im.with) }} /></div>
                <div className="mt-1 h-2 rounded-full bg-slate-100"><div className="h-2 rounded-full bg-slate-400" style={{ width: pct(im.without) }} /></div>
                <div className="mt-1.5 text-[12px] text-slate-600">fără agent: <b>{pct(im.without)}</b> <span className="font-semibold text-emerald-700">(+{((im.with - im.without) * 100).toFixed(1)} puncte)</span></div>
                {im.fp_without != null && <div className="mt-0.5 text-[11.5px] text-slate-500">alarme false: {pct(im.fp_without)} → {pct(im.fp_with)}</div>}
                {im.cleared_with != null && <div className="mt-0.5 text-[11.5px] text-slate-500">dosare închise corect: {im.cleared_without} → {im.cleared_with}</div>}
                {im.real && <div className="mt-1 inline-block rounded-full bg-emerald-50 px-2 text-[10.5px] font-semibold text-emerald-700">documente reale</div>}
              </button>)
          })}
        </div>
      </Panel>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {d.agents.map((x: any, i: number) => {
          const meta = AGENT_BY_ID[x.id]; const Icon = meta.icon
          return (
            <button key={x.id} onClick={() => setSel(x.id)} className={`group relative overflow-hidden rounded-2xl border bg-white text-left shadow-[0_1px_2px_rgba(16,24,40,.04)] transition hover:-translate-y-0.5 hover:shadow-lg ${sel === x.id ? 'border-brand-400' : 'border-slate-200/80'}`}>
              <div className="relative h-20 overflow-hidden bg-ink-950">
                <div className="arena-grid absolute inset-0 opacity-60" />
                <div className="absolute inset-0" style={{ background: `radial-gradient(260px 120px at 20% 0%, ${meta.color}55, transparent 70%)` }} />
                <div className="absolute left-4 top-3 flex h-12 w-12 items-center justify-center rounded-2xl border" style={{ borderColor: `${meta.color}88`, background: `radial-gradient(circle at 30% 25%, ${meta.color}55, #111833 75%)`, boxShadow: `0 0 22px ${meta.glow}` }}>
                  <Icon size={22} color={meta.color} strokeWidth={1.7} /></div>
                <div className="absolute right-4 top-3 text-right">
                  <div className="font-mono text-[10px] text-slate-500">#{String(i + 1).padStart(2, '0')}</div>
                  <span className={`mt-1 inline-block rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${x.kind === 'hybrid' ? (d.llm_blocked ? 'bg-amber-400/20 text-amber-200' : 'bg-violet-500/20 text-violet-200') : 'bg-white/10 text-slate-300'}`}>
                    {x.kind === 'hybrid' ? (d.llm_blocked ? 'AI în pauză' : 'AI + verificare') : 'determinist'}</span>
                </div>
              </div>
              <div className="p-4">
                <div className="text-[15px] font-semibold text-slate-900">{x.name}</div>
                <p className="mt-1.5 line-clamp-3 text-[12.5px] leading-relaxed text-slate-600">{x.role}</p>
                <div className="mt-3 grid grid-cols-3 gap-2 border-t border-slate-100 pt-3 text-center">
                  <Mini label="dosare" value={x.stats?.cases ?? 0} /><Mini label="acțiuni" value={x.stats?.events ?? 0} />
                  <Mini label="apeluri AI" value={x.llm?.calls ?? (x.kind === 'hybrid' ? 0 : '–')} />
                </div>
              </div>
            </button>)
        })}
      </div>

      <Panel title="Cum colaborează" sub="propunere → verificare → decizie">
        <div className="grid gap-4 text-[12.5px] text-slate-600 md:grid-cols-3">
          <div><b className="text-slate-900">1. Agenții AI propun.</b> Citesc formate necunoscute, atribuie plătitori prescurtați, caută dovezi omise, scriu rezumatul.</div>
          <div><b className="text-slate-900">2. Codul verifică.</b> Valoarea trebuie să apară pe rândul citat, tranzacția trebuie să existe, suma trebuie să se potrivească la ban. Altfel propunerea e respinsă.</div>
          <div><b className="text-slate-900">3. Omul decide.</b> Fiecare verificare vine cu dovezi citate; operatorul acceptă, contestă sau cere documente. Nicio decizie de credit automată.</div>
        </div>
        <div className="mt-4 grid grid-cols-3 gap-3 border-t border-slate-100 pt-4 text-center">
          <Mini label="obiecții ale criticului AI" value={t.objections_llm ?? 0} /><Mini label="obiecții ale verificatorului" value={t.objections_code ?? 0} /><Mini label="ipoteze propuse de AI" value={t.hyp_llm ?? 0} />
        </div>
      </Panel>

      {a && (() => {
        const meta = AGENT_BY_ID[a.id]; const Icon = meta.icon
        return (
          <div className="fixed inset-0 z-40 flex justify-end bg-black/30" onClick={() => setSel(null)}>
            <div className="h-full w-full max-w-md overflow-y-auto bg-white p-6 shadow-2xl" onClick={e => e.stopPropagation()}>
              <div className="flex items-start gap-3">
                <div className="flex h-12 w-12 items-center justify-center rounded-2xl" style={{ background: `${meta.color}22`, color: meta.color }}><Icon size={24} /></div>
                <div className="flex-1"><div className="text-lg font-semibold text-slate-900">{a.name}</div><div className="text-[12.5px] text-slate-500">{a.ro} · {a.kind === 'hybrid' ? 'AI + verificare' : 'determinist'}</div></div>
                <button onClick={() => setSel(null)} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100"><X size={18} /></button>
              </div>
              <p className="mt-4 text-[13px] leading-relaxed text-slate-700">{a.role}</p>
              <div className="mt-4 grid grid-cols-3 gap-2 rounded-xl bg-slate-50 p-3 text-center">
                <Mini label="timp mediu" value={a.avg_ms != null ? `${a.avg_ms} ms` : '–'} /><Mini label="dosare" value={a.stats?.cases ?? 0} /><Mini label="acțiuni" value={a.stats?.events ?? 0} />
              </div>
              {a.llm && <div className="mt-2 text-center text-[11.5px] text-slate-500">AI: {a.llm.calls} apeluri · {a.llm.input_tokens.toLocaleString('en-GB')} tokeni in · {a.llm.output_tokens.toLocaleString('en-GB')} out · ${a.llm.usd.toFixed(3)} ({a.llm.calls ? `$${(a.llm.usd / a.llm.calls).toFixed(4)} / apel` : ''})</div>}
              {a.impact && <div className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-[12.5px] text-emerald-900"><TrendingUp size={14} className="mr-1 inline" />{a.impact.text}: {pct(a.impact.without)} → cu agent {pct(a.impact.with)}{a.impact.free_heldout != null && <span className="block text-emerald-800">Gratuit, pe {a.impact.free_heldout_n} câmpuri din 170 de rapoarte noi: {pct(a.impact.free_heldout)}</span>}</div>}
              <div className="mt-5 text-[12px] font-semibold uppercase tracking-wider text-slate-500">Reguli de siguranță</div>
              <div className="mt-2 space-y-1.5">{a.guardrails.map((g: string) => <div key={g} className="flex gap-2 text-[12.5px] text-slate-700"><ShieldCheck size={14} className="mt-0.5 shrink-0 text-emerald-500" />{g}</div>)}</div>
              <div className="mt-5 text-[12px] font-semibold uppercase tracking-wider text-slate-500">Ultimele acțiuni</div>
              <div className="mt-2 space-y-2">
                {a.recent.length === 0 && <div className="text-[12.5px] text-slate-400">Nimic înregistrat încă.</div>}
                {a.recent.map((e: any, i: number) => (
                  <div key={i} className="rounded-xl border border-slate-100 p-2.5 text-[12.5px]">
                    <div className="flex items-center gap-2 text-[11px] text-slate-400"><button onClick={() => onOpen?.(e.case_id)} className="font-mono text-brand-600 hover:underline">{e.case_id}</button><span>{e.kind}</span><span className="ml-auto">{e.at.slice(11, 16)}</span></div>
                    <div className="mt-0.5 text-slate-700">{e.text}</div>
                  </div>))}
              </div>
            </div>
          </div>)
      })()}
    </div>
  )
}

function Tile({ icon: Icon, label, value, sub }: { icon: any; label: string; value: string; sub: string }) {
  return (
    <div className="rounded-2xl border border-slate-200/80 bg-white p-4">
      <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500"><Icon size={14} />{label}</div>
      <div className="mt-2 text-[26px] font-bold tabular text-slate-900">{value}</div>
      <div className="text-[11.5px] text-slate-500">{sub}</div>
    </div>
  )
}

function Mini({ label, value }: { label: string; value: number | string }) {
  return (
    <div>
      <div className="text-[17px] font-bold tabular text-slate-900">{value}</div>
      <div className="text-[10px] uppercase tracking-wider text-slate-400">{label}</div>
    </div>
  )
}
