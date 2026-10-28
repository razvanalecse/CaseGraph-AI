import { englishText } from './i18n/translate'
import { PageSkeleton } from './ui'
import { Suspense, lazy, useEffect, useState } from 'react'
import { LayoutDashboard, FolderKanban, ChevronRight, FileArchive, Timer, MessageSquareText, Bot, PlayCircle, FileBadge, BarChart3, ShieldCheck, Database, Presentation, Search, ListChecks, ScrollText, Settings, LogOut, Network, Zap, Scale, FilePlus2, Plug, Activity, Gauge, Workflow, FlaskConical, Building2, Menu, X } from 'lucide-react'
import { api } from './api'
const Dashboard = lazy(() => import('./views/Dashboard'))
const CommandCenter = lazy(() => import('./views/CommandCenter'))
const CaseWorkspace = lazy(() => import('./views/CaseWorkspace'))
const Benchmark = lazy(() => import('./views/Benchmark'))
const AgentsView = lazy(() => import('./views/AgentsView'))
const DataLab = lazy(() => import('./views/DataLab'))
const Pitch = lazy(() => import('./views/Pitch'))
import CommandPalette from './views/CommandPalette'
import Login, { Welcome } from './views/Login'
const NetworkView = lazy(() => import('./views/NetworkView'))
const ClientPortal = lazy(() => import('./views/ClientPortal'))
const BatchView = lazy(() => import('./views/BatchView'))
const ComplianceView = lazy(() => import('./views/ComplianceView'))
const IntakeView = lazy(() => import('./views/IntakeView'))
const QueueBoard = lazy(() => import('./views/QueueBoard'))
const EfficiencyView = lazy(() => import('./views/EfficiencyView'))
const AutomationsView = lazy(() => import('./views/AutomationsView'))
const IntegrationsView = lazy(() => import('./views/IntegrationsView'))
const MonitoringView = lazy(() => import('./views/MonitoringView'))
const LiveRoom = lazy(() => import('./views/LiveRoom'))
const ModelCard = lazy(() => import('./views/ModelCard'))
const ResilienceView = lazy(() => import('./views/ResilienceView'))
const AdoptionView = lazy(() => import('./views/AdoptionView'))
const PileView = lazy(() => import('./views/PileView'))
const RaceView = lazy(() => import('./views/RaceView'))
const HubTabs = lazy(() => import('./views/HubTabs'))
const AskView = lazy(() => import('./views/AskView'))
import DemoGuide from './views/DemoGuide'
import PrefsMenu from './views/PrefsMenu'
import Shortcuts from './views/Shortcuts'
import { Toasts } from './toast'
import { loadPrefs } from './prefs'
import { NotificationBell } from './views/Notifications'
import { AuditView, SettingsView } from './views/Ops'

// Any 401 from the API sends the user back to the login screen.
const _fetch = window.fetch.bind(window)
window.fetch = async (...args) => {
  const [input, init] = args
  const method = (init?.method ?? (input instanceof Request ? input.method : 'GET')).toUpperCase()
  if (method !== 'GET' && method !== 'HEAD') {          // double-submit CSRF token on every change
    const csrf = document.cookie.split('; ').find(c => c.startsWith('cg_csrf='))?.slice(8)
    if (csrf) args[1] = { ...init, headers: { ...(init?.headers ?? {}), 'X-CSRF-Token': decodeURIComponent(csrf) } }
  }
  const r = await _fetch(...args)
  const url = String(args[0] instanceof Request ? args[0].url : args[0])
  if (r.status === 401 && !url.includes('/api/auth/')) window.dispatchEvent(new Event('cg-unauth'))
  return r
}
const RANK: Record<string, number> = { operator: 1, supervisor: 2, admin: 3 }
const ROLE_RO: Record<string, string> = { operator: 'Operator', supervisor: 'Supervizor', admin: 'Administrator' }

type View = { name: 'dash' } | { name: 'cases' } | { name: 'case'; id: string; tab?: string } | { name: 'agents' } | { name: 'bench' } | { name: 'data' } | { name: 'pitch' } | { name: 'queue' } | { name: 'network' } | { name: 'live'; id: string } | { name: 'batch' } | { name: 'compliance' } | { name: 'intake' } | { name: 'integrations' } | { name: 'monitoring' } | { name: 'efficiency' } | { name: 'automations' } | { name: 'audit' } | { name: 'settings' } | { name: 'model' } | { name: 'pile' } | { name: 'race' } | { name: 'ask' } | { name: 'resilience' } | { name: 'adoption' }

