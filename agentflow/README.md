# AgentFlow

**Empower Your Teams. Orchestrate Intelligence.**

AgentFlow is an AI Customer Experience & Multi-Agent Orchestration SaaS built with Python, Streamlit (`st.Page` + `st.navigation`), MongoDB Atlas (PyMongo), Pydantic v2, OpenAI-compatible AI provider interfaces, FastAPI webhooks, Pandas, and Plotly.

---

## 1. Architecture Overview

AgentFlow enforces strict layer separation and multi-tenant isolation (`organization_id` scoping on every tenant database query):

- **`streamlit_app.py`** — Role-aware entrypoint configuring theme (`assets/styles.css`), session state, and conditional `st.navigation` (public marketing, Contact & Support Center, auth pages when signed out; role-filtered workspace modules when signed in).
- **`config/`** — Settings & secrets loader (`settings.py`), RBAC matrix & permission guards (`permissions.py`), subscription/quota limits (`plans.py`), sample public pricing (`pricing.py`), structured logging (`logging_config.py`).
- **`database/`** — Cached PyMongo pooling & health checks (`connection.py`), collection constants (`collections.py`), unique/compound/text/TTL & Vector Search indexes (`indexes.py`), tenant-scoped CRUD base repository (`repositories.py`), idempotent CLI initializer (`initialize.py`), and `is_demo=True` fixture seeder (`seed.py`).
- **`models/`** — Pydantic v2 schemas (`base.py`, `organization.py`, `user.py`, `customer.py`, `conversation.py`, `agent.py`, `workflow.py`, `operations.py`) with UTC timestamps and `PyObjectId` serialization.
- **`services/` & `backend/`** — Domain services for auth/RBAC/invitations (`auth_service.py`), enquiries/spam protection/CSV export (`contact_service.py`, `email_service.py`), OpenAI-compatible provider & token usage estimation (`ai_service.py`), agent management & multi-agent orchestrator (`agent_service.py`), safe structured workflow automation (`workflow_service.py`), backend subscription quota checks (`billing_service.py`), modular connectivity probes (`services/integrations/`), analytics (`analytics_service.py`), conversations (`conversation_service.py`, `channels.py`), customers (`customer_service.py`), RAG knowledge base (`knowledge_service.py`), and notifications (`notification_service.py`).
- **`ai/`** — Provider abstraction & `MockLLMProvider` (`llm_provider.py`), 7 specialized read-only agents (`base_agent.py`, `agents.py`), central task planner (`coordinator.py`), and DAG execution helpers (`dag_executor.py`, `orchestrator.py`).
- **`api/`** — FastAPI webhook endpoints (`webhooks.py`) for external conversation ingestion and external cron/webhook workflow triggers.
- **`app_pages/`** — Public pages (`home.py`, `features.py`, `solutions.py`, `pricing.py`, `about.py`, `contact.py`, `login.py`, `register.py`, `reset_password.py`, `accept_invite.py`) and authenticated workspace pages (`overview.py`, `dashboard.py`, `ai_assistant.py`, `agents.py`, `orchestration.py`, `customers.py`, `conversations.py`, `inbox.py`, `workflows.py`, `knowledge_base.py`, `analytics.py`, `billing.py`, `team.py`, `notifications.py`, `enquiries_admin.py`, `settings_page.py`, `settings.py`, `profile.py`).
- **`tests/`** — Comprehensive `pytest` suite covering foundation, DB isolation, public pages, contact center, auth/RBAC, customers, inbox, AI agents, orchestration, workflows, RAG, analytics, billing limits, integrations, security scan, and end-to-end flows.

---

## 2. Pinned Dependencies (`requirements.txt`)

| Package | Version | Role |
|---|---|---|
| `streamlit` | `1.44.1` | Multi-page UI (`st.Page` / `st.navigation`), state, caching |
| `pymongo` | `4.11.3` | MongoDB Atlas driver & connection pooling |
| `dnspython` | `2.9.2` | `mongodb+srv://` DNS resolution |
| `pydantic` | `2.10.6` | Typed models, validation, JSON parsing |
| `openai` | `1.68.2` | OpenAI-compatible LLM SDK |
| `pandas` | `2.2.3` | Tabular analytics & CSV exports |
| `plotly` | `6.0.1` | Interactive dark-theme charts |
| `numpy` | `2.5.5` | Cosine similarity fallback for RAG |
| `python-dotenv` | `1.1.0` | Local `.env` file loader |
| `bcrypt` | `4.3.0` | Salted password hashing |
| `pytest` | `8.3.5` | Automated test runner |
| `pillow` | `11.1.0` | Image & icon assets |
| `pypdf` | `5.4.0` | PDF extraction for Knowledge Base |
| `fastapi` | `0.115.12` | External conversation & workflow webhook endpoints |

---

## 3. Local Setup (Clean Clone)

