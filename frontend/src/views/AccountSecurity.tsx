import { useEffect, useState } from 'react'
import QRCode from 'qrcode'
import { FileX2, KeyRound, ShieldCheck, Smartphone, Trash2 } from 'lucide-react'
import { Panel } from '../ui'
import { j, post } from '../http'

export function TwoFactorPanel() {
  const [on, setOn] = useState<boolean | null>(null)
  const [setup, setSetup] = useState<any>(null)
  const [qr, setQr] = useState<string | null>(null)
  const [code, setCode] = useState('')
  const [msg, setMsg] = useState<string | null>(null)
  useEffect(() => { j('/api/auth/me').then(u => setOn(!!u.totp)) }, [])
  const start = async () => { const s = await post('/api/auth/2fa/setup'); setSetup(s); setQr(await QRCode.toDataURL(s.uri, { margin: 1, width: 180 })) }
  const confirm = async () => {
    try { await post(on ? '/api/auth/2fa/disable' : '/api/auth/2fa/enable', { code }); setOn(!on); setSetup(null); setCode(''); setMsg(on ? 'Autentificarea în doi pași a fost dezactivată.' : 'Gata: de acum login-ul cere și codul din telefon.') }
    catch (e: any) { setMsg(e.message) }
  }
  return (
    <Panel title="Securitatea contului meu" sub="autentificare în doi pași (TOTP, compatibil cu Google Authenticator, Microsoft Authenticator, 1Password)">
      <div className="flex flex-wrap items-start gap-5">
        <div className={`flex items-center gap-2 rounded-xl px-3 py-2 text-sm font-semibold ${on ? 'bg-emerald-50 text-emerald-800' : 'bg-amber-50 text-amber-800'}`}>
          {on ? <ShieldCheck size={16} /> : <Smartphone size={16} />} {on == null ? '…' : on ? '2FA activ' : '2FA inactiv'}</div>
        {!on && !setup && <button onClick={start} className="inline-flex items-center gap-1.5 rounded-lg bg-ink-900 px-3 py-2 text-sm font-semibold text-white"><KeyRound size={14} /> Activează</button>}
        {(setup || on) && (
          <div className="flex items-start gap-4">
            {setup && qr && <img src={qr} alt="cod QR" className="rounded-lg border border-slate-200" />}
            <div className="space-y-2 text-[13px]">
              {setup && <><div>Scanează codul QR cu aplicația de pe telefon sau introdu manual cheia:</div>
                <code className="block rounded bg-slate-100 px-2 py-1 font-mono text-[12px]">{setup.secret.match(/.{1,4}/g).join(' ')}</code></>}
              <div className="flex gap-2">
                <input value={code} onChange={e => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))} placeholder="cod din aplicație" className="w-40 rounded-lg border border-slate-300 px-2.5 py-1.5 text-center font-mono tracking-widest" />
                <button onClick={confirm} disabled={code.length !== 6} className="rounded-lg bg-brand-500 px-3 py-1.5 font-semibold text-white disabled:opacity-40">{on ? 'Dezactivează' : 'Confirmă'}</button>
              </div>
            </div>
          </div>)}
      </div>
      {msg && <div className="mt-3 text-sm text-slate-600">{msg}</div>}
    </Panel>
  )
}

