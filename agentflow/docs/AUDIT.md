# AgentFlow Repository Audit & Improvement Plan

**Tagline:** *Empower Your Teams. Orchestrate Intelligence.*  
**Audit Scope:** Local repository inspection at `c:\Users\dell\SIN\agentflow\`.  
> **Access Note:** External live URL (`https://8xgjnjosdrhv9irm2nzuqy.streamlit.app`) was not directly opened or scraped from this CLI environment; all findings below are verified exclusively from repository source files and local automated checks.

---

## 1. Existing Architecture & Dependency Review

### Directory Layout (Pre-Improvement Baseline)
- `streamlit_app.py`: Entry point configuring `st.set_page_config`, `load_css()`, `st.logo()`, and conditional `st.navigation` (public vs. authenticated workspace).
- `config/`: `settings.py`, `permissions.py`, `pricing.py`, `logging_config.py`.
- `database/`: `connection.py` (cached `MongoClient`), `collections.py` (16 core + 2 security TTL collections), `indexes.py`, `repositories.py` (`BaseRepository` enforcing `organization_id`), `initialize.py`, `seed.py`.
- `models/`: `base.py`, `organization.py`, `user.py`, `customer.py`, `conversation.py`, `agent.py`, `workflow.py`, `operations.py`.
- `backend/`: Domain services (`auth_service.py`, `customer_service.py`, `conversation_service.py`, `channels.py`, `contact_service.py`, `analytics_service.py`, `workflow_service.py`, `knowledge_service.py`, `notification_service.py`).
- `ai/`: `llm_provider.py`, `base_agent.py`, `agents.py`, `coordinator.py`, `dag_executor.py`, `orchestrator.py`.
- `app_pages/`: Public site (`home.py`, `features.py`, `solutions.py`, `pricing.py`, `about.py`, `contact.py`), auth (`login.py`, `register.py`, `reset_password.py`, `accept_invite.py`), and 12+ authenticated modules (`overview.py`, `ai_assistant.py`, `agents.py`, `orchestration.py`, `customers.py`, `conversations.py`, `workflows.py`, `knowledge_base.py`, `analytics.py`, `team.py`, `notifications.py`, `settings_page.py`, `profile.py`, `coming_soon.py`).
- `utils/` & `assets/`: `helpers.py`, `visuals.py`, `styles.css`, `logo.*`, `favicon.*`.

### Dependencies (`requirements.txt`)
Pinned versions (`streamlit==1.44.1`, `pymongo==4.11.3`, `pydantic==2.10.6`, `openai==1.68.2`, `pandas==2.2.3`, `plotly==6.0.1`, `python-dotenv==1.1.0`, `bcrypt==4.3.0`, `pytest==8.3.5`, `pillow==11.1.0`, `pypdf==5.4.0`).  
- **Finding:** `pandas==2.2.3` compiles from source on Python `3.14`; Streamlit Cloud deployments should target Python `3.12` (or `3.11`).

---

## 2. Page-by-Page & Feature Audit

| Area / File | Status | Findings & Improvement Needs |
|---|---|---|
| Public Pages (`home.py`, `features.py`, `solutions.py`, `pricing.py`, `about.py`) | Functional | Consistent dark layout and SVG orchestration diagram (`utils/visuals.py`). Tagline in `streamlit_app.py` needs update to `"Empower Your Teams. Orchestrate Intelligence."` |
| `render_contact_page` (`app_pages/contact.py`) | Needs polish | Validated & rate-limited via `backend/contact_service.py`, saving to `contact_submissions`. However: (1) form inputs do not reset cleanly on success and can double-submit, (2) `_MIN_HUMAN_FORM_SECONDS = 1.5` can false-trigger if `contact_form_opened_at` resets right at mount, and (3) records are stored only in `contact_submissions`, not exposed via the `enquiries` collection/repository. |
| Auth (`login.py`, `register.py`, `reset_password.py`, `accept_invite.py`, `profile.py`) | Good, gap in Membership | Uses `bcrypt`, expiring SHA-256 reset tokens, and MongoDB login lockouts. Gap: registration creates `users` + `organizations` without a separate `memberships` record or explicit `owner` / `admin` / `manager` / `agent` / `viewer` permission matrix parity. |
| Teams (`app_pages/team.py`) | Functional | Lists org members, pending invitations, role changes, deactivation, and audit logs. Needs `memberships` sync, `owner`/`admin`/`manager`/`agent`/`viewer` role support, and a dedicated **Team Activity Feed** backed by `audit_logs`. |
| Navigation (`streamlit_app.py`) | Missing role filtering & auth gate | Currently exposes all 12 workspace items to every logged-in user regardless of role, relying only on in-page permission warnings. Needs role-aware navigation filtering + explicit `require_auth` / permission guards + `Billing & Usage` module backed by `subscriptions` and `usage_records`. |
| Workspace Modules (`overview`, `customers`, `conversations`, `agents`, `ai_assistant`, `orchestration`, `workflows`, `knowledge_base`, `analytics`, `notifications`, `settings_page`) | Functional | All 12 modules render backed by repositories, `MockLLMProvider`, or honest unconfigured states. Missing global `DEMO_MODE` environment flag (`config/settings.py`) and consistent `"DEMO DATA"` badge helper when `DEMO_MODE` is enabled. |