function fromHash(): View {
  const [, a, b, c] = window.location.hash.split('/')
  if (a === 'cases') return { name: 'cases' }
  if (a === 'case' && b) return { name: 'case', id: b, tab: c }
  if (a === 'agents') return { name: 'agents' }
  if (a === 'bench') return { name: 'bench' }
  if (a === 'data') return { name: 'data' }
  if (a?.startsWith('pitch')) return { name: 'pitch' }
  if (a === 'queue') return { name: 'queue' }
  if (a === 'network') return { name: 'network' }
  if (a === 'live' && b) return { name: 'live', id: b }
  if (a === 'batch') return { name: 'batch' }
  if (a === 'compliance') return { name: 'compliance' }
  if (a === 'intake') return { name: 'intake' }
  if (a === 'integrations') return { name: 'integrations' }
  if (a === 'monitoring') return { name: 'monitoring' }
  if (a === 'efficiency') return { name: 'efficiency' }
  if (a === 'automations') return { name: 'automations' }
  if (a === 'audit') return { name: 'audit' }
  if (a === 'settings') return { name: 'settings' }
  if (a === 'model') return { name: 'model' }
  if (a === 'pile') return { name: 'pile' }
  if (a === 'race') return { name: 'race' }
  if (a?.startsWith('ask')) return { name: 'ask' }
  if (a === 'resilience') return { name: 'resilience' }
  if (a === 'adoption') return { name: 'adoption' }
  return { name: 'dash' }
}
const toHash = (v: View) => v.name === 'live' ? `#/live/${v.id}` : v.name === 'case' ? `#/case/${v.id}${v.tab ? `/${v.tab}` : ''}` : v.name === 'dash' ? '#/' : `#/${v.name}`

export default function App() {
  const [user, setUser] = useState<any | null | undefined>(undefined)
  const fallback = <PageSkeleton />
  useEffect(() => {
    fetch('/api/auth/me').then(r => r.ok ? r.json() : null).then(setUser).catch(() => setUser(null))
    const on = () => setUser(null)
    window.addEventListener('cg-unauth', on)
    return () => window.removeEventListener('cg-unauth', on)
  }, [])
  if (user === undefined) return <div className="login-bg h-full" />
  if (!user) return <Login onLogin={setUser} />
  const logout = async () => { await fetch('/api/auth/logout', { method: 'POST' }); setUser(null) }
  const welcome = user._welcome && <Welcome user={user} onDone={() => setUser({ ...user, _welcome: false })} />
  if (user.role === 'client') return <>{welcome}<Suspense fallback={fallback}><ClientPortal user={user} onLogout={logout} /></Suspense></>
  return <>{welcome}<Shell user={user} onLogout={logout} /></>
}

