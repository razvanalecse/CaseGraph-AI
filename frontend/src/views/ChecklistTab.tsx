import { englishText } from '../i18n/translate'
import { useEffect, useState } from 'react'
import { CheckCircle2, ChevronDown, ChevronRight, CircleDashed, CircleHelp, CircleMinus, CircleX, ClipboardList, Home, Landmark, Plus, Send, Trash2, Users } from 'lucide-react'
import { j, post } from '../http'
import { toast } from '../toast'

type Part = { cnp: string; name: string; role: string; income: string }
type Item = { req_id: string; label: string; level: string; source: string; participant: string; who: string; alternatives: string[]
  evidence: string[]; status: string; reason: string; confirmed?: boolean }
type Data = { profile: { product: string; stage: string; participants: Part[]; saved: boolean; updated_by: string | null }
  options: { products: Record<string, string>; stages: Record<string, string>; roles: Record<string, string>; incomes: Record<string, string> }
  items: Item[]; counts: Record<string, number>; complete: boolean; open_required: number; status_ro: Record<string, string>
  documents: { doc_id: string; filename: string; doc_type: string; owner: string | null; how: string }[]; request_text: string | null
  loans: Loan[]; loan_totals: { loans: number; with_problems: number; balance_total: string | null }
  property: { fields: Record<string, Src & { all: Src[] }>; documents: string[]; conflicts: string[]; problems: { area: string; what: string }[]; ok: boolean } | null }
const PROP_FIELDS: [string, string][] = [['property_address', 'Adresa'], ['cadastral_number', 'Număr cadastral'], ['land_book_number', 'Carte funciară'],
  ['surface', 'Suprafață (mp)'], ['owner_name', 'Proprietar (CF)'], ['seller_name', 'Vânzător'], ['buyer_name', 'Cumpărător'], ['price', 'Preț'],
  ['encumbrances', 'Sarcini'], ['energy_class', 'Clasa energetică']]
type Src = { value: string; doc: string; page: number | null }
type Loan = { n: number; title: string; documents: string[]; ok: boolean; balance_age_days: number | null; owner: string | null
  fields: Record<string, Src & { all: Src[] }>; conflicts: { field: string }[]; problems: { kind: string; what: string }[] }
const LOAN_FIELDS: [string, string][] = [['lender', 'Creditor'], ['contract_number', 'Număr contract'], ['contract_date', 'Data acordării'],
  ['holder_name', 'Titular'], ['principal', 'Suma acordată'], ['purpose', 'Destinație'], ['repayment_iban', 'Cont de rambursare'],
  ['balance', 'Sold la zi'], ['balance_date', 'Data soldului']]
// a field that differs between documents: each distinct value once, with the documents that give it
const byValue = (all: Src[]) => Object.entries(all.reduce((m: Record<string, string[]>, a) => ({ ...m, [a.value]: [...(m[a.value] ?? []), `${a.doc}${a.page ? `, p. ${a.page}` : ''}`] }), {}))
const Conflict = ({ all }: { all: Src[] }) => <div className="space-y-0.5">{byValue(all).map(([v, docs], i) =>
  <div key={v}>{i > 0 && <span className="mr-1 text-rose-600">≠</span>}<span className="font-semibold">{v}</span> <span className="font-normal text-slate-400">({docs.join(' · ')})</span></div>)}</div>
const lei = (v?: string | null) => v == null ? '–' : `${Number(v).toLocaleString('en-GB', { minimumFractionDigits: 2 })} lei`

const STYLE: Record<string, [string, any]> = {
  indeplinita: ['bg-emerald-50 text-emerald-700 ring-emerald-200', CheckCircle2], lipsa: ['bg-rose-50 text-rose-700 ring-rose-200', CircleX],
  incompleta: ['bg-amber-50 text-amber-800 ring-amber-200', CircleDashed], necesita_confirmare: ['bg-sky-50 text-sky-700 ring-sky-200', CircleHelp],
  neaplicabila: ['bg-slate-50 text-slate-500 ring-slate-200', CircleMinus],
}
const sel = 'rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-[13px] text-slate-800'

