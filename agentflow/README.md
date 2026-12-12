# AgentFlow

**Intelligent Agents. Seamless Workflows.**

AgentFlow is an AI Customer Experience & Multi-Agent Orchestration SaaS built with Python, Streamlit (`st.Page` + `st.navigation`), MongoDB Atlas (PyMongo), Pydantic v2, OpenAI-compatible AI provider interfaces, Pandas, and Plotly.

---

## 1. Architecture Overview

AgentFlow enforces strict separation of concerns across modular layers and guarantees multi-tenant data isolation (`organization_id` scoping on every database read and write):

- **`streamlit_app.py`** — Application entrypoint configuring page chrome, shared black + neon theme (`assets/styles.css`), session state, and conditional `st.navigation` (public marketing & auth pages when signed out; 12 workspace modules + profile when signed in).
- **`config/`** — Environment & `st.secrets` loader (`settings.py`), RBAC permissions matrix & guards (`permissions.py`), pricing configuration (`pricing.py`), and structured logging (`logging_config.py`).
- **`database/`** — Cached PyMongo client with health checks (`connection.py`), 16 core + 2 auth/rate-limit collection constants (`collections.py`), compound/unique/text/TTL & Vector Search index definitions (`indexes.py`), tenant-scoped CRUD base repository (`repositories.py`), idempotent CLI initializer (`initialize.py`), and `is_demo=True` fixture seeder (`seed.py`).
- **`models/`** — Pydantic v2 schemas (`base.py`, `organization.py`, `user.py`, `customer.py`, `conversation.py`, `agent.py`, `workflow.py`, `operations.py`) with UTC timestamps and `PyObjectId` serialization.
- **`backend/`** — Domain services for authentication/invitations/audit (`auth_service.py`), customers (`customer_service.py`), conversations & channel adapters (`conversation_service.py`, `channels.py`), contact form (`contact_service.py`), overview & deep analytics (`analytics_service.py`), workflow automation (`workflow_service.py`), Knowledge Base RAG (`knowledge_service.py`), and notifications (`notification_service.py`).
- **`ai/`** — Provider interface & `MockLLMProvider` (`llm_provider.py`), 7 specialized read-only agents (`base_agent.py`, `agents.py`), Central Assistant task planner (`coordinator.py`), and threaded DAG orchestration engine with retries, timeouts, and approval gates (`dag_executor.py`, `orchestrator.py`).
- **`app_pages/`** — Public marketing pages (`home.py`, `features.py`, `solutions.py`, `pricing.py`, `about.py`, `contact.py`), auth flows (`login.py`, `register.py`, `reset_password.py`, `accept_invite.py`), and authenticated workspace views (`overview.py`, `ai_assistant.py`, `agents.py`, `orchestration.py`, `customers.py`, `conversations.py`, `workflows.py`, `knowledge_base.py`, `analytics.py`, `team.py`, `notifications.py`, `settings_page.py`, `profile.py`).
- **`utils/` & `assets/`** — Brand SVG/PNG logo & favicon, shared CSS design system (`styles.css`), UI components (`helpers.py`), and architecture diagram (`visuals.py`).
- **`tests/`** — Automated pytest suite covering configuration, UI helpers, Pydantic models, MongoDB isolation, authentication, customers, conversations, AI agents, DAG orchestration, workflows, RAG citations, analytics exports, notifications, and security hardening.

---

## 2. Pinned Dependencies

From `requirements.txt`:

| Package | Pinned Version | Role |
|---|---|---|
| `streamlit` | `1.45.1` | Multi-page UI (`st.Page` / `st.navigation`), state, caching |
| `pymongo` | `4.12.1` | MongoDB Atlas synchronous driver & pooling |
| `pydantic` | `2.11.4` | Typed schemas, JSON validation, settings validation |
| `openai` | `1.78.1` | Official OpenAI SDK behind `LLMProvider` |
| `pandas` | `2.2.3` | Tabular analytics & CSV exports |
| `plotly` | `6.0.1` | Interactive dark-theme telemetry charts |
| `python-dotenv` | `1.1.0` | Local `.env` loading |
| `bcrypt` | `4.3.0` | Salted password hashing |
| `pypdf` | `5.4.0` | PDF text extraction for Knowledge Base |
| `numpy` | `2.2.5` | Cosine similarity fallback for RAG |
| `pytest` | `8.3.5` | Automated test runner |
| `dnspython` | `2.7.0` | `mongodb+srv://` DNS resolution |
| `email-validator` | `2.2.0` | Pydantic `EmailStr` validation |
| `pillow` | `11.2.1` | Image / icon handling |

