// English coverage of the text the server sends (findings, coordinator, checklist, loans, property, unexpected
// situations, adoption). The list is produced by scripts/collect_server_text.py; this script translates each string
// with the same catalogue the UI uses and fails on any that still reads as Romanian.
//   node scripts/check-server-text.cjs [--list]
const path = require('node:path'); const fs = require('fs'); const Module = require('module')
const root = path.resolve(__dirname, '..'); const ts = require(path.join(root, 'node_modules/typescript'))
const p = path.join(root, 'src/i18n/translate.ts')
const code = ts.transpileModule(fs.readFileSync(p, 'utf8'), { compilerOptions: { module: ts.ModuleKind.CommonJS, esModuleInterop: true, resolveJsonModule: true, target: ts.ScriptTarget.ES2023 } }).outputText
const m = new Module(p, module); m.filename = p; m.paths = module.paths; m._compile(code, p)
const t = m.exports.englishText
const romanian = /[ăâîșțĂÂÎȘȚşţ]|\b(?:din|dosarul|dosar|lipsește|lipsesc|peste|cerut|pentru|trimis|sunt|doar|verificare|verific|nume|salariu|documentul|documente|nou|gata|și|sau|pe|la|cu|de|un|o|nu|în|care|fără|este|e|ale|al|lui|ei|zile|luna|cont|creditul|sold|adresa|imobil\w*|valori|nicio|potrivir\w*|existente|citire|cereri|pregătite|[a-z]+(?:ului|ilor|area|erea|irea|ește|ează))\b/i
const { names, strings } = JSON.parse(fs.readFileSync(path.join(__dirname, 'server-text.json'), 'utf8'))
// generated people, places and employers keep their Romanian spelling; so do identifiers and bank names
const keep = new RegExp(`(?<![\\p{L}])(?:${names.map(n => n.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})(?![\\p{L}])|\\b(?:RON|CNP|CUI|IBAN|ANAF|BNR|SRL|SA|S\\.A\\.|IFN|XTST)\\b|\\S+\\.pdf\\b`, 'gu')
// postal addresses are quoted from the documents and stay as printed; "e.g." is English
const address = /(?:Str|Bd|Calea)\.?\s[^()\n;]*?jud\.\s[\p{L}-]+|\be\.g\.|“[^”]*”/gu   // also text quoted from a document
const left = strings.map(s => [s, t(s)]).filter(([, e]) => romanian.test(e.replace(address, '').replace(keep, '')))
if (process.argv.includes('--list')) for (const [s, e] of left) console.log(`${s}\n  -> ${e}`)
console.log(`${strings.length - left.length} of ${strings.length} server strings read as English`)
process.exit(left.length ? 1 : 0)
