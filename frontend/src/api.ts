// Typed client for the CaseGraph FastAPI backend.

export type Status = 'consistent' | 'explained' | 'contradicted' | 'insufficient_evidence'
export type Routing = 'clear' | 'request_evidence' | 'human_review'

export interface SourceSpan { doc_id: string; page: number; bbox: [number, number, number, number]; text: string }
export interface Claim {
  claim_id: string; doc_id: string; doc_type: string; key: string; value: string
  currency?: string | null; basis?: string | null; sources: SourceSpan[]; extractor: string; state: string
}
export interface Transaction {
  tx_id: string; doc_id: string; booked_on: string; amount: string; currency: string
  counterparty: string; description: string; source?: SourceSpan | null; state: string
}
export interface Hypothesis {
  hyp_id: string; rule_id: string; kind: string; statement: string; supporting: string[]
  contradicting: string[]; untested_assumptions: string[]; status: 'supported' | 'refuted' | 'unresolved'
  proposed_by: 'catalogue' | 'llm'
}
export interface Objection { target_hyp_id: string; check: string; evidence_ids: string[]; message: string; source: string }
export interface Action {
  action_id: string; rule_id: string; kind: string; question_ro: string; question_en: string
  effort_min: number; customer_contact: boolean; expected_entropy_reduction?: number | null; utility: number
}
export interface Finding {
  finding_id: string; rule_id: string; status: Status; summary: string
  rule_result: { rule_id: string; outcome: string; claim_ids: string[]; tx_ids: string[]; detail: Record<string, unknown>; message: string }
  hypotheses: Hypothesis[]; objections: Objection[]; actions: Action[]; evidence: string[]
}
export interface LogEntry { stage: string; started_at: string; duration_ms: number; detail: string }
export interface CaseResult {
  case_id: string; system: string
  documents: { doc_id: string; filename: string; doc_type: string; pages: number; state: string }[]
  claims: Claim[]; transactions: Transaction[]
  entities: { entity_id: string; kind: string; names: string[]; identifiers: Record<string, string> }[]
  entity_links: { a: string; b: string; level: string; reason: string }[]
  findings: Finding[]; routing: Routing; actions: Action[]; log: LogEntry[]
  report: { summary_ro?: string; summary_en?: string; source?: string; note?: string }
  llm: { mode?: string; model?: string; calls?: number }
  events?: { t: number; agent: string; kind: string; text: string; data: Record<string, any> }[]
}
export interface CaseRow {
  case_id: string; source: string; split: string | null; family: string | null; description: string
  case_date: string; routing: Routing | null; last_run: string | null; duration_ms: number | null; reviews: number
}
export interface CaseDetail {
  case: CaseRow & { docs_dir: string; extra_dir: string | null }
  result: CaseResult | null
  reviews: { finding_id: string; decision: string; note: string; created_at: string }[]
  documents: string[]; extra_documents: string[]
}
export interface Diff { rule_id: string; before: Status; after: Status; changed: boolean; after_summary: string }

async function j<T>(r: Promise<Response>): Promise<T> {
  const res = await r
  if (!res.ok) {
    let msg = res.statusText
    try { msg = (await res.json()).detail ?? msg } catch { /* not json */ }
    throw new Error(msg)
  }
  return res.json() as Promise<T>
}
const post = (url: string, body?: unknown) =>
  fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body ?? {}) })