function Shell({ user, onLogout }: { user: any; onLogout: () => void }) {
  const can = (role: string) => (RANK[user.role] ?? 0) >= RANK[role]
  const [view, setViewState] = useState<View>(fromHash)
  const setView = (v: View) => { window.history.pushState(null, '', toHash(v)); setViewState(v) }
  useEffect(() => {
    const on = () => setViewState(fromHash())
    window.addEventListener('popstate', on)
    return () => window.removeEventListener('popstate', on)
  }, [])
  const [status, setStatus] = useState<Record<string, any> | null>(null)
  useEffect(() => { api.status().then(setStatus).catch(() => setStatus(null)) }, [view])
  const open = (id: string) => setView({ name: 'case', id })
  useEffect(() => {
    const T: Record<string, string> = { dash: 'Dashboard', cases: 'Dosare', queue: 'Coadă de lucru', network: 'Rețea de dosare', batch: 'Procesare în lot',
      automations: 'Automatizări', efficiency: 'Eficiență și economii', agents: 'Agenți AI', data: 'Laborator de date', bench: 'Benchmark',
      intake: 'Dosar nou', audit: 'Jurnal de audit', monitoring: 'Monitorizare', compliance: 'Conformitate AI Act', integrations: 'Integrări',
      settings: 'Setări', model: 'Fișa modelului', pitch: 'Prezentare', pile: 'Teanc de documente', race: 'Manual vs. agenți', ask: 'Întreabă portofoliul', resilience: 'Situații neprevăzute', adoption: 'Adoptare în bancă' }
    const t = view.name === 'case' ? `Dosar ${view.id}` : view.name === 'live' ? `Live · ${view.id}` : T[view.name] ?? ''
    document.title = t ? `${englishText(t)} · CaseGraph AI` : 'CaseGraph AI'
  }, [view])
  const goHash = (h: string) => { window.history.pushState(null, '', h); setViewState(fromHash()) }

  const [slimPref, setSlim] = useState(() => loadPrefs().sidebar === 'icons')
  const [navOpen, setNavOpen] = useState(false)                       // the menu as a drawer on phones
  const [phone, setPhone] = useState(() => window.matchMedia('(max-width: 767px)').matches)
  useEffect(() => { const m = window.matchMedia('(max-width: 767px)'); const f = () => setPhone(m.matches); m.addEventListener('change', f); return () => m.removeEventListener('change', f) }, [])
  useEffect(() => setNavOpen(false), [view])
  const slim = slimPref && !phone                                    // the drawer always shows the labels
  useEffect(() => {
    const on = (e: any) => setSlim(e.detail.sidebar === 'icons')
    window.addEventListener('cg-prefs', on)
    return () => window.removeEventListener('cg-prefs', on)
  }, [])
  useEffect(() => {                                // preferred start page, only when the app opens on the default route
    const start = loadPrefs().start
    if (start !== 'dash' && (window.location.hash === '' || window.location.hash === '#/')) setView({ name: start } as View)
  }, [])
  const item = (label: string, Icon: any, v: View, active: boolean) => (
    <button onClick={() => setView(v)} title={slim ? label : undefined}
      className={`group relative flex w-full items-center gap-3 whitespace-nowrap rounded-lg py-[7px] text-left text-[13px] font-medium transition ${slim ? 'justify-center px-0' : 'px-3'} ${active ? 'bg-brand-50 text-brand-700' : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'}`}>
      {active && <span className="absolute -left-3 top-1.5 bottom-1.5 w-[3px] rounded-r bg-brand-600" />}
      <Icon size={17} className={`shrink-0 ${active ? 'text-brand-600' : 'text-slate-400 group-hover:text-slate-600'}`} />
      {!slim && label}
    </button>
  )
  const SECTION: Record<string, [string, string]> = {
    dash: ['Operațiuni', 'Dashboard'], intake: ['Operațiuni', 'Dosar nou'], pile: ['Operațiuni', 'Dosar nou'], race: ['Inteligență', 'Eficiență și economii'], ask: ['Inteligență', 'Întreabă portofoliul'], cases: ['Operațiuni', 'Dosare'], queue: ['Operațiuni', 'Coadă de lucru'],
    network: ['Operațiuni', 'Rețea de dosare'], batch: ['Operațiuni', 'Procesare în lot'], automations: ['Operațiuni', 'Automatizări'],
    efficiency: ['Inteligență', 'Eficiență și economii'], agents: ['Inteligență', 'Agenți AI'], model: ['Inteligență', 'Fișa modelului'],
    data: ['Inteligență', 'Laborator de date'], bench: ['Inteligență', 'Benchmark și impact'], resilience: ['Inteligență', 'Situații neprevăzute'], adoption: ['Inteligență', 'Adoptare în bancă'], audit: ['Guvernanță', 'Jurnal de audit'],
    monitoring: ['Guvernanță', 'Monitorizare'], compliance: ['Guvernanță', 'Conformitate AI Act'], integrations: ['Guvernanță', 'Integrări'],
    settings: ['Guvernanță', 'Setări'], pitch: ['Prezentare', ''],
  }
  const crumb: [string, string, string?] = view.name === 'case' ? ['Operațiuni', 'Dosare', view.id] : view.name === 'live' ? ['Operațiuni', 'Sesiune cu clientul', view.id] : [...(SECTION[view.name] ?? ['', ''])] as any
  const label = (t: string) => slim ? <div className="mx-3 mb-2 mt-4 border-t border-slate-200" /> : <div className="px-3 pb-1.5 pt-5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">{t}</div>

  return (
    <div className="flex h-full bg-[#f6f7f9]">
      {navOpen && <div className="fixed inset-0 z-40 bg-slate-900/40 md:hidden" onClick={() => setNavOpen(false)} />}
      <aside className={`print:hidden flex h-full shrink-0 flex-col border-r border-slate-200 bg-white px-3 pb-3 pt-4 transition-[width,transform] duration-200 max-md:fixed max-md:inset-y-0 max-md:left-0 max-md:z-50 max-md:w-72 max-md:shadow-2xl ${navOpen ? 'max-md:translate-x-0' : 'max-md:-translate-x-full'} ${slim ? 'md:w-[68px]' : 'md:w-60'}`}>
        <button onClick={() => setNavOpen(false)} aria-label="Închide meniul" className="absolute right-3 top-4 rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 md:hidden"><X size={18} /></button>
        <button onClick={() => setView({ name: 'dash' })} className="mb-2 flex shrink-0 items-center gap-2.5 px-2 text-left">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-brand-600 to-brand-800 shadow-sm ring-1 ring-brand-900/10">
            <ShieldCheck size={17} className="text-white" />
          </div>
          {!slim && <div>
            <div className="text-[14.5px] font-semibold tracking-tight text-slate-900">CaseGraph AI</div>
            <div className="text-[10.5px] text-slate-500">Verificarea dosarelor de credit</div>
          </div>}
        </button>
        <div className="-mx-1 min-h-0 flex-1 overflow-y-auto px-1 [scrollbar-width:thin]">
        {label('Operațiuni')}
        <nav className="space-y-0.5">
          {item('Dashboard', LayoutDashboard, { name: 'dash' }, view.name === 'dash')}
          {item('Dosar nou', FilePlus2, { name: 'intake' }, view.name === 'intake' || view.name === 'pile')}
          {item('Dosare', FolderKanban, { name: 'cases' }, view.name === 'cases' || view.name === 'case')}
          {item('Coadă de lucru', ListChecks, { name: 'queue' }, view.name === 'queue')}
          {item('Rețea de dosare', Network, { name: 'network' }, view.name === 'network')}
          {item('Procesare în lot', Zap, { name: 'batch' }, view.name === 'batch')}
          {item('Automatizări', Workflow, { name: 'automations' }, view.name === 'automations')}
        </nav>
        {label('Inteligență')}
        <nav className="space-y-0.5">
          {item('Eficiență și economii', Gauge, { name: 'efficiency' }, view.name === 'efficiency' || view.name === 'race')}
          {item('Adoptare în bancă', Building2, { name: 'adoption' }, view.name === 'adoption')}
          {item('Întreabă portofoliul', MessageSquareText, { name: 'ask' }, view.name === 'ask')}
          {item('Agenți AI', Bot, { name: 'agents' }, view.name === 'agents')}
          {item('Fișa modelului', FileBadge, { name: 'model' }, view.name === 'model')}
          {item('Laborator de date', Database, { name: 'data' }, view.name === 'data')}
          {item('Benchmark și impact', BarChart3, { name: 'bench' }, view.name === 'bench')}
          {item('Situații neprevăzute', FlaskConical, { name: 'resilience' }, view.name === 'resilience')}
        </nav>
        {can('supervisor') && <>
          {label('Guvernanță')}
          <nav className="space-y-0.5">
            {item('Jurnal de audit', ScrollText, { name: 'audit' }, view.name === 'audit')}
            {item('Monitorizare', Activity, { name: 'monitoring' }, view.name === 'monitoring')}
            {item('Conformitate AI Act', Scale, { name: 'compliance' }, view.name === 'compliance')}
            {can('admin') && item('Integrări', Plug, { name: 'integrations' }, view.name === 'integrations')}
            {can('admin') && item('Setări', Settings, { name: 'settings' }, view.name === 'settings')}
          </nav>
        </>}
        </div>
        <div title={slim ? (status?.llm_blocked || !status?.api_key_present ? 'AI plătit oprit · rulează gratuit' : 'AI activ') : status?.model} className={`mt-3 flex shrink-0 items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 py-2 text-[11.5px] text-slate-600 ${slim ? 'justify-center px-0' : 'px-3'}`}>
          <span className={`h-2 w-2 rounded-full ${status?.llm_blocked || !status?.api_key_present ? 'bg-slate-400' : 'bg-emerald-500 shadow-[0_0_0_3px_rgba(16,185,129,.18)]'}`} />
          {!slim && (status?.llm_blocked || !status?.api_key_present ? 'AI plătit oprit · rulează gratuit' : `AI activ · ${status?.llm_mode ?? ''}`)}
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="relative z-30 flex h-14 shrink-0 items-center gap-2 border-b border-slate-200/80 bg-white/90 px-3 backdrop-blur-md print:hidden md:gap-4 md:px-6">
          <button onClick={() => setNavOpen(true)} aria-label="Meniu" className="-ml-1 rounded-lg p-2 text-slate-600 hover:bg-slate-100 md:hidden"><Menu size={20} /></button>
          <nav className="flex min-w-0 items-center gap-1.5 overflow-hidden whitespace-nowrap text-[13px] md:shrink-0">
            {crumb[0] && <span className="hidden text-slate-400 md:inline">{crumb[0]}</span>}
            {crumb[1] && <><ChevronRight size={14} className="hidden text-slate-300 md:inline" /><span className={crumb[2] ? 'text-slate-500' : 'font-medium text-slate-900'}>{crumb[1]}</span></>}
            {crumb[2] && <><ChevronRight size={14} className="text-slate-300" /><span className="font-mono font-medium text-slate-900">{crumb[2]}</span></>}
          </nav>
          <button onClick={() => window.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', metaKey: true }))}
            className="mx-auto hidden w-full max-w-md items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-[13px] text-slate-400 hover:border-slate-300 hover:bg-white md:flex">
            <Search size={15} /> Caută sau întreabă: „dosare cu salariul sub 5.000 lei”… <kbd className="ml-auto rounded border border-slate-200 bg-white px-1.5 text-[10.5px] text-slate-500">⌘K</kbd>
          </button>
          <div className="ml-auto flex items-center gap-1.5">
            <button onClick={() => window.dispatchEvent(new Event('cg-guide'))} className="hidden items-center gap-1.5 whitespace-nowrap rounded-lg px-2.5 py-1.5 text-[13px] text-slate-600 hover:bg-slate-100 lg:inline-flex"><PlayCircle size={16} /> Ghid demo</button>
            <button onClick={() => setView({ name: 'pitch' })} className="hidden items-center gap-1.5 whitespace-nowrap rounded-lg px-2.5 py-1.5 text-[13px] text-slate-600 hover:bg-slate-100 xl:inline-flex"><Presentation size={16} /> Prezentare</button>
            <div className="mx-1 h-6 w-px bg-slate-200" />
            <NotificationBell onOpen={open} />
            <PrefsMenu user={user} role={ROLE_RO[user.role] ?? user.role} onLogout={user.auth !== false ? onLogout : undefined} />
            {user.auth !== false && <button title="Ieșire" onClick={onLogout} className="ml-1 rounded-lg p-2 text-slate-400 hover:bg-slate-100 hover:text-slate-700"><LogOut size={16} /></button>}
          </div>
        </header>
      <CommandPalette go={goHash} />
      <DemoGuide go={goHash} canReset={can('admin')} />
      <Shortcuts go={goHash} />
      <Toasts />
      <main className="page-in min-w-0 flex-1 overflow-y-auto print:overflow-visible" key={view.name === 'case' ? `case-${view.id}` : view.name === 'ask' ? window.location.hash : view.name}><Suspense fallback={<PageSkeleton />}>
        {view.name === 'dash' && <Dashboard status={status} onOpen={open} goCases={() => setView({ name: 'cases' })} />}
        {view.name === 'cases' && <CommandCenter status={status} onOpen={open} user={user} />}
        {view.name === 'case' && <CaseWorkspace key={view.id} id={view.id} initialTab={view.tab} role={user.role} onBack={() => setView({ name: 'cases' })} />}
        {view.name === 'agents' && <AgentsView onOpen={open} />}
        {view.name === 'bench' && <Benchmark />}
        {view.name === 'data' && <DataLab />}
        {view.name === 'network' && <NetworkView onOpen={open} />}
        {view.name === 'batch' && <BatchView onOpen={open} />}
        {view.name === 'compliance' && <ComplianceView />}
        {(view.name === 'intake' || view.name === 'pile') && <HubTabs active={view.name} onChange={k => setView({ name: k } as View)}
          tabs={[['intake', 'Un client', FilePlus2], ['pile', 'Teanc amestecat, mai mulți clienți', FileArchive]]}>
          {view.name === 'intake' ? <IntakeView onOpen={open} /> : <PileView onOpen={open} />}</HubTabs>}
        {view.name === 'integrations' && <IntegrationsView />}
        {view.name === 'monitoring' && <MonitoringView />}
        {(view.name === 'efficiency' || view.name === 'race') && <HubTabs active={view.name} onChange={k => setView({ name: k } as View)}
          tabs={[['efficiency', 'Economii și cost', Gauge], ['race', 'Manual vs. agenți', Timer]]}>
          {view.name === 'efficiency' ? <EfficiencyView /> : <RaceView onOpen={open} />}</HubTabs>}
        {view.name === 'automations' && <AutomationsView onOpen={open} user={user} />}
        {view.name === 'live' && <LiveRoom key={view.id} id={view.id} onBack={() => setView({ name: 'case', id: view.id })} />}
        {view.name === 'queue' && <QueueBoard user={user} onOpen={open} />}
        {view.name === 'audit' && <AuditView />}
        {view.name === 'settings' && <SettingsView />}
        {view.name === 'model' && <ModelCard />}
        {view.name === 'resilience' && <ResilienceView />}
        {view.name === 'adoption' && <AdoptionView />}
        {view.name === 'ask' && <AskView onOpen={open} />}
        {view.name === 'pitch' && <Pitch onExit={() => setView({ name: 'dash' })} onDemo={goHash} />}
      </Suspense></main>
      </div>
    </div>
  )
}
