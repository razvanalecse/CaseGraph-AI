import { useEffect, useMemo, useState } from 'react'
import { AlertTriangle, Building2, CheckCircle2, FileText, Fingerprint, Landmark, Map as MapIcon, RefreshCw, RotateCcw, Siren, Target } from 'lucide-react'
import { RoutingBadge, PageSkeleton } from '../ui'
import { j, post } from '../http'

const KIND: Record<string, { label: string; icon: any; color: string; why: string }> = {
  person: { label: 'Aceeași persoană', icon: Fingerprint, color: '#0ea5e9', why: 'Același CNP valid apare în dosare diferite. Dacă un dosar conține și CNP-ul altei persoane, documentele cuiva au fost folosite în dosarul altcuiva.' },
  account: { label: 'Cont comun', icon: Landmark, color: '#f43f5e', why: 'Același IBAN valid apare la solicitanți diferiți. Poate fi un cont de familie, dar și un cont colector; merită întrebat.' },
  document: { label: 'Document identic', icon: FileText, color: '#f59e0b', why: 'Același fișier, octet cu octet (amprentă SHA-256), apare în dosare diferite. Un document personal nu ar trebui să se repete.' },
  document_content: { label: 'Conținut identic', icon: FileText, color: '#d97706', why: 'Același text normalizat (inclusiv sumele și identificatorii), în PDF-uri care pot avea metadate diferite. Nu comparăm doar numele fișierului. Verifică solicitanții și originalele.' },
  template: { label: 'Șablon comun', icon: FileText, color: '#64748b', why: 'Cel puțin trei dosare conțin aceeași structură de pagină și același CUI de angajator. Este normal ca o firmă să folosească un șablon comun; această asemănare nu dovedește reutilizarea documentului.' },
  employer: { label: 'Angajator comun', icon: Building2, color: '#2556e0', why: 'Același CUI valid. De obicei normal (angajator mare); devine relevant împreună cu alte legături.' },
}
const REV: Record<string, [string, string]> = { explained: ['Explicat', 'bg-emerald-100 text-emerald-800'], escalated: ['Escaladat', 'bg-rose-100 text-rose-800'] }

