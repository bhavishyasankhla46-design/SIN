# AgentFlow — Deployment & Release Checklist

Each checklist item is marked honestly based on checks actually executed in this workspace.
Items marked **Not Verified** require your live credentials, MongoDB Atlas account, or Streamlit Community Cloud dashboard.

---

## 1. Repository & Secrets Hygiene

| Item | Status | Evidence / Notes |
|---|---|---|
| `.gitignore` excludes `.env`, `.streamlit/secrets.toml`, `.venv/`, logs | **Verified** | Verified in `.gitignore`; neither `.env` nor `.streamlit/secrets.toml` exists in the repo directory. |
| `.env.example` and `.streamlit/secrets.toml.example` provided | **Verified** | Both templates exist with safe placeholder values and complete env variable coverage. |
| No hardcoded API keys or MongoDB credentials in source code | **Verified** | Automated Python regex scan across 96 source files found 0 leaked credentials or keys. |
| Pinned `requirements.txt` matches installed environment | **Verified** | `requirements.txt` pins core packages (`streamlit==1.44.1`, `pymongo==4.11.3`, `pydantic==2.10.6`, `fastapi==0.115.12`, etc.). |

---

## 2. Application & Automated QA

| Item | Status | Evidence / Notes |
|---|---|---|
| Full `pytest` unit, RBAC, isolation, AI mock, orchestration & QA suite | **Verified** | `90 passed, 3 skipped` (`tests/test_database_atlas.py` skipped cleanly because `MONGODB_URI` is unset locally). |
| Multi-tenant `organization_id` isolation & RBAC enforcement | **Verified** | Tested across repositories, services, auth/team, inbox, workflows, billing quotas, and E2E flow. |
| Honest unconfigured states (`AI not configured`, unconfigured payment & integrations) | **Verified** | Tested cleanly when `OPENAI_API_KEY` / SMTP / CRM / WhatsApp / webhooks / payment provider are absent. |
| SSRF protection & safe condition parser (no `eval()`/`exec()`) | **Verified** | `services/workflow_service.py` and `services/integrations/providers.py` block private/loopback/metadata IPs. |
| Live local `streamlit run streamlit_app.py` startup & HTTP 200 | **Verified** | Verified via ephemeral headless check (`/_stcore/health` HTTP `200 ok`, root `/` HTTP `200`). |
| Mobile responsive layout (< 640px viewport) | **Not Verified** | CSS includes responsive styling (`assets/styles.css`), but multi-column Streamlit layouts (`st.columns`) were not visually tested on physical mobile devices from CLI. |

---

## 3. External Services & Cloud Deployment (Manual User Steps Required)

| Item | Status | Action Required |
|---|---|---|
| MongoDB Atlas cluster, least-privilege `readWrite` user & IP allowlist | **Not Verified** | Create Atlas cluster + database user (`readWrite` on `agentflow`), allowlist your IP + `0.0.0.0/0` (or deployment egress IPs) for Streamlit Cloud. |
| Atlas database initialization (`python -m database.initialize`) | **Not Verified** | Run `python -m database.initialize` locally once `.env` has a live `MONGODB_URI` (live Atlas tests were skipped locally). |
| OpenAI-compatible API live generation check | **Not Verified** | Add live `OPENAI_API_KEY` to `.env` or `st.secrets`, then run **Settings -> Channel Integrations -> Test Connection**. |
| SMTP / WhatsApp / CRM / External webhook live checks | **Not Verified** | Configure real credentials in secrets and click **Test Connection** inside **Settings**. |
| GitHub push to clean `main` branch (`bhavishyasankhla46-design/SIN` or repo) | **Not Verified** | Verify `git status` shows no secrets, commit & push `main` to GitHub. |
| Streamlit Community Cloud deployment (`agentflow/streamlit_app.py`) | **Not Verified** | Connect GitHub repo on `share.streamlit.io`, set Branch=`main`, Main file=`agentflow/streamlit_app.py`, Python=`3.12`, paste `secrets.toml` values, deploy, and confirm live URL loads. |
| External cron trigger for scheduled workflows | **Not Verified** | Configure an external cron/scheduler to POST to FastAPI `/api/webhooks/trigger` with `X-Webhook-Secret` if recurring schedules are needed. |
