import { useState } from 'react'
import { ArrowRight, Check, Eye, EyeOff, FileCheck2, Fingerprint, Lock, ShieldCheck, User } from 'lucide-react'

export const greeting = () => {
  const h = new Date().getHours()
  return h < 5 ? 'Bună' : h < 12 ? 'Bună dimineața' : h < 18 ? 'Bună ziua' : 'Bună seara'
}

export default function Login({ onLogin }: { onLogin: (u: any) => void }) {
  const [username, setU] = useState('operator')
  const [password, setP] = useState('')
  const [show, setShow] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [need2fa, setNeed2fa] = useState(false)
  const [code, setCode] = useState('')
  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (busy) return
    setBusy(true); setErr(null)
    try {
      const r = await fetch('/api/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ username: username.trim(), password, code: need2fa ? code : undefined }) })
      const d = await r.json().catch(() => ({}))
      if (!r.ok) {
        if (d.need_2fa) { setNeed2fa(true); setErr(null); return }
        setErr(r.status === 429 ? d.detail : need2fa ? 'Cod greșit sau expirat. Încearcă următorul cod.' : 'Utilizatorul sau parola nu se potrivesc.'); return
      }
      onLogin({ ...d, _welcome: true })
    } catch { setErr('Nu am putut contacta serverul. Verifică legătura și încearcă din nou.') }
    finally { setBusy(false) }
  }
  return (
    <main className="access-page">
      <section className="access-story" aria-label="Despre CaseGraph">
        <div className="access-brand"><span className="access-mark"><ShieldCheck size={23} strokeWidth={1.7} /></span><span>CaseGraph<span className="access-ai">AI</span></span></div>
        <div className="access-story-content">
          <div className="access-eyebrow"><span /> CLARITATE ÎN FIECARE DOSAR</div>
          <h1>Din documente,<br /><em>dovezi.</em><br />Din dovezi, decizii.</h1>
          <p>Un spațiu în care documentele se leagă,<br className="hidden xl:block" /> diferențele se explică și fiecare concluzie are o sursă.</p>
          <div className="access-evidence" aria-hidden="true">
            <div className="access-paper access-paper-back"><FileCheck2 size={20} /><span>EXTRAS DE CONT</span><div className="access-paper-line" /><div className="access-paper-line short" /><div className="access-amount">4,250.00 <small>RON</small></div></div>
            <div className="access-paper access-paper-front"><div className="access-paper-head"><span className="access-paper-icon"><Fingerprint size={18} /></span><span>Conexiuni verificate<small>Document → valoare → sursă</small></span><span className="access-paper-check"><Check size={14} /></span></div><div className="access-proof-row"><span>Identitate</span><span><Check size={12} /> Concordantă</span></div><div className="access-proof-row"><span>Venit declarat</span><span><Check size={12} /> Sursă identificată</span></div><div className="access-proof-note"><span /> Ilustrație a fluxului de verificare</div></div>
          </div>
          <div className="access-principle"><ShieldCheck size={16} /><span>Tehnologia verifică. <b>Tu iei decizia.</b></span></div>
        </div>
        <div className="access-story-footer"><span>DOCUMENT INTELLIGENCE</span><span>Construit în jurul dovezilor.</span></div>
      </section>
      <section className="access-entry" aria-label="Autentificare">
        <div className="access-entry-top"><span>SPAȚIUL TĂU DE LUCRU</span><span><Lock size={12} /> Acces autentificat</span></div>
        <div className="access-form-wrap">
          <div className="access-mobile-brand"><ShieldCheck size={22} /> CaseGraph AI</div>
          <div className="access-welcome">{greeting()}.</div>
          <h2>Bine ai revenit.</h2>
          <p className="access-intro">Conectează-te la spațiul de lucru al băncii sau la portalul tău de client.</p>
          <form onSubmit={submit} className="access-form" aria-busy={busy}>
            <label htmlFor="login-username">Utilizator</label>
            <div className="access-input"><User size={17} /><input id="login-username" value={username} onChange={e => { setU(e.target.value); setNeed2fa(false); setCode(''); setErr(null) }} autoComplete="username" required disabled={busy} placeholder="Numele tău de utilizator" /></div>
            <label htmlFor="login-password">Parolă</label>
            <div className="access-input"><Lock size={17} /><input id="login-password" type={show ? 'text' : 'password'} value={password} onChange={e => setP(e.target.value)} autoFocus autoComplete="current-password" required disabled={busy} placeholder="Introdu parola" /><button type="button" onClick={() => setShow(s => !s)} aria-label={show ? 'Ascunde parola' : 'Arată parola'} aria-pressed={show}>{show ? <EyeOff size={17} /> : <Eye size={17} />}</button></div>
            {need2fa && <><label htmlFor="login-code">Cod de autentificare</label><div className="access-input"><ShieldCheck size={17} /><input id="login-code" value={code} onChange={e => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))} inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" required disabled={busy} placeholder="Codul de 6 cifre" /></div></>}
            {err && <div role="alert" className="access-error">{err}</div>}
            <button disabled={busy} className="access-submit" type="submit"><span>{busy ? 'Se verifică…' : 'Intră în spațiul de lucru'}</span><ArrowRight size={18} /></button>
            <p className="access-form-note"><ShieldCheck size={13} /> Accesul respectă rolul și permisiunile contului tău.</p>
          </form>
          <details className="access-demo"><summary>Explorezi aplicația? Conturi demonstrative</summary><p>Utilizatori: <b>operator</b>, <b>supervizor</b>, <b>admin</b> sau <b>client</b>.<br />Parola demo: <code>demo</code>, dacă nu a fost schimbată de administrator.</p></details>
        </div>
        <footer className="access-entry-footer"><span>CaseGraph AI</span><span>Mai multă claritate. Mai puțină muncă repetitivă.</span></footer>
      </section>
    </main>
  )
}

// A short welcome after signing in: the user's name, then the app fades in.
export function Welcome({ user, onDone }: { user: any; onDone: () => void }) {
  const first = (user.name ?? user.username ?? '').split(' ')[0]
  const initials = (user.name ?? user.username ?? '?').split(' ').map((w: string) => w[0]).join('').slice(0, 2).toUpperCase()
  return (
    <div className="welcome-out login-bg fixed inset-0 z-[200] flex items-center justify-center" onAnimationEnd={e => { if (e.target === e.currentTarget) onDone() }}>
      <div className="login-orb left-[10%] top-[5%] h-[420px] w-[420px] bg-indigo-300/50" />
      <div className="login-orb bottom-[0%] right-[8%] h-[460px] w-[460px] bg-violet-300/45" style={{ animationDelay: '-6s' }} />
      <div className="relative flex flex-col items-center text-center">
        <div className="login-rise flex h-20 w-20 items-center justify-center rounded-full bg-gradient-to-br from-indigo-500 to-violet-600 text-2xl font-bold text-white shadow-xl ring-4 ring-white">{initials}</div>
        <div className="login-rise mt-6 text-[34px] font-bold tracking-tight text-slate-900" style={{ animationDelay: '.1s' }}>{greeting()}, {first}!</div>
        <div className="login-rise mt-2 text-[15px] text-slate-500" style={{ animationDelay: '.2s' }}>Îți pregătim dosarele…</div>
        <div className="login-rise mt-6 h-1 w-48 overflow-hidden rounded-full bg-indigo-100" style={{ animationDelay: '.25s' }}>
          <div className="welcome-bar h-full rounded-full bg-gradient-to-r from-indigo-500 to-violet-500" />
        </div>
      </div>
    </div>
  )
}
