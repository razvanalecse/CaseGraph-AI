// Two related pages under one menu entry: a tab bar on top, the chosen page below (its address stays shareable).
export default function HubTabs<K extends string>({ tabs, active, onChange, children }:
  { tabs: [K, string, any][]; active: K; onChange: (k: K) => void; children: React.ReactNode }) {
  return (
    <div>
      <div className="mx-auto max-w-7xl px-5 pt-6 md:px-8">
        <div className="flex gap-1 overflow-x-auto border-b border-slate-200">
          {tabs.map(([k, label, Icon]) => (
            <button key={k} onClick={() => onChange(k)}
              className={`-mb-px flex items-center gap-2 whitespace-nowrap border-b-2 px-3 py-2.5 text-[13px] font-medium transition ${active === k ? 'border-brand-600 text-brand-700' : 'border-transparent text-slate-500 hover:border-slate-300 hover:text-slate-800'}`}>
              <Icon size={15} />{label}
            </button>
          ))}
        </div>
      </div>
      {children}
    </div>
  )
}
