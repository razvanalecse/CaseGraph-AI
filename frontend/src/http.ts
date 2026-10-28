// Small JSON helper for the newer screens; errors carry the server's message.
export async function j<T = any>(url: string, init?: RequestInit): Promise<T> {
  const isForm = init?.body instanceof FormData
  const r = await fetch(url, { ...init, headers: { ...(isForm ? {} : { 'Content-Type': 'application/json' }), ...(init?.headers ?? {}) } })
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? r.statusText)
  return r.json()
}
export const post = <T = any>(url: string, body?: unknown) =>
  j<T>(url, { method: 'POST', body: body instanceof FormData ? body : JSON.stringify(body ?? {}) })

export async function waitJob(id: string, onTick?: (j: any) => void): Promise<any> {
  for (let i = 0; i < 600; i++) {
    const job = await j(`/api/jobs/${id}`)
    onTick?.(job)
    if (job.status === 'done' || job.status === 'failed') return job
    await new Promise(r => setTimeout(r, 400))
  }
  throw new Error('analiza durează prea mult')
}

export const RULE_RO: Record<string, string> = {
  R01: 'CNP valid', R02: 'Identitate solicitant', R03: 'Identitate angajator', R04: 'Cont declarat', R05: 'Salariu declarat vs fluturaș',
  R06: 'Brut → net', R07: 'Salariu încasat', R08: 'Data angajării', R09: 'Contract activ', R10: 'Valabilitate documente',
  R11: 'Acoperire extras', R12: 'Monedă', R13: 'Aceeași lună', R14: 'Continuitate solduri', R15: 'Istoric venituri',
}
export const STATUS_RO: Record<string, string> = { consistent: 'Consistent', explained: 'Explicat', contradicted: 'Contrazis', insufficient_evidence: 'Dovezi insuficiente' }
export const STATUS_TONE: Record<string, string> = { consistent: 'text-emerald-600', explained: 'text-sky-600', contradicted: 'text-rose-600', insufficient_evidence: 'text-amber-600' }
