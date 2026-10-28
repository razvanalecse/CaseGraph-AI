// Per-user interface preferences, kept in this browser: theme, accent, density, sidebar, start page, motion.
export type Prefs = {
  theme: 'light' | 'dark' | 'auto'; accent: 'blue' | 'teal' | 'indigo' | 'graphite'
  density: 'comfortable' | 'compact'; sidebar: 'full' | 'icons'; start: 'dash' | 'cases' | 'queue'; motion: 'on' | 'reduced'
}
export const DEFAULTS: Prefs = { theme: 'light', accent: 'blue', density: 'comfortable', sidebar: 'full', start: 'dash', motion: 'on' }
const KEY = 'cg.prefs'

export function loadPrefs(): Prefs {
  try { return { ...DEFAULTS, ...JSON.parse(localStorage.getItem(KEY) ?? '{}') } } catch { return { ...DEFAULTS } }
}

const media = typeof window !== 'undefined' ? window.matchMedia('(prefers-color-scheme: dark)') : null

export function applyPrefs(p: Prefs = loadPrefs()) {
  const el = document.documentElement
  const dark = p.theme === 'dark' || (p.theme === 'auto' && !!media?.matches)
  el.dataset.theme = dark ? 'dark' : 'light'
  el.dataset.accent = p.accent
  el.dataset.density = p.density
  el.dataset.motion = p.motion
}

export function savePrefs(p: Prefs) {
  try { localStorage.setItem(KEY, JSON.stringify(p)) } catch { /* private mode: applies for this session only */ }
  applyPrefs(p)
  window.dispatchEvent(new CustomEvent('cg-prefs', { detail: p }))
}

media?.addEventListener('change', () => applyPrefs())