export const api = {
  status: () => j<Record<string, any>>(fetch('/api/status')),
  cases: () => j<CaseRow[]>(fetch('/api/cases')),
  detail: (id: string) => j<CaseDetail>(fetch(`/api/cases/${id}`)),
  investigate: (id: string, useLlm: boolean) =>
    j<{ duration_ms: number; result: CaseResult }>(post(`/api/cases/${id}/investigate`, { system: 'B3', use_llm: useLlm, engine: useLlm ? 'claude' : 'local' })),
  compare: (id: string) => j<Record<string, { routing: Routing; findings: Record<string, Status> }>>(fetch(`/api/cases/${id}/compare`)),
  graph: (id: string) => j<{ nodes: any[]; edges: any[] }>(fetch(`/api/cases/${id}/graph`)),
  addExtra: (id: string, name: string) => {
    const fd = new FormData(); fd.append('extra_name', name)
    return j<{ doc_id: string }>(fetch(`/api/cases/${id}/documents`, { method: 'POST', body: fd }))
  },
  addFile: (id: string, file: File) => {
    const fd = new FormData(); fd.append('file', file)
    return j<{ doc_id: string }>(fetch(`/api/cases/${id}/documents`, { method: 'POST', body: fd }))
  },
  upload: (files: File[], caseDate: string, anonymize = true, names = '') => {
    const fd = new FormData(); files.forEach(f => fd.append('files', f)); fd.append('case_date', caseDate)
    fd.append('anonymize', String(anonymize)); fd.append('names', names)
    return j<{ case_id: string; anonymization: { anonymized: boolean; replaced?: Record<string, number>; residual?: string[] } }>(
      fetch('/api/cases', { method: 'POST', body: fd }))
  },
  getTruth: (id: string) => j<{ claims?: any[]; findings?: any[]; transactions?: any[] }>(fetch(`/api/cases/${id}/truth`)),
  saveTruth: (id: string, body: unknown) => j<{ saved_to: string }>(post(`/api/cases/${id}/truth`, body)),
  reset: (id: string) => j(post(`/api/cases/${id}/reset`)),
  counterfactual: (id: string, body: unknown) =>
    j<{ diffs: Diff[]; routing_before: Routing; routing_after: Routing; after: CaseResult }>(post(`/api/cases/${id}/counterfactual`, body)),
  review: (id: string, finding_id: string, decision: string, note = '') =>
    j(post(`/api/cases/${id}/reviews`, { finding_id, decision, note })),
  meta: (id: string, doc: string) => j<{ pages: { width: number; height: number }[] }>(fetch(`/api/cases/${id}/documents/${doc}/meta`)),
  benchmark: () => j<Record<string, any>>(fetch('/api/benchmark')),
  ask: (id: string, question: string, useLlm: boolean) =>
    j<{ answer: string; verified_citations: string[]; unknown_citations: string[]; source: string; warning?: string | null; note?: string }>(
      post(`/api/cases/${id}/ask`, { question, use_llm: useLlm })),
  letter: (id: string) => j<{ subject: string; body: string; items: { request: string; reason: string }[]; note?: string }>(fetch(`/api/cases/${id}/letter`)),
  agents: () => j<{ agents: any[]; totals: Record<string, number>; ledger: Record<string, any>; budget_usd: number }>(fetch('/api/agents')),
  portfolio: () => j<{ cases: number; routing: Record<string, number>; matrix: Record<string, Record<string, number>>;
    top_actions: Record<string, number>; explanations: Record<string, number>; avg_ms: number | null;
    flows?: { routing: string; action: string; n: number }[] }>(fetch('/api/portfolio')),
}

export const pageUrl = (id: string, doc: string, page: number) => `/api/cases/${id}/documents/${doc}/page/${page}.png`