---

## 3. UI, Design System & Structural Gaps

1. **Structural alignment:** Project lacks top-level `components/`, `services/`, `api/` (for future FastAPI webhook endpoints), `database/models.py` consolidated schema export, and `docs/` engineering records.
2. **Design palette drift:** `.streamlit/config.toml` and `assets/styles.css` currently emphasize cyan (`#24E6D0`) rather than **deep black background**, **charcoal cards with subtle borders**, **neon green**, **electric purple**, and **subtle blue** accents requested for the target design system (while maintaining backward compatibility with existing CSS tokens).
3. **Reusable UI components:** `utils/helpers.py` provides `load_css`, `kpi_card`, `section_header`, `status_badge`, and `render_footer`, but lacks dedicated `components/` exports for `metric_card`, `empty_state`, `page_header`, and `confirm_dialog`.
4. **Missing Domain Collections:** Task 5 requires `memberships`, `agents`, `enquiries`, `subscriptions`, and `usage_records` with `id`, `created_at`, `updated_at`, tenant `org_id` isolation, and indexes.

---

## 4. Security & Isolation Audit

- **Secrets:** Verified `.env` and `.streamlit/secrets.toml` do not exist in the repo and are excluded via `.gitignore`. `settings_page.py` masks secret values.
- **Database Scoping:** `BaseRepository` enforces `organization_id` across all `TENANT_SCOPED_COLLECTIONS`. Needs alias/support for `org_id` parameter semantics so callers passing `org_id` cannot accidentally bypass isolation.
- **Input & Query Safety:** Existing `$regex` searches use `re.escape(...)`; upload handlers enforce `.pdf`/`.txt` + 5 MB limits; auth & contact routes enforce TTL `rate_limits`.

---

## 5. Prioritized Improvement Plan

1. **P0 — Structure & Design System:** Add `components/` (`metric_card`, `status_badge`, `empty_state`, `page_header`, `confirm_dialog`), `services/`, `api/` stub, `docs/`; update `.streamlit/config.toml` & `assets/styles.css` to deep black + charcoal + neon green / electric purple / subtle blue accents; add `DEMO_MODE` to `config/settings.py` & `.env.example`.
2. **P1 — Database & Tenant Repositories:** Add Pydantic models (`Membership`, `Agent`, `Enquiry`, `Subscription`, `UsageRecord`), consolidated `database/models.py`, `org_id`-enforcing repository updates, and indexes (including TTL indexes for `rate_limits`, `password_reset_tokens`, and `usage_records`).
3. **P1 — Auth, Roles & Teams:** Extend `UserRole` and `PERMISSIONS_MATRIX` to cleanly support `owner`, `admin`, `manager`, `agent`, `viewer` (preserving backward compatibility); create `owner` `Membership` on registration; sync invitations/role changes with `memberships`; add team activity feed & Billing/Usage empty/live module.
4. **P2 — Role-Aware Navigation, Auth Gate & Contact Polish:** Filter sidebar `st.navigation` pages by role permissions, add shared auth/role gate helper, polish `render_contact_page` (`enquiries` + clean reset), and build Billing/Usage page showing real empty state.
5. **P3 — Verification & State Tracking:** Expand `pytest` suite (`bcrypt`, session expiry, RBAC across all 5 roles, rate limiting, `org_id` isolation, components, contact/enquiry, membership creation), execute full test suite + app startup check, and update `docs/PROJECT_STATE.md`.
