# AgentFlow Conversation Webhook Documentation (`api/webhooks.py`)

External messaging providers are **not connected** directly until credentials/webhooks are configured. Use the FastAPI webhook endpoint below to ingest customer conversations into an organization's CX Inbox cleanly.

## Endpoint
- **Method & Path:** `POST /api/webhooks/conversations/{organization_id}`
- **Health Check:** `GET /api/health`
- **Authentication Header:** `X-AgentFlow-Webhook-Secret: <AGENTFLOW_WEBHOOK_SECRET>`

## Request Payload (`application/json`)
```json
{
  "customer_name": "Jane Doe",
  "customer_email": "jane@company.com",
  "subject": "Webhook Ticket",
  "message": "Need assistance configuring organization roles.",
  "team": "Support",
  "priority": "high",
  "source": "external_form",
  "external_reference": "ext-1042"
}
```

## Response (`201 Created`)
```json
{
  "ok": true,
  "conversation_id": "<object_id>",
  "customer_id": "<object_id>",
  "message": "Conversation ingested via webhook."
}
```

- Missing or invalid `X-AgentFlow-Webhook-Secret` returns `401 Unauthorized`.
- Unknown `organization_id` returns `404 Not Found`.
- Every ingested conversation creates or matches the `Customer` strictly within `organization_id`, persists the initial `Message`, and records `webhook.conversation_ingested` in `audit_logs`.

---

## Workflow Trigger & External Cron Endpoint
Streamlit Community Cloud does not run native background timers or cron workers. To run a workflow on a schedule, configure an external scheduler (e.g., GitHub Actions, Cloud Scheduler, or cron) to call:

- **Method & Path:** `POST /api/webhooks/workflows/{organization_id}/{workflow_id}`
- **Header:** `X-AgentFlow-Webhook-Secret: <AGENTFLOW_WEBHOOK_SECRET>`
- **Body (`application/json`, optional):** event context object evaluated against the workflow's AST-safe condition expression.

