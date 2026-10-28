/** English presentation catalogue. Domain values, API payloads and stored documents stay unchanged. */
import catalogue from './en.json'

const entries: Record<string, string> = { ...catalogue }
for (const [key, value] of Object.entries(catalogue)) {
  const lower = key[0]?.toLocaleLowerCase('ro-RO') + key.slice(1)
  if (!(lower in entries) && key.length > 3) entries[lower] = value[0]?.toLowerCase() + value.slice(1)
}
const normalise = (value: string) => value.replace(/\s+/g, ' ').trim()
const cache = new Map<string, string>()
const englishValues = new Set(Object.values(entries))
// Match complete server templates after their variables have been interpolated.
const templateRules = Object.entries(entries).flatMap(([source, target]) => {
  if (!/\{\w+\}/.test(source)) return []
  const names: string[] = []
  const parts = source.split(/(\{\w+\})/g)
  const pattern = parts.map(part => {
    if (/^\{\w+\}$/.test(part)) { names.push(part.slice(1, -1)); return '(.+?)' }
    return part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  }).join('')
  return [{ regex: new RegExp(`^${pattern}$`, 'u'), names, target }]
})
// A trie matches the longest known phrase in linear scans without a giant regex.
type PhraseNode = { next: Map<string, PhraseNode>; translation?: string; beginsWithWord?: boolean; endsWithWord?: boolean }
const phrases: PhraseNode = { next: new Map() }
const word = (character: string | undefined) => character !== undefined && /[\p{L}\p{N}_]/u.test(character)
for (const [key, translation] of Object.entries(entries)) {
  if ((key.length < 3 && !['și', 'în', 'dă'].includes(key)) || key === translation) continue
  // These are Romanian navigation/field labels, but also ordinary English
  // words. Translate them only as whole labels, never inside English prose.
  if (['Credit', 'credit', 'Data', 'data'].includes(key)) continue
  let node = phrases
  for (const character of key) {
    let child = node.next.get(character)
    if (!child) { child = { next: new Map() }; node.next.set(character, child) }
    node = child
  }
  node.translation = translation
  node.beginsWithWord = word(key[0])
  node.endsWithWord = word(key.at(-1))
}
function translatePhrases(value: string): string {
  let output = '', position = 0
  while (position < value.length) {
    let node = phrases, cursor = position, match: { end: number; text: string } | undefined
    while (cursor < value.length) {
      const whitespace = /\s/.test(value[cursor])
      const child = node.next.get(whitespace ? ' ' : value[cursor])
      if (!child) break
      node = child
      cursor++
      if (whitespace) while (cursor < value.length && /\s/.test(value[cursor])) cursor++
      if (node.translation !== undefined && (!node.beginsWithWord || !word(value[position - 1])) &&
          (!node.endsWithWord || !word(value[cursor]))) match = { end: cursor, text: node.translation }
    }
    if (match) { output += match.text; position = match.end }
    else { output += value[position]; position++ }
  }
  return output
}

export function englishText(value: string): string {
  if (!value || !/[a-zăâîșț]/i.test(value)) return value
  const hit = cache.get(value)
  if (hit !== undefined) return hit
  const key = normalise(value)
  if (englishValues.has(key)) return value
  const exact = entries[key]
  if (exact === undefined) for (const rule of templateRules) {
    const match = rule.regex.exec(key)
    if (!match) continue
    const result = rule.target.replace(/\{(\w+)\}/g, (slot, name) => {
      const index = rule.names.indexOf(name)
      return index < 0 ? slot : englishText(match[index + 1])
    })
    cache.set(value, result)
    cache.set(result, result)
    return result
  }
  const result = exact !== undefined
    ? value.replace(/\S[\s\S]*\S|\S/, () => exact)
    : translatePhrases(value.replace(/(\d+) din (\d+)/g, '$1 of $2'))
  if (cache.size > 5000) cache.clear()
  cache.set(value, result)
  cache.set(result, result)
  return result
}

export function localiseChildren(value: unknown): unknown {
  if (typeof value === 'string') return englishText(value)
  if (Array.isArray(value)) return value.map(localiseChildren)
  return value
}