---

## 3. Local Setup (Clean Clone)

1. **Navigate to the app directory and create a Python 3.11+ virtual environment:**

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

3. **Create your local `.env` file (never commit `.env`):**

   ```powershell
   Copy-Item .env.example .env
   ```

   Edit `.env` with real values:
   - `MONGODB_URI` — MongoDB Atlas connection string
   - `MONGODB_DB_NAME` — Primary database name (e.g., `agentflow`)
   - `MONGODB_TEST_DB_NAME` — Separate database for integration tests (e.g., `agentflow_test`)
   - `OPENAI_API_KEY` — OpenAI secret key (if omitted, AI features display a clear `Not configured` state)
   - `OPENAI_MODEL` — e.g., `gpt-4o-mini`
   - `APP_SECRET_KEY` — 32+ character random hex string (e.g., `python -c "import secrets; print(secrets.token_hex(32))"`)
   - Optional SMTP settings (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`) for password reset & invite emails
   - Optional bootstrap Super Admin credentials (`SUPER_ADMIN_EMAIL`, `SUPER_ADMIN_PASSWORD`, `SUPER_ADMIN_NAME`)

---

## 4. Database Initialization & Optional Demo Data

1. **Initialize collections and indexes on MongoDB Atlas (idempotent):**

   ```powershell
   python -m database.initialize
   ```

   This creates all collections, unique user email index, `organization_id` compound indexes, text search indexes, TTL indexes (`password_reset_tokens`, `rate_limits`), and optional Super Admin user when `SUPER_ADMIN_EMAIL` / `SUPER_ADMIN_PASSWORD` are set.

2. **Atlas Vector Search Index (optional for large corpora):**
   - For small document sets, AgentFlow automatically uses an exact NumPy cosine similarity fallback over stored embeddings.
   - To enable native Atlas Vector Search (`vector_idx` on `knowledge_documents`), create a Search Index in Atlas using `database.indexes.ATLAS_VECTOR_SEARCH_INDEX_DEFINITION` (1536 cosine dimensions on `chunks.embedding` + `organization_id` filter).

3. **Optional Demo Seed (`is_demo=True`):**
   - Via CLI: `python -m database.seed`
   - Or inside the signed-in **Overview** page using **Load Demo Data** / **Clear Demo Data**. All demo fixtures are flagged `is_demo: true` and separated cleanly from production records in both **Overview** and **Analytics**.

---

## 5. Least-Privilege MongoDB Atlas User Setup

Do **not** run production workloads with a cluster-wide `atlasAdmin` or root database user:

1. In MongoDB Atlas **Database Access -> Add New Database User**, choose **Password** authentication.
2. Under **Database User Privileges**, select **Grant Specific Privileges** (or Custom Role) instead of `Atlas Admin`.
3. Grant **`readWrite`** strictly on your two AgentFlow databases only:
   - Database: `agentflow`, Role: `readWrite`
   - Database: `agentflow_test`, Role: `readWrite` (only needed in non-production environments running Atlas tests)
4. Avoid granting `dbAdminAnyDatabase`, `clusterAdmin`, or `root` to the runtime application user.
5. Under **Network Access**, restrict allowed IP addresses to your development IP or deployment platform egress CIDR/IPs before going live.
6. Confirm TLS (`mongodb+srv://...`) is enabled and store the generated connection string only in `.env` or `st.secrets`.

---

## 6. Sample `.streamlit/secrets.toml` (For Deployment / Local Streamlit Secrets)

Copy the template below into `.streamlit/secrets.toml` on Streamlit Community Cloud (never commit `.streamlit/secrets.toml` — it is listed in `.gitignore`):

```toml
APP_ENV = "production"
APP_NAME = "AgentFlow"
LOG_LEVEL = "INFO"

MONGODB_URI = "mongodb+srv://<least_privilege_user>:<password>@<cluster>.mongodb.net/?retryWrites=true&w=majority"
MONGODB_DB_NAME = "agentflow"
MONGODB_TEST_DB_NAME = "agentflow_test"

OPENAI_API_KEY = "sk-your-openai-api-key"
OPENAI_MODEL = "gpt-4o-mini"

APP_SECRET_KEY = "replace-with-64-char-random-hex-secret"
SESSION_TTL_MINUTES = 480
APP_BASE_URL = "https://your-app-name.streamlit.app"

# Optional SMTP configuration for password reset and team invitations
SMTP_HOST = "smtp.yourprovider.com"
SMTP_PORT = 587
SMTP_USERNAME = "postmaster@yourdomain.com"
SMTP_PASSWORD = "your-smtp-password"
SMTP_FROM_EMAIL = "no-reply@yourdomain.com"
SMTP_USE_TLS = true
```

---

## 7. GitHub & Streamlit Community Cloud Deployment

1. **Verify clean repository before pushing:**
   - Ensure `.env` and `.streamlit/secrets.toml` do **not** exist in tracked files (`git status` must never show them).
   - Ensure `agentflow/requirements.txt` and `agentflow/streamlit_app.py` are committed to your GitHub branch (e.g., `main`).
2. **Initialize Atlas once from your local environment** (`python -m database.initialize`) so all collections and indexes exist before first login.
3. **Create the app on [Streamlit Community Cloud](https://share.streamlit.io/):**
   - Connect your GitHub repository and branch (`main`).
   - Set **Main file path** to `agentflow/streamlit_app.py` (or `streamlit_app.py` if `agentflow/` is the repo root).
   - Select **Python 3.12** under Advanced Settings.
   - Paste your secrets from Section 6 into **Advanced Settings -> Secrets** and click **Deploy**.
4. **Post-deploy verification:**
   - Register your first workspace user (assigned **Organization Admin**), verify **Settings -> Database Health** shows `Healthy`, and verify **Settings -> AI Provider** shows `Configured` (with no key text exposed).

---

## 8. Authentication & Security Architecture

- **Password & Token Security:** Uses `bcrypt` salted hashing for passwords, SHA-256 hashed single-use tokens with TTL expiry for password resets and team invitations, and MongoDB-backed rate limiting/lockout (`rate_limits`) for login attempts and public contact submissions.
- **Tenant & Role Isolation:** Every tenant-scoped repository (`BaseRepository`) enforces `organization_id` filtering on reads, updates, counts, and deletes. Service operations validate roles via `require_role` / `require_permission` and log security actions to `audit_logs`.
- **Upload & Input Limits:** Knowledge Base uploads validate extension (`.pdf`, `.txt`), MIME/magic headers, and `5 MB` size cap before chunking/embedding. All regex searches escape user input (`re.escape`).
- **Note on Streamlit Native OIDC (`st.login` / `st.user`):** Native OIDC can be layered in later for enterprise SSO (Google/Okta/Azure AD) alongside AgentFlow's RBAC (`organizations` + `users`), while keeping `bcrypt` email/password auth active for multi-tenant workspaces without a corporate IdP.

---

## 9. Running & Testing

### Launch the Streamlit Application

```powershell
cd agentflow
.\.venv\Scripts\streamlit.exe run streamlit_app.py
```

Open `http://localhost:8501` in your browser.

### Run the Automated Test Suite

```powershell
cd agentflow
.\.venv\Scripts\python.exe -m pytest -v
```

- Offline unit, RBAC, isolation, AI mock-provider, orchestration, workflow, RAG citation, analytics, notification, and UI smoke tests run automatically with zero external API keys required.
- When `MONGODB_URI` is configured in `.env`, `tests/test_database_atlas.py` also runs live Atlas integration checks against `MONGODB_TEST_DB_NAME` (skipped automatically when `MONGODB_URI` is unset).

---

## 10. Troubleshooting

- **`Missing required AgentFlow configuration key(s)` on DB init:** Verify `.env` exists inside `agentflow/` (not only `.env.example`) or secrets are pasted in Streamlit Cloud Secrets, and no `<username>`/`<password>` placeholder strings remain.
- **`ServerSelectionTimeoutError` / MongoDB connection failed:** Confirm your IP is allowlisted in Atlas **Network Access**, `dnspython` is installed (`pip install -r requirements.txt`), and your database user password special characters are URL-encoded.
- **AI features say `Not configured`:** Add a valid `OPENAI_API_KEY` to `.env` or `st.secrets` and refresh; without a key, the app runs normally and honestly disables live LLM generation.
- **Password reset / invitation emails don't send:** Configure `SMTP_HOST` and `SMTP_FROM_EMAIL`. In `APP_ENV="development"`, AgentFlow safely surfaces the reset/invite link directly in the UI with a clear notice; in production mode without SMTP, links are hidden and SMTP configuration is required.
- **Port 8501 already in use:** Run `streamlit run streamlit_app.py --server.port 8502`.
