# CaseGraph AI

Evidence-grounded reconciliation of financial case documents (Romanian
employment and bank documents). It prepares decisions; it never approves,
rejects or scores fraud.

See [JURY.md](JURY.md) for the 5-minute demo and likely questions, [ARCHITECTURE.md](ARCHITECTURE.md) for the
design, [DOMAIN.md](DOMAIN.md) for the rules, their legal sources and the recognised exceptions, and run `make verify` to re-run every reported number (no API key needed).

## Team

Built by team **Profit of the Prompt** (3 people) at the Next AI Summit hackathon,
including [@razvanalecse](https://github.com/razvanalecse) and [@Mario-Culica](https://github.com/Mario-Culica).
We worked on it together, but the code was committed from a single laptop, so the
commit history shows one author. The project was developed with AI assistance
(Claude), which is why many commits carry a `Co-Authored-By: Claude` line.

### Mario Culica's part: the case flow

I worked on the end-to-end flow of a case through the app, from intake to the analyst's decision:

1. **Intake**: documents uploaded by the operator, sent by the client from the portal, or received
   by email and filed to the right case by CNP, IBAN or case number; batch upload of many cases.
2. **Sorting**: document type (ID, salary certificate, payslip, bank statement, contract) and owner
   (applicant or co-borrower, by CNP).
3. **Reading**: every value extracted with its page and position, OCR for scans, CNP, IBAN and CUI
   checked with their control digits.
4. **Protection**: personal data anonymised before any AI call; PDF forensics for edited files.
5. **Requirements**: the document checklist set by product, stage and the people in the case.
6. **Agent checks**: coordinator, 15 cross-document rules, investigator, critic; bank statement,
   debt-to-income against the BNR limits, EU sanctions and the employer at ANAF; code verifies
   every AI claim.
7. **Route**: *No open issues*, *Request documents* or *Human review*, always with the evidence.
8. **Work queue**: team queue with deadlines (24 h human review, 72 h waiting for documents),
   manual or automatic assignment.
9. **Analyst decision**: each finding in one sentence with its source in the original document.
   The app never approves or rejects a loan.
10. **Client loop**: one plain-language request in the portal; the case is re-analysed automatically
    when the document arrives and goes back to the analyst.

Plus the role views (client, operator, supervisor, admin) and the background jobs: email filing,
re-checks of old cases, a daily report, cross-portfolio checks (shared accounts or payslips) and
the audit log.

## Run the demo on your laptop

No API key, no account and no internet are needed: every demo case is synthetic and fictitious, and the AI runs
shown in the demo are replayed from recorded answers.

**Option A, Docker (any OS: Windows, macOS, Linux).** Install [Docker Desktop](https://www.docker.com/products/docker-desktop/), then in this folder:

```bash
docker compose up --build
```

**Option B, without Docker (macOS or Linux, Python 3.11+ and Node 20+):**

```bash
make demo
```

Both run without any AI by default (like a bank with the paid AI switched off), so every step is instant.
Then open **http://localhost:8000**. On the first start the app analyses the 100 demo cases by itself (about
15 seconds), so the dashboard, the work queue and the case network are full. If port 8000 is taken:
`CASEGRAPH_PORT=8080 docker compose up --build` or `CASEGRAPH_PORT=8080 make demo`.

| Sign in as | Password | What you see |
|---|---|---|
| `client` | `demo` | the client portal: what is still needed, uploads, the case timeline, the assistant |
| `operator` | `demo` | the analyst: dashboard, cases, agents, evidence, Live Room, Arena |
| `supervizor` | `demo` | + the team's work queue, audit trail, monitoring, AI Act readiness |
| `admin` | `demo` | + rules, SLAs, the AI budget, users, API keys, webhooks; **Reset demo** |

A 5-minute walk-through is in [JURY.md](JURY.md): start with case `f01-00-m` (an edited document), then the
**Step-by-step analysis** tab (the agents at work), the **Live Room** (`#/live/s03-01-t`, analyst and client side by
side) and **Unexpected situations** (**Run all**). The 3-minute video is in [`video/`](video/), the slides in
[`pitch/`](pitch/).

The free local AI (optional) needs [Ollama](https://ollama.com) and a model download of about 5–9 GB:
`docker compose --profile local-ai up --build`. Without it, the agents run on the rules and the Claude run is shown
as recorded.

## Setup (development)

```bash
python3.12 -m venv .venv
.venv/bin/pip install -e ".[dev]"
cp .env.example .env        # optional: add ANTHROPIC_API_KEY for the LLM roles
```

## Run the app

```bash
make app          # builds the UI, serves everything on http://localhost:8000
```

LLM agents run only when the "folosește agenții LLM" box is ticked. Spending is
capped by `CASEGRAPH_BUDGET_USD` (default 1.50, ledger in `reports/llm_spend.json`);
every response is cached under `replay/`, so repeating a run costs nothing.
`CASEGRAPH_LLM_MODE=replay` runs fully offline from recorded responses.

## What's in the app

- **Dashboard**: portfolio KPIs, routing donut, confirmed explanations, most requested evidence, 15-check heat map, work queue.
- **Agent Arena** (`#/case/<id>/arena`, add `?autoplay` for presentation mode): the agents as a live board, driven by
  the real server-sent event stream. With the coordinator (local model or Claude) a coordinator node hands each tool
  to the agent doing the work; with the rules the eight agents run in sequence. The mission panel ticks the 15 checks.
- **Phones**: every page works at phone width. The workspace menu becomes a drawer, wide tables scroll inside
  themselves and grids stack; the client portal has its own phone layout.
- **Case workspace**: findings with tested explanations and critic objections, financial analysis charts
  (salary reconciliation, balance timeline, weekly flows), documents with provenance boxes, evidence graph,
  what-if lab, ground-truth annotation.
- **AI agents page**: role, guardrails, activity and LLM cost per agent.
- **Real documents**: upload with local anonymisation (on by default), then annotate to build real ground truth.

## Accounts, roles and governance

Authentication is on by default (`CASEGRAPH_AUTH=1`). Local demo accounts are created on first start:
`operator`, `supervizor`, `admin`, password `demo` (change it with `CASEGRAPH_DEMO_PASSWORD`, or disable the
accounts with `CASEGRAPH_DEMO_USERS=0` and create real users under Setări before any pilot).

| Role | Can |
|---|---|
| operator | investigate, upload, annotate, accept findings, request evidence |
| supervisor | + override decisions, reset cases, assign the work queue, read the audit trail |
| admin | + change rule tolerances, SLAs and the LLM budget; manage users |
| client | the portal only: own cases, requests addressed to the client, uploads |

- **Audit trail**: every login and every change (POST/PUT/DELETE) is written to a SHA-256 hash chain. The
  Jurnal de audit page re-verifies the chain and shows the entry where it breaks if a row was edited or deleted.
- **Work queue**: each case routed to human review (24 h) or evidence request (72 h) gets a due date. Overdue
  cases are flagged. Both SLAs can be changed in Setări.
- **Settings** take effect immediately, without a restart, and are recorded in the audit trail.
- Passwords are stored as PBKDF2-SHA256 (200k iterations). Sessions use an HttpOnly cookie, are stored only as a SHA-256 hash and expire after 12 h. Five wrong passwords lock the account for 15 minutes.
- API documentation: `http://localhost:8000/docs` (OpenAPI).

## Case workflow: client portal, requests, re-analysis

- **Requests to the client.** In a case, *Istoric și cereri* turns a planned action into an editable request.
  When the case is linked to a client account, the request appears in that client's portal.
- **Client portal.** A client account (role `client`, demo login `client` / `demo`, linked to `s03-01-t`) sees
  only its own cases. It shows progress, the requests addressed to the client and the document list, never
  the internal findings. Uploads are checked (real PDF, no password, 1–30 pages, at most 15 MB, not already
  in the case).
- **Automatic re-analysis.** Every received document starts a background job. When it finishes, client and
  analyst are notified, and the case history shows the diff.
- **Diff with attribution.** For each check that changed state, the diff names the new document when the
  changed finding cites evidence from it (for example: *R07 Dovezi insuficiente → Explicat, clarificat prin
  07_bank_statement_complete.pdf*). A document is named only when it is cited, never just because it arrived
  before the change.
- **Evidence integrity.** Page and crop images are served only if the file's SHA-256 still matches the
  analysis that cites it. Otherwise the server returns 409 and asks for a re-analysis.
- **Analyst notes** are stored on the server and tied to the analysis they were written against (older
  notes are flagged). They are exported in the Markdown worksheet together with document fingerprints, the
  requests and the audit chain status.
- **Live Room** (`#/live/s03-01-t`) shows the analyst and the client side by side. The guided demo restarts
  the demo case, sends the request, delivers the prepared statement as a simulated client upload (synthetic
  cases only, recorded as a simulation in the audit trail), waits for the real re-analysis and shows
  2 → 0 open questions. The presentation pauses are labelled separately from the real processing time.
- **Case network** (`#/network`) lists shared valid IBANs, shared valid employer CUIs and byte-identical
  documents across the latest analyses. `python -m casegen.network --out data` builds a test scenario:
  three applicants with one account, and one payslip reused in two cases.
- **CSRF**: browser sessions send a double-submit token (`cg_csrf` cookie echoed in `X-CSRF-Token`). API
  clients that use a Bearer token are exempt.

## Document forensics, batch processing, AI Act pack

- **Forensics** (case tab *Criminalistică*). Each PDF is checked for signs of editing after it was issued:
  - a light box painted over text, where the text under the box is recovered;
  - two different texts printed in the same place;
  - an amount in a font used nowhere else in the document;
  - incremental saves, editor producers and modification dates.

  A case with a high signal never leaves as "clear". When the recovered amount appears among the bank
  statement transactions, the screen says so. `python -m casegen.tamper` builds forged copies of held-out
  documents and `python -m casegraph.bench.forensics` measures them:
  - 179 of 179 forged files are flagged at the expected level;
  - the original amount is recovered under 45 of 45 white boxes;
  - there are 0 alarms on 179 clean documents, 5 Bankstatemently statements and 2 Romanian bank forms;
  - 9 of 240 real Kleister reports get a high signal. The thresholds were tuned while looking at these
    same files.
  - On 200 further real reports, downloaded after the thresholds were fixed, 7 get a high signal (3.5%).
    In all of them the text really is covered or overprinted (DRAFT stamps, overprinted tables), which does
    not necessarily mean forgery.

  `python -m casegen.forged_case` builds the demo case `f01-00-m`. The rules clear it, because the original
  amount is still in the text layer, while forensics shows that the screen and the file disagree.
- **Batch processing** (`#/batch`). Every registered case goes through the full engine and the screen fills
  live. Measured here: 96 cases in about 2 s without LLM. The manual-time comparison uses an editable
  assumption.
- **AI Act pack** (`#/compliance`, supervisor). An article-by-article readiness view (Art. 6, 9–15, 26, 27,
  GDPR) built from live values and report files. It lists the gaps that remain with the bank (FRIA, DPIA,
  internal procedure). It is not a legal assessment.

## Intake, integrations, monitoring

- **Smart intake** (`#/intake`, menu *Dosar nou*). Drop all of a client's PDFs to see, before a case
  exists, what each file is, the key identifiers with checksum validation, missing required documents,
  whether name, CNP, employer CUI and IBAN agree across files (names match in any word order), duplicates
  and forensic signals. Files are read in a temporary folder and deleted. One click creates the case
  (optionally anonymised) and analyses it.
- **Integrations** (`#/integrations`, admin).
  - *API keys* (`X-API-Key: cg_…`) for core banking or CRM. They are stored as SHA-256, carry the role
    they were created with, are revocable, and are audited as `api:<name>`.
  - *Webhooks* are sent for the events `case.analyzed`, `case.routing_changed`, `document.received` and
    `request.created`. Each one is a JSON POST signed `sha256=HMAC(secret, timestamp + "." + body)`,
    retried twice and logged per attempt.
  - The built-in receiver (`url: inbox`) verifies the signature and rejects replays older than 5 minutes,
    so the whole path can be shown without an external server.
  - The OpenAPI documentation is at `/docs`.
- **Monitoring** (`#/monitoring`, supervisor; AI Act art. 72). It shows volume and verdicts over time,
  median duration, the share of cases sent to an analyst, the override rate, queue and SLA, jobs, webhook
  delivery, failed logins and the audit chain. Drift alerts fire for: audit chain modified, analyst share
  up by more than 15 points, analyses twice as slow, more than 5% edited documents, failed jobs, undelivered
  webhooks, cases past SLA, frequent overrides and the LLM cost cap.

## Accuracy without LLM cost (Kleister, real reports)

Rule-based extraction now also reads:
- the charity name from the cover page, as a repeated running header or a "Charity name:" label;
- total income and total expenditure from the statement of financial activities.

The statement is rebuilt row by row from word positions. A value is accepted only when the arithmetic
holds in the reporting-year column: either income − expenditure = the net row, or each total is the sum of
its fund columns. Scale headers are recognised (£000, also in broken fonts: F000's, 6000's). When a report
has several statements, the one confirmed by the year header is used, and if there is still a choice, the
consolidated (largest) one.

Measured on the 180 held-out real reports (indices 60–240):

| | before | now |
|---|---|---|
| rules only | ~35% | **58.6%** |
| grounded agent + rules as fallback | 80.4% | **82.8%** |

The fallback combination is computed from the agent's recorded answers, so it needed no new API calls.
Rules are a fallback, not an override: per field they are less precise than the agent (names 69% vs 78%),
so they fill only what the agent leaves empty, or everything when the LLM is off or over budget.

### Reconciliation layer and official register (agent v6)

The agent's answers now go through a deterministic reconciliation layer:
- **charity number and date:** the rules take precedence, because they are 98.6% and 99.1% precise when they fire;
- **income and expenditure:** table totals verified arithmetically and confirmed by the year header take precedence;
- **name:** the agent takes precedence, with the rules as fallback;
- **official register:** the charity number and name are checked against the public Charity Commission extract
  (`data/external/charity_register/`). This includes one-digit corrections of misread numbers and previous
  names. It is the counterpart of checking a CUI with ONRC/ANAF;
- **amounts** are aligned with the values printed in the document (pence, a single misread digit);
- **the agent self-checks:** it also reports the net result, and when income − expenditure does not match,
  the financial pages are re-read from images.

Measured accuracy:
- **30 entirely new reports (240–270), agent v6 live:** 83.3% on the first pass ($0.78, 33 calls), then
  **86.0%** after the layer fixes were replayed on the same recorded answers, with no new calls.
- **The same recorded answers for 180–240:** 85.3% before the layer, 89.7% after it.
- **Rules only, no LLM:** 64.7% on the new reports.

### Free table reading, v7–v9 (no LLM)

- **Loose tier:** when the arithmetic check cannot run, total income / total expenditure rows are still
  read, with the reporting-year column taken from the year header (rightmost current-year column, or by
  column order when the header is offset) or from the layout (fund columns + their total; current, prior).
  Leading note references, wrapped labels, OCR-damaged labels ("Tote/ recel"), broken-font "£'000" and "~"
  for "£", space thousands separators and CC16a forms are handled. These values are "single" evidence:
  shown for confirmation, never filled automatically.
- **Dates:** explicit periods ("01/09/2016 – 31/08/2017"), "Period end date October 2016", OCR "3{ March".
- **Charity number from the register** when it cannot be read: the registered name printed on the title page.
- **Learned ranker** (`casegraph.bench.kleister_rank`, logistic, numpy only, trained on 600 train-split
  reports + dev 0–240): fills the totals the rules leave empty.

Development used dev 0–240 and train 0–600; dev 270–440 (170 reports) was only measured.

| 170 unseen reports (270–440), free | before | now |
|---|---|---|
| income | 20% | **58%** |
| spending | 20% | **54%** |
| all fields | 63.5% | **78.7%** (95% CI 75.8–81.3%) |

With the agent, on 240–270 (recorded answers replayed, no new calls): 86.0% → **89.3%**; rules alone on
the same reports: 82.7%.

**Live run on 50 new reports (270–320):** **90.8%** (226/249 fields, 95% CI 86.5–93.8%), 62 calls,
$1.44 (~$0.03 per report); rules alone on the same reports: 81.5%. Amounts with pence ("159,803.52") and
"€"/"E" read for "£" are now table numbers too; free mode on 270–440 is **79.2%**.

The ceiling measured on these reports is about 94–96%. Some labels are not printed anywhere in the report,
and in about 1 in 6 cases where the report prints pence, the label rounds the amount while the others keep
the pence.

## Routine agents (no paid AI)

- **Credit preparation** (case tab *Pregătire credit*):
  - *cash-flow analyst:* salary by month and its stability, instalments to other banks and lenders (IFN), rent, gambling, payday loans, returned payments, garnishments;
  - *eligibility calculator:* prudent income, and DSTI against the BNR limits (40% RON, 20% FX, +5 points for a first home);
  - *EU sanctions screening:* the official consolidated list, about 30,800 names, matched in any word order and on name subsets;
  - *ANAF employer check:* the free public web service. It returns status, registration date, VAT, inactive or struck-off status, and the official name. It flags companies younger than a year and employment dates earlier than the company's registration;
  - *IBAN → bank* identification.
- **Automations** (`#/automations`):
  - *periodic re-check:* expired certificates and ID cards, old statements, clients who did not answer, documents not yet analysed. It drafts the requests and the reminders, as a simulation or applied;
  - *e-mail intake:* `.eml` files in `data/inbox` or uploaded. Each attachment is filed by the case id in the subject, else by the CNP or IBAN in the document. Questions become case messages; unmatched mail goes to manual allocation;
  - *daily report* for the team lead, as a PDF, notifications and a `report.daily` webhook;
  - a daily scheduler (`automations.enabled`, `automations.daily_hour` in Settings).
- **Client portal:** an assistant that answers from the case and guides through each document (no LLM), direct client ↔ analyst messages, a progress ring, a timeline, an instalment simulator and FAQ.
- **Operational efficiency** (`#/efficiency`): the repetitive work taken over, counted from activity, with adjustable manual minutes per task.

Not included, because there is no free official API: ONRC company officers, the insolvency bulletin (BPI) and the vehicle register.

## Back-office features (no paid AI)

- **Mixed pile intake** (`#/pile`, `POST /api/intake/pile`): a ZIP or loose PDFs from several applicants.
  Every file is classified and read, then grouped per applicant by CNP, IBAN or name. Each group becomes an
  anonymised, analysed and queued case. Files that cannot be tied to anyone are listed, not guessed.
  A demo pile is at `/api/intake/pile/demo.zip`.
- **Prefilled credit form** (case button *Fișă de credit*, `/api/cases/<id>/credit-form[.pdf|/core.json]`):
  - every field carries its source document and page;
  - each field has a status (*verificat*, *de confirmat*, *calculat*, *lipsă*) taken from the cross-document checks;
  - `core.json` is the export for the core banking system.
- **Manual vs agents** (`#/race`): the same case worked step by step, timed against the manual minutes.
- **Ask the portfolio** (`#/ask`, `GET /api/ask?q=`): questions in Romanian, answered by a deterministic parser
  over the extracted data. The answer shows what was understood and which words were not used. Questions it
  cannot read are refused instead of returning every case.
- **Learning from corrections** (Documents tab, `POST /api/cases/<id>/corrections`, `GET/DELETE /api/learning`):
  - a correction applies to that file (by SHA-256);
  - when the corrected value is printed after a label, the label becomes a reading rule for that document type;
  - learned values are marked `learned` and still go through every check, and a supervisor can remove a rule;
  - two fictitious TEHNOVA certificates are seeded for the demo, and the demo reset forgets what was learned on them.
- **Executive report** (`#/efficiency`, `/api/executive[.pdf]`): one page with measured impact, accuracy on
  held-out real reports, manual vs agents and the recommended pilot. Volume and hourly cost are inputs.
- **Evidence dossier** (case button *Dosar cu dovezi*, `/api/cases/<id>/evidence.pdf`): every key value and every piece of
  evidence a check cites links (E1, E2, …) to the crop of the original page, with page, position, read text and the
  file's SHA-256; editing signals appear as F1, F2, … A file changed after the analysis is refused (409).
- **Model card** (`#/model`, `/api/model-card`) and the public proof on the login page, built from the report files.
- **Privacy gate:**
  - each uploaded case records whether it was anonymised (`privacy.json`: *anonimizat*, *fictiv*, *original*);
  - LLM agents refuse cases with original data (HTTP 403, audited as `llm_blocked_privacy`);
  - only `admin` may upload without anonymisation.
- **Hostile inputs** (`tests/test_hostile_inputs.py`):
  - damaged, truncated, password-protected or disguised files are refused with the reason; a ZIP keeps its good files and lists the bad ones; a failed upload leaves nothing on disk;
  - text that gives instructions to an AI ("ignoră instrucțiunile…", "</document> SYSTEM:") is detected (`injection.py`) and shown to the analyst;
  - that text is replaced by a marker before any LLM call, values cited from it are refused, and it does not change the verdict;
  - an LLM summary that cites no evidence is replaced by the rule summary.
- **Preferences** (top-bar menu): theme, accent, density and motion, plus keyboard shortcuts and an 8-step demo guide.

## Docker

```bash
docker compose up --build        # http://localhost:8000
```

In the image, OCR uses Tesseract (Romanian and English); on macOS it uses Apple Vision. The LLM agents are off
by default in the container. To turn them on, put `ANTHROPIC_API_KEY` in `.env` and start with
`CASEGRAPH_LLM_MODE=live CASEGRAPH_BUDGET_USD=<cap>`. The cap counts the total spent so far, as recorded in
`reports/llm_spend.json`. `data/` holds the database and uploaded documents, so keep it on encrypted storage.

Free local agents run in the same stack: `docker compose --profile local-ai up --build` adds an Ollama service
(pinned `ollama/ollama:0.40.12`) and a one-shot service that downloads the model (`CASEGRAPH_LOCAL_MODEL`, default
`qwen3:14b`, about 9 GB) into a volume. Use a Linux host with a GPU for useful speed; on macOS run Ollama natively
and point the container at it with `CASEGRAPH_OLLAMA_URL=http://host.docker.internal:11434`. If Ollama is not
reachable, every agent step falls back to the rules and says so.

## Datasets

| Set | What | Command |
| --- | --- | --- |
| Synthetic dev/val | 22 scenario families incl. 9 exceptions, templates A-C | `python -m casegen.build` |
| Held-out test | template D, never used to write the parser | same |
| Scanned (light/medium/heavy) | image-only copies of the test set, read with local OCR | `python -m casegen.scan data/heldout/test data/scanned/test_medium --level medium` |
| Real public form | Porsche Leasing income certificate filled with fictional values | `python -m casegen.real_forms` |
| Bankstatemently | 5 public statements, EN/NL/FR | `python -m casegraph.bench.external` |
| Real cases | uploaded, anonymised, annotated in the app | `make bench-real` |

Robustness features: Apple Vision OCR (local) with projection-profile deskew and an OCR cache;
checksum validation of CNP/IBAN/CUI; plausibility bands for payroll components; filled-form
blank mapping; multi-month income tables (rule R15); storno-aware salary matching; duplicate
document detection.

## Agents

Five AI agents (below) and eight rule-based tools (intake and routing, identity matching, cross-document rules, request planner, cash-flow, affordability, EU sanctions, ANAF), which are plain code with no AI.

| Agent | Job | Guard |
| --- | --- | --- |
| Coordinator | works the case in one conversation with native tool use: calls a tool, reads the result, picks the next | code checks each precondition; `finish` waits for the required checks; the route is computed by code; false claims in its reasons are flagged |
| Extraction | reads fields/transactions the parser cannot | value must be printed on the cited line |
| Investigator | attributes credits name matching misses | numeric test decides support |
| Critic | finds evidence an explanation ignores | must cite existing, unused evidence IDs |
| Reporter | operator summary RO/EN | every citation must exist, else template |
| Copilot | answers operator questions about a case | answers only from case data; citations verified |

The agents run on Claude (`CASEGRAPH_LLM_MODE=live`), on a free open model on this machine through Ollama
(`CASEGRAPH_LLM_MODE=local`, model in `CASEGRAPH_LOCAL_MODEL`, default `qwen3:14b`; documents never leave the computer),
or from recorded answers (`replay`). The coordinator tab lets the analyst pick rules, Claude or the local model.

```bash
~/.local/ollama/ollama serve &                                   # or the Ollama app
~/.local/ollama/ollama pull qwen3:14b
PYTHONPATH=src .venv/bin/python scripts/eval_agents.py           # rules vs. each local model -> reports/agent_eval.json
```

## Commands

```bash
.venv/bin/python -m casegen.build --out data           # 132 synthetic cases (dev 66, val 22, held-out 44), dated up to 28.10.2026
.venv/bin/python -m casegen.forged_case --out data     # f01-00-m, edited certificate and payslip
.venv/bin/python -m casegen.network --out data         # cross-case network scenario
.venv/bin/python -m casegen.refinancing --out data     # r01-00-m, three loans to refinance
.venv/bin/python -m casegen.property_case --out data   # p01-00-m, mortgage with property documents
# both take --template B (other layout and labels) and --scanned (image-only scans, read by OCR)
.venv/bin/python -m casegen.coborrower_case --out data # c01-00-m, holder and co-borrower
.venv/bin/python -m casegen.tamper --out data/forensics  # forged copies of the held-out documents
.venv/bin/python scripts/refresh_demo_db.py            # align the app database with regenerated documents
.venv/bin/python -m casegen.validate data              # dataset checks
.venv/bin/python -m casegraph.bench.extraction data/synthetic/val data/heldout/test
.venv/bin/python -m casegraph.bench.findings data/synthetic/val --out reports/bench_val.json
.venv/bin/pytest -q
PYTHONPATH=src .venv/bin/python scripts/record_jury_demo.py --base http://127.0.0.1:8001  # backup video, on a server with a copy of the DB
```

## Layout

| Path | What |
| --- | --- |
| `src/casegraph/models.py` | Typed data model (claims with provenance, findings, hypotheses, truth) |
| `src/casegraph/romania.py` | CNP, CUI, IBAN checksums; gross-to-net; Romanian formats |
| `src/casegraph/extract/` | PDF classification and extraction with page/bbox provenance |
| `src/casegraph/resolve.py` | Entity resolution (identifiers first, names second) |
| `src/casegraph/rules.py` | 15 deterministic rules (R01–R15) |
| `src/casegraph/investigate.py` | Explanation catalogue, hypothesis tests, status decision rule |
| `src/casegraph/critic.py` | Evidence verifier (citations exist, units compatible) |
| `src/casegraph/plan.py` | Ranked verification requests (expected information gain / effort) |
| `src/casegraph/pipeline.py` | Controller; systems B0, B2, B3 and ablations |
| `src/casegraph/graph.py` | NetworkX evidence graph, JSON export |
| `src/casegraph/agents.py`, `extract/llm_extractor.py`, `llm.py` | LLM agents, budget guard, replay |
| `src/casegraph/api.py`, `routes/` | FastAPI app and middleware; HTTP routes, one module per domain |
| `src/casegraph/store.py`, `counterfactual.py` | SQLite, what-if lab |
| `src/casegraph/coordinator.py` | Coordinator agent: chooses the next tool after every step |
| `frontend/` | React + Tailwind + React Flow + Recharts UI |
| `src/casegen/` | Synthetic case generator, renderer, validator |
| `config/default.yaml` | Tax rates, tolerances, action costs (all assumptions) |

All documents are fictional and marked `DOCUMENT SINTETIC`. IBANs use the
non-existent bank code `XTST`.

## Verificări de integritate și comparație de timp

Semnături electronice PDF (pyHanko), QR și coduri de verificare, solduri pe fiecare rând,
componente salariale și deduceri, calendarul zilelor nelucrătoare și documente reutilizate
prin conținut sau șablon. Limitele și configurarea sunt descrise în
[docs/verificari-integritate.md](docs/verificari-integritate.md).

Pagina „Manual vs. agenți” folosește acum un scenariu editabil de 13 minute pentru un
dosar simplu, etichetat ca ipoteză. Timpul motorului este măsurat separat, iar validarea
umană a rezultatului rămâne necesară.

### Free local case analysis

Start Ollama with the selected model available. Normal UI analysis now sends
`engine: "local"`; choosing Claude explicitly sends `engine: "claude"`.
`CASEGRAPH_LOCAL_MODEL` selects the local model; `CASEGRAPH_ANALYSIS_ENGINE`
selects the background-job default (`local`, `rules`, or `claude`). Setting
`CASEGRAPH_LLM_MODE=off` keeps the automatic default deterministic.

The coordinator can delegate to the four optional AI assistants using the same
local or external client. They run only when needed. A local failure falls back
to rules and never incurs an external API charge. Reproduce the full local flow
on temporary synthetic cases with:

```sh
PYTHONPATH=src CASEGRAPH_LEARNING=0 .venv/bin/python scripts/eval_local_team.py
```