/** Keep the existing assistant's deterministic intents usable from its English UI. */
export function clientQuestion(value: string): string {
  const questions = ['Ce documente trebuie să încarc?', 'Cum obțin extrasul de cont?', 'Cum obțin adeverința de venit?',
    'În ce stadiu e dosarul meu?', 'Cât durează verificarea?', 'Ce format acceptați?',
    'Datele mele sunt în siguranță?', 'Vreau să vorbesc cu un analist']
  const match = questions.find(question => englishText(question).toLowerCase() === value.trim().toLowerCase())
  if (match) return match
  const q = value.toLowerCase()
  if (/\b(analyst|human|contact|person)\b/.test(q)) return 'Vreau să vorbesc cu un analist'
  if (/\b(bank statement|income certificate|payslip|employment contract|identity card)\b/.test(q)) {
    return value.replace(/bank statement/gi, 'extrasul de cont').replace(/income certificate/gi, 'adeverința de venit')
      .replace(/payslip/gi, 'fluturașul de salariu').replace(/employment contract/gi, 'contractul de muncă')
      .replace(/identity card/gi, 'carte de identitate')
  }
  if (/\b(status|stage|progress|approved|rejected|result)\b/.test(q)) return 'În ce stadiu e dosarul meu?'
  if (/\b(how long|when|deadline|duration)\b/.test(q)) return 'Cât durează verificarea?'
  if (/\b(privacy|safe|secure|security|personal data|who sees)\b/.test(q)) return 'Datele mele sunt în siguranță?'
  if (/\b(format|pdf|scan|photo|file size|pages)\b/.test(q)) return 'Ce format acceptați?'
  if (/\b(documents?|upload|missing|send)\b/.test(q)) return 'Ce documente trebuie să încarc?'
  if (/\b(thank you|thanks)\b/.test(q)) return 'Mulțumesc'
  return value
}

/** Translate presentation props only; never values, names, keys, IDs, URLs or event handlers. */
export function localiseProps(type: unknown, props: any): any {
  if (!props || props['data-original'] || type === 'code' || type === 'script' || type === 'style') return props
  const result = { ...props }
  if (type === 'option' && props.value === undefined && typeof props.children === 'string') result.value = props.children
  if ('children' in result) result.children = localiseChildren(result.children)
  for (const key of ['title', 'placeholder', 'alt', 'aria-label', 'label', 'sub', 'hint']) {
    if (typeof result[key] === 'string') result[key] = englishText(result[key])
  }
  if (typeof type !== 'string' && typeof result.name === 'string') result.name = englishText(result.name)
  // Recharts uses dataKey as the legend/tooltip label when a series has no name.
  // Keep the lookup key intact and supply its translated presentation name.
  if (typeof type !== 'string' && typeof result.dataKey === 'string' && result.name === undefined) {
    const label = englishText(result.dataKey)
    if (label !== result.dataKey) result.name = label
  }
  if (Array.isArray(result.data)) result.data = result.data.map((item: any) => {
    if (!item || typeof item !== 'object') return item
    const display = { ...item }
    for (const key of ['name', 'label', 'metric', 'task']) if (typeof display[key] === 'string') display[key] = englishText(display[key])
    return display
  })
  return result
}

/** Adapt English portfolio questions to the existing deterministic query vocabulary. */
export function portfolioQuery(value: string): string {
  const examples = [
    'câte dosare au salariul net sub 5.000 lei?', 'dosarele cu document editat',
    'media salariului la dosarele fără probleme', 'dosare peste termen neasignate',
    'câte dosare cer documente și au extrasul incomplet?', 'top angajatori la dosarele la analist',
    'dosarele cu salariul peste 10.000 lei', 'dosarele lui andrei',
  ]
  const match = examples.find(source => englishText(source).toLowerCase() === value.trim().toLowerCase())
  if (match) return match
  const vocabulary: [RegExp, string][] = [
    [/\bhow many\b/gi, 'cate'], [/\baverage\b/gi, 'media'], [/\bnet salary\b/gi, 'salariul net'],
    [/\bgross salary\b/gi, 'salariul brut'], [/\bdeclared income\b/gi, 'venitul declarat'],
    [/\bsalary\b/gi, 'salariul'], [/\bno (?:open )?issues\b/gi, 'fara probleme'],
    [/\bedited documents?\b/gi, 'document editat'], [/\bincomplete statements?\b/gi, 'extras incomplet'],
    [/\b(?:need|request|awaiting) documents\b/gi, 'cer documente'], [/\bhuman review\b/gi, 'la analist'],
    [/\bwith analysts?\b/gi, 'la analist'], [/\bunassigned\b/gi, 'neasignate'],
    [/\boverdue\b/gi, 'peste termen'], [/\bemployers?\b/gi, 'angajatori'],
    [/\bbelow\b/gi, 'sub'], [/\babove\b/gi, 'peste'], [/\bbetween\b/gi, 'intre'],
    [/\bassigned to\b/gi, 'lui'], [/\bcases?\b/gi, 'dosare'], [/\bRON\b/gi, 'lei'],
    [/\band\b/gi, 'si'], [/\bwith\b/gi, 'cu'], [/\bhave\b/gi, 'au'],
  ]
  return vocabulary.reduce((query, [pattern, replacement]) => query.replace(pattern, replacement),
    value.replace(/(\d),(?=\d{3}(?:\D|$))/g, '$1.'))
}
