import { englishText } from '../i18n/translate'
import { useEffect, useState } from 'react'
import { GraduationCap, Trash2 } from 'lucide-react'
import { j } from '../http'
import { DOC_LABEL, fieldLabel } from '../api'
import { Panel } from '../ui'
import { toast } from '../toast'

// What the reading agent learned from analysts' corrections, and how much retyping it has saved since.
export default function LearningCard({ canEdit }: { canEdit: boolean }) {
  const [d, setD] = useState<any>(null)
  const load = () => j('/api/learning').then(setD).catch(() => null)
  useEffect(() => { load() }, [])
  if (!d) return null
  const forget = async (id: number) => {
    if (!window.confirm(englishText('Ștergi această regulă învățată? Documentele de acest tip se vor citi din nou fără ea.'))) return
    await fetch(`/api/learning/${id}`, { method: 'DELETE', headers: { 'X-CSRF-Token': decodeURIComponent(document.cookie.split('; ').find(c => c.startsWith('cg_csrf='))?.slice(8) ?? '') } })
    toast('Regula a fost ștearsă', 'info'); load()
  }
  return (
    <Panel title="Agentul care învață din corecturi" sub="o corectură a analistului devine o regulă de citire pentru toate documentele de același fel"
      right={<GraduationCap size={16} className="text-slate-400" />}>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {[['Corecturi ale analiștilor', d.corrections], ['Reguli învățate', d.rules.length], ['Valori citite apoi automat', d.auto_applied],
          ['Retastare evitată', `${d.minutes_saved.toLocaleString('en-GB')} min`]].map(([l, v]: any) => (
          <div key={l} className="rounded-xl bg-slate-50 p-3"><div className="text-[11.5px] text-slate-500">{l}</div><div className="mt-1 text-[22px] font-semibold tabular text-slate-900">{v}</div></div>))}
      </div>
      {d.rules.length === 0
        ? <p className="mt-3 text-[13px] text-slate-500">Nicio regulă încă. Corectează o valoare în tab-ul „Documente” al unui dosar (de exemplu dosarele „Șablon nou de adeverință”) și urmărește cum următorul document se citește singur.</p>
        : <table className="mt-4 w-full text-[13px]">
            <thead className="text-left text-[11px] uppercase tracking-wider text-slate-400"><tr><th className="pb-2 font-semibold">Document</th><th className="font-semibold">Eticheta învățată</th><th className="font-semibold">Câmp</th><th className="text-right font-semibold">Aplicată</th><th className="font-semibold pl-4">De la</th><th /></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {d.rules.map((r: any) => (
                <tr key={r.id}><td className="py-2 text-slate-700">{DOC_LABEL[r.doc_type] ?? r.doc_type}</td>
                  <td className="text-slate-900" title={r.example}>„{r.anchor}”</td><td className="text-slate-600">{fieldLabel(r.key)}</td>
                  <td className="text-right tabular text-slate-900">{r.hits}×</td><td className="pl-4 text-slate-500">{r.created_by}</td>
                  <td className="text-right">{canEdit && <button onClick={() => forget(r.id)} title="Șterge regula" className="rounded p-1 text-slate-300 hover:bg-rose-50 hover:text-rose-600"><Trash2 size={14} /></button>}</td></tr>))}
            </tbody>
          </table>}
    </Panel>
  )
}
