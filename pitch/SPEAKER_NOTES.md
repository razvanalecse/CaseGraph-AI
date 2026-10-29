# CaseGraph AI — Pitch · speaker notes

## 1. CaseGraph AI

Good afternoon, we are team Profit of the Prompt, and our project is CaseGraph AI. We built a team of AI agents that checks a loan file in a few seconds. The agents read the client’s documents, apply the bank’s rules, explain every difference and ask the client only for what is really missing. Our principle has three parts: the AI proposes, the code verifies, and the analyst decides. All the data in the demo is synthetic.

## 2. Analysts spend their day copying and comparing documents

The problem: a loan file holds five or more documents for every person: ID, employer certificate, payslips, bank statement, contracts. They all have to tell the same story. When the certificate says 8,500 and the statement shows 5,200, the analyst has to find out whether it is fraud or just a salary paid in two instalments. Today the data is typed in by hand, every difference is checked manually, the client gets several emails, and an edited document is caught only by luck.

## 3. From a pile of PDFs to a decision-ready file

Our solution turns a pile of PDFs into a file that is ready for a decision. The documents come in scanned or digital, even by email. The app picks the rules for the product, the stage and every person in the file, and every rule cites its public source. The agents read, compare, investigate the differences and check that the documents are authentic. In the end the file gets one of three routes: no open issues, request documents, or human review, always with the evidence attached. Nothing approves or rejects credit automatically.

## 4. Minutes of manual work, done in seconds

This is the main gain: speed. One file means about 13 minutes of repetitive manual work, by our step-by-step estimate: open and sort the documents, copy the data, compare the income, find the salary in the statement, check debts, sanctions and the employer, write the request to the client. The agents do all of these steps in about two seconds, each with its evidence. The analyst sees only what is still open. The manual estimate can be adjusted in the app, on the Manual vs. agents page, where you can also watch the race live.

## 5. Each agent has one job, a coordinator runs the case

The agent team. The coordinator runs the file: after each result it decides the next step and says why. The document reader extracts every field and remembers where on the page it came from. The investigator looks for the explanation of a difference, for example a salary in instalments or gross versus net. The critic rejects any explanation the documents do not prove. The report writer writes the summary for the analyst, with the source of every claim. The agents use safe tools: identity matching, cross-document checks, bank statement analysis, debt-to-income within the BNR limits, the EU sanctions list and the ANAF employer check.

## 6. The agents are free to decide, never free to invent

How we keep the AI honest: the agents are free to decide, but not to invent. Every step cites the facts it relies on, and the code checks them; a false claim blocks the step. A tool runs only when its inputs exist, and the file cannot be closed before the required checks. You can see all of it in the Arena: the file moves from agent to agent and the checklist ticks live. The same agent runs on three engines: Claude, for strong reasoning, with a budget cap; a free local model through Ollama, running inside the bank; and rules only, instant, also used when the AI is down. On all three, the final route was the same.

## 7. The checklist adapts to the product and the people

Validation against requirements. The document list adapts to the product and to the people. For a personal loan we check identity, the employer, the declared salary against the payslip and against what reaches the account, and debt-to-income within the BNR limits. For refinancing we group every loan by contract: balance, IBAN, and how old the balance letter is. For a mortgage we compare the property documents field by field: cadastral number, address, owner. For co-borrowers, documents are attributed by personal ID number, and each person is asked only for their own. Every requirement has one of five statuses and cites its source.

## 8. A page for every person in the process

The app has a page for every person in the process. The client sees what is still needed, uploads documents, follows the stage of the file and asks the assistant. The operator gets the files with a proposed route, sees the findings and the evidence, runs the agents and sends the request to the client. The supervisor assigns the work queue and follows monitoring, the audit trail and the daily report. The admin manages users, the AI budget cap, API keys and webhooks to the bank’s systems. Every page also works on a phone.

## 9. One entrance for everyone

The sign-in page. One entrance for the bank’s staff and for clients. After signing in, each person sees only what their role allows: client, operator, supervisor or admin. Every sign-in goes into the audit trail.

## 10. The client always knows where the file stands

The client portal. In four simple steps the client sees where the file stands, what is still to send and which documents were already accepted. There is a history of everything that happened and an assistant for questions. Here, after a single uploaded document, two open questions went down to zero.

## 11. The analyst starts the day with the work already sorted

The operator’s page. The analyst starts the day with the work already sorted: the next recommended file, with the reason and the deadline; the documents just received from clients; and how much the agents have already done: fields read, requests drafted automatically.

