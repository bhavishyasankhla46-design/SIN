"""Command Center telemetry aggregation strictly scoped by `organization_id` and date range."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timezone
from typing import Any

import pandas as pd
from bson import ObjectId
from pymongo import DESCENDING
from pymongo.database import Database

from config.permissions import require_permission
from database import collections as col
from database.connection import get_database
from database.repositories import (
    AgentExecutionRepository,
    AIAgentRepository,
    AssistantTaskRepository,
    AuditLogRepository,
    ConversationRepository,
    WorkflowExecutionRepository,
    coerce_object_id,
)
from models.agent import AgentStatus, ExecutionStatus
from models.user import UserRole


@dataclass(frozen=True, slots=True)
class CommandCenterMetrics:
    """Real database metrics for the Command Center (`app_pages/dashboard.py`)."""

    active_agents: int
    total_conversations: int
    tasks_completed: int
    pending_tasks: int
    workflow_activity: int
    automation_success_rate: float | None
    demo_records_present: bool


@dataclass(frozen=True, slots=True)
class CommandCenterData:
    """Metrics, Plotly-ready DataFrames, and Recent Activity Feed."""

    metrics: CommandCenterMetrics
    conversations_by_day: pd.DataFrame
    automation_outcomes: pd.DataFrame
    recent_activity: list[dict[str, str]]


def _to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _in_window(ts: datetime | None, start_dt: datetime | None, end_dt: datetime | None) -> bool:
    if ts is None:
        return False
    utc_ts = _to_utc(ts)
    if start_dt is not None and utc_ts < start_dt:
        return False
    if end_dt is not None and utc_ts > end_dt:
        return False
    return True


def compute_command_center(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    start_date: date | None = None,
    end_date: date | None = None,
    include_demo: bool = False,
    db: Database | None = None,
) -> CommandCenterData:
    """Aggregate Command Center metrics, charts, and activity feed strictly for `organization_id`."""
    require_permission(actor_role, "overview:read")
    if start_date and end_date and start_date > end_date:
        raise ValueError("start_date cannot be after end_date.")

    start_dt = datetime.combine(start_date, time.min, tzinfo=timezone.utc) if start_date else None
    end_dt = datetime.combine(end_date, time.max, tzinfo=timezone.utc) if end_date else None

    org_oid = coerce_object_id(organization_id, "organization_id")
    target_db = db if db is not None else get_database()
    filt: dict[str, Any] = {} if include_demo else {"is_demo": {"$ne": True}}

    agents = AIAgentRepository(target_db[col.AI_AGENTS]).find_many(org_oid, filters=filt, limit=200)
    conversations = [
        c
        for c in ConversationRepository(target_db[col.CONVERSATIONS]).find_many(org_oid, filters=filt, limit=500)
        if _in_window(c.created_at, start_dt, end_dt)
    ]
    tasks = [
        t
        for t in AssistantTaskRepository(target_db[col.ASSISTANT_TASKS]).find_many(org_oid, filters=filt, limit=500)
        if _in_window(t.created_at, start_dt, end_dt)
    ]
    agent_execs = [
        e
        for e in AgentExecutionRepository(target_db[col.AGENT_EXECUTIONS]).find_many(org_oid, filters=filt, limit=500)
        if _in_window(e.created_at, start_dt, end_dt)
    ]
    wf_execs = [
        w
        for w in WorkflowExecutionRepository(target_db[col.WORKFLOW_EXECUTIONS]).find_many(org_oid, filters=filt, limit=500)
        if _in_window(w.created_at, start_dt, end_dt)
    ]
    audits = [
        a
        for a in AuditLogRepository(target_db[col.AUDIT_LOGS]).find_many(
            org_oid, sort=[("created_at", DESCENDING)], limit=100
        )
        if _in_window(a.created_at, start_dt, end_dt)
    ]

    active_agents = sum(1 for a in agents if a.status == AgentStatus.ACTIVE)
    total_conversations = len(conversations)
    tasks_completed = (
        sum(1 for t in tasks if t.status == ExecutionStatus.SUCCEEDED)
        + sum(1 for e in agent_execs if e.status == ExecutionStatus.SUCCEEDED)
    )
    pending_tasks = (
        sum(1 for t in tasks if t.status in {ExecutionStatus.QUEUED, ExecutionStatus.PENDING, ExecutionStatus.RUNNING, ExecutionStatus.AWAITING_APPROVAL})
        + sum(1 for w in wf_execs if w.status in {ExecutionStatus.QUEUED, ExecutionStatus.PENDING, ExecutionStatus.RUNNING, ExecutionStatus.AWAITING_APPROVAL})
    )
    workflow_activity = len(wf_execs)

    terminal_statuses = [
        item.status
        for item in (*agent_execs, *wf_execs)
        if item.status in {ExecutionStatus.SUCCEEDED, ExecutionStatus.FAILED, ExecutionStatus.TIMED_OUT}
    ]
    automation_success_rate = (
        round((sum(1 for s in terminal_statuses if s == ExecutionStatus.SUCCEEDED) / len(terminal_statuses)) * 100.0, 1)
        if terminal_statuses
        else None
    )
    demo_present = any(
        getattr(item, "is_demo", False)
        for item in (*agents, *conversations, *tasks, *agent_execs, *wf_execs)
    )

    if conversations:
        conv_df = (
            pd.DataFrame([{"date": _to_utc(c.created_at).date().isoformat()} for c in conversations])
            .groupby("date", as_index=False)
            .size()
            .rename(columns={"size": "count"})
            .sort_values("date")
        )
    else:
        conv_df = pd.DataFrame(columns=["date", "count"])

    outcome_rows = [{"status": item.status.value} for item in (*agent_execs, *wf_execs)]
    if outcome_rows:
        outcomes_df = (
            pd.DataFrame(outcome_rows)
            .groupby("status", as_index=False)
            .size()
            .rename(columns={"size": "count"})
        )
    else:
        outcomes_df = pd.DataFrame(columns=["status", "count"])

    activity: list[tuple[datetime, dict[str, str]]] = []
    for log in audits[:25]:
        activity.append(
            (
                _to_utc(log.created_at),
                {
                    "timestamp": _to_utc(log.created_at).strftime("%Y-%m-%d %H:%M UTC"),
                    "source": "Audit",
                    "summary": f"{log.action} ({log.resource_type})",
                    "status": "logged",
                },
            )
        )
    for ex in agent_execs[:20]:
        activity.append(
            (
                _to_utc(ex.created_at),
                {
                    "timestamp": _to_utc(ex.created_at).strftime("%Y-%m-%d %H:%M UTC"),
                    "source": ex.agent_name or "AI Agent",
                    "summary": ex.input_preview[:80] or ex.step_name or "Agent execution",
                    "status": ex.status.value,
                },
            )
        )
    for w in wf_execs[:20]:
        activity.append(
            (
                _to_utc(w.created_at),
                {
                    "timestamp": _to_utc(w.created_at).strftime("%Y-%m-%d %H:%M UTC"),
                    "source": "Workflow",
                    "summary": w.run_name or w.pipeline_type,
                    "status": w.status.value,
                },
            )
        )
    activity.sort(key=lambda pair: pair[0], reverse=True)
    recent_feed = [entry for _, entry in activity[:25]]

    return CommandCenterData(
        metrics=CommandCenterMetrics(
            active_agents=active_agents,
            total_conversations=total_conversations,
            tasks_completed=tasks_completed,
            pending_tasks=pending_tasks,
            workflow_activity=workflow_activity,
            automation_success_rate=automation_success_rate,
            demo_records_present=demo_present,
        ),
        conversations_by_day=conv_df,
        automation_outcomes=outcomes_df,
        recent_activity=recent_feed,
    )