export default function ChecklistTab({ id }: { id: string }) {
  const [d, setD] = useState<Data | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [draft, setDraft] = useState<{ product: string; stage: string; participants: Part[] } | null>(null)
  const [showNa, setShowNa] = useState(false)
  const [busy, setBusy] = useState(false)
  const load = (x: Data) => { setD(x); setDraft({ product: x.profile.product, stage: x.profile.stage, participants: x.profile.participants.map(p => ({ ...p })) }) }
  useEffect(() => { j<Data>(`/api/cases/${id}/checklist`).then(load).catch(e => setErr(e.message)) }, [id])
  if (err) return <div className="rounded-xl bg-rose-50 p-4 text-sm text-rose-700">{err}</div>
  if (!d || !draft) return <div className="p-6 text-sm text-slate-500">Se încarcă lista de documente…</div>

  const act = async (fn: () => Promise<Data>, ok?: string) => {
    setBusy(true)
    try { load(await fn()); if (ok) toast(ok) } catch (e: any) { toast(e.message, 'warn') } finally { setBusy(false) }
  }
  const saveProfile = () => act(() => j<Data>(`/api/cases/${id}/checklist/profile`, { method: 'PUT', body: JSON.stringify(draft) }), 'Profilul dosarului a fost salvat')
  const confirm = (it: Item, undo = false) => {
    const note = undo ? '' : (window.prompt(englishText(`Confirmi „${it.label}” pentru ${it.who}? Notă (opțional):`), '') ?? null)
    if (note === null) return
    act(() => post<Data>(`/api/cases/${id}/checklist/confirm`, { req_id: it.req_id, participant: it.participant, note, undo }))
  }
  const sendRequest = () => act(async () => (await post<{ checklist: Data }>(`/api/cases/${id}/checklist/request`)).checklist, 'Cererea consolidată a fost trimisă în portal')
  const setPart = (i: number, k: keyof Part, v: string) => setDraft({ ...draft, participants: draft.participants.map((p, n) => n === i ? { ...p, [k]: v } : p) })
  const dirty = JSON.stringify(draft) !== JSON.stringify({ product: d.profile.product, stage: d.profile.stage, participants: d.profile.participants })
  const who = [...new Set(d.items.map(i => i.who))]
  const openRecommended = d.items.filter(i => i.level === 'recommended' && (i.status === 'lipsa' || i.status === 'incompleta')).length
  const names: Record<string, string> = Object.fromEntries(d.profile.participants.map(p => [p.cnp, `${d.options.roles[p.role]} ${p.name}`]))

  return (
    <div className="space-y-5">
      <div className={`flex flex-wrap items-center gap-4 rounded-2xl p-5 ${d.complete ? 'bg-emerald-50 text-emerald-900' : 'bg-amber-50 text-amber-900'}`}>
        <ClipboardList size={28} />
        <div className="min-w-0 flex-1">
          <div className="text-lg font-semibold">{d.complete ? 'Documentele obligatorii sunt complete' : `${d.open_required} cerințe obligatorii deschise`}{openRecommended > 0 && ` · ${openRecommended} recomandate lipsesc`}</div>
          <div className="text-sm opacity-80">Lista se alege după produs, etapă, fiecare participant și tipul venitului. Documentele sunt atribuite persoanelor după CNP, apoi după nume; ce nu se poate atribui sigur rămâne de confirmat.</div>
        </div>
        <div className="flex flex-wrap gap-1.5">{Object.entries(d.counts).filter(([, n]) => n).map(([s, n]) =>
          <span key={s} className={`rounded-full px-2.5 py-1 text-[12px] font-medium ring-1 ${STYLE[s][0]}`}>{n} {d.status_ro[s]}</span>)}</div>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-5">
        <h3 className="mb-3 flex items-center gap-2 text-[15px] font-semibold text-slate-900"><Users size={16} className="text-brand-600" /> Profilul dosarului</h3>
        <div className="flex flex-wrap gap-3">
          <label className="flex flex-col gap-1 text-[12px] text-slate-500">Produs
            <select className={sel} value={draft.product} onChange={e => setDraft({ ...draft, product: e.target.value })}>
              {Object.entries(d.options.products).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <label className="flex flex-col gap-1 text-[12px] text-slate-500">Etapa
            <select className={sel} value={draft.stage} onChange={e => setDraft({ ...draft, stage: e.target.value })}>
              {Object.entries(d.options.stages).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        </div>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-[620px] text-[13px]">
            <thead><tr className="text-left text-[12px] text-slate-500"><th className="py-1.5 pr-2">Nume</th><th className="pr-2">CNP</th><th className="pr-2">Rol</th><th className="pr-2">Venit</th><th /></tr></thead>
            <tbody>{draft.participants.map((p, i) => (
              <tr key={i} className="border-t border-slate-100">
                <td className="py-1.5 pr-2"><input className={`${sel} w-full`} value={p.name} onChange={e => setPart(i, 'name', e.target.value)} /></td>
                <td className="pr-2"><input className={`${sel} w-36 font-mono`} value={p.cnp} onChange={e => setPart(i, 'cnp', e.target.value)} /></td>
                <td className="pr-2"><select className={sel} value={p.role} onChange={e => setPart(i, 'role', e.target.value)}>
                  {Object.entries(d.options.roles).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></td>
                <td className="pr-2"><select className={sel} value={p.income} onChange={e => setPart(i, 'income', e.target.value)}>
                  {Object.entries(d.options.incomes).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></td>
                <td>{draft.participants.length > 1 && <button title="Elimină" onClick={() => setDraft({ ...draft, participants: draft.participants.filter((_, n) => n !== i) })}
                  className="rounded p-1 text-slate-400 hover:text-rose-600"><Trash2 size={15} /></button>}</td>
              </tr>))}</tbody>
          </table>
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <button onClick={() => setDraft({ ...draft, participants: [...draft.participants, { cnp: '', name: '', role: 'codebitor', income: 'salariu' }] })}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-[13px] text-slate-700 hover:bg-slate-50"><Plus size={14} /> Adaugă codebitor</button>
          <button onClick={saveProfile} disabled={!dirty || busy} className="rounded-lg bg-brand-600 px-3 py-1.5 text-[13px] font-semibold text-white disabled:opacity-40">Salvează profilul</button>
          <span className="text-[12px] text-slate-400">{d.profile.saved ? `salvat de ${d.profile.updated_by}` : 'detectat din documente; nesalvat'}</span>
        </div>
      </div>

      {who.map(w => {
        const rows = d.items.filter(i => i.who === w && (showNa || i.status !== 'neaplicabila'))
        if (!rows.length) return null
        return (
          <div key={w} className="rounded-2xl border border-slate-200 bg-white p-5">
            <h3 className="mb-2 text-[15px] font-semibold text-slate-900">{w}</h3>
            <div className="divide-y divide-slate-100">{rows.map(it => {
              const [tone, Icon] = STYLE[it.status]
              const manual = it.status === 'necesita_confirmare' && !it.evidence.length
              return (
                <div key={it.req_id + it.participant} className="flex flex-wrap items-start gap-x-3 gap-y-1 py-2.5">
                  <span className={`inline-flex shrink-0 items-center gap-1 rounded-md px-2 py-0.5 text-[11.5px] font-semibold ring-1 ${tone}`}><Icon size={12} />{d.status_ro[it.status]}</span>
                  <div className="min-w-0 flex-1">
                    <div className="text-[13.5px] font-medium text-slate-900">{it.label}{it.level === 'recommended' && <span className="ml-1.5 text-[11px] font-normal text-slate-400">recomandat</span>}</div>
                    <div className="break-words text-[12.5px] text-slate-600">{it.reason}</div>
                    <div className="text-[11px] text-slate-400">Acceptat: {it.alternatives.join(' · ')} · sursa {it.source}</div>
                  </div>
                  {manual && <button onClick={() => confirm(it)} className="rounded-lg border border-sky-200 px-2.5 py-1 text-[12px] font-medium text-sky-700 hover:bg-sky-50">Confirm primirea</button>}
                  {it.confirmed && <button onClick={() => confirm(it, true)} className="rounded-lg border border-slate-200 px-2.5 py-1 text-[12px] text-slate-500 hover:bg-slate-50">Anulează</button>}
                </div>)
            })}</div>
          </div>)
      })}
      {d.property && (() => {
        const pr = d.property, conflict = new Set(pr.conflicts)
        return (
          <div className={`rounded-2xl border bg-white p-5 ${pr.ok ? 'border-slate-200' : 'border-amber-300'}`}>
            <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
              <h3 className="flex items-center gap-2 text-[15px] font-semibold text-slate-900"><Home size={16} className="text-brand-600" /> Imobilul</h3>
              <span className="text-[12px] text-slate-400">{pr.documents.join(' · ')}</span>
            </div>
            {pr.problems.length > 0 && <ul className="mb-2 space-y-0.5">{pr.problems.map((p, i) =>
              <li key={i} className="break-words text-[12.5px] font-medium text-amber-800">{p.what}</li>)}</ul>}
            <div className="overflow-x-auto"><table className="w-full min-w-[560px] text-[12.5px]"><tbody>
              {PROP_FIELDS.filter(([k]) => pr.fields[k]).map(([k, label]) => {
                const f = pr.fields[k], many = f.all.length > 1
                return (
                  <tr key={k} className={`border-t border-slate-100 align-top ${conflict.has(k) ? 'bg-rose-50' : ''}`}>
                    <td className="w-40 py-1 pr-2 text-slate-500">{label}</td>
                    <td className="py-1 pr-2 font-medium text-slate-900" colSpan={conflict.has(k) ? 2 : 1}>{conflict.has(k) ? <Conflict all={f.all} /> : k === 'price' ? lei(f.value) : f.value}</td>
                    {!conflict.has(k) && <td className="py-1 text-slate-400">{(many ? f.all : [f]).map(a => `${a.doc}${a.page ? `, p. ${a.page}` : ''}`).join(' · ')}</td>}
                  </tr>)
              })}</tbody></table></div>
            <p className="mt-2 text-[11.5px] text-slate-400">Compararea datelor pregătește verificarea; interpretarea juridică rămâne la notar și la specialistul băncii.</p>
          </div>)
      })()}

      {d.loans.length > 0 && <div className="rounded-2xl border border-slate-200 bg-white p-5">
        <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
          <h3 className="flex items-center gap-2 text-[15px] font-semibold text-slate-900"><Landmark size={16} className="text-brand-600" /> Credite de refinanțat</h3>
          <span className="text-[12.5px] text-slate-500">{d.loan_totals.loans} credite · sold total {lei(d.loan_totals.balance_total)} · {d.loan_totals.with_problems} cu probleme</span>
        </div>
        <div className="space-y-3">{d.loans.map(l => {
          const conflict = new Set(l.conflicts.map(c => c.field))
          return (
            <div key={l.n} className={`rounded-xl border p-4 ${l.ok ? 'border-emerald-200' : 'border-amber-300'}`}>
              <div className="flex flex-wrap items-center gap-2">
                {l.ok ? <CheckCircle2 size={16} className="text-emerald-600" /> : <CircleDashed size={16} className="text-amber-600" />}
                <span className="text-[14px] font-semibold text-slate-900">{l.n}. {l.title}</span>
                <span className="text-[12px] text-slate-400">{l.documents.join(' · ')}</span>
              </div>
              {l.problems.length > 0 && <ul className="mt-2 space-y-0.5">{l.problems.map((p, i) =>
                <li key={i} className="break-words text-[12.5px] font-medium text-amber-800">{p.what}</li>)}</ul>}
              <div className="mt-2 overflow-x-auto"><table className="w-full min-w-[560px] text-[12.5px]"><tbody>
                {LOAN_FIELDS.filter(([k]) => l.fields[k]).map(([k, label]) => {
                  const f = l.fields[k]
                  return (
                    <tr key={k} className={`border-t border-slate-100 align-top ${conflict.has(k) ? 'bg-rose-50' : ''}`}>
                      <td className="w-40 py-1 pr-2 text-slate-500">{label}</td>
                      <td className="py-1 pr-2 font-medium text-slate-900" colSpan={conflict.has(k) ? 2 : 1}>{conflict.has(k) ? <Conflict all={f.all} /> : k === 'principal' || k === 'balance' ? lei(f.value) : f.value}</td>
                      {!conflict.has(k) && <td className="py-1 text-slate-400">{`${f.doc}${f.page ? `, p. ${f.page}` : ''}`}</td>}
                    </tr>)
                })}</tbody></table></div>
            </div>)
        })}</div>
      </div>}

      <button onClick={() => setShowNa(!showNa)} className="inline-flex items-center gap-1 text-[12.5px] font-medium text-slate-500 hover:text-slate-800">
        {showNa ? <ChevronDown size={14} /> : <ChevronRight size={14} />} {showNa ? 'Ascunde' : 'Arată'} cerințele neaplicabile ({d.counts.neaplicabila})</button>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <h3 className="mb-2 text-[15px] font-semibold text-slate-900">Al cui e fiecare document</h3>
          <ul className="space-y-1 text-[13px]">{d.documents.map(x => (
            <li key={x.doc_id} className="flex flex-wrap justify-between gap-2">
              <span className="break-all text-slate-700">{x.filename}</span>
              <span className={x.owner ? 'text-slate-600' : 'font-medium text-sky-700'}>{x.owner ? `${names[x.owner] ?? x.owner} · după ${x.how}` : `neatribuit: ${x.how}`}</span>
            </li>))}</ul>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <h3 className="mb-2 text-[15px] font-semibold text-slate-900">Cererea consolidată către client</h3>
          {d.request_text ? <>
            <pre className="whitespace-pre-wrap rounded-lg bg-slate-50 p-3 text-[12.5px] text-slate-700">{d.request_text}</pre>
            <button onClick={sendRequest} disabled={busy} className="mt-3 inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-3 py-1.5 text-[13px] font-semibold text-white disabled:opacity-50">
              <Send size={14} /> Trimite în portalul clientului</button>
          </> : <p className="text-[13px] text-slate-500">Nu lipsește nimic de cerut clientului.</p>}
        </div>
      </div>
    </div>
  )
}