export function PrivacyPanel() {
  const [d, setD] = useState<any>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const load = () => j('/api/privacy').then(setD).catch(e => setMsg(e.message))
  useEffect(() => { load() }, [])
  if (!d) return null
  return (
    <Panel title="Confidențialitate și GDPR" sub="dreptul la ștergere (art. 17) și limitarea stocării (art. 5)">
      <div className="mb-3 text-[13px] text-slate-600">Retenție configurată: <b>{d.retention_days ? `${d.retention_days} zile` : 'oprită'}</b> (se schimbă mai sus, la „Retenție dosare încărcate”). Dosarele încărcate fără activitate mai veche se șterg automat la pornire, cu certificat.</div>
      {d.retention_days > 0 && <div className="mb-3 flex items-center gap-2 text-[13px]">
        <span>{d.expired.length} dosare expirate acum.</span>
        {d.expired.length > 0 && <button onClick={async () => { await post('/api/privacy/purge?dry_run=false'); setMsg('Dosarele expirate au fost șterse.'); load() }} className="inline-flex items-center gap-1 rounded-lg border border-rose-200 px-2 py-1 text-rose-700"><Trash2 size={13} /> Șterge acum</button>}
      </div>}
      <div className="text-[12px] font-semibold uppercase tracking-wider text-slate-400">Certificate de ștergere</div>
      {d.erasures.length === 0 && <div className="mt-1 text-sm text-slate-400">Nicio ștergere efectuată.</div>}
      {d.erasures.map((c: any) => (
        <div key={c.certificate_id} className="flex items-center gap-3 border-t border-slate-100 py-2 text-[13px]">
          <FileX2 size={15} className="text-slate-400" /><span className="font-mono">{c.certificate_id}</span><span className="font-mono text-slate-500">{c.case_id}</span>
          <span className="text-slate-500">{c.erased_at.replace('T', ' ')} · {c.erased_by} · {c.reason}</span>
          <a href={`/api/privacy/certificates/${c.certificate_id}.pdf`} target="_blank" className="ml-auto text-brand-600 hover:underline">PDF</a>
        </div>))}
      {msg && <div className="mt-2 text-sm text-slate-600">{msg}</div>}
    </Panel>
  )
}

export function EraseButton({ id, onDone, menu }: { id: string; onDone: () => void; menu?: boolean }) {
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState('')
  const [cert, setCert] = useState<any>(null)
  const [err, setErr] = useState<string | null>(null)
  const go = async () => { try { setCert(await post(`/api/cases/${id}/erase`, { reason })) } catch (e: any) { setErr(e.message) } }
  return <>
    <button onClick={() => setOpen(true)} className={menu ? 'flex w-full items-center gap-2 px-3 py-2 text-left text-[13px] text-rose-700 hover:bg-rose-50' : 'inline-flex items-center gap-1.5 rounded-lg border border-rose-200 px-3 py-1.5 text-[13px] font-medium text-rose-700 hover:bg-rose-50'}><Trash2 size={14} /> Șterge dosarul (GDPR)</button>
    {open && (
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onClick={() => !cert && setOpen(false)}>
        <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl" onClick={e => e.stopPropagation()}>
          {!cert ? <>
            <div className="text-lg font-semibold text-slate-900">Ștergere definitivă a dosarului {id}</div>
            <p className="mt-2 text-sm text-slate-600">Se șterg analizele, notițele, cererile, notificările și fișierele dosarului. Rămâne doar un certificat cu amprentele documentelor și intrarea din jurnalul de audit. Operația nu poate fi anulată.</p>
            <input value={reason} onChange={e => setReason(e.target.value)} placeholder="motiv (ex.: cerere client art. 17)" className="mt-4 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            {err && <div className="mt-2 text-sm text-rose-600">{err}</div>}
            <div className="mt-4 flex justify-end gap-2"><button onClick={() => setOpen(false)} className="rounded-lg px-3 py-1.5 text-sm">Renunță</button>
              <button onClick={go} disabled={!reason.trim()} className="rounded-lg bg-rose-600 px-3 py-1.5 text-sm font-semibold text-white disabled:opacity-40">Șterge definitiv</button></div>
          </> : <>
            <div className="text-lg font-semibold text-emerald-800">Dosar șters</div>
            <p className="mt-2 text-sm text-slate-600">Certificat {cert.certificate_id}: {cert.files_deleted} fișiere și {Object.values(cert.records_deleted).reduce((a: number, b: any) => a + b, 0)} înregistrări șterse. Jurnalul de audit e {cert.audit.chain_ok ? 'intact' : 'RUPT'}.</p>
            <div className="mt-4 flex justify-end gap-2"><a href={`/api/privacy/certificates/${cert.certificate_id}.pdf`} target="_blank" className="rounded-lg border border-slate-200 px-3 py-1.5 text-sm">Certificat PDF</a>
              <button onClick={() => { setOpen(false); onDone() }} className="rounded-lg bg-ink-900 px-3 py-1.5 text-sm font-semibold text-white">Închide</button></div>
          </>}
        </div>
      </div>)}
  </>
}
