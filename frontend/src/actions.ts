// Audit-log actions in plain Romanian, for the activity feeds.
const ACTION_RO: Record<string, string> = {
  'POST investigate': 'a analizat dosarul', 'auto_reanalysis': 'reanaliză automată', 'document_received': 'document primit',
  'POST requests': 'cerere către client', 'POST notes': 'notă adăugată', 'POST reviews': 'revizuire', 'POST queue/assign': 'asignare',
  'POST queue/claim': 'a preluat dosarul', 'gdpr_erasure': 'ștergere GDPR', 'batch_run': 'procesare în lot', 'POST live/restart': 'demo repornit',
  'POST live/simulate-client': 'document trimis (demo)', 'PUT settings': 'setare schimbată', 'POST documents': 'document adăugat', 'POST reset': 'dosar resetat',
  'POST integrations/webhooks': 'webhook adăugat', 'POST integrations/keys': 'cheie API creată', 'POST cases': 'dosar nou creat',
  'POST erase': 'ștergere GDPR', 'POST reanalyze': 'reanaliză cerută', 'POST client': 'client legat', 'POST users': 'utilizator creat',
  'POST portal/cases/upload': 'clientul a trimis un document', 'webhook_failed': 'webhook nelivrat', 'POST counterfactual': 'scenariu „ce-ar fi dacă”',
  'POST cases/investigate': 'a analizat dosarul', 'POST cases/requests': 'cerere către client', 'automation_daily_report': 'raportul zilei generat',
  'POST portal/cases/chat': 'clientul a întrebat asistentul', 'POST portal/cases/messages': 'clientul a scris analistului', 'POST cases/messages': 'mesaj către client',
  'message_sent': 'mesaj trimis', 'POST intake/preview': 'documente verificate la primire', 'queue_auto_assign': 'distribuire automată a cozii',
  'POST queue/auto-assign': 'distribuire automată a cozii', 'client_contact_request': 'clientul a cerut un analist', 'automation_email': 'e-mailuri îndosariate',
  'POST automations/email/run': 'e-mailuri îndosariate', 'automation_recheck': 'reverificare periodică', 'POST automations/recheck': 'reverificare periodică',
  'demo_reset': 'demo resetat', 'POST automations/email/demo': 'e-mailuri demo generate', 'POST auth/2fa/setup': 'autentificare în doi pași configurată',
  'login_failed': 'autentificare eșuată', 'POST demo/reset': 'demo resetat', 'bulk_intake': 'a creat dosare dintr-un teanc', 'POST intake/pile': 'a sortat un teanc de documente', 'login': 'autentificare', 'POST auth/logout': 'ieșire din cont', 'POST notifications/read': 'notificări citite', 'login_blocked': 'cont blocat temporar', 'POST auth/2fa/enable': 'autentificare în doi pași activată',
}
export const QUIET = new Set(['login', 'POST auth/logout', 'POST notifications/read'])
export const actionRo = (a: string) => ACTION_RO[a] ?? (a.includes('webhooks/') && a.endsWith('/test') ? 'test webhook'
  : a.startsWith('POST requests/') ? 'cerere anulată' : /^POST live\/[^/]+\/simulate-client$/.test(a) ? 'document trimis (demo)'
  : /^POST live\/[^/]+\/restart$/.test(a) ? 'demo repornit' : 'acțiune în sistem')

