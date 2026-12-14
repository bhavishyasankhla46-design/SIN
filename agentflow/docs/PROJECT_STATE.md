# AgentFlow — Project State

**Tagline:** *Empower Your Teams. Orchestrate Intelligence.*
**Status:** Feature-complete application & QA hardening (offline test suite green; external Atlas/OpenAI/Cloud deploy require runtime secrets).

---

## 1. Architecture Overview

- **`streamlit_app.py`** — Role-aware entrypoint using `st.Page` + `st.navigation`, shared dark+neon design system (`assets/styles.css`), public/auth gate, and 12-item workspace sidebar.
- **`config/`** — Settings (`settings.py`), RBAC permissions matrix (`permissions.py`), subscription/quota limits (`plans.py`), sample public pricing (`pricing.py`), logging (`logging_config.py`).
- **`database/`** — Cached PyMongo pooling (`connection.py`), 16 core + v2 collection constants (`collections.py`), compound/unique/text/TTL indexes (`indexes.py`), tenant-scoped `BaseRepository` (`repositories.py`), `initialize.py`, `seed.py` (`is_demo=True`).
- **`models/`** — Pydantic v2 schemas (`base.py`, `organization.py`, `user.py`, `customer.py`, `conversation.py`, `agent.py`, `workflow.py`, `operations.py`) with UTC timestamps and `organization_id` tenant scoping.
- **`services/` & `backend/`** — Domain services:
  - `auth_service.py` — Organization registration (`Starter` plan), `bcrypt` hashing, expiring hashed password reset tokens, team invitations, rate limiting, `audit_logs`.
  - `contact_service.py` & `email_service.py` — Public enquiry submission (`AF-YYYYMMDD-XXXXXX`), honeypot/rate-limit/duplicate spam guards, tracking privacy, admin triage + CSV export.
  - `ai_service.py` & `ai/` — OpenAI-compatible client, `MockLLMProvider`, honest `"AI not configured"` state, token + `"estimate"` cost recording in `usage_records`, 7 read-only specialized agents, DAG executor, approvals, RAG knowledge base.
  - `agent_service.py` — Custom agent templates, tool permission enforcement, multi-agent sequential orchestrator with retries/backoff/failure policies (`stop`, `skip`, `escalate`), HITL approval gates.
  - `workflow_service.py` — Structured step builder + safe expression evaluator (no `eval`), SSRF-validated outbound webhooks, dry-run & execution audit logs.
  - `billing_service.py` — `Free`/`Starter`/`Pro`/`Enterprise` quota enforcement (`enforce_plan_limit`) in backend services, `usage_records` rollups, honest `UnconfiguredPaymentProvider`.
  - `integrations/` (`base.py`, `providers.py`) — `IntegrationAdapter` (`connect`, `test_connection`, `status`) for Email (SMTP), WhatsApp Business API, OpenAI-compatible APIs, CRM, Webhooks, and External Apps; reports `"Connected"` strictly after a real connectivity probe succeeds.
  - `analytics_service.py`, `conversation_service.py`, `customer_service.py`, `notification_service.py`, `knowledge_service.py` — Tenant-scoped analytics (with CSV/Markdown export), inbox simulator, customer CRM, notifications, and RAG.
- **`api/`** — FastAPI webhook endpoints (`api/webhooks.py`) for external conversation ingestion and external cron/webhook workflow triggers.
- **`app_pages/`** — Public marketing/contact/auth pages and authenticated workspace views (`overview.py`, `dashboard.py`, `ai_assistant.py`, `agents.py`, `orchestration.py`, `customers.py`, `conversations.py`, `inbox.py`, `workflows.py`, `knowledge_base.py`, `analytics.py`, `billing.py`, `team.py`, `notifications.py`, `enquiries_admin.py`, `settings_page.py`, `settings.py`, `profile.py`).
- **`tests/`** — Comprehensive `pytest` suite covering foundation, DB, public site, auth/RBAC, customers, inbox/conversations, AI agents, orchestration, workflows, RAG, analytics, billing quotas, integrations, security scan, and end-to-end flows.

---

## 2. Completed Work (Prompts 1–5)

- **Prompt 1 (Foundation, Auth & Multi-Tenant Architecture):** Dark neon theme, `st.navigation`, MongoDB isolation (`organization_id`), RBAC (`Owner`, `Admin`, `Manager`, `Support Agent`, `Viewer`), rate limiting, audit logs.
- **Prompt 2 (Contact & Support Center):** Public `/render_contact_page` route with dynamic enquiry-type fields, spam guards, private enquiry tracker, admin triage console & CSV export.
- **Prompt 3 (AI Core, Agent Management, Dashboard & Inbox):** `AIService` with honest unconfigured UI + usage estimation, agent builder & tool permissions, DB-driven Command Center, unified Inbox with AI draft + human handoff + FastAPI webhook ingestion.
- **Prompt 4 (Multi-Agent Orchestration & Workflow Automation):** Ordered multi-agent orchestrator with retries/timeouts/policies (`stop`/`skip`/`escalate`), HITL approval gates, structured workflow builder, safe condition evaluator (no `eval`), SSRF protection, dry-run & execution history.
- **Prompt 5 (Analytics, Subscriptions/Quotas, Integrations, QA & Deployment):**
  - **Part A:** Real DB analytics (empty state when no customer satisfaction ratings exist), AI call/token/`estimate` cost metrics + daily AI usage chart, date-range filters, Plotly charts, CSV & Markdown downloads.
  - **Part B:** `config/plans.py` (`Free`, `Starter`, `Pro`, `Enterprise`), `services/billing_service.py` backend limit checks (`create_agent`, `create_structured_workflow`, `create_invitation`, `AIService.generate_response`), honest unconfigured payment provider, `app_pages/billing.py` quota UI.
  - **Part C:** `services/integrations/` (`EmailSMTPIntegration`, `WhatsAppIntegration`, `OpenAICompatibleIntegration`, `CRMIntegration`, `WebhookIntegration`, `ExternalAppsIntegration`) + interactive **Test Connection** hub in `app_pages/settings_page.py` / `app_pages/settings.py`.
  - **Part D & E:** Automated security audit, end-to-end integration test (`register -> create_agent -> submit_enquiry -> run_workflow -> analytics`), `.streamlit/secrets.toml.example`, `README.md`, and `docs/DEPLOYMENT_CHECKLIST.md`.

---

## 3. Known Limitations & Streamlit Constraints

1. **No Native Background Workers:** Orchestrations and workflows execute synchronously step by step in Streamlit with state persisted to MongoDB after each step so paused runs can resume.
2. **No Native Drag-and-Drop Canvas:** Workflows use a structured ordered step editor paired with interactive Plotly flow visuals instead of an unverified third-party drag-and-drop widget.
3. **Scheduled Workflows Require External Cron:** Streamlit Community Cloud sleeps idle apps and has no persistent cron daemon; scheduled runs must call FastAPI (`POST /api/webhooks/trigger`) from an external scheduler (GitHub Actions, cron-job.org, Cloud Scheduler).
4. **Payment Provider Not Active:** `UnconfiguredPaymentProvider` prevents false live checkout claims until Stripe/LemonSqueezy credentials & webhooks are wired.
5. **Offline CLI Verification Scope:** `tests/test_database_atlas.py` skips cleanly without `MONGODB_URI`, and live Streamlit Community Cloud / Atlas / OpenAI / mobile viewport checks require live deployment and manual verification.
