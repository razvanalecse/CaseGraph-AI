import { useState } from 'react'
import { api, HYP_LABEL, RULE_LABEL, STATUS_LABEL, type CaseResult, type Finding, type Status, evidenceLabel, fieldLabel } from '../api'
import { Button, Card, StatusBadge } from '../ui'
import EvidenceStrip from './EvidenceStrip'

const ORDER: Record<Status, number> = { contradicted: 0, insufficient_evidence: 1, explained: 2, consistent: 3 }
const HYP_STYLE = { supported: 'text-emerald-700 bg-emerald-50', refuted: 'text-slate-500 bg-slate-100 line-through', unresolved: 'text-amber-800 bg-amber-50' }
const HYP_STATUS = { supported: 'susținută', refuted: 'infirmată', unresolved: 'netestabilă încă' }

export default function InvestigationTab({ id, result, reviews, compare, extras, onAddExtra, onReviewed, busy }: {
  id: string; result: CaseResult; reviews: { finding_id: string; decision: string; created_at: string }[]
  compare: Record<string, { routing: string; findings: Record<string, Status> }> | null
  extras: string[]; onAddExtra: (n: string) => void; onReviewed: () => void; busy: boolean
}) {
  const [showAll, setShowAll] = useState(false)
  const findings = [...result.findings].sort((a, b) => ORDER[a.status] - ORDER[b.status])
  const open = findings.filter(f => f.status !== 'consistent')
  const consistent = findings.filter(f => f.status === 'consistent')

  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <div className="space-y-4 lg:col-span-2">
        {open.length === 0 && (((result as any).report?.forensics?.level === 'high' || (result as any).report?.integrity?.documents?.some((d: any) => d.balance?.status === 'review' || d.payroll?.status === 'review'))
          ? <Card><p className="text-sm text-rose-700"><b>Verificările între documente sunt încheiate, dar integritatea sau calculele dintr-un document necesită verificare.</b> Valorile lui nu pot fi folosite ca dovadă până nu sunt verificate cu originalul; vezi tab-ul Criminalistică.</p></Card>
          : <Card><p className="text-sm text-emerald-700">Toate verificările sunt consistente. Decizia finală aparține operatorului.</p></Card>)}
        {open.map(f => <FindingCard key={f.finding_id} f={f} id={id} result={result} reviewed={reviews.filter(r => r.finding_id === f.finding_id)} onReviewed={onReviewed} />)}
        <Card title={`Verificări consistente (${consistent.length})`} right={<Button small kind="ghost" onClick={() => setShowAll(!showAll)}>{showAll ? 'ascunde' : 'arată'}</Button>}>
          {showAll ? (
            <ul className="grid grid-cols-2 gap-1 text-sm">
              {consistent.map(f => <li key={f.rule_id}><span className="font-mono text-xs text-slate-400">{f.rule_id}</span> {RULE_LABEL[f.rule_id]} <span className="text-slate-400">— {f.summary}</span></li>)}
            </ul>
          ) : <p className="text-sm text-slate-500">{consistent.map(f => RULE_LABEL[f.rule_id]).join(' · ')}</p>}
        </Card>
      </div>

      <div className="space-y-4">
        {result.actions.length > 0 && (
          <Card title="Următoarea dovadă de cerut">
            <ol className="space-y-3">
              {result.actions.map((a, i) => (
                <li key={a.action_id} className={`rounded-lg p-3 text-sm ${i === 0 ? 'bg-brand-50 ring-1 ring-brand-200' : 'bg-slate-50'}`}>
                  <div className="font-medium text-slate-800">{i + 1}. {a.question_ro}</div>
                  <div className="mt-1 text-xs text-slate-500">
                    pentru {a.rule_id} · {a.effort_min} min operator · {a.customer_contact ? 'contactează clientul' : 'verificare internă'}
                    
                  </div>
                </li>
              ))}
            </ol>
            {extras.length > 0 && (
              <div className="mt-4 border-t border-slate-100 pt-3">
                <div className="mb-2 text-xs text-slate-500">Documente disponibile în demo ca răspuns al clientului:</div>
                {extras.map(n => <Button key={n} small onClick={() => onAddExtra(n)} disabled={busy}>Adaugă {n}</Button>)}
              </div>
            )}
          </Card>
        )}

        {compare && (
          <details className="group rounded-xl border border-slate-200 bg-white">
            <summary className="flex cursor-pointer list-none items-center justify-between px-5 py-3.5 text-[13.5px] font-semibold text-slate-800">Comparație cu metodele clasice<span className="text-[12px] font-normal text-slate-400 group-open:hidden">arată</span></summary>
            <div className="border-t border-slate-100 px-5 py-4">
            <table className="w-full table-fixed text-xs">
              <thead className="text-left text-slate-500"><tr><th className="w-[34%] pb-1.5 font-medium">Verificare</th><th className="font-medium">Câmp cu câmp</th><th className="font-medium">Doar reguli</th><th className="font-medium">CaseGraph</th></tr></thead>
              <tbody>
                {Object.keys(compare.B3.findings).filter(rid => ['B0', 'B2', 'B3'].some(s => compare[s].findings[rid] !== 'consistent')).map(rid => (
                  <tr key={rid} className="border-t border-slate-100">
                    <td className="py-1">{RULE_LABEL[rid]}</td>
                    {['B0', 'B2', 'B3'].map(s => <td key={s}><StatusBadge s={compare[s].findings[rid]} /></td>)}
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-2 text-xs text-slate-500">Comparația câmp cu câmp dă alarme false; regulile singure nu caută explicații; CaseGraph testează și explicațiile legitime înainte de alarmă.</p>
            </div>
          </details>
        )}

        <Card title="Rezumat pentru operator" right={<span className="text-xs text-slate-400">{result.report?.source === 'llm' ? 'scris de agent, citări verificate' : 'șablon'}</span>}>
          <pre className="whitespace-pre-wrap font-sans text-sm text-slate-700">{result.report?.summary_ro}</pre>
          {result.report?.note && <p className="mt-2 text-xs text-amber-700">{result.report.note}</p>}
        </Card>

        <Card title="Jurnal de execuție">
          <ul className="space-y-1 text-xs">
            {result.log.map((l, i) => (
              <li key={i} className="flex gap-2"><span className="w-20 shrink-0 font-medium text-slate-700">{l.stage}</span>
                <span className="w-14 shrink-0 text-right text-slate-400">{l.duration_ms} ms</span><span className="text-slate-500">{l.detail}</span></li>
            ))}
          </ul>
        </Card>
      </div>
    </div>
  )
}

function FindingCard({ f, id, result, reviewed, onReviewed }: { f: Finding; id: string; result: CaseResult; reviewed: { decision: string }[]; onReviewed: () => void }) {
  const review = async (decision: string) => { await api.review(id, f.finding_id, decision); onReviewed() }
  const d = f.rule_result.detail as Record<string, any>
  return (
    <Card title={<span className="flex items-center gap-2"><span className="font-mono text-xs text-slate-400">{f.rule_id}</span>{RULE_LABEL[f.rule_id]}<StatusBadge s={f.status} /></span>}
      right={reviewed.length ? <span className="text-xs text-emerald-700">revizuit: {reviewed.at(-1)!.decision}</span> : null}>
      <p className="text-sm text-slate-700">{f.summary}</p>
      {d && Object.keys(d).length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {Object.entries(d).filter(([, v]) => typeof v !== 'object').map(([k, v]) => (
            <span key={k} className="rounded bg-slate-100 px-1.5 py-0.5 text-[11.5px] text-slate-600">{fieldLabel(k)}: <b className="tabular font-medium">{String(v)}</b></span>
          ))}
        </div>
      )}
      {f.hypotheses.length > 0 && (
        <div className="mt-3">
          <div className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Explicații testate</div>
          <ul className="space-y-1.5">
            {f.hypotheses.map(h => (
              <li key={h.hyp_id} className="text-sm">
                <span className={`mr-2 rounded px-1.5 py-0.5 text-xs font-medium ${HYP_STYLE[h.status]}`}>{HYP_LABEL[h.kind] ?? h.kind}: {HYP_STATUS[h.status]}</span>
                {h.proposed_by === 'llm' && <span className="mr-2 rounded bg-violet-50 px-1.5 py-0.5 text-xs text-violet-700">propusă de agent</span>}
                <span className="text-slate-600">{h.statement}</span>
                {h.supporting.length > 0 && h.status === 'supported' && <div className="ml-1 mt-0.5 text-[11.5px] text-slate-500">dovezi: {h.supporting.map(evidenceLabel).join(' · ')}</div>}
              </li>
            ))}
          </ul>
        </div>
      )}
      {f.objections.length > 0 && (
        <div className="mt-3 rounded-lg bg-orange-50 p-2.5">
          <div className="mb-1 text-xs font-semibold uppercase tracking-wide text-orange-700">Obiecțiile criticului</div>
          {f.objections.map((o, i) => (
            <p key={i} className="text-sm text-orange-900">{o.message} <span className="text-[11.5px] text-orange-700">({o.evidence_ids.map(evidenceLabel).join(' · ')} · {o.source === 'llm_critic' ? 'agent critic' : 'verificator'})</span></p>
          ))}
        </div>
      )}
      <EvidenceStrip id={id} result={result} finding={f} />
      {f.evidence.length > 0 && <div className="mt-2 text-[11.5px] text-slate-500"><span className="font-medium text-slate-600">Dovezi:</span> {Array.from(new Set(f.evidence.map(evidenceLabel))).join(' · ')}</div>}
      {f.status !== 'consistent' && (
        <div className="mt-3 flex gap-2 border-t border-slate-100 pt-3">
          <span className="text-xs text-slate-500">Decizia operatorului:</span>
          <Button small kind="secondary" onClick={() => review('accept')}>Accept „{STATUS_LABEL[f.status]}”</Button>
          <Button small kind="secondary" onClick={() => review('override')}>Nu sunt de acord</Button>
          <Button small kind="secondary" onClick={() => review('request_evidence')}>Cer documente</Button>
        </div>
      )}
    </Card>
  )
}