1. **Create a Python 3.11+ virtual environment inside `agentflow/`:**

   ```powershell
   cd agentflow
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
   *(macOS/Linux: `source .venv/bin/activate`)*

2. **Install pinned dependencies:**

   ```powershell
   pip install -r requirements.txt
   ```

3. **Configure environment variables (`.env`):**

   ```powershell
   Copy-Item .env.example .env
   ```

   Required for full live operation:
   - `MONGODB_URI` — MongoDB Atlas connection string (`mongodb+srv://...`)
   - `MONGODB_DB_NAME` — Primary database name (default `agentflow`)
   - `MONGODB_TEST_DB_NAME` — Separate database for Atlas tests (default `agentflow_test`)
   - `OPENAI_API_KEY` — API key for live AI responses (without it, AI features honestly report `AI not configured`)
   - `OPENAI_MODEL` — Model name (default `gpt-4o-mini`)
   - `OPENAI_BASE_URL` — Optional custom OpenAI-compatible base URL
   - `APP_SECRET_KEY` — Random 32+ byte hex secret (`python -c "import secrets; print(secrets.token_hex(32))"`)
   - `AGENTFLOW_WEBHOOK_SECRET` — Shared secret validating FastAPI `/api/webhooks/*` requests

   Optional SMTP & Integration variables (see `.env.example` & `.streamlit/secrets.toml.example`):
   - `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `SMTP_USE_TLS`
   - `WHATSAPP_API_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`
   - `CRM_API_URL`, `CRM_API_KEY`, `CRM_PROVIDER`
   - `WEBHOOK_HEALTHCHECK_URL`, `EXTERNAL_APP_WEBHOOK_URL`, `EXTERNAL_APP_API_KEY`

4. **Initialize MongoDB Atlas collections and indexes (idempotent):**

   ```powershell
   python -m database.initialize
   ```

5. **Run the application locally:**

   ```powershell
   .\.venv\Scripts\streamlit.exe run streamlit_app.py
   ```
   Open `http://localhost:8501`.

---

## 4. Running Tests

```powershell
cd agentflow
.\.venv\Scripts\python.exe -m pytest -v
```

- All unit, RBAC, tenant isolation, contact form, AI mock provider, orchestration, safe workflow, RAG citation, analytics, billing quota, integration probe, security scan, and end-to-end tests run offline using `FakeDatabase` and `MockLLMProvider`.
- Live MongoDB Atlas integration tests (`tests/test_database_atlas.py`) run automatically when `MONGODB_URI` is set in `.env` and skip safely otherwise.

---

## 5. GitHub & Streamlit Community Cloud Deployment

### GitHub Workflow (Never Commit Secrets)

Files that **must never be committed** (already listed in `.gitignore`):
- `.env`, `.env.local`, `.env.*.local`
- `.streamlit/secrets.toml`
- `.venv/`, `__pycache__/`, `.pytest_cache/`, `*.log`

Push cleanly from your repository root:

```powershell
git checkout -b main
git status   # Confirm .env and .streamlit/secrets.toml are NOT listed
git add .
git commit -m "Prepare AgentFlow for production deployment"
git push -u origin main
```

### MongoDB Atlas Network Access & Least-Privilege User

1. In MongoDB Atlas **Database Access -> Add New Database User**, select **Password** authentication and grant **`readWrite`** strictly on `agentflow` (avoid `atlasAdmin` / `root`).
2. In **Network Access -> Add IP Address**:
   - Streamlit Community Cloud uses dynamic outbound IPs. Add `0.0.0.0/0` (with strong credentials + TLS `mongodb+srv://`) or restrict to known egress IPs if deploying on dedicated infrastructure.

### Streamlit Community Cloud Setup

1. Open [share.streamlit.io](https://share.streamlit.io/) and click **Create app**.
2. Connect your GitHub repository (e.g., `bhavishyasankhla46-design/SIN`).
3. Set **Branch** to `main`.
4. Set **Main file path** to `agentflow/streamlit_app.py` (or `streamlit_app.py` if `agentflow/` is the repo root).
5. Open **Advanced Settings**:
   - Select **Python 3.12**.
   - Paste your TOML secrets using `.streamlit/secrets.toml.example` as a reference.
6. Click **Deploy**, verify database health under **Settings -> AI Provider & Database Health**, and run **Test Connection** under **Settings -> Channel Integrations**.

---

## 6. Security Notes

- **Tenant Isolation:** Every tenant repository requires `organization_id` and filters all reads, updates, counts, and deletes by `organization_id`.
- **RBAC Enforcement:** Role guards (`require_role` / `require_permission`) protect services in addition to UI navigation filtering.
- **No `eval()` / `exec()` & SSRF Protection:** Structured workflow conditions use a strict AST/token parser without `eval()`, and outbound webhook/integration HTTP probes enforce HTTPS, domain allowlists, and non-public IP blocking (`validate_outbound_webhook_url`).
- **Authentication & Abuse Controls:** Salted `bcrypt` password hashes, SHA-256 hashed expiring reset/invitation tokens, honeypot & duplicate-hash spam guards on public enquiries, and MongoDB-backed login rate limiting.
- **Credential Privacy:** Secrets are loaded strictly from `.env` or `st.secrets` and masked in all UI views and integration diagnostics.

---

## 7. Known Limitations

1. **No Native Background Workers:** Orchestrations and workflows execute synchronously step by step in Streamlit, persisting state after every step so paused or failed runs can resume.
2. **Structured Workflow Builder:** Because Streamlit has no native drag-and-drop workflow canvas, workflows are edited via an ordered step builder with interactive Plotly flow previews.
3. **External Cron for Scheduled Triggers:** Recurring schedules are not executed by Streamlit internally; configure an external cron/scheduler to call FastAPI (`POST /api/webhooks/trigger` with `X-Webhook-Secret`).
4. **Billing / Payments Abstraction:** `UnconfiguredPaymentProvider` is active by default — billing clearly reports as not configured until Stripe or another live payment gateway is wired.
5. **Channel & Integration Live Status:** Integrations only display `Connected` after a real connectivity probe succeeds; without live credentials they remain honestly marked `Not configured` or `Failed`.
