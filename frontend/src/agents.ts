import { Inbox, ScanText, Fingerprint, Scale, Search, ShieldAlert, Route, FileText, Wallet, Calculator, ShieldCheck, Building2, type LucideIcon } from 'lucide-react'

export interface AgentMeta {
  id: string; name: string; ro: string; short: string; color: string; glow: string; icon: LucideIcon
  kind: 'deterministic' | 'hybrid'
}

// Order = order of the investigation pipeline.
export const AGENTS: AgentMeta[] = [
  { id: 'intake', name: 'Case Dispatcher', ro: 'Dispecer', short: 'Dispecer', color: '#94a3b8', glow: 'rgba(148,163,184,.55)', icon: Inbox, kind: 'deterministic' },
  { id: 'extract', name: 'Document Intelligence', ro: 'Citire documente', short: 'Documente', color: '#38bdf8', glow: 'rgba(56,189,248,.6)', icon: ScanText, kind: 'hybrid' },
  { id: 'resolve', name: 'Entity Resolution', ro: 'Identitate', short: 'Identitate', color: '#60a5fa', glow: 'rgba(167,139,250,.6)', icon: Fingerprint, kind: 'deterministic' },
  { id: 'verify', name: 'Rules Engine', ro: 'Motor de reguli', short: 'Reguli', color: '#2556e0', glow: 'rgba(91,108,255,.65)', icon: Scale, kind: 'deterministic' },
  { id: 'investigate', name: 'Investigator', ro: 'Investigator', short: 'Investigator', color: '#f59e0b', glow: 'rgba(245,158,11,.6)', icon: Search, kind: 'hybrid' },
  { id: 'criticize', name: 'Evidence Critic', ro: 'Critic', short: 'Critic', color: '#f43f5e', glow: 'rgba(244,63,94,.6)', icon: ShieldAlert, kind: 'hybrid' },
  { id: 'plan', name: 'Resolution Planner', ro: 'Planificator', short: 'Planificator', color: '#10b981', glow: 'rgba(16,185,129,.6)', icon: Route, kind: 'deterministic' },
  { id: 'report', name: 'Case Reporter', ro: 'Raportor', short: 'Raportor', color: '#e2e8f0', glow: 'rgba(226,232,240,.5)', icon: FileText, kind: 'hybrid' },
  { id: 'cashflow', name: 'Cash-flow Analyst', ro: 'Cash-flow', short: 'Cash-flow', color: '#22c55e', glow: 'rgba(34,197,94,.55)', icon: Wallet, kind: 'deterministic' },
  { id: 'eligibility', name: 'Eligibility Calculator', ro: 'Eligibilitate', short: 'Eligibilitate', color: '#06b6d4', glow: 'rgba(6,182,212,.55)', icon: Calculator, kind: 'deterministic' },
  { id: 'sanctions', name: 'Sanctions Screening', ro: 'Sancțiuni', short: 'Sancțiuni', color: '#ef4444', glow: 'rgba(239,68,68,.55)', icon: ShieldCheck, kind: 'deterministic' },
  { id: 'anaf', name: 'Employer Registry Check', ro: 'ANAF', short: 'ANAF', color: '#eab308', glow: 'rgba(234,179,8,.55)', icon: Building2, kind: 'deterministic' },
]
export const PIPELINE = AGENTS.slice(0, 8)             // the investigation pipeline; the rest work on adjacent tasks
export const AGENT_BY_ID = Object.fromEntries(AGENTS.map(a => [a.id, a])) as Record<string, AgentMeta>

export interface AgentEvent { t: number; agent: string; kind: string; text: string; data: Record<string, any> }
