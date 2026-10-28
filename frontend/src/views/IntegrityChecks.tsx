import { BadgeCheck, CalendarDays, CheckCircle2, FileKey2, QrCode, Scale, Table2 } from 'lucide-react'

const STATUS: Record<string, [string, string]> = {
  pass: ['Verificat', 'bg-emerald-50 text-emerald-700'], match: ['Conținut concordant', 'bg-emerald-50 text-emerald-700'],
  review: ['De verificat', 'bg-amber-50 text-amber-800'], fail: ['Diferență', 'bg-rose-50 text-rose-700'], mismatch: ['Diferență', 'bg-rose-50 text-rose-700'],
  incomplete: ['Date insuficiente', 'bg-slate-100 text-slate-600'], partial: ['Verificare parțială', 'bg-sky-50 text-sky-800'],
  trusted: ['Integră · lanț de încredere valid', 'bg-emerald-50 text-emerald-700'],
  untrusted: ['Integră · încredere neconfirmată', 'bg-amber-50 text-amber-800'], invalid: ['Semnătură nevalidă / modificări nepermise', 'bg-rose-50 text-rose-700'],
  error: ['Nu s-a putut verifica', 'bg-amber-50 text-amber-800'], reference_only: ['Referință · emitent neverificat', 'bg-slate-100 text-slate-600'],
}
function Badge({ value }: { value: string }) {
  const [label, tone] = STATUS[value] ?? [value, 'bg-slate-100 text-slate-600']
  return <span className={`inline-block rounded-full px-2.5 py-1 text-[11px] font-semibold ${tone}`}>{label}</span>
}
const money = (value: any) => value == null ? '—' : Number(value).toLocaleString('en-GB', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

export function DocumentAuthenticity({ doc }: { doc: any }) {
  const signatures = doc.signature_check
  const qr = doc.qr_check
  return <div className="space-y-3">
    <div className="rounded-2xl border border-slate-200 bg-white p-4">
      <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-slate-900"><FileKey2 size={17} /> Semnături electronice</div>
      {doc.checked_at && <p className="mb-2 text-[10px] text-slate-400">Verificare {doc.judged_on === 'original' ? 'la primire' : 'locală'}: {new Date(doc.checked_at).toLocaleString('en-GB')}</p>}
      {!signatures ? <p className="text-xs text-slate-500">Fișierul original nu a fost verificat cu această versiune. Reîncarcă originalul pentru validarea semnăturii.</p> : <>
        <p className="text-xs leading-relaxed text-slate-500">{signatures.status === 'unsigned' ? 'Nicio semnătură electronică încorporată. Acest lucru nu indică un fals.' : signatures.detail}</p>
        {signatures.signatures.map((s: any, i: number) => <div key={i} className="mt-3 space-y-1.5 border-t border-slate-100 pt-3 text-xs text-slate-600">
          <Badge value={s.status} />
          {s.demo && <p className="rounded-lg bg-sky-50 p-2 text-sky-800">Certificat DEMO generat local, pentru documente fictive. Nu confirmă identitatea unei bănci sau a ANAF.</p>}
          <p className="break-words font-medium text-slate-800">{s.signer ?? s.field}</p>
          {s.issuer && <p className="break-words">Emitent certificat: {s.issuer}</p>}
          {s.coverage && <p>Acoperire: {s.coverage === 'ENTIRE_FILE' ? 'întregul fișier' : s.coverage === 'ENTIRE_REVISION' ? 'versiunea semnată; există salvări ulterioare' : s.coverage}</p>}
          {s.modification && <p>Modificări ulterioare: {s.modification}</p>}
          <p>{s.detail}</p>
        </div>)}
      </>}
    </div>
    <div className="rounded-2xl border border-slate-200 bg-white p-4">
      <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-slate-900"><QrCode size={17} /> Coduri QR și verificare</div>
      <p className="text-xs leading-relaxed text-slate-500">{qr?.status === 'not_found' ? 'Nu s-a găsit un QR lizibil. Lipsa lui nu indică un fals.' : qr?.detail ?? 'Nu a fost verificat pe fișierul original cu această versiune.'}</p>
      {qr?.verification_codes?.map((c: any, i: number) => <p key={`printed-${i}`} className="mt-2 break-all rounded-lg bg-slate-50 p-2 text-xs text-slate-600">Cod de verificare tipărit, pag. {c.page}: <b>{c.code}</b> · referință pentru verificare la emitent</p>)}
      {qr?.codes.map((c: any, i: number) => <div key={i} className="mt-3 space-y-2 border-t border-slate-100 pt-3 text-xs">
        <div className="flex items-center justify-between gap-2"><Badge value={c.status} /><span className="text-slate-400">pag. {c.page}</span></div>
        <details><summary className="cursor-pointer text-slate-500">Conținut citit · afișează</summary><pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap break-all rounded-lg bg-slate-50 p-2 text-[11px] text-slate-600">{c.payload}</pre></details>
        {c.comparisons.map((v: any, j: number) => <p key={j} className={v.status === 'mismatch' ? 'text-rose-700' : 'text-emerald-700'}>{v.key}: QR {v.qr} · document {v.printed.join(', ')}</p>)}
      </div>)}
    </div>
  </div>
}

export function SignatureOverview({ documents }: { documents: any[] }) {
  const signed = documents.filter(d => d.signature_check?.signatures?.length)
  if (!signed.length) return null
  return <div className="space-y-3">{signed.map(d => <div key={d.doc_id} className="rounded-2xl border border-slate-200 bg-white p-5">
    <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-900"><FileKey2 size={18} /> Semnătura electronică · {d.file}</div>
    {d.signature_check.signatures.map((s: any, i: number) => <div key={i} className="space-y-2 text-xs text-slate-600">
      <Badge value={s.status} /><p className="font-medium text-slate-800">{s.signer ?? s.field}</p>
      {s.issuer && <p>Autoritate emitentă: {s.issuer}</p>}
      <p>{s.status === 'trusted' ? 'Semnătura se verifică matematic și lanțul ajunge la un certificat de încredere configurat în aplicație.' : s.status === 'invalid' ? 'Conținutul semnat nu mai corespunde semnăturii sau există modificări nepermise. Compară documentul cu originalul.' : s.status === 'untrusted' ? 'Semnătura se verifică matematic, dar emitentul nu este confirmat de certificatele configurate.' : s.detail}</p>
      {s.demo && <p className="font-medium text-sky-700">DEMO gratuit și local · certificat fictiv, fără validare calificată eIDAS.</p>}
    </div>)}
  </div>)}</div>
}

export default function IntegrityChecks({ report, needsRun }: { report: any; needsRun: boolean }) {
  if (needsRun) return <div className="rounded-2xl border border-sky-200 bg-sky-50 p-4 text-sm text-sky-900">Rulează o analiză nouă pentru verificarea soldurilor pe rând, a componentelor salariale și a calendarului. Analizele vechi rămân în istoric.</div>
  if (!report) return null
  return <div className="space-y-4">
    <div className="flex items-center gap-2 text-base font-semibold text-slate-900"><BadgeCheck size={20} /> Verificări de calcul și calendar</div>
    {report.documents.map((d: any) => <div key={d.doc_id} className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
      <div className="border-b border-slate-100 px-5 py-3 text-sm font-semibold text-slate-800">{d.file}</div>
      {d.balance && <div className="space-y-3 p-5">
        <div className="flex flex-wrap items-center gap-2"><Table2 size={17} className="text-sky-600" /><h3 className="text-sm font-semibold">Sold calculat rând cu rând</h3><Badge value={d.balance.status} /><span className="ml-auto text-xs text-slate-500">{d.balance.checked} / {d.balance.total} rânduri verificate</span></div>
        {d.balance.first_mismatch && <p className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">Prima diferență apare la rândul {d.balance.first_mismatch} în ordinea contabilizării.</p>}
        {d.balance.rows.length > 0 && <div className="max-h-80 overflow-auto"><table className="w-full whitespace-nowrap text-left text-xs"><thead className="sticky top-0 bg-slate-50 text-slate-500"><tr>{['Rând / dată', 'Tranzacție', 'Sold anterior', 'Calculat', 'Tipărit', 'Diferență'].map(t => <th key={t} className="px-3 py-2 font-medium">{t}</th>)}</tr></thead><tbody>
          {d.balance.rows.map((r: any) => <tr key={r.tx_id} className={r.status === 'fail' ? 'bg-rose-50 text-rose-800' : 'border-t border-slate-100 text-slate-700'}><td className="px-3 py-2">{r.row} · {r.date}{r.source && <span className="block text-[10px] text-slate-400">pag. {r.source.page}</span>}</td>{[r.amount, r.previous, r.expected, r.stated, r.difference].map((n, i) => <td key={i} className="px-3 py-2 font-mono">{money(n)}</td>)}</tr>)}
        </tbody></table></div>}
        {d.balance.notes.map((n: string) => <p key={n} className="text-xs leading-relaxed text-slate-500">{n}</p>)}
      </div>}
      {d.payroll && <div className="space-y-3 p-5">
        <div className="flex flex-wrap items-center gap-2"><Scale size={17} className="text-indigo-600" /><h3 className="text-sm font-semibold">Componente salariale și deducere personală</h3><Badge value={d.payroll.status} />{d.payroll.month && <span className="ml-auto text-xs text-slate-500">Luna {d.payroll.month}</span>}</div>
        <p className="text-xs text-slate-500">{d.payroll.scope}</p>
        {d.payroll.checks.length > 0 && <div className="overflow-auto"><table className="w-full text-left text-xs"><thead className="bg-slate-50 text-slate-500"><tr>{['Verificare', 'Calculat', 'Tipărit', 'Rezultat'].map(t => <th key={t} className="px-3 py-2 font-medium">{t}</th>)}</tr></thead><tbody>{d.payroll.checks.map((c: any, i: number) => <tr key={i} className="border-t border-slate-100 text-slate-700"><td className="px-3 py-2">{c.label}</td><td className="px-3 py-2 font-mono">{money(c.expected)}</td><td className="px-3 py-2 font-mono">{money(c.stated)}</td><td className="px-3 py-2"><Badge value={c.status} /></td></tr>)}</tbody></table></div>}
        {d.payroll.notes.map((n: string) => <p key={n} className="text-xs leading-relaxed text-slate-500">{n}</p>)}
        <a href={d.payroll.source} target="_blank" rel="noreferrer" className="inline-block text-xs text-indigo-600 underline">Referință ANAF · deduceri și baze de calcul</a>
      </div>}
      {d.calendar && <details className="border-t border-slate-100 p-5"><summary className="cursor-pointer text-sm font-medium text-slate-700"><CalendarDays size={16} className="mr-2 inline text-slate-400" />Calendar · {d.calendar.rows.length} operațiuni în zile nelucrătoare <span className="text-xs font-normal text-slate-400">informativ</span></summary>
        <p className="mt-3 text-xs leading-relaxed text-slate-500">{d.calendar.detail}</p>
        <div className="mt-3 max-h-48 space-y-2 overflow-auto">{d.calendar.rows.map((r: any) => <div key={r.tx_id} className="flex flex-wrap gap-3 rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600"><span>{r.date} · {r.reason}</span><span className="font-mono">{money(r.amount)}</span><span className="truncate">{r.description}</span><CheckCircle2 size={13} className="ml-auto text-slate-400" /></div>)}</div>
      </details>}
    </div>)}
  </div>
}