export default function NetworkView({ onOpen }: { onOpen: (id: string) => void }) {
  const [d, setD] = useState<any>(null)
  const [sel, setSel] = useState<string | null>(null)
  const [kind, setKind] = useState<string>('all')
  const [mode, setMode] = useState<'link' | 'map'>('link')
  const [note, setNote] = useState('')
  const load = () => j('/api/network').then(x => { setD(x); setSel(s => s ?? x.groups[0]?.id ?? null) })
  useEffect(() => { load() }, [])
  const groups = useMemo(() => (d?.groups ?? []).filter((g: any) => kind === 'all' || (kind === 'open' ? !g.review : g.kind === kind)), [d, kind])
  const g = d?.groups.find((x: any) => x.id === sel)
  const cases = useMemo(() => Object.fromEntries((d?.cases ?? []).map((c: any) => [c.id, c])), [d])
  const review = async (status: string) => { await post(`/api/network/${g.id}/review`, { status, note }); setNote(''); load() }
  if (!d) return <PageSkeleton />
  const s = d.stats
  return (
    <div className="mx-auto max-w-[1400px] space-y-6 p-8">
      <div className="flex flex-wrap items-end gap-3">
        <div><div className="text-[12px] font-semibold uppercase tracking-wider text-slate-500">Analiză între dosare</div>
          <h1 className="mt-1 text-[24px] font-semibold tracking-tight text-slate-900">Rețea de dosare</h1>
          <p className="mt-1 max-w-3xl text-sm text-slate-500">Un dosar poate fi coerent luat singur și totuși să împartă o persoană, un cont sau un document cu alte dosare. O legătură e un indiciu de verificat, nu o acuzație; decizia analistului rămâne pe legătură până apare un dosar nou în ea.</p></div>
        <div className="ml-auto flex gap-2">
          <div className="flex rounded-xl border border-slate-200 bg-white p-0.5 text-sm">
            <button onClick={() => setMode('link')} className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 ${mode === 'link' ? 'bg-ink-900 text-white' : 'text-slate-600'}`}><Target size={14} /> Legătură</button>
            <button onClick={() => setMode('map')} className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 ${mode === 'map' ? 'bg-ink-900 text-white' : 'text-slate-600'}`}><MapIcon size={14} /> Hartă completă</button>
          </div>
          <button onClick={load} className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-sm hover:bg-slate-50"><RefreshCw size={14} /> Actualizează</button>
        </div>
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-6">
        {[['Dosare comparate', s.analyzed, 'text-slate-900'], ['Dosare cu legături', s.linked_cases, s.linked_cases ? 'text-rose-600' : 'text-emerald-600'],
          ['Aceeași persoană', s.shared_persons, s.shared_persons ? 'text-violet-600' : 'text-slate-900'], ['Conturi comune', s.shared_accounts, s.shared_accounts ? 'text-rose-600' : 'text-slate-900'],
          ['Documente / conținut identic', s.shared_documents + (s.shared_content ?? 0), s.shared_documents ? 'text-amber-600' : 'text-slate-900'], ['Neverificate', s.unreviewed, s.unreviewed ? 'text-amber-600' : 'text-emerald-600']].map(([l, v, c]: any) => (
          <div key={l} className="rounded-2xl border border-slate-200/80 bg-white p-4"><div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">{l}</div><div className={`mt-2 text-[26px] font-bold tabular ${c}`}>{v}</div></div>))}
      </div>
      {d.groups.length === 0 ? (
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-8 text-center text-sm text-emerald-800">Nicio legătură: nicio persoană, cont, angajator sau document nu se repetă între dosarele analizate.</div>
      ) : mode === 'map' ? (
        <div className="arena-bg relative overflow-hidden rounded-2xl"><FullMap d={d} cases={cases} onOpen={onOpen} onPick={(id: string) => { setSel(id); setMode('link') }} /></div>
      ) : (
        <div className="grid grid-cols-[290px_1fr_320px] gap-4">
          <div className="rounded-2xl border border-slate-200/80 bg-white p-3">
            <div className="mb-2 flex flex-wrap gap-1">
              {['all', 'open', 'person', 'account', 'document', 'document_content', 'template', 'employer'].map(k => <button key={k} onClick={() => setKind(k)} className={`rounded-full px-2.5 py-1 text-[11.5px] ${kind === k ? 'bg-ink-900 text-white' : 'bg-slate-100 text-slate-600'}`}>{k === 'all' ? 'Toate' : k === 'open' ? 'Neverificate' : KIND[k].label}</button>)}
            </div>
            <div className="space-y-1">
              {groups.map((x: any) => { const K = KIND[x.kind] ?? KIND.employer; return (
                <button key={x.id} onClick={() => setSel(x.id)} className={`flex w-full items-center gap-3 rounded-xl p-2.5 text-left ${sel === x.id ? 'bg-slate-100' : 'hover:bg-slate-50'}`}>
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg" style={{ background: K.color + '1a', color: K.color }}><K.icon size={17} /></div>
                  <div className="min-w-0 flex-1"><div className="flex items-center gap-1.5 text-[11px] text-slate-500">{K.label}{x.mixed_cases?.length > 0 && <AlertTriangle size={11} className="text-rose-500" />}</div>
                    <div className="truncate font-mono text-[12.5px] font-semibold">{x.label}</div>
                    <div className="flex items-center gap-1.5 text-[11px] text-slate-400">{x.count} dosare{x.review && <span className={`rounded-full px-1.5 text-[10px] font-semibold ${REV[x.review.status][1]}`}>{REV[x.review.status][0]}</span>}</div></div>
                </button>) })}
              {groups.length === 0 && <div className="p-4 text-center text-[12.5px] text-slate-400">Nimic pentru acest filtru.</div>}
            </div>
          </div>
          <div className="arena-bg relative min-h-[480px] overflow-hidden rounded-2xl">{g && <Radial g={g} cases={cases} onOpen={onOpen} />}</div>
          <div className="space-y-3">
            {g && <>
              <div className="rounded-2xl border border-slate-200/80 bg-white p-4">
                <div className="text-[11px] font-semibold uppercase tracking-wider" style={{ color: KIND[g.kind].color }}>{KIND[g.kind].label}</div>
                <div className="mt-1 font-mono text-sm font-semibold">{g.label}</div>
                <p className="mt-2 text-[12.5px] leading-relaxed text-slate-600">{KIND[g.kind].why}</p>
                {g.different_applicants && <p className="mt-3 rounded-xl bg-amber-50 p-3 text-xs text-amber-900">Documentul se repetă în dosare care conțin CNP-uri diferite. Verifică titularul documentului.</p>}
                {g.mixed_cases?.length > 0 && <div className="mt-3 flex gap-2 rounded-xl bg-rose-50 p-3 text-[12px] text-rose-800"><Siren size={15} className="mt-0.5 shrink-0" /><span>{g.mixed_cases.join(', ')} conține documentele a două persoane diferite (două CNP-uri valide).</span></div>}
                {g.members.some((m: any) => cases[m.case_id]?.routing === 'clear') && <div className="mt-3 rounded-xl bg-amber-50 p-3 text-[12px] text-amber-900">O parte din aceste dosare au trecut individual toate verificările. Doar comparația între dosare arată legătura.</div>}
              </div>
              <div className="rounded-2xl border border-slate-200/80 bg-white p-4">
                <div className="text-[12px] font-semibold uppercase tracking-wider text-slate-500">Decizia analistului</div>
                {g.review ? <div className="mt-2 text-[13px]"><span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${REV[g.review.status][1]}`}>{REV[g.review.status][0]}</span> by {g.review.reviewed_by} · {g.review.reviewed_at.slice(0, 16).replace('T', ' ')}
                  {g.review.note && <div className="mt-1 text-slate-600">„{g.review.note}”</div>}
                  <button onClick={() => review('open')} className="mt-2 inline-flex items-center gap-1 text-[12px] text-slate-500 hover:underline"><RotateCcw size={12} /> Redeschide</button></div> : <>
                  <textarea value={note} onChange={e => setNote(e.target.value)} rows={2} placeholder="ex.: soți, cont comun declarat în cerere" className="mt-2 w-full rounded-lg border border-slate-200 p-2 text-[12.5px]" />
                  <div className="mt-2 flex gap-2">
                    <button onClick={() => review('explained')} className="inline-flex flex-1 items-center justify-center gap-1 rounded-lg bg-emerald-600 px-2 py-1.5 text-[12.5px] font-semibold text-white"><CheckCircle2 size={13} /> Explicat</button>
                    <button onClick={() => review('escalated')} className="inline-flex flex-1 items-center justify-center gap-1 rounded-lg bg-rose-600 px-2 py-1.5 text-[12.5px] font-semibold text-white"><Siren size={13} /> Escaladează</button>
                  </div></>}
              </div>
              <div className="space-y-2">
                {g.members.map((m: any) => (
                  <div key={m.case_id} className="rounded-xl border border-slate-200 bg-white p-2.5">
                    <div className="flex items-center justify-between"><span className="font-mono text-[12.5px] font-semibold">{m.case_id}</span><RoutingBadge r={cases[m.case_id]?.routing} /></div>
                    <div className="mt-1 line-clamp-2 text-[11.5px] text-slate-500">{cases[m.case_id]?.description}</div>
                    <div className="mt-1 flex items-center gap-2 text-[11px] text-slate-400">{m.citation && <span>{m.citation.document} · pag. {m.citation.source.page}</span>}{cases[m.case_id]?.link_strength > 1 && <span className="font-semibold text-rose-600">{cases[m.case_id].link_strength} tipuri de legături</span>}</div>
                    <button onClick={() => onOpen(m.case_id)} className="mt-1 text-[12px] font-medium text-brand-600 hover:underline">Deschide dosarul →</button>
                  </div>))}
              </div>
            </>}
          </div>
        </div>
      )}
      <p className="text-[11.5px] text-slate-400">Comparate: ultimele {s.analyzed} analize{d.limited ? ` (limită ${d.limit})` : ''}. Sunt luate în calcul doar CNP-uri, IBAN-uri și CUI-uri cu cifră de control validă. Nu se consultă registre externe și nu se calculează scoruri de fraudă.</p>
    </div>
  )
}

function Radial({ g, cases, onOpen }: { g: any; cases: Record<string, any>; onOpen: (id: string) => void }) {
  const K = KIND[g.kind]
  const W = 500, H = 520, cx = W / 2, cy = H / 2, R = 175
  const shown = g.members.slice(0, 10)
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-full w-full">
      <circle cx={cx} cy={cy} r={R} fill="none" stroke="rgba(255,255,255,.06)" strokeDasharray="4 6" />
      {shown.map((m: any, i: number) => {
        const a = -Math.PI / 2 + (2 * Math.PI * i) / shown.length
        const x = cx + R * Math.cos(a), y = cy + R * Math.sin(a)
        const clear = cases[m.case_id]?.routing === 'clear'
        const mixed = g.mixed_cases?.includes(m.case_id)
        return (
          <g key={m.case_id} className="cursor-pointer" onClick={() => onOpen(m.case_id)}>
            <line x1={cx} y1={cy} x2={x} y2={y} stroke={K.color} strokeOpacity=".55" strokeWidth="1.5" strokeDasharray="5 5">
              <animate attributeName="stroke-dashoffset" from="20" to="0" dur="1.2s" repeatCount="indefinite" />
            </line>
            <rect x={x - 78} y={y - 26} width="156" height="52" rx="12" fill="#0f172a" stroke={mixed ? '#f43f5e' : clear ? '#34d399' : '#fb7185'} strokeWidth={mixed ? 2.5 : 1} strokeOpacity=".8" />
            <text x={x} y={y - 4} textAnchor="middle" fill="#fff" fontSize="15" fontFamily="ui-monospace,monospace" fontWeight="600">{m.case_id}</text>
            <text x={x} y={y + 15} textAnchor="middle" fill={mixed ? '#fda4af' : clear ? '#6ee7b7' : '#fda4af'} fontSize="12">{mixed ? 'două persoane în dosar' : clear ? 'trecut individual' : 'semnalat individual'}</text>
          </g>)
      })}
      <circle cx={cx} cy={cy} r="62" fill={K.color} fillOpacity=".15" stroke={K.color} strokeWidth="2">
        <animate attributeName="r" values="60;66;60" dur="2.4s" repeatCount="indefinite" />
      </circle>
      <text x={cx} y={cy - 4} textAnchor="middle" fill="#fff" fontSize="16" fontWeight="700">{K.label}</text>
      <text x={cx} y={cy + 18} textAnchor="middle" fill="#cbd5e1" fontSize="13">{g.count} dosare</text>
    </svg>
  )
}

function FullMap({ d, cases, onOpen, onPick }: { d: any; cases: Record<string, any>; onOpen: (id: string) => void; onPick: (id: string) => void }) {
  const W = 1100, H = 560
  const groups = d.groups
  const hubs = groups.map((g: any, i: number) => {
    const a = -Math.PI / 2 + (2 * Math.PI * i) / groups.length
    return { g, x: W / 2 + 300 * Math.cos(a), y: H / 2 + 190 * Math.sin(a) }
  })
  const ids: string[] = [...new Set<string>(groups.flatMap((g: any) => g.members.map((m: any) => m.case_id)))]
  const pos: Record<string, { x: number; y: number }> = {}
  ids.forEach((id, k) => {                               // a case sits between its hubs, nudged apart
    const hs = hubs.filter((h: any) => h.g.members.some((m: any) => m.case_id === id))
    const x = hs.reduce((a: number, h: any) => a + h.x, 0) / hs.length, y = hs.reduce((a: number, h: any) => a + h.y, 0) / hs.length
    const r = hs.length > 1 ? 35 : 75
    pos[id] = { x: x + r * Math.cos(k * 2.4), y: y + r * Math.sin(k * 2.4) }
  })
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-[560px] w-full">
      {hubs.map((h: any) => h.g.members.map((m: any) => <line key={h.g.id + m.case_id} x1={h.x} y1={h.y} x2={pos[m.case_id].x} y2={pos[m.case_id].y} stroke={KIND[h.g.kind].color} strokeOpacity=".5" strokeWidth="1.5" />))}
      {hubs.map((h: any) => (
        <g key={h.g.id} className="cursor-pointer" onClick={() => onPick(h.g.id)}>
          <circle cx={h.x} cy={h.y} r="30" fill={KIND[h.g.kind].color} fillOpacity=".2" stroke={KIND[h.g.kind].color} strokeWidth="2" />
          <text x={h.x} y={h.y + 4} textAnchor="middle" fill="#fff" fontSize="11" fontWeight="700">{({ person: 'Persoană', account: 'Cont', document: 'Document', employer: 'Angajator' } as any)[h.g.kind]}</text>
          <text x={h.x} y={h.y + 46} textAnchor="middle" fill="#94a3b8" fontSize="10.5" fontFamily="ui-monospace,monospace">{h.g.label}</text>
        </g>))}
      {ids.map(id => (
        <g key={id} className="cursor-pointer" onClick={() => onOpen(id)}>
          <circle cx={pos[id].x} cy={pos[id].y} r={10 + 4 * (cases[id]?.link_strength ?? 1)} fill="#0f172a" stroke={cases[id]?.routing === 'clear' ? '#34d399' : '#fb7185'} strokeWidth="2" />
          <text x={pos[id].x} y={pos[id].y - 18 - 4 * (cases[id]?.link_strength ?? 1)} textAnchor="middle" fill="#e2e8f0" fontSize="11.5" fontFamily="ui-monospace,monospace">{id}</text>
        </g>))}
      <text x="16" y={H - 14} fill="#64748b" fontSize="11">Mărimea nodului = câte tipuri de legături are dosarul · verde = trecut individual · roșu = semnalat individual · click pe un hub deschide legătura</text>
    </svg>
  )
}
