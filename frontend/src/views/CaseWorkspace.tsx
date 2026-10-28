import { englishText } from '../i18n/translate'
import { toast } from '../toast'
import CaseBrief from './CaseBrief'
import CreditForm from './CreditForm'
import { useCallback, useEffect, useState } from 'react'
import { ArrowLeft, ChevronDown, ClipboardCheck, Lock, Bot, Mail, Workflow, GitFork, LineChart, ListChecks, FlaskConical, PenLine, RefreshCw, RotateCcw, ScanText, History, Radio, FileSearch, ShieldAlert, Calculator, Compass, ClipboardList } from 'lucide-react'
import { api, type CaseDetail, type Status } from '../api'
import { RoutingBadge, fmtMoney, PageSkeleton } from '../ui'
import Arena from './Arena'
import DocumentsTab from './DocumentsTab'
import GraphTab from './GraphTab'
import InvestigationTab from './InvestigationTab'
import CounterfactualTab from './CounterfactualTab'
import AnnotateTab from './AnnotateTab'
import FinanceTab from './FinanceTab'
import HistoryTab from './HistoryTab'
import ForensicsTab from './ForensicsTab'
import AdjacentTab from './AdjacentTab'
import CoordinatorTab from './CoordinatorTab'
import ChecklistTab from './ChecklistTab'
import { AuditButton, CopilotDrawer, EvidenceButton, LetterModal } from './Copilot'
import { EraseButton } from './AccountSecurity'

const TABS = [
  ['investigation', 'Constatări', ListChecks], ['checklist', 'Documente necesare', ClipboardList], ['coordinator', 'Agent coordonator', Compass], ['documents', 'Documente', ScanText], ['finance', 'Financiar', LineChart],
  ['adjacent', 'Credit', Calculator], ['forensics', 'Criminalistică', FileSearch], ['history', 'Istoric și cereri', History], ['arena', 'Analiză pas cu pas', Workflow],
  ['graph', 'Graf', GitFork], ['counterfactual', 'Scenarii', FlaskConical], ['annotate', 'Adnotare', PenLine],
] as const
type Tab = typeof TABS[number][0]

