# PharmaLead AI

PharmaLead AI is a B2B sales CRM demo for the AVISHKAAR Healthcare problem statement. A lead agent qualifies new inquiries, holds suspected duplicates, processes a priority queue and assigns qualified leads to the best eligible sales rep. Managers can inspect each decision. Reps can track follow-ups and use a consent-aware copilot. This tool is not a substitute for clinical advice.

![Sales dashboard](demo/dashboard.png)

[Open the GitHub Pages preview](https://gurupadayyaodeyar.github.io/pharmalead-ai/) to try a fictional lead-routing batch. The preview runs in your browser. The full CRM and OpenRouter chatbot use the FastAPI backend described below.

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
4. Open the original record's **Follow-up** tab. Advance the opportunity and add a due task. Open the notification bell to see agent assignment and overdue alerts.
5. Set promotional email consent to **Withdrawn** and try to generate a promotional draft in **Copilot**. The server blocks the draft.
6. Inspect **Opportunities**, **Agent activity**, representative capacity, and the public organization directory. Sign out and open the rep demo to see how the visible queue changes.

[Lead decision screenshot](demo/lead-decision.png) · [Mobile screenshot](demo/mobile.png)

## Sales chatbot via OpenRouter

Set OPENROUTER_API_KEY in your local .env or the deployed service's environment, then start or restart the server. OPENROUTER_MODEL defaults to openrouter/free and can be set to another OpenRouter model ID. Select **Sales chatbot** in the sidebar. Chat uses a bounded conversation history and either one accessible lead or up to 20 of the highest-ranked leads you can access. It sends the necessary structured demo details to OpenRouter and uses read-only access. Promotional drafts remain in the separate consent-gated Copilot.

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
- **AI.** With an optional OpenAI key, the intake agent classifies unstructured inquiry text against approved categories. It can use a bounded, read-only organization lookup before returning its findings. The model also generates scoped copilot responses. In its absence or on failure, rules-based classification and labeled templates keep the workflow usable. The model has no direct database or messaging access. A scikit-learn logistic regression estimates opportunity conversion using a seeded synthetic dataset. The Agent activity screen shows a real holdout calculation for this synthetic model. Performance on these fixtures does not establish real sales accuracy.
- **Data and privacy.** Prospects, reps, interactions, consent states and conversion outcomes are fictional. Three public organization records in demo/organizations.json support a separate read-only reference directory. Their Wikidata item URLs are recorded individually. Wikidata structured data is [CC0](https://www.wikidata.org/wiki/Wikidata:Data_access). Clinical records and unauthorized contact data are outside the demo.
- **Prototype limits.** PDF extraction supports text PDFs. TXT and vCard files are also supported. Scanned cards require manual entry. External CRM intake is demonstrated through the authenticated lead API. The single-workspace demo uses one manager role and one signed-in representative identity. Authenticated production credentials are configurable. Promotional drafts are internal, with promotional email as the demo consent channel. The attendance of the hosted worker affects reminder timing. The reminder scanner catches up after restart.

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

## Deploy from GitHub

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/GURUPADAYYAODEYAR/pharmalead-ai)

1. Open the Render deploy button for this repository and connect the GitHub integration if prompted. When using a fork, import the fork as a Render Blueprint.
2. Enter distinct passwords of at least 12 characters for DEMO_MANAGER_PASSWORD and DEMO_REP_PASSWORD. Render generates SESSION_SECRET and provides DATABASE_URL. If you have an authorized model key, optionally add OPENAI_API_KEY in Render's environment settings. Never commit real credentials.
3. The Blueprint creates a Docker web service and PostgreSQL in Singapore. The web service serves the React bundle and FastAPI together. CI runs the frontend build and the backend tests using SQLite and PostgreSQL. Render watches the linked branch and deploys after CI passes.
4. Verify the service /health endpoint, judge login, new lead persistence and the deployed commit in the Render dashboard. Give judge credentials privately. Render's [free-tier demo plan](https://render.com/docs/free) can sleep when idle and its free PostgreSQL instance expires after 30 days. Paid plans are a team decision.

Configuration examples are in .env.example. Keep local defaults bound to loopback. Verify local tests with python -m pytest -q. To test PostgreSQL, set TEST_DATABASE_URL to a disposable test database whose schema may be recreated.

## Attribution and event submission

OpenAI Codex assisted with implementation, review, and documentation. Optional runtime GenAI uses the OpenAI API for enrichment and the lead Copilot, and OpenRouter for the Sales chatbot. The npm and Python dependency files identify React, Vite, Lucide, FastAPI, SQLAlchemy, psycopg, pypdf, scikit-learn, and supporting libraries. The model fixture generator and fictional sales data are included in source.

For the organizer submission, provide the public repository, working demo link once launched, pitch deck, and screenshots or demo video. See [the judge walkthrough](#judge-walkthrough) and [pitch outline](demo/PITCH.md). The team lead submits through the organizer form before the event deadline.
