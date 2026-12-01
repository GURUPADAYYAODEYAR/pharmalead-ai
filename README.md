# PharmaLead AI

PharmaLead AI is a B2B sales CRM demo for the AVISHKAAR Healthcare problem statement. A lead agent qualifies new inquiries, holds suspected duplicates, processes a priority queue and assigns qualified leads to the best eligible sales rep. Managers can inspect each decision. Reps can track follow-ups and use a consent-aware copilot. This tool is not a substitute for clinical advice.

![Sales dashboard](demo/dashboard.png)

## Open on GitHub Pages

[Open the PharmaLead AI workspace](https://gurupadayyaodeyar.github.io/pharmalead-ai/). Choose the manager or representative demo. In this edition your leads and changes stay in the current browser. The demo roles illustrate the product views and do not provide production authentication. The Pages build supports intake, CSV and text document import, qualification, duplicate review, assignments, pipeline stages, alerts, tasks, consent, analytics, and a sales chatbot.

## Run locally

Requires Node.js 22+ and Python 3.12+. From the repository root:

~~~sh
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS or Linux: source .venv/bin/activate
python -m pip install -r requirements-dev.txt
npm --prefix frontend ci
npm --prefix frontend run build
python -m uvicorn pharmalead.main:app --host 127.0.0.1 --port 8000
~~~

Open [the local workspace](http://127.0.0.1:8000). Choose **Open manager demo** or **Open rep demo**. On local startup the app creates a SQLite database and seeds fictional leads. Set DATABASE_URL to PostgreSQL to use a shared database. Schema definitions live in pharmalead/store.py and the MVP initializes missing tables on startup.

## Judge walkthrough

1. Open **Lead inbox → Import leads** and download and import the sample CSV. Four fictional inquiries are evaluated, including a duplicate.
2. Open the assigned **Ambergate Hospital** lead. Inspect qualification factors, why Ananya Rao is eligible, and the agent timeline. **Stonemill Labs** shows the unassigned case.
3. Open the second Ambergate row. Merge it into the canonical record from the duplicate review. The more restrictive consent is preserved.
4. For a lead with missing qualification details, open **Decision**, complete the city, product and purchase intent, and choose **Save and rerun qualification**. The same lead is scored, checked for duplicates, and routed again. Open the original record's **Follow-up** tab. Advance the opportunity and add a due task. Open the notification bell to see agent assignment and overdue alerts.
5. Set promotional email consent to **Withdrawn** and try to generate a promotional draft in **Copilot**. The server blocks the draft.
6. Inspect **Opportunities**, **Agent activity**, representative capacity, and the public organization directory. Sign out and open the rep demo to see how the visible queue changes.

[Lead decision screenshot](demo/lead-decision.png) · [Mobile screenshot](demo/mobile.png)

## MVP deliverables

| Deliverable | Where to demonstrate it |
|---|---|
| Lead capture | New lead, CSV preview and import, and authenticated intake API for external sources |
| Lead enrichment | Document and business card import, organization profile, department, specialty and business requirement |
| Qualification | Score breakdown, configurable weights, priority queue and interaction-driven rescoring |
| Assignment | Automatic routing, candidate reasons, Coverage Simulator and the two-rep Leave Challenge |
| Opportunity management | Opportunity stages, interaction history, consent, and follow-up task controls |
| GenAI sales assistant | Sales Chatbot and the lead Copilot with summaries, briefs and Next Best Action |
| Analytics | Management analytics with territory, source and rep performance plus attention signals |
| Notifications | In-app assignment, due and overdue reminders |
| Working prototype | Fictional sample CSV, sample card and judge walkthrough |
| Technical documentation | This README, configuration examples and FastAPI OpenAPI docs |
| Public source | Public repository with frontend, backend, fixtures, model and deployment workflow |

Under **Representatives**, managers can add city coverage to a rep's primary territory. Home-city matches receive a higher territory score. Additional coverage gives the routing agent eligible backup candidates when a city’s local representatives are unavailable or at capacity.

The dashboard distinguishes win rate from lead-to-opportunity conversion. On a lead, **Interactions** updates the engagement signal, and **Copilot → Next best action** suggests a channel and due date. External channels can send records through the authenticated intake API. On FastAPI, set LEAD_INGESTION_TOKEN and submit the same lead payload to POST /api/v1/intake/webhook with an Authorization Bearer header, a source, and an external_id. Identical replays reuse the lead. Keep the token server-side in the source integration. The demo uses sample data for those sources and does not provision live CRM or marketing accounts.

## Mystery challenge

Open **Intelligence → Leave challenge** as manager. The sample defaults are Ananya Rao and Dr. Meera Nair. Choose two available representatives and click **Mark on leave and route**. The agent handles both absences together, releases their open leads, then matches high-priority leads by territory, product and available capacity. Leads without a suitable backup stay unassigned with a reason.

Use the **Demo view** selector in the header to switch between the manager and individual representative demos. The challenge results also link to the receiving rep’s demo, where their assigned leads and notifications are visible.

## Coverage simulator

In the manager workspace, open **Intelligence → Coverage simulator**. Change a rep’s availability or capacity and run the preview to see proposed owners, eligibility reasons, and the value of leads that would lose coverage. The preview uses the assignment rules and never saves changes, sends alerts, or edits rep settings.

## Sales chatbot via OpenRouter

On GitHub Pages, open **Sales chatbot** and connect your own OpenRouter key. The key is used directly with OpenRouter and kept in tab memory until refresh or sign-out. For the local FastAPI edition, set OPENROUTER_API_KEY in your .env, then start or restart the server. OPENROUTER_MODEL defaults to openrouter/free and can be set to another OpenRouter model ID. Select **Sales chatbot** in the sidebar. Chat uses a bounded conversation history and either one accessible lead or up to 20 of the highest-ranked leads you can access. It sends the necessary structured demo details to OpenRouter and uses read-only access. Promotional drafts remain in the separate consent-gated Copilot. Choose **Next best action** in a lead’s Copilot tab for an OpenRouter recommendation based on that lead, its status, consent and pending follow-up dates. The app shows a labeled template if a key is missing or the provider is unavailable.

## How it works

~~~text
Form / CSV / document → intake and enrichment → duplicate review and qualification
                                                 ↓
React workspace ← FastAPI ← PostgreSQL ← priority routing and assignment
                                  ↓
          opportunity model, consent-gated copilot, follow-up alerts
~~~

- **Qualification.** Seven configurable weighted factors produce an auditable 0–100 score. Default priority bands are High at 75+, Medium at 50–74 and Low under 50. Qualification starts at 65 by default and holds leads with missing required fields or suspected duplication. A new policy version applies to new decisions while preserving past scoring explanations.
- **Routing.** The agent sorts by priority, score, age and stable ID. It runs after capture and reroutes waiting leads when capacity is released or eligibility changes. Territory, availability and capacity are hard checks. Specialization and segment fit contribute to the match. One write transaction serializes routing, preventing two leads from consuming one remaining rep slot. The app holds suspected duplicates for review and records policy/routing decisions.
- **AI.** With an optional OpenAI or OpenRouter key, intake uses model-assisted classification against approved categories. CSV preview uses deterministic extraction to keep batch imports repeatable. It can use a bounded, read-only organization lookup before returning its findings. The model also generates scoped copilot responses. In its absence or on failure, rules-based classification and labeled templates keep the workflow usable. The model has no direct database or messaging access. A scikit-learn logistic regression estimates opportunity conversion using a seeded synthetic dataset. The Agent activity screen shows a real holdout calculation for this synthetic model. Performance on these fixtures does not establish real sales accuracy.
- **Data and privacy.** Prospects, reps, interactions, consent states and conversion outcomes are fictional. Three public organization records in demo/organizations.json support a separate read-only reference directory. Their Wikidata item URLs are recorded individually. Wikidata structured data is [CC0](https://www.wikidata.org/wiki/Wikidata:Data_access). Clinical records and unauthorized contact data are outside the demo.
- **Prototype limits.** PDF extraction supports text PDFs. TXT and vCard files are also supported. JPG, PNG, and WebP business cards are read with browser-based Tesseract OCR. The reader downloads its English OCR assets on first use. Only extracted text is passed into the enrichment form. External CRM intake is demonstrated through the authenticated lead API. The single-workspace demo uses one manager role and one signed-in representative identity. Authenticated production credentials are configurable. Promotional drafts are internal, with promotional email as the demo consent channel. The attendance of the hosted worker affects reminder timing. The reminder scanner catches up after restart.

## API

Browse [OpenAPI docs locally](http://127.0.0.1:8000/docs). Application routes use /api/v1. Authenticate via POST /auth/login using the role and password fields. Store the session cookie for subsequent requests.

~~~http
POST /api/v1/leads
Content-Type: application/json

{
  "organization": "Fictional Cedarview Hospital",
  "city": "Bengaluru",
  "segment": "Hospital",
  "product": "Oncology diagnostics",
  "intent": "Demo request",
  "source": "CRM",
  "external_id": "judge-demo-001",
  "engagement": 4,
  "value": 450000,
  "consent": "Unknown"
}
~~~

An exact replay of an external ID returns its original lead. A different payload with the same source and ID returns 409. CSV batches also retain a replay receipt. POST /import/csv and POST /import/document accept the multipart file field. Pass preview=true to the CSV endpoint to validate and preview rows without writing leads. GET /leads/{id} returns score factors, the lead history, tasks and routing candidates where authorized.

## Publish to GitHub Pages

The repository's Publish GitHub Pages workflow builds the React workspace in Pages mode and deploys the static bundle on changes to the frontend or demo fixtures. GitHub Pages runs the browser workspace. Each visitor has separate browser storage. The public bundle contains fictional fixtures and no private credentials. Regenerate the fixture snapshot and fitted prediction coefficients with python -m pharmalead.export_pages when the seed or model changes.

The local Docker and FastAPI builds remain available for shared PostgreSQL, verified server-side authentication, CRM API integrations, and server-side secret storage. Reminders in the GitHub Pages edition run while the workspace is open and catch up when it opens again.

## Attribution and event submission

OpenAI Codex assisted with implementation, review, and documentation. Optional runtime GenAI uses the OpenAI API for enrichment and the lead Copilot, and OpenRouter for the Sales chatbot. The npm and Python dependency files identify React, Vite, Lucide, FastAPI, SQLAlchemy, psycopg, pypdf, scikit-learn, and supporting libraries. The model fixture generator and fictional sales data are included in source.

For the organizer submission, provide the public repository, working demo link once launched, pitch deck, and screenshots or demo video. See [the judge walkthrough](#judge-walkthrough) and [pitch outline](demo/PITCH.md). The team lead submits through the organizer form before the event deadline.