export default function CaseWorkspace({ id, onBack, initialTab, role }: { id: string; onBack: () => void; initialTab?: string; role?: string }) {
  const [d, setD] = useState<CaseDetail | null>(null)
  const [tab, setTabState] = useState<Tab>((TABS.find(t => t[0] === initialTab?.split('?')[0])?.[0] ?? 'investigation') as Tab)
  const setTab = (t: Tab) => { window.history.replaceState(null, '', `#/case/${id}/${t}`); setTabState(t) }
  useEffect(() => {                                // a new address on the same case (demo guide, back button) changes the tab
    const t = TABS.find(x => x[0] === initialTab?.split('?')[0])?.[0]
    if (t) setTabState(t as Tab)
  }, [initialTab])
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [copilot, setCopilot] = useState(false)
  const [letter, setLetter] = useState(false)
  const [form, setForm] = useState(false)
  const [compare, setCompare] = useState<Record<string, { routing: string; findings: Record<string, Status> }> | null>(null)

  const load = useCallback(async () => {
    try {
      const det = await api.detail(id)
      setD(det)
      if (det.result) setCompare(await api.compare(id))
    } catch (e) { setErr(String(e)) }
  }, [id])
  useEffect(() => { setCompare(null); load() }, [load])

  const investigate = async () => {
    setBusy(true); setErr(null)
    try { await api.investigate(id, false); await load(); toast(`Dosarul ${id} a fost reanalizat`) } catch (e) { setErr(String(e)) } finally { setBusy(false) }
  }
  const addExtra = async (name: string) => {
    setBusy(true)
    try { await api.addExtra(id, name); await api.investigate(id, false); await load() } catch (e) { setErr(String(e)) } finally { setBusy(false) }
  }
  const reset = async () => {
    if (!window.confirm(englishText(`Resetezi dosarul ${id}? Analizele, cererile către client și notițele lui se șterg; documentele rămân.`))) return
    await api.reset(id); setCompare(null); await load(); toast(`Dosarul ${id} a fost resetat`, 'info')
  }

  if (!d) return <PageSkeleton error={err} />
  const r = d.result
  const claim = (doc: string, key: string) => r?.claims.find(c => c.doc_type === doc && c.key === key)
  const person = r?.entities.find(e => e.kind === 'person')?.names[0]
  const employer = r?.entities.find(e => e.kind === 'organization')?.names[0]
  const open = r?.findings.filter(f => f.status === 'contradicted' || f.status === 'insufficient_evidence').length ?? 0
  const explained = r?.findings.filter(f => f.status === 'explained').length ?? 0

  return (
    <div className="mx-auto max-w-[1400px] space-y-5 p-8">
      <button onClick={onBack} className="flex items-center gap-1.5 text-[13px] font-medium text-slate-500 hover:text-slate-800"><ArrowLeft size={15} /> Toate dosarele</button>

      <div className="rounded-xl border border-slate-200 bg-white">
        <div className="flex flex-wrap items-start gap-x-4 gap-y-3 px-6 pt-5">
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="font-mono text-[20px] font-semibold text-slate-900">{id}</h1>
              <RoutingBadge r={r?.routing ?? null} />
              {(d as any).data_status && (() => {
                const st = (d as any).data_status as string
                const [label, tone, tip] = st === 'anonimizat' ? ['Date anonimizate', 'bg-emerald-50 text-emerald-700 ring-emerald-200', 'CNP, IBAN, nume, adrese și telefoane înlocuite local, la încărcare; AI-ul extern vede doar pseudonime']
                  : st === 'fictiv' ? ['Date fictive (demo)', 'bg-slate-100 text-slate-600 ring-slate-200', 'Dosar demonstrativ, cu persoane și firme inventate']
                  : ['Date originale · fără AI extern', 'bg-amber-50 text-amber-800 ring-amber-200', 'Încărcat fără anonimizare de un administrator: se analizează doar local, AI-ul extern e blocat']
                return <span title={tip} className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[12px] font-medium ring-1 ring-inset ${tone}`}><Lock size={12} />{label}</span>
              })()}
              {(r?.report as any)?.forensics?.level === 'high' && (
                <button onClick={() => setTab('forensics')} className="inline-flex items-center gap-1.5 rounded-md bg-rose-50 px-2 py-0.5 text-[12px] font-semibold text-rose-700 ring-1 ring-rose-200"><ShieldAlert size={13} /> Integritate de verificat</button>)}
              {(r?.report as any)?.forensics?.level === 'medium' && (
                <button onClick={() => setTab('forensics')} className="inline-flex items-center gap-1.5 rounded-md bg-amber-50 px-2 py-0.5 text-[12px] font-semibold text-amber-700 ring-1 ring-amber-200"><ShieldAlert size={13} /> Semne de editare</button>)}
            </div>
            <div className="mt-1 text-[13px] text-slate-500">{d.case.description}</div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {r && <button onClick={() => setCopilot(true)} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-[13px] font-medium text-slate-700 hover:bg-slate-50"><Bot size={14} /> Asistent analist</button>}
            {r && r.actions.some(a => a.customer_contact) && <button onClick={() => setLetter(true)} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-[13px] font-medium text-slate-700 hover:bg-slate-50"><Mail size={14} /> Scrisoare client</button>}
            {r && <button onClick={() => setForm(true)} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-[13px] font-medium text-slate-700 hover:bg-slate-50"><ClipboardCheck size={14} /> Fișă de credit</button>}
            {r && <AuditButton id={id} />}
            {r && <EvidenceButton id={id} />}
            <MoreMenu>
              {d.extra_documents.length > 0 && <a href={`#/live/${id}`} className="flex items-center gap-2 px-3 py-2 text-[13px] text-slate-700 hover:bg-slate-50"><Radio size={14} /> Sesiune cu clientul</a>}
              {d.case.source !== 'upload' && <button onClick={reset} className="flex w-full items-center gap-2 px-3 py-2 text-left text-[13px] text-slate-700 hover:bg-slate-50"><RotateCcw size={14} /> Resetează dosarul</button>}
              {role === 'admin' && <EraseButton id={id} onDone={onBack} menu />}
            </MoreMenu>
            <button onClick={investigate} disabled={busy} className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-3.5 py-1.5 text-[13px] font-semibold text-white hover:bg-brand-700 disabled:opacity-50">
              <RefreshCw size={14} className={busy ? 'animate-spin' : ''} /> {r ? 'Reanalizează' : 'Analizează'}
            </button>
          </div>
        </div>
        <div className="mt-4 grid grid-cols-2 border-t border-slate-100 md:grid-cols-6">
          <Fact label="Solicitant" value={person ?? '–'} />
          <Fact label="Angajator" value={employer ?? '–'} />
          <Fact label="Salariu net (fluturaș)" value={claim('payslip', 'net') ? `${fmtMoney(claim('payslip', 'net')!.value)} ${claim('payslip', 'net')!.currency ?? ''}` : '–'} />
          <Fact label="Documente" value={`${d.documents.length}`} />
          <Fact label="Întrebări deschise" value={r ? `${open}` : '–'} tone={open ? 'warn' : 'ok'} />
          <Fact label="Diferențe explicate" value={r ? `${explained}` : '–'} />
        </div>
      </div>

      {err && <div className="rounded-xl bg-rose-50 p-3 text-sm text-rose-700">{err}</div>}

      {r && <CaseBrief r={r} onTab={setTab} />}

      <div className="flex gap-1 overflow-x-auto border-b border-slate-200">
        {TABS.map(([k, label, Icon]) => (
          <button key={k} onClick={() => setTab(k)} ref={tab === k ? (el => el?.scrollIntoView({ block: 'nearest', inline: 'nearest' })) : undefined}
            className={`-mb-px flex items-center gap-2 whitespace-nowrap border-b-2 px-3 py-2.5 text-[13px] font-medium transition ${tab === k ? 'border-brand-600 text-brand-700' : 'border-transparent text-slate-500 hover:border-slate-300 hover:text-slate-800'}`}>
            <Icon size={15} />{label}
          </button>
        ))}
      </div>

      {tab === 'arena' && <Arena id={id} result={r} onDone={load} />}
      {tab === 'forensics' && <ForensicsTab id={id} />}
      {tab === 'coordinator' && <CoordinatorTab id={id} />}
      {tab === 'checklist' && r && <ChecklistTab id={id} />}
      {tab === 'adjacent' && r && <AdjacentTab id={id} />}
      {tab !== 'arena' && !r && tab !== 'documents' && tab !== 'forensics' && (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-500">
          Dosarul nu a fost investigat. Pornește din <b>Analiză pas cu pas</b> sau apasă „Investighează rapid”.
        </div>
      )}
      {tab === 'investigation' && r && (
        <InvestigationTab id={id} result={r} reviews={d.reviews} compare={compare} extras={d.extra_documents}
          onAddExtra={addExtra} onReviewed={load} busy={busy} />
      )}
      {tab === 'finance' && r && <FinanceTab result={r} />}
      {tab === 'documents' && <DocumentsTab id={id} detail={d} onChanged={load} />}
      {tab === 'graph' && r && <GraphTab id={id} />}
      {tab === 'counterfactual' && r && <CounterfactualTab id={id} result={r} />}
      {tab === 'history' && r && <HistoryTab id={id} result={r} runId={(d as any).run_id} client={(d as any).client} onChanged={load} />}
      {tab === 'annotate' && r && <AnnotateTab id={id} result={r} />}
      <CreditForm id={id} open={form} onClose={() => setForm(false)} />
      <CopilotDrawer id={id} open={copilot} onClose={() => setCopilot(false)} />
      <LetterModal id={id} open={letter} onClose={() => setLetter(false)} />
    </div>
  )
}

function Fact({ label, value, tone }: { label: string; value: string; tone?: 'ok' | 'warn' }) {
  return (
    <div className="border-slate-100 px-6 py-3 [&:not(:first-child)]:border-l">
      <div className="text-[11.5px] text-slate-500">{label}</div>
      <div className={`mt-0.5 truncate text-[14px] font-semibold ${tone === 'warn' ? 'text-amber-600' : 'text-slate-900'}`} title={value}>{value}</div>
    </div>
  )
}

function MoreMenu({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="relative" onMouseLeave={() => setOpen(false)}>
      <button onClick={() => setOpen(o => !o)} className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-[13px] font-medium text-slate-700 hover:bg-slate-50">Mai multe <ChevronDown size={14} /></button>
      {open && <div className="absolute right-0 z-30 mt-1 w-56 overflow-hidden rounded-lg border border-slate-200 bg-white py-1 shadow-lg" onClick={() => setOpen(false)}>{children}</div>}
    </div>
  )
}
