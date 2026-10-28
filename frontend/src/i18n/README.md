# English interface

The UI is English by default (`index.html` sets `lang="en"`). The central
`en.json` catalogue contains interface labels, help, errors, agent descriptions,
requirements and known server-generated text fragments.

Both Vite and TypeScript use this directory as their JSX import source. The
production and development JSX runtimes delegate to React's own runtimes after
localising presentation children and accessibility/display props. This also
covers messages delivered by the existing Romanian API and SSE streams without
rewriting stored cases or changing domain identifiers.

`translate.ts` uses exact matches first, then a longest-phrase trie. Whitespace,
interpolated identifiers and numeric values are preserved. Results are cached,
and already translated phrases are not translated a second time.
Complete catalogue templates also match interpolated server messages, including
document-expiry reminders and requests for a specified statement period.

Chart data labels are translated before tick truncation. Series keep their
original data keys and receive English display names for legends and tooltips.
Suggested client-request drafts use the existing English action text. Search
matches both original and English case descriptions and page labels.

Do not translate form values, option values, IDs, filenames, URLs or handlers.
Wrap verbatim source text in an element with `data-original`; code blocks and
original PDF images are also excluded. Source documents and server-generated
PDF/Markdown exports retain their original language. New free-text document
content is not machine translated.

`portfolioQuery` adapts supported English question vocabulary to the existing
Romanian query parser. Example questions work in either language; this is a
bounded deterministic adapter, not unrestricted natural-language understanding.
The client assistant has a corresponding adapter for its supported English
document, status, timing, privacy and analyst-contact questions.

Validation:

```sh
npm run check:english
npm run build
```

To extend coverage, add complete source/English pairs to `en.json`, preferring
whole sentences over isolated words. No external translation service is used.
`check:english` checks all frontend TS/TSX modules for untranslated Romanian copy
and exercises all-role regressions, interpolated reminders, client intents,
chart labels and preservation of original input values and evidence.