// ---- labels (Romanian UI)
export const STATUS_LABEL: Record<Status, string> = {
  consistent: 'Consistent', explained: 'Explicat', contradicted: 'Contrazis', insufficient_evidence: 'Dovezi insuficiente',
}
export const STATUS_STYLE: Record<Status, string> = {
  consistent: 'bg-emerald-50 text-emerald-700 ring-emerald-200',
  explained: 'bg-sky-50 text-sky-700 ring-sky-200',
  contradicted: 'bg-rose-50 text-rose-700 ring-rose-200',
  insufficient_evidence: 'bg-amber-50 text-amber-800 ring-amber-200',
}
export const ROUTING_LABEL: Record<Routing, string> = {
  clear: 'Fără probleme deschise', request_evidence: 'Cere documente', human_review: 'Revizuire umană',
}
export const ROUTING_STYLE: Record<Routing, string> = {
  clear: 'bg-emerald-50 text-emerald-700 ring-emerald-200', request_evidence: 'bg-amber-50 text-amber-800 ring-amber-200',
  human_review: 'bg-rose-50 text-rose-700 ring-rose-200',
}
export const ROUTING_DOT: Record<Routing, string> = { clear: 'bg-emerald-500', request_evidence: 'bg-amber-500', human_review: 'bg-rose-500' }
export const RULE_LABEL: Record<string, string> = {
  R01: 'CNP valid', R02: 'Identitate solicitant', R03: 'Identitate angajator', R04: 'Cont declarat',
  R05: 'Salariu declarat vs fluturaș', R06: 'Brut → net', R07: 'Salariu încasat', R08: 'Data angajării',
  R09: 'Contract activ', R10: 'Valabilitate documente', R11: 'Acoperire extras', R12: 'Monedă',
  R13: 'Aceeași lună', R14: 'Continuitate solduri', R15: 'Istoric venituri',
}
export const DOC_LABEL: Record<string, string> = {
  id_record: 'Fișă KYC', employment_contract: 'Contract de muncă', salary_certificate: 'Adeverință de venit',
  payslip: 'Fluturaș', bank_statement: 'Extras de cont', addendum: 'Act adițional', payment_confirmation: 'Dovadă de plată', loan_contract: 'Contract de credit', refinancing_letter: 'Adresă de refinanțare', purchase_precontract: 'Antecontract', land_register_extract: 'Extras CF',
  cadastral_plan: 'Documentație cadastrală', energy_certificate: 'Certificat energetic', unknown: 'Necunoscut',
}
export const HYP_LABEL: Record<string, string> = {
  multiple_payments: 'Plăți multiple', partial_payment: 'Plată parțială', gross_net: 'Brut vs net',
  period_shift: 'Plată decalată', fx_conversion: 'Conversie valutară', name_variant: 'Variantă de nume',
  salary_change_documented: 'Mărire documentată', date_semantics: 'Altă dată din contract',
  missing_document: 'Document lipsă', extraction_error: 'Eroare de citire', genuine_inconsistency: 'Neconcordanță reală',
  different_account: 'Alt cont', bonus_or_reimbursement: 'Bonus / decont', other: 'Altă explicație',
}

// Extracted field names as an analyst reads them
export const FIELD_LABEL: Record<string, string> = {
  person_name: 'Nume și prenume', person_name_form: 'Nume (formular)', holder_name: 'Titular cont', cnp: 'CNP', birth_date: 'Data nașterii',
  id_valid_until: 'Act de identitate valabil până la', iban: 'IBAN', employer_name: 'Angajator', employer_cui: 'CUI angajator',
  employment_start: 'Data angajării', employment_end: 'Data încetării', signing_date: 'Data semnării', issue_date: 'Data emiterii',
  declared_income: 'Venit declarat', reference_month: 'Luna de referință', pay_month: 'Luna de plată', gross: 'Salariu brut',
  gross_salary: 'Salariu brut (contract)', new_gross: 'Salariu brut nou', net: 'Salariu net', cas: 'CAS', cass: 'CASS', tax: 'Impozit',
  bonus: 'Primă', effective_from: 'Aplicabil de la', opening_balance: 'Sold inițial', closing_balance: 'Sold final',
  period: 'Perioada', period_start: 'Început perioadă', period_end: 'Sfârșit perioadă', fx_rate: 'Curs valutar', currency: 'Monedă',
  amount: 'Sumă', value_date: 'Data plății', auth_date: 'Data autorizării', status: 'Stare', transfer_type: 'Tip plată',
  payer_name: 'Plătitor', payer_iban: 'IBAN plătitor', payee_name: 'Beneficiar', payee_tag: 'Identificator beneficiar',
  payee_iban: 'IBAN beneficiar', account_type: 'Tip cont', card_last4: 'Card (ultimele 4 cifre)', direction: 'Sens', booking_date: 'Data înregistrării',
}
export const fieldLabel = (k: string) => FIELD_LABEL[k] ?? k.replaceAll('_', ' ')

// "payslip.net" -> "Fluturaș · Salariu net"; "bank_statement.tx.2026-06-08.5184.00" -> "Extras · tranzacția din 08.06.2026"
export const evidenceLabel = (e: string) => {
  const [doc, ...rest] = e.split('.')
  if (rest[0] === 'tx') return `${DOC_LABEL[doc] ?? doc} · tranzacția din ${rest[1]?.split('-').reverse().join('.')}`
  return `${DOC_LABEL[doc] ?? doc} · ${fieldLabel(rest.join('.'))}`
}
