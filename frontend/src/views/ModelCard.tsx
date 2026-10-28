import { useEffect, useState } from 'react'
import { AlertTriangle, CheckCircle2, FileBadge, Lock, Printer, ShieldCheck, Users, XCircle } from 'lucide-react'
import { j } from '../http'

const pct = (v: number | null | undefined, d = 1) => v == null ? '–' : `${(v * 100).toLocaleString('ro-RO', { minimumFractionDigits: d, maximumFractionDigits: d })}%`
const tone = (v: number) => v >= 0.95 ? 'text-emerald-700' : v >= 0.85 ? 'text-slate-900' : 'text-amber-700'

function Section({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  return (
    <section className="break-inside-avoid rounded-2xl border border-slate-200 bg-white p-6 print:rounded-none print:border-0 print:border-t print:p-0 print:pt-4">
      <h2 className="mb-3 flex items-baseline gap-2 text-[15px] font-semibold text-slate-900"><span className="tabular text-brand-600">{n}.</span>{title}</h2>
      {children}
    </section>
  )
}

function Bar({ v }: { v: number }) {
  return <div className="h-1.5 w-28 overflow-hidden rounded-full bg-slate-100"><div className={`h-full ${v >= 0.95 ? 'bg-emerald-500' : v >= 0.85 ? 'bg-brand-500' : 'bg-amber-500'}`} style={{ width: `${Math.round(v * 100)}%` }} /></div>
}

function FieldTable({ r }: { r: any }) {
  return (
    <table className="w-full text-[13px]">
      <thead className="text-left text-[11px] uppercase tracking-wider text-slate-400">
        <tr><th className="py-1.5 font-semibold">Câmp</th><th className="font-semibold">Corecte</th><th /><th className="text-right font-semibold">Greșite</th><th className="text-right font-semibold">Lipsă</th></tr>
      </thead>
      <tbody className="divide-y divide-slate-100">
        {r.fields.map((f: any) => (
          <tr key={f.field}><td className="py-2 text-slate-700">{f.field}</td>
            <td className={`tabular font-semibold ${tone(f.accuracy)}`}>{pct(f.accuracy)} <span className="font-normal text-slate-400">({f.correct}/{f.total})</span></td>
            <td><Bar v={f.accuracy} /></td><td className="text-right tabular text-slate-600">{f.wrong}</td><td className="text-right tabular text-slate-600">{f.missing}</td></tr>))}
        <tr className="font-semibold"><td className="py-2">Total</td><td className={`tabular ${tone(r.accuracy)}`}>{pct(r.accuracy)} <span className="font-normal text-slate-400">IÎ 95%: {pct(r.ci95[0])}–{pct(r.ci95[1])}</span></td><td /><td /><td /></tr>
      </tbody>
    </table>
  )
}

export default function ModelCard() {
  const [c, setC] = useState<any>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => { j('/api/model-card').then(setC).catch(e => setErr(e.message)) }, [])
  if (err) return <div className="m-8 rounded-xl bg-rose-50 p-4 text-sm text-rose-700">Fișa modelului nu a putut fi încărcată: {err}</div>
  if (!c) return <div className="mx-auto max-w-5xl space-y-4 p-8">{[0, 1, 2].map(i => <div key={i} className="h-40 animate-pulse rounded-2xl bg-slate-100" />)}</div>
  const ev = c.evaluation, rr = ev.real_reports

  return (
    <div className="mx-auto max-w-5xl space-y-5 p-8 print:max-w-none print:space-y-3 print:p-0">
      <div className="flex flex-wrap items-end gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-[24px] font-semibold tracking-tight text-slate-900"><FileBadge size={22} className="text-brand-600 print:hidden" />Fișa modelului</h1>
          <p className="mt-1 text-sm text-slate-500">{c.name} · versiunea {c.version} · generată la {new Date(c.date).toLocaleDateString('ro-RO')} din rapoartele de evaluare</p>
        </div>
        <div className="ml-auto flex gap-2 print:hidden">
          <a href="/api/executive.pdf" target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"><FileBadge size={15} /> Raport pentru conducere</a>
          <button onClick={() => window.print()} className="inline-flex items-center gap-1.5 rounded-lg bg-ink-900 px-3.5 py-2 text-sm font-semibold text-white"><Printer size={15} /> Descarcă fișa (PDF)</button>
        </div>
      </div>

      {rr && <div className="grid gap-3 md:grid-cols-4 print:grid-cols-4">
        {[
          ['Cu AI, rapoarte reale noi', pct(rr.ai?.accuracy), `${rr.ai?.reports ?? 0} rapoarte · ${rr.ai?.total ?? 0} câmpuri`],
          ['Gratuit, rapoarte reale noi', pct(rr.free?.accuracy), `${rr.free?.reports ?? 0} rapoarte · ${rr.free?.total ?? 0} câmpuri`],
          ['Completate automat', pct(rr.free?.proved?.precision), `precizie, pe ${pct(rr.free?.proved?.share, 0)} din câmpuri`],
          ['Cost AI pe raport', c.cost.usd_per_report_live != null ? `$${c.cost.usd_per_report_live.toFixed(3)}` : '–', 'măsurat într-o rulare reală'],
        ].map(([l, v, s]) => (
          <div key={l} className="rounded-2xl border border-slate-200 bg-white p-4 print:rounded-none"><div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">{l}</div>
            <div className="mt-1 text-2xl font-bold tabular text-slate-900">{v}</div><div className="text-[12px] text-slate-500">{s}</div></div>))}
      </div>}

      <Section n={1} title="Scop și limite de utilizare">
        <p className="text-[13.5px] leading-relaxed text-slate-700">{c.purpose}</p>
        <div className="mt-3 space-y-1.5">{c.not_for.map((t: string) => <div key={t} className="flex items-start gap-2 text-[13px] text-slate-700"><XCircle size={15} className="mt-0.5 shrink-0 text-rose-500" />{t}</div>)}</div>
      </Section>

      <Section n={2} title="Cine decide: supravegherea umană">
        <div className="space-y-1.5">{c.human_oversight.map((t: string) => <div key={t} className="flex items-start gap-2 text-[13px] text-slate-700"><Users size={15} className="mt-0.5 shrink-0 text-brand-600" />{t}</div>)}</div>
      </Section>

      <Section n={3} title="Componente">
        <div className="grid gap-2 md:grid-cols-2">{c.components.map((x: any) => (
          <div key={x.name} className="rounded-xl bg-slate-50 p-3 print:bg-white"><div className="text-[13px] font-semibold text-slate-900">{x.name}</div><div className="mt-0.5 text-[12.5px] text-slate-600">{x.how}</div></div>))}</div>
      </Section>

      <Section n={4} title="Rezultate măsurate">
        <div className="space-y-6">
          {rr && <div>
            <div className="text-[13px] font-semibold text-slate-800">{rr.title}</div>
            <div className="mt-2 grid gap-6 lg:grid-cols-2 print:grid-cols-2">
              {rr.ai && <div><div className="mb-1 text-[12px] text-slate-500">Cu agentul AI de citire · rapoartele {rr.ai.range?.join('–')}</div><FieldTable r={rr.ai} /></div>}
              {rr.free && <div><div className="mb-1 text-[12px] text-slate-500">Gratuit, doar reguli · rapoartele {rr.free.range?.join('–')}</div><FieldTable r={rr.free} /></div>}
            </div>
            {rr.free?.proved?.n > 0 && <div className="mt-3 flex items-start gap-2 rounded-xl bg-emerald-50 p-3 text-[12.5px] text-emerald-900"><CheckCircle2 size={15} className="mt-0.5 shrink-0" />
              Valorile marcate „dovedite” ({rr.free.proved.n}, adică {pct(rr.free.proved.share, 0)} din câmpuri) au fost corecte în {pct(rr.free.proved.precision)} din cazuri; restul sunt arătate analistului pentru confirmare.</div>}
          </div>}
          {ev.synthetic && <div>
            <div className="text-[13px] font-semibold text-slate-800">{ev.synthetic.title}</div>
            <div className="mt-2 grid grid-cols-2 gap-2 md:grid-cols-4 print:grid-cols-4">
              {[['Verdict corect pe verificare', pct(ev.synthetic.status_accuracy, 2)], ['Alarme false', pct(ev.synthetic.false_positive_rate, 2)],
                ['Probleme reale găsite', pct(ev.synthetic.flag_recall)], ['Timp pe dosar', `${ev.synthetic.ms_per_case.toLocaleString('ro-RO')} ms`]].map(([l, v]) => (
                <div key={l} className="rounded-xl bg-slate-50 p-3 print:bg-white"><div className="text-[11px] text-slate-500">{l}</div><div className="text-lg font-bold tabular text-slate-900">{v}</div></div>))}
            </div>
            <div className="mt-1 text-[11.5px] text-slate-400">{ev.synthetic.cases} dosare, {ev.synthetic.findings} verificări. Alarme false: cu cât mai mic, cu atât mai bine.</div>
          </div>}
          {ev.scans && <div>
            <div className="text-[13px] font-semibold text-slate-800">Documente scanate (aceleași dosare, citite cu OCR local)</div>
            <div className="mt-2 grid gap-2 md:grid-cols-3 print:grid-cols-3">{ev.scans.map((s: any) => (
              <div key={s.quality} className="rounded-xl bg-slate-50 p-3 print:bg-white"><div className="text-[11px] text-slate-500">{s.quality}</div>
                <div className={`text-lg font-bold tabular ${tone(s.accuracy)}`}>{pct(s.accuracy)}</div><div className="text-[11.5px] text-slate-500">{s.wrong} valori greșite din {s.total.toLocaleString('ro-RO')}</div></div>))}</div>
          </div>}
          {ev.forensics && <div>
            <div className="text-[13px] font-semibold text-slate-800">Documente editate</div>
            <div className="mt-1 text-[13px] text-slate-700">Detectate {ev.forensics.detected} din {ev.forensics.files} documente modificate; {ev.forensics.clean_false_alarms} alarme pe {ev.forensics.clean_files} documente curate;
              pe {ev.forensics.real_files} rapoarte reale, {pct(ev.forensics.real_high_rate)} au semnal ridicat (de obicei editări legitime, verificate de analist).</div>
          </div>}
          {ev.bank_statements && <div className="text-[13px] text-slate-700"><b>{ev.bank_statements.title}:</b> {ev.bank_statements.tx_found} din {ev.bank_statements.tx_expected} tranzacții citite.</div>}
        </div>
      </Section>

      <Section n={5} title="Limitări cunoscute">
        <div className="space-y-1.5">{c.limitations.map((t: string) => <div key={t} className="flex items-start gap-2 text-[13px] text-slate-700"><AlertTriangle size={15} className="mt-0.5 shrink-0 text-amber-500" />{t}</div>)}</div>
      </Section>

      <Section n={6} title="Date personale și securitate">
        <div className="space-y-1.5">{c.privacy.map((t: string) => <div key={t} className="flex items-start gap-2 text-[13px] text-slate-700"><Lock size={15} className="mt-0.5 shrink-0 text-slate-500" />{t}</div>)}</div>
      </Section>

      <Section n={7} title="Cost">
        <div className="text-[13px] text-slate-700">
          {c.cost.usd_per_report_live != null && <>Agentul AI costă în medie <b>${c.cost.usd_per_report_live.toFixed(3)}</b> pe raport (măsurat). </>}
          Cheltuit în total la dezvoltare și testare: <b>${c.cost.spent_usd.toFixed(2)}</b> în {c.cost.calls} apeluri. {c.cost.free_mode}
        </div>
      </Section>

      <div className="flex items-center gap-2 pb-4 text-[11.5px] text-slate-400"><ShieldCheck size={13} />Toate cifrele sunt citite din rapoartele de evaluare din <code>reports/</code>; nicio valoare nu e introdusă manual.</div>
    </div>
  )
}
