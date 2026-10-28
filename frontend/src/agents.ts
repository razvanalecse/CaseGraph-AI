import { Workflow, Inbox, ScanText, Fingerprint, Scale, Search, ShieldAlert, Route, FileText, Wallet, Calculator, ShieldCheck, Building2, type LucideIcon } from 'lucide-react'

export interface AgentMeta {
  id: string; name: string; ro: string; short: string; color: string; glow: string; icon: LucideIcon
  kind: 'tool' | 'agent'        // agent: Claude decides or proposes; tool: rules and arithmetic, no AI
}

// Order = order of the investigation pipeline.
export const AGENTS: AgentMeta[] = [
  { id: 'intake', name: 'Intake and Routing', ro: 'Primire și rutare', short: 'Primire', color: '#94a3b8', glow: 'rgba(148,163,184,.55)', icon: Inbox, kind: 'tool' },
  { id: 'extract', name: 'Document Reader Agent', ro: 'Agent de citire', short: 'Citire', color: '#38bdf8', glow: 'rgba(56,189,248,.6)', icon: ScanText, kind: 'agent' },
  { id: 'resolve', name: 'Identity Matching', ro: 'Identitate', short: 'Identitate', color: '#60a5fa', glow: 'rgba(167,139,250,.6)', icon: Fingerprint, kind: 'tool' },
  { id: 'verify', name: 'Cross-document Rules', ro: 'Reguli între documente', short: 'Reguli', color: '#2556e0', glow: 'rgba(91,108,255,.65)', icon: Scale, kind: 'tool' },
  { id: 'investigate', name: 'Investigator Agent', ro: 'Agent investigator', short: 'Investigator', color: '#f59e0b', glow: 'rgba(245,158,11,.6)', icon: Search, kind: 'agent' },
  { id: 'criticize', name: 'Evidence Critic Agent', ro: 'Agent critic', short: 'Critic', color: '#f43f5e', glow: 'rgba(244,63,94,.6)', icon: ShieldAlert, kind: 'agent' },
  { id: 'plan', name: 'Request Planner', ro: 'Planificator', short: 'Planificator', color: '#10b981', glow: 'rgba(16,185,129,.6)', icon: Route, kind: 'tool' },
  { id: 'report', name: 'Report Writer Agent', ro: 'Agent de raportare', short: 'Raportor', color: '#e2e8f0', glow: 'rgba(226,232,240,.5)', icon: FileText, kind: 'agent' },
  { id: 'cashflow', name: 'Cash-flow Analysis', ro: 'Cash-flow', short: 'Cash-flow', color: '#22c55e', glow: 'rgba(34,197,94,.55)', icon: Wallet, kind: 'tool' },
  { id: 'eligibility', name: 'Affordability Calculator', ro: 'Grad de îndatorare', short: 'Îndatorare', color: '#06b6d4', glow: 'rgba(6,182,212,.55)', icon: Calculator, kind: 'tool' },
  { id: 'sanctions', name: 'EU Sanctions Check', ro: 'Sancțiuni UE', short: 'Sancțiuni', color: '#ef4444', glow: 'rgba(239,68,68,.55)', icon: ShieldCheck, kind: 'tool' },
  { id: 'anaf', name: 'ANAF Employer Check', ro: 'ANAF', short: 'ANAF', color: '#eab308', glow: 'rgba(234,179,8,.55)', icon: Building2, kind: 'tool' },
  { id: 'coordinate', name: 'Coordinator Agent', ro: 'Agent coordonator', short: 'Coordonator', color: '#a78bfa', glow: 'rgba(167,139,250,.65)', icon: Workflow, kind: 'agent' },
]
export const PIPELINE = AGENTS.slice(0, 8)             // the investigation pipeline; then the adjacent tools and the coordinator
export const AGENT_BY_ID = Object.fromEntries(AGENTS.map(a => [a.id, a])) as Record<string, AgentMeta>

export interface AgentEvent { t: number; agent: string; kind: string; text: string; data: Record<string, any> }
