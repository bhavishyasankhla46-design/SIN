"""Organization-scoped overview KPIs and Plotly-ready Pandas aggregations."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

import pandas as pd
from bson import ObjectId
from pymongo.database import Database

from config.logging_config import get_logger
from config.permissions import require_permission
from database import collections as col
from database.connection import get_database
from database.repositories import (
    AgentExecutionRepository,
    AIAgentRepository,
    AnalyticsRepository,
    AssistantTaskRepository,
    ConversationRepository,
    CustomerRepository,
    UsageRecordRepository,
    UserRepository,
    WorkflowExecutionRepository,
    WorkflowRepository,
    coerce_object_id,
)
from models.agent import AgentStatus, ExecutionStatus
from models.base import utc_now
from models.conversation import ConversationStatus, PriorityLevel
from models.customer import Customer, CustomerStatus
from models.user import UserRole

logger = get_logger(__name__)

_ACTIVE_CONV_STATUSES = {
    ConversationStatus.OPEN.value,
    ConversationStatus.PENDING.value,
    ConversationStatus.ESCALATED.value,
}
_RESOLVED_CONV_STATUSES = {
    ConversationStatus.RESOLVED.value,
    ConversationStatus.CLOSED.value,
}


@dataclass(frozen=True, slots=True)
class OverviewKPIs:
    """Eight real-data KPIs computed strictly from `organization_id`-scoped records."""

    total_customers: int
    active_conversations: int
    resolved_conversations: int
    avg_response_time_ms: float | None
    satisfaction_score: float | None
    active_ai_agents: int
    pending_tasks: int
    automation_success_rate: float | None
    demo_records_present: bool


@dataclass(frozen=True, slots=True)
class OverviewCharts:
    """Five Pandas DataFrames backing the Overview Plotly charts."""

    conversations_over_time: pd.DataFrame
    conversations_by_status_priority: pd.DataFrame
    customer_tags: pd.DataFrame
    execution_outcomes: pd.DataFrame
    latency_trend: pd.DataFrame


@dataclass(frozen=True, slots=True)
class OverviewDashboardData:
    """Combined KPIs and chart datasets for the Overview page."""

    kpis: OverviewKPIs
    charts: OverviewCharts


def _demo_filter(include_demo: bool) -> dict[str, Any]:
    return {} if include_demo else {"is_demo": {"$ne": True}}


def compute_overview_dashboard(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    include_demo: bool = False,
    db: Database | None = None,
) -> OverviewDashboardData:
    """Compute all 8 Overview KPIs and 5 chart DataFrames strictly for `organization_id`."""
    require_permission(actor_role, "overview:read")
    org_oid = coerce_object_id(organization_id, "organization_id")
    target_db = db if db is not None else get_database()

    filt = _demo_filter(include_demo)

    cust_repo = CustomerRepository(target_db[col.CUSTOMERS])
    conv_repo = ConversationRepository(target_db[col.CONVERSATIONS])
    agent_repo = AIAgentRepository(target_db[col.AI_AGENTS])
    task_repo = AssistantTaskRepository(target_db[col.ASSISTANT_TASKS])
    agent_exec_repo = AgentExecutionRepository(target_db[col.AGENT_EXECUTIONS])
    wf_exec_repo = WorkflowExecutionRepository(target_db[col.WORKFLOW_EXECUTIONS])
    analytics_repo = AnalyticsRepository(target_db[col.ANALYTICS])

    customers = cust_repo.find_many(org_oid, filters=filt, limit=500)
    conversations = conv_repo.find_many(org_oid, filters=filt, limit=500)
    agents = agent_repo.find_many(org_oid, filters=filt, limit=500)
    tasks = task_repo.find_many(org_oid, filters=filt, limit=500)
    agent_execs = agent_exec_repo.find_many(org_oid, filters=filt, limit=500)
    wf_execs = wf_exec_repo.find_many(org_oid, filters=filt, limit=500)
    analytics_records = analytics_repo.find_many(org_oid, filters=filt, limit=500)

    total_customers = cust_repo.count(org_oid, filters=filt)
    active_conversations = sum(1 for c in conversations if c.status.value in _ACTIVE_CONV_STATUSES)
    resolved_conversations = sum(1 for c in conversations if c.status.value in _RESOLVED_CONV_STATUSES)
    active_ai_agents = sum(1 for a in agents if a.status == AgentStatus.ACTIVE)
    pending_tasks = sum(
        1 for t in tasks if t.status in {ExecutionStatus.QUEUED, ExecutionStatus.RUNNING}
    )

    latencies = [e.latency_ms for e in agent_execs if e.latency_ms > 0]
    if not latencies:
        latencies = [
            c.last_response_time_ms
            for c in conversations
            if c.last_response_time_ms is not None and c.last_response_time_ms >= 0
        ]
    avg_response_time_ms = round(sum(latencies) / len(latencies), 1) if latencies else None

    sat_scores = [c.satisfaction_score for c in conversations if c.satisfaction_score is not None]
    if not sat_scores:
        sat_scores = [
            r.metric_value for r in analytics_records if r.metric_name == "satisfaction_score"
        ]
    satisfaction_score = round(sum(sat_scores) / len(sat_scores), 2) if sat_scores else None

    completed_statuses = [
        e.status
        for e in (*agent_execs, *wf_execs)
        if e.status in {ExecutionStatus.SUCCEEDED, ExecutionStatus.FAILED}
    ]
    automation_success_rate = (
        round(
            (sum(1 for s in completed_statuses if s == ExecutionStatus.SUCCEEDED) / len(completed_statuses))
            * 100.0,
            1,
        )
        if completed_statuses
        else None
    )

    demo_present = any(
        item.is_demo
        for item in (*customers, *conversations, *agents, *tasks, *agent_execs, *wf_execs)
    )

    # Chart 1: Conversations over time
    if conversations:
        conv_df = pd.DataFrame(
            [{"date": c.created_at.date().isoformat(), "status": c.status.value, "priority": c.priority.value} for c in conversations]
        )
        conv_over_time = (
            conv_df.groupby("date", as_index=False)
            .size()
            .rename(columns={"size": "count"})
            .sort_values("date")
        )
        conv_status_priority = (
            conv_df.groupby(["status", "priority"], as_index=False)
            .size()
            .rename(columns={"size": "count"})
        )
    else:
        conv_over_time = pd.DataFrame(columns=["date", "count"])
        conv_status_priority = pd.DataFrame(columns=["status", "priority", "count"])

    # Chart 3: Customer tags distribution
    tag_rows: list[dict[str, str]] = []
    for cust in customers:
        for t in cust.tags or ["untagged"]:
            tag_rows.append({"tag": t})
    if tag_rows:
        customer_tags_df = (
            pd.DataFrame(tag_rows)
            .groupby("tag", as_index=False)
            .size()
            .rename(columns={"size": "count"})
            .sort_values("count", ascending=False)
            .head(10)
        )
    else:
        customer_tags_df = pd.DataFrame(columns=["tag", "count"])

    # Chart 4: Agent & Workflow execution outcomes
    exec_rows = [{"status": e.status.value} for e in (*agent_execs, *wf_execs)]
    if exec_rows:
        execution_outcomes_df = (
            pd.DataFrame(exec_rows)
            .groupby("status", as_index=False)
            .size()
            .rename(columns={"size": "count"})
        )
    else:
        execution_outcomes_df = pd.DataFrame(columns=["status", "count"])

    # Chart 5: Response latency trend
    latency_rows = [
        {
            "timestamp": e.created_at.strftime("%Y-%m-%d %H:%M"),
            "latency_ms": e.latency_ms,
        }
        for e in sorted(agent_execs, key=lambda item: item.created_at)
        if e.latency_ms > 0
    ]
    if not latency_rows:
        latency_rows = [
            {
                "timestamp": c.updated_at.strftime("%Y-%m-%d %H:%M"),
                "latency_ms": c.last_response_time_ms,
            }
            for c in sorted(conversations, key=lambda item: item.updated_at)
            if c.last_response_time_ms is not None
        ]
    latency_trend_df = (
        pd.DataFrame(latency_rows)
        if latency_rows
        else pd.DataFrame(columns=["timestamp", "latency_ms"])
    )

    kpis = OverviewKPIs(
        total_customers=total_customers,
        active_conversations=active_conversations,
        resolved_conversations=resolved_conversations,
        avg_response_time_ms=avg_response_time_ms,
        satisfaction_score=satisfaction_score,
        active_ai_agents=active_ai_agents,
        pending_tasks=pending_tasks,
        automation_success_rate=automation_success_rate,
        demo_records_present=demo_present,
    )
    charts = OverviewCharts(
        conversations_over_time=conv_over_time,
        conversations_by_status_priority=conv_status_priority,
        customer_tags=customer_tags_df,
        execution_outcomes=execution_outcomes_df,
        latency_trend=latency_trend_df,
    )
    return OverviewDashboardData(kpis=kpis, charts=charts)


def seed_org_demo_records(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    db: Database | None = None,
) -> int:
    """Insert illustrative `is_demo=True` telemetry fixtures scoped to `organization_id`."""
    require_permission(actor_role, "customers:manage")
    org_oid = coerce_object_id(organization_id, "organization_id")
    target_db = db if db is not None else get_database()

    if target_db[col.CUSTOMERS].count_documents({"organization_id": org_oid, "is_demo": True}) > 0:
        return 0

    now = utc_now()
    demo_customers = [
        Customer(
            organization_id=org_oid,
            full_name="Sample VIP Account",
            email=f"demo.vip.{str(org_oid)[-6:]}@example.invalid",
            company="Example Retail (DEMO)",
            status=CustomerStatus.VIP,
            tags=["demo", "vip", "ecommerce"],
            notes="Illustrative demo customer record.",
            created_at=now - timedelta(days=3),
            is_demo=True,
        ),
        Customer(
            organization_id=org_oid,
            full_name="Sample SaaS Onboarding",
            email=f"demo.saas.{str(org_oid)[-6:]}@example.invalid",
            company="Example SaaS (DEMO)",
            status=CustomerStatus.ACTIVE,
            tags=["demo", "onboarding"],
            notes="Illustrative demo customer record.",
            created_at=now - timedelta(days=1),
            is_demo=True,
        ),
    ]
    inserted_cust_ids = [
        target_db[col.CUSTOMERS].insert_one(c.to_mongo()).inserted_id
        for c in demo_customers
    ]

    agent_id = target_db[col.AI_AGENTS].insert_one(
        {
            "organization_id": org_oid,
            "name": f"Demo Support Triage ({str(org_oid)[-4:]})",
            "description": "Illustrative demo agent.",
            "role_type": "triage",
            "system_prompt": "Illustrative demo prompt.",
            "provider": "openai",
            "model_name": "gpt-4o-mini",
            "temperature": 0.2,
            "status": AgentStatus.ACTIVE.value,
            "tools": [],
            "created_at": now - timedelta(days=3),
            "updated_at": now - timedelta(days=3),
            "is_demo": True,
        }
    ).inserted_id

    convs = [
        {
            "organization_id": org_oid,
            "customer_id": inserted_cust_ids[0],
            "assigned_agent_id": agent_id,
            "subject": "[DEMO] Order status inquiry",
            "summary": "Illustrative active thread.",
            "channel": "web",
            "status": ConversationStatus.OPEN.value,
            "priority": PriorityLevel.HIGH.value,
            "satisfaction_score": 4.8,
            "created_at": now - timedelta(days=2),
            "updated_at": now - timedelta(days=2),
            "is_demo": True,
        },
        {
            "organization_id": org_oid,
            "customer_id": inserted_cust_ids[1],
            "assigned_agent_id": agent_id,
            "subject": "[DEMO] Workspace setup question",
            "summary": "Illustrative resolved thread.",
            "channel": "email",
            "status": ConversationStatus.RESOLVED.value,
            "priority": PriorityLevel.MEDIUM.value,
            "satisfaction_score": 4.6,
            "created_at": now - timedelta(days=1),
            "updated_at": now - timedelta(days=1),
            "is_demo": True,
        },
    ]
    target_db[col.CONVERSATIONS].insert_many(convs)

    target_db[col.ASSISTANT_TASKS].insert_one(
        {
            "organization_id": org_oid,
            "agent_id": agent_id,
            "title": "[DEMO] Follow-up onboarding review",
            "instructions": "Illustrative demo task.",
            "priority": "medium",
            "status": ExecutionStatus.QUEUED.value,
            "created_at": now - timedelta(hours=6),
            "updated_at": now - timedelta(hours=6),
            "is_demo": True,
        }
    )

    target_db[col.AGENT_EXECUTIONS].insert_many(
        [
            {
                "organization_id": org_oid,
                "agent_id": agent_id,
                "status": ExecutionStatus.SUCCEEDED.value,
                "input_preview": "[DEMO] Classify ticket",
                "output_preview": "[DEMO] Priority: high",
                "latency_ms": 420,
                "prompt_tokens": 120,
                "completion_tokens": 45,
                "created_at": now - timedelta(days=2),
                "updated_at": now - timedelta(days=2),
                "is_demo": True,
            },
            {
                "organization_id": org_oid,
                "agent_id": agent_id,
                "status": ExecutionStatus.SUCCEEDED.value,
                "input_preview": "[DEMO] Draft onboarding reply",
                "output_preview": "[DEMO] Draft ready",
                "latency_ms": 380,
                "prompt_tokens": 140,
                "completion_tokens": 60,
                "created_at": now - timedelta(days=1),
                "updated_at": now - timedelta(days=1),
                "is_demo": True,
            },
        ]
    )
    return len(inserted_cust_ids)


def clear_org_demo_records(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    db: Database | None = None,
) -> int:
    """Remove `is_demo=True` fixture records strictly within `organization_id`."""
    require_permission(actor_role, "customers:manage")
    org_oid = coerce_object_id(organization_id, "organization_id")
    target_db = db if db is not None else get_database()

    deleted = 0
    for coll_name in (
        col.CUSTOMERS,
        col.AI_AGENTS,
        col.CONVERSATIONS,
        col.ASSISTANT_TASKS,
        col.AGENT_EXECUTIONS,
        col.WORKFLOWS,
        col.WORKFLOW_EXECUTIONS,
        col.ANALYTICS,
    ):
        res = target_db[coll_name].delete_many({"organization_id": org_oid, "is_demo": True})
        deleted += int(res.deleted_count)
    return deleted


_VALID_SCOPES = {"production", "demo", "all"}


@dataclass(frozen=True, slots=True)
class DetailedAnalyticsMetrics:
    """Summary KPIs for the Analytics page with explicit demo/production separation."""

    data_scope: str
    start_date: str
    end_date: str
    total_conversations: int
    resolved_conversations: int
    resolution_rate: float | None
    avg_response_time_ms: float | None
    satisfaction_score: float | None
    total_agent_executions: int
    total_workflow_executions: int
    automation_success_rate: float | None
    total_tokens: int
    production_record_count: int
    demo_record_count: int
    ai_calls_count: int = 0
    estimated_cost_usd: float = 0.0


@dataclass(frozen=True, slots=True)
class DetailedAnalyticsData:
    """Complete dataset backing the Analytics dashboard, charts, CSV, and reports."""

    metrics: DetailedAnalyticsMetrics
    volume_by_day: pd.DataFrame
    response_time_by_day: pd.DataFrame
    sentiment_distribution: pd.DataFrame
    agent_metrics: pd.DataFrame
    team_metrics: pd.DataFrame
    workflow_metrics: pd.DataFrame
    automation_summary: pd.DataFrame
    export_rows: pd.DataFrame
    ai_usage_by_day: pd.DataFrame | None = None


def _normalize_scope(data_scope: str) -> str:
    cleaned = (data_scope or "production").strip().lower()
    if cleaned not in _VALID_SCOPES:
        raise ValueError(f"data_scope must be one of {sorted(_VALID_SCOPES)}.")
    return cleaned


def _scope_filter(data_scope: str) -> dict[str, Any]:
    if data_scope == "production":
        return {"is_demo": {"$ne": True}}
    if data_scope == "demo":
        return {"is_demo": True}
    return {}


def _to_utc_datetime(val: datetime) -> datetime:
    if val.tzinfo is None:
        return val.replace(tzinfo=timezone.utc)
    return val.astimezone(timezone.utc)


def _within_date_window(
    ts: datetime | None,
    start_dt: datetime | None,
    end_dt: datetime | None,
) -> bool:
    if ts is None:
        return False
    utc_ts = _to_utc_datetime(ts)
    if start_dt is not None and utc_ts < start_dt:
        return False
    if end_dt is not None and utc_ts > end_dt:
        return False
    return True


def compute_detailed_analytics(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    start_date: date | None = None,
    end_date: date | None = None,
    data_scope: str = "production",
    db: Database | None = None,
) -> DetailedAnalyticsData:
    """Compute organization-scoped CX, agent, team, workflow, and automation analytics.

    Production (`is_demo != True`) and Demo (`is_demo == True`) records are separated
    explicitly via `data_scope` (`"production"`, `"demo"`, or `"all"`).
    """
    require_permission(actor_role, "analytics:read")
    scope = _normalize_scope(data_scope)
    if start_date and end_date and start_date > end_date:
        raise ValueError("start_date cannot be after end_date.")

    start_dt = (
        datetime.combine(start_date, time.min, tzinfo=timezone.utc)
        if start_date is not None
        else None
    )
    end_dt = (
        datetime.combine(end_date, time.max, tzinfo=timezone.utc)
        if end_date is not None
        else None
    )

    org_oid = coerce_object_id(organization_id, "organization_id")
    target_db = db if db is not None else get_database()
    filt = _scope_filter(scope)

    conv_repo = ConversationRepository(target_db[col.CONVERSATIONS])
    agent_repo = AIAgentRepository(target_db[col.AI_AGENTS])
    agent_exec_repo = AgentExecutionRepository(target_db[col.AGENT_EXECUTIONS])
    wf_repo = WorkflowRepository(target_db[col.WORKFLOWS])
    wf_exec_repo = WorkflowExecutionRepository(target_db[col.WORKFLOW_EXECUTIONS])
    analytics_repo = AnalyticsRepository(target_db[col.ANALYTICS])
    usage_repo = UsageRecordRepository(target_db[col.USAGE_RECORDS])
    user_repo = UserRepository(target_db[col.USERS])

    # Count production vs demo inventory cleanly across core operational collections
    prod_count = (
        conv_repo.count(org_oid, {"is_demo": {"$ne": True}})
        + agent_exec_repo.count(org_oid, {"is_demo": {"$ne": True}})
        + wf_exec_repo.count(org_oid, {"is_demo": {"$ne": True}})
    )
    demo_count = (
        conv_repo.count(org_oid, {"is_demo": True})
        + agent_exec_repo.count(org_oid, {"is_demo": True})
        + wf_exec_repo.count(org_oid, {"is_demo": True})
    )

    conversations = [
        c
        for c in conv_repo.find_many(org_oid, filters=filt, limit=500)
        if _within_date_window(c.created_at, start_dt, end_dt)
    ]
    agent_execs = [
        e
        for e in agent_exec_repo.find_many(org_oid, filters=filt, limit=500)
        if _within_date_window(e.created_at, start_dt, end_dt)
    ]
    wf_execs = [
        w
        for w in wf_exec_repo.find_many(org_oid, filters=filt, limit=500)
        if _within_date_window(w.created_at, start_dt, end_dt)
    ]
    analytics_records = [
        r
        for r in analytics_repo.find_many(org_oid, filters=filt, limit=500)
        if _within_date_window(r.created_at, start_dt, end_dt)
    ]
    usage_records = [
        u
        for u in usage_repo.find_many(org_oid, filters=filt, limit=500)
        if _within_date_window(u.created_at, start_dt, end_dt)
    ]

    agents_by_id = {
        str(a.id): a for a in agent_repo.find_many(org_oid, limit=100) if a.id is not None
    }
    workflows_by_id = {
        str(w.id): w for w in wf_repo.find_many(org_oid, limit=200) if w.id is not None
    }
    team_users = {
        str(u.id): u for u in user_repo.find_many(org_oid, limit=200) if u.id is not None
    }

    total_convs = len(conversations)
    resolved_convs = sum(
        1 for c in conversations if c.status.value in _RESOLVED_CONV_STATUSES
    )
    resolution_rate = (
        round((resolved_convs / total_convs) * 100.0, 1) if total_convs > 0 else None
    )

    conv_latencies = [
        float(c.last_response_time_ms)
        for c in conversations
        if c.last_response_time_ms is not None and c.last_response_time_ms >= 0
    ]
    exec_latencies = [float(e.latency_ms) for e in agent_execs if e.latency_ms > 0]
    all_latencies = conv_latencies or exec_latencies
    avg_response_time_ms = (
        round(sum(all_latencies) / len(all_latencies), 1) if all_latencies else None
    )

    sat_scores = [
        float(c.satisfaction_score)
        for c in conversations
        if c.satisfaction_score is not None
    ]
    if not sat_scores:
        sat_scores = [
            float(r.metric_value)
            for r in analytics_records
            if r.metric_name == "satisfaction_score"
        ]
    satisfaction_score = (
        round(sum(sat_scores) / len(sat_scores), 2) if sat_scores else None
    )

    completed_statuses = [
        e.status
        for e in (*agent_execs, *wf_execs)
        if e.status in {ExecutionStatus.SUCCEEDED, ExecutionStatus.FAILED, ExecutionStatus.TIMED_OUT}
    ]
    automation_success_rate = (
        round(
            (sum(1 for s in completed_statuses if s == ExecutionStatus.SUCCEEDED) / len(completed_statuses))
            * 100.0,
            1,
        )
        if completed_statuses
        else None
    )
    from services.ai_service import estimate_token_cost

    exec_tokens = sum(int(e.prompt_tokens) + int(e.completion_tokens) for e in agent_execs)
    usage_token_records = [u for u in usage_records if u.metric_name == "ai_tokens"]
    usage_tokens = sum(int(u.quantity) for u in usage_token_records)
    total_tokens = max(exec_tokens, usage_tokens)
    ai_calls_count = max(len(usage_token_records), sum(1 for e in agent_execs if (e.prompt_tokens + e.completion_tokens) > 0))
    prompt_sum = sum(int(e.prompt_tokens) for e in agent_execs)
    completion_sum = sum(int(e.completion_tokens) for e in agent_execs)
    if prompt_sum == 0 and completion_sum == 0 and total_tokens > 0:
        prompt_sum = int(total_tokens * 0.7)
        completion_sum = total_tokens - prompt_sum
    estimated_cost_usd = estimate_token_cost(
        model="gpt-4o-mini",
        prompt_tokens=prompt_sum,
        completion_tokens=completion_sum,
    ).estimated_usd

    ai_day_rows: list[dict[str, Any]] = []
    if usage_token_records:
        for u in usage_token_records:
            ai_day_rows.append(
                {
                    "date": _to_utc_datetime(u.created_at).date().isoformat(),
                    "tokens": int(u.quantity),
                    "calls": 1,
                }
            )
    else:
        for e in agent_execs:
            tok = int(e.prompt_tokens) + int(e.completion_tokens)
            if tok > 0:
                ai_day_rows.append(
                    {
                        "date": _to_utc_datetime(e.created_at).date().isoformat(),
                        "tokens": tok,
                        "calls": 1,
                    }
                )
    if ai_day_rows:
        ai_usage_df = (
            pd.DataFrame(ai_day_rows)
            .groupby("date", as_index=False)
            .sum()
            .sort_values("date")
        )
    else:
        ai_usage_df = pd.DataFrame(columns=["date", "tokens", "calls"])

    # 1. Conversation volume & resolution over time
    if conversations:
        conv_rows = [
            {
                "date": _to_utc_datetime(c.created_at).date().isoformat(),
                "conversations": 1,
                "resolved": 1 if c.status.value in _RESOLVED_CONV_STATUSES else 0,
                "data_origin": "demo" if c.is_demo else "production",
            }
            for c in conversations
        ]
        volume_df = (
            pd.DataFrame(conv_rows)
            .groupby(["date", "data_origin"], as_index=False)
            .sum()
            .sort_values("date")
        )
    else:
        volume_df = pd.DataFrame(columns=["date", "data_origin", "conversations", "resolved"])

    # 2. Daily response time trend
    rt_rows = [
        {
            "date": _to_utc_datetime(c.updated_at).date().isoformat(),
            "response_time_ms": float(c.last_response_time_ms),
        }
        for c in conversations
        if c.last_response_time_ms is not None and c.last_response_time_ms >= 0
    ]
    if not rt_rows:
        rt_rows = [
            {
                "date": _to_utc_datetime(e.created_at).date().isoformat(),
                "response_time_ms": float(e.latency_ms),
            }
            for e in agent_execs
            if e.latency_ms > 0
        ]
    if rt_rows:
        rt_df = (
            pd.DataFrame(rt_rows)
            .groupby("date", as_index=False)["response_time_ms"]
            .mean()
            .rename(columns={"response_time_ms": "avg_response_time_ms"})
            .sort_values("date")
        )
        rt_df["avg_response_time_ms"] = rt_df["avg_response_time_ms"].round(1)
    else:
        rt_df = pd.DataFrame(columns=["date", "avg_response_time_ms"])

    # 3. Sentiment distribution
    sent_rows = [
        {"sentiment": (c.sentiment.strip().lower() if c.sentiment else "not_analyzed")}
        for c in conversations
    ]
    if sent_rows:
        sentiment_df = (
            pd.DataFrame(sent_rows)
            .groupby("sentiment", as_index=False)
            .size()
            .rename(columns={"size": "count"})
            .sort_values("count", ascending=False)
        )
    else:
        sentiment_df = pd.DataFrame(columns=["sentiment", "count"])

    # 4. Agent performance metrics
    agent_buckets: dict[str, dict[str, Any]] = {}
    for e in agent_execs:
        agent_obj = agents_by_id.get(str(e.agent_id)) if e.agent_id else None
        agent_label = agent_obj.name if agent_obj else (e.step_name or "Unassigned Agent")
        bucket = agent_buckets.setdefault(
            agent_label,
            {"executions": 0, "succeeded": 0, "failed": 0, "latencies": [], "tokens": 0},
        )
        bucket["executions"] += 1
        if e.status == ExecutionStatus.SUCCEEDED:
            bucket["succeeded"] += 1
        elif e.status in {ExecutionStatus.FAILED, ExecutionStatus.TIMED_OUT}:
            bucket["failed"] += 1
        if e.latency_ms > 0:
            bucket["latencies"].append(float(e.latency_ms))
        bucket["tokens"] += int(e.prompt_tokens) + int(e.completion_tokens)

    agent_rows = []
    for name, stats in sorted(agent_buckets.items()):
        finished = stats["succeeded"] + stats["failed"]
        rate = round((stats["succeeded"] / finished) * 100.0, 1) if finished > 0 else 0.0
        avg_lat = (
            round(sum(stats["latencies"]) / len(stats["latencies"]), 1)
            if stats["latencies"]
            else 0.0
        )
        agent_rows.append(
            {
                "agent_name": name,
                "executions": stats["executions"],
                "succeeded": stats["succeeded"],
                "failed": stats["failed"],
                "success_rate": rate,
                "avg_latency_ms": avg_lat,
                "total_tokens": stats["tokens"],
            }
        )
    agent_metrics_df = (
        pd.DataFrame(agent_rows).sort_values("executions", ascending=False)
        if agent_rows
        else pd.DataFrame(
            columns=[
                "agent_name",
                "executions",
                "succeeded",
                "failed",
                "success_rate",
                "avg_latency_ms",
                "total_tokens",
            ]
        )
    )

    # 5. Team metrics across assigned conversations
    team_buckets: dict[str, dict[str, Any]] = {}
    for u_id, user_obj in team_users.items():
        team_buckets[u_id] = {
            "member_name": user_obj.full_name,
            "role": user_obj.role.value,
            "assigned_conversations": 0,
            "resolved_conversations": 0,
            "latencies": [],
        }
    for conv in conversations:
        assignee_key = str(conv.assigned_user_id) if conv.assigned_user_id else "unassigned"
        if assignee_key not in team_buckets:
            team_buckets[assignee_key] = {
                "member_name": "Unassigned" if assignee_key == "unassigned" else assignee_key,
                "role": "-",
                "assigned_conversations": 0,
                "resolved_conversations": 0,
                "latencies": [],
            }
        tb = team_buckets[assignee_key]
        tb["assigned_conversations"] += 1
        if conv.status.value in _RESOLVED_CONV_STATUSES:
            tb["resolved_conversations"] += 1
        if conv.last_response_time_ms is not None and conv.last_response_time_ms >= 0:
            tb["latencies"].append(float(conv.last_response_time_ms))

    team_rows = []
    for tb in team_buckets.values():
        assigned = tb["assigned_conversations"]
        resolved = tb["resolved_conversations"]
        if assigned == 0 and tb["role"] == "-":
            continue
        res_rate = round((resolved / assigned) * 100.0, 1) if assigned > 0 else 0.0
        avg_lat = (
            round(sum(tb["latencies"]) / len(tb["latencies"]), 1) if tb["latencies"] else 0.0
        )
        team_rows.append(
            {
                "member_name": tb["member_name"],
                "role": tb["role"],
                "assigned_conversations": assigned,
                "resolved_conversations": resolved,
                "resolution_rate": res_rate,
                "avg_response_time_ms": avg_lat,
            }
        )
    team_metrics_df = (
        pd.DataFrame(team_rows).sort_values("assigned_conversations", ascending=False)
        if team_rows
        else pd.DataFrame(
            columns=[
                "member_name",
                "role",
                "assigned_conversations",
                "resolved_conversations",
                "resolution_rate",
                "avg_response_time_ms",
            ]
        )
    )

    # 6. Workflow metrics
    wf_buckets: dict[str, dict[str, int]] = {}
    for wexec in wf_execs:
        wf_obj = workflows_by_id.get(str(wexec.workflow_id))
        wf_label = (
            wf_obj.name
            if wf_obj
            else (wexec.run_name or wexec.pipeline_type or "Orchestration Pipeline")
        )
        wb = wf_buckets.setdefault(
            wf_label,
            {"runs": 0, "succeeded": 0, "awaiting_approval": 0, "failed": 0},
        )
        wb["runs"] += 1
        if wexec.status == ExecutionStatus.SUCCEEDED:
            wb["succeeded"] += 1
        elif wexec.status == ExecutionStatus.AWAITING_APPROVAL:
            wb["awaiting_approval"] += 1
        elif wexec.status in {ExecutionStatus.FAILED, ExecutionStatus.TIMED_OUT}:
            wb["failed"] += 1

    wf_rows = []
    for wf_label, wb in sorted(wf_buckets.items()):
        terminal = wb["succeeded"] + wb["failed"]
        rate = round((wb["succeeded"] / terminal) * 100.0, 1) if terminal > 0 else 0.0
        wf_rows.append(
            {
                "workflow_name": wf_label,
                "runs": wb["runs"],
                "succeeded": wb["succeeded"],
                "awaiting_approval": wb["awaiting_approval"],
                "failed": wb["failed"],
                "success_rate": rate,
            }
        )
    workflow_metrics_df = (
        pd.DataFrame(wf_rows).sort_values("runs", ascending=False)
        if wf_rows
        else pd.DataFrame(
            columns=[
                "workflow_name",
                "runs",
                "succeeded",
                "awaiting_approval",
                "failed",
                "success_rate",
            ]
        )
    )

    # 7. Automation summary (agent executions vs workflow runs)
    agent_succ = sum(1 for e in agent_execs if e.status == ExecutionStatus.SUCCEEDED)
    agent_fail = sum(
        1 for e in agent_execs if e.status in {ExecutionStatus.FAILED, ExecutionStatus.TIMED_OUT}
    )
    wf_succ = sum(1 for w in wf_execs if w.status == ExecutionStatus.SUCCEEDED)
    wf_fail = sum(
        1 for w in wf_execs if w.status in {ExecutionStatus.FAILED, ExecutionStatus.TIMED_OUT}
    )
    automation_rows = [
        {
            "category": "Agent Executions",
            "total": len(agent_execs),
            "succeeded": agent_succ,
            "failed": agent_fail,
            "success_rate": round((agent_succ / (agent_succ + agent_fail)) * 100.0, 1)
            if (agent_succ + agent_fail) > 0
            else 0.0,
        },
        {
            "category": "Workflow Runs",
            "total": len(wf_execs),
            "succeeded": wf_succ,
            "failed": wf_fail,
            "success_rate": round((wf_succ / (wf_succ + wf_fail)) * 100.0, 1)
            if (wf_succ + wf_fail) > 0
            else 0.0,
        },
    ]
    automation_df = pd.DataFrame(automation_rows)

    # 8. Export summary CSV dataframe
    export_rows = [
        {"section": "Summary", "name": "Data Scope", "value": scope},
        {"section": "Summary", "name": "Date Range", "value": f"{start_date or 'All'} to {end_date or 'All'}"},
        {"section": "Summary", "name": "Total Conversations", "value": str(total_convs)},
        {"section": "Summary", "name": "Resolved Conversations", "value": str(resolved_convs)},
        {"section": "Summary", "name": "Resolution Rate (%)", "value": str(resolution_rate if resolution_rate is not None else "N/A")},
        {"section": "Summary", "name": "Avg Response Time (ms)", "value": str(avg_response_time_ms if avg_response_time_ms is not None else "N/A")},
        {"section": "Summary", "name": "Satisfaction Score", "value": str(satisfaction_score if satisfaction_score is not None else "N/A")},
        {"section": "Summary", "name": "Total Agent Executions", "value": str(len(agent_execs))},
        {"section": "Summary", "name": "Total Workflow Runs", "value": str(len(wf_execs))},
        {"section": "Summary", "name": "Automation Success Rate (%)", "value": str(automation_success_rate if automation_success_rate is not None else "N/A")},
        {"section": "Summary", "name": "Total Tokens Consumed", "value": str(total_tokens)},
        {"section": "Summary", "name": "AI Calls Count", "value": str(ai_calls_count)},
        {"section": "Summary", "name": "Estimated AI Cost USD (estimate)", "value": f"{estimated_cost_usd:.6f}"},
    ]
    for _, row in agent_metrics_df.iterrows():
        export_rows.append(
            {
                "section": "Agent",
                "name": str(row["agent_name"]),
                "value": f"runs={row['executions']}, success={row['success_rate']}%, tokens={row['total_tokens']}",
            }
        )
    for _, row in workflow_metrics_df.iterrows():
        export_rows.append(
            {
                "section": "Workflow",
                "name": str(row["workflow_name"]),
                "value": f"runs={row['runs']}, success={row['success_rate']}%, pending={row['awaiting_approval']}",
            }
        )
    export_df = pd.DataFrame(export_rows)

    metrics = DetailedAnalyticsMetrics(
        data_scope=scope,
        start_date=start_date.isoformat() if start_date else "All",
        end_date=end_date.isoformat() if end_date else "All",
        total_conversations=total_convs,
        resolved_conversations=resolved_convs,
        resolution_rate=resolution_rate,
        avg_response_time_ms=avg_response_time_ms,
        satisfaction_score=satisfaction_score,
        total_agent_executions=len(agent_execs),
        total_workflow_executions=len(wf_execs),
        automation_success_rate=automation_success_rate,
        total_tokens=total_tokens,
        production_record_count=prod_count,
        demo_record_count=demo_count,
        ai_calls_count=ai_calls_count,
        estimated_cost_usd=estimated_cost_usd,
    )
    return DetailedAnalyticsData(
        metrics=metrics,
        volume_by_day=volume_df,
        response_time_by_day=rt_df,
        sentiment_distribution=sentiment_df,
        agent_metrics=agent_metrics_df,
        team_metrics=team_metrics_df,
        workflow_metrics=workflow_metrics_df,
        automation_summary=automation_df,
        export_rows=export_df,
        ai_usage_by_day=ai_usage_df,
    )


def build_analytics_csv(report: DetailedAnalyticsData) -> bytes:
    """Serialize detailed analytics summary and breakdowns into UTF-8 CSV bytes."""
    return report.export_rows.to_csv(index=False).encode("utf-8")


def build_analytics_markdown_report(
    report: DetailedAnalyticsData,
    *,
    organization_name: str = "Workspace",
) -> str:
    """Generate a structured, factual Markdown report from `DetailedAnalyticsData`."""
    m = report.metrics
    lines = [
        f"# AgentFlow Analytics Report — {organization_name}",
        "",
        f"- **Data Scope:** `{m.data_scope.upper()}` (Production records: {m.production_record_count}, Demo records: {m.demo_record_count})",
        f"- **Date Window:** {m.start_date} to {m.end_date}",
        "",
        "## Core CX & Automation Metrics",
        "",
        f"- **Total Conversations:** {m.total_conversations}",
        f"- **Resolved Conversations:** {m.resolved_conversations}",
        f"- **Resolution Rate:** {f'{m.resolution_rate:.1f}%' if m.resolution_rate is not None else 'No data'}",
        f"- **Average Response Time:** {f'{m.avg_response_time_ms:.1f} ms' if m.avg_response_time_ms is not None else 'No data'}",
        f"- **Satisfaction Score:** {f'{m.satisfaction_score:.2f} / 5' if m.satisfaction_score is not None else 'No ratings yet'}",
        f"- **Agent Executions:** {m.total_agent_executions}",
        f"- **Workflow Runs:** {m.total_workflow_executions}",
        f"- **Automation Success Rate:** {f'{m.automation_success_rate:.1f}%' if m.automation_success_rate is not None else 'No completed runs'}",
        f"- **Total AI Tokens:** {m.total_tokens:,}",
        "",
        "## Sentiment Distribution",
        "",
    ]
    if report.sentiment_distribution.empty:
        lines.append("_No conversation sentiment records in selected range._")
    else:
        for _, row in report.sentiment_distribution.iterrows():
            lines.append(f"- **{row['sentiment']}**: {int(row['count'])}")

    lines.extend(["", "## Agent Performance", ""])
    if report.agent_metrics.empty:
        lines.append("_No agent executions recorded in selected range._")
    else:
        for _, row in report.agent_metrics.iterrows():
            lines.append(
                f"- **{row['agent_name']}**: {int(row['executions'])} runs, "
                f"{row['success_rate']}% success, {row['avg_latency_ms']} ms avg latency, "
                f"{int(row['total_tokens'])} tokens"
            )

    lines.extend(["", "## Workflow Execution Summary", ""])
    if report.workflow_metrics.empty:
        lines.append("_No workflow runs recorded in selected range._")
    else:
        for _, row in report.workflow_metrics.iterrows():
            lines.append(
                f"- **{row['workflow_name']}**: {int(row['runs'])} runs, "
                f"{row['success_rate']}% success, {int(row['awaiting_approval'])} awaiting approval"
            )

    lines.append("")
    return "\n".join(lines)