## 12. Every case explained in one sentence, with the evidence

A file opened by the operator. The app says in one sentence what it found: the salary was raised by 25% over a white box, and the original amount underneath, 9,126, was recovered. The next step is spelled out, and the evidence dossier is one click away.

## 13. The supervisor sees the whole team at a glance

The supervisor’s page. The whole team at a glance: how many files each analyst has and who is falling behind; files by status: overdue, unassigned, in progress, awaiting the client. A file can be dragged onto an analyst, or the queue assigned automatically. The supervisor also has the audit trail, monitoring and the AI Act pack.

## 14. The bank changes the rules without changing the code

The admin’s page. The bank changes the rules without changing the code: tolerances, the maximum age of documents and the deadlines apply immediately. Here is also the cost cap for the paid AI, plus users, API keys and webhooks to the bank’s systems.

## 15. One request, one upload, the file re-checks itself

The client round trip. The planner picks the document that clears the most questions and writes one request the client can understand, per person and per loan. The client uploads the document in the portal, with no internal codes, and the assistant answers questions like “how long will it take?” or “what is missing?”. The new document is analysed at once, and the history shows which document settled each check. In the Live Room demo you see the analyst and the client side by side: after a single document, the file goes from two open questions to zero.

## 16. It catches fraud, and it doesn’t cry wolf

Exceptions and anomalies. PDF forensics finds white boxes, overlaid text and foreign fonts, and recovers the original amount hidden underneath. Legitimate differences, such as a salary in two instalments, gross on the certificate, a bonus month or foreign currency, are tested numerically before any alarm. The app also looks for links across the whole portfolio: the same account or the same payslip used by several applicants, plus the EU sanctions list. And it holds up when something goes wrong: a damaged file, a registry that is down, the AI down, hidden instructions in a PDF. All six situations run live in the app.

## 17. Built for a bank’s rules, not around them

Trust and compliance. The evidence dossier links every figure to the crop of the original page, and a document changed after the analysis is refused. Data is anonymised before anything else, original documents never reach an external AI, and everything can run inside the bank. The analyst decides every file, in line with GDPR article 22; there is a tamper-evident audit trail and an AI Act readiness pack generated from the live system.

## 18. More than a checker: a full working back office

What we built beyond the brief. The Agent Arena, where you watch the file move from agent to agent with the checklist ticking live. The Live Room, with the analyst and the client side by side. The same agents on a free local AI model through Ollama. “Ask the portfolio”: plain-language questions about all the files. Automations: emails with documents land in the right file by themselves, stale files are re-checked, and the manager gets a daily report. A live race of manual work against the agents, with a savings calculator. Six unexpected situations that run live. The AI Act pack and the model card. And it all works on a phone.

## 19. Measured on cases it never saw, and on real documents

Everything is tested, not promised. 179 of 179 edited documents caught, with zero false alarms on clean files. 91% of fields read correctly on real public financial reports we never saw during development. And the same final route on Claude, on three local models and on the rules. One command, make verify, re-runs all the tests and benchmarks and checks every number, with no API key. We also state the limit: most test cases are synthetic.

## 20. Faster files, fewer round trips, almost no cost

What the bank gains. Analysts judge the exceptions instead of copying data, with the same rules every time. Clients get one clear request, a portal and an assistant, and an answer sooner. The cost is about three cents per file with Claude, and zero on a local model or on the rules. Adoption takes three steps: install inside the bank with Docker, connect to the existing systems through the API and webhooks, then a shadow pilot running alongside the current process.

## 21. Ready to run in a bank, and cheap to keep running

How feasible and sustainable it is. Feasible today: we use a standard stack, Python, FastAPI and React, delivered as a single Docker image that runs inside the bank. It runs on a laptop; the rules need no GPU. It connects through an API and signed webhooks. And it is adopted gradually: a shadow pilot first, with the analyst in charge. Sustainable over time: the rules and limits, such as the BNR ones, live in one configuration file, each with its source, so a regulation change does not mean new code. We do not depend on a single AI vendor. We train no models, so there is nothing to retrain. The cost has a hard cap and is zero locally. And make verify and CI catch regressions before release; it has already caught a real one, in salaries paid in euro.

## 22. Seconds, not minutes. Proof, not guesses.

In short: seconds, not minutes; proof, not guesses. The next step we propose is a shadow pilot on the bank’s anonymised files, measuring accuracy, false alarms and handling time. Now let us show you the app live. Thank you.
