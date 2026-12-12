"""Thread-pooled DAG step executor with timeouts, retries, limits, and approval gates."""

from __future__ import annotations

import time
from concurrent.futures import Future, ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable

from config.logging_config import get_logger
from models.agent import ExecutionStatus
from models.base import utc_now

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class ExecutionLimits:
    """Safety budgets enforced on every orchestration DAG run."""

    max_steps: int = 20
    max_duration_seconds: float = 60.0
    max_tokens: int = 20_000
    max_workers: int = 4


@dataclass(frozen=True, slots=True)
class StepOutcome:
    """Result returned by a single step runner callable."""

    ok: bool
    output_data: dict[str, Any] = field(default_factory=dict)
    output_preview: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    error: str | None = None
    timed_out: bool = False


@dataclass(frozen=True, slots=True)
class StepSpec:
    """Declarative specification for one node in a DAG pipeline."""

    step_id: str
    name: str
    agent_key: str
    agent_name: str
    depends_on: tuple[str, ...]
    runner: Callable[[dict[str, dict[str, Any]]], StepOutcome]
    timeout_seconds: float = 20.0
    max_retries: int = 1
    retry_backoff_seconds: float = 0.2
    is_approval_gate: bool = False


@dataclass
class StepState:
    """Mutable runtime state for a single DAG step."""

    step_id: str
    name: str
    agent_key: str
    agent_name: str
    sequence_order: int
    depends_on: tuple[str, ...]
    status: ExecutionStatus = ExecutionStatus.PENDING
    attempts: int = 0
    latency_ms: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    output_data: dict[str, Any] = field(default_factory=dict)
    output_preview: str = ""
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class DAGRunResult:
    """Final or paused outcome of executing a DAG."""

    status: ExecutionStatus
    steps: list[StepState]
    total_tokens: int
    duration_ms: int
    error_message: str | None = None
    awaiting_step_id: str | None = None


class DAGValidationError(ValueError):
    """Raised when a DAG definition is invalid, cyclic, or exceeds `max_steps`."""


def validate_dag(steps: list[StepSpec], max_steps: int) -> list[StepSpec]:
    """Validate step IDs, dependencies, acyclicity, and return topological order."""
    if not steps:
        raise DAGValidationError("Pipeline must contain at least one step.")
    if len(steps) > max_steps:
        raise DAGValidationError(f"Pipeline has {len(steps)} steps, exceeding limit of {max_steps}.")

    by_id: dict[str, StepSpec] = {}
    for step in steps:
        if step.step_id in by_id:
            raise DAGValidationError(f"Duplicate step_id '{step.step_id}'.")
        by_id[step.step_id] = step

    for step in steps:
        for dep in step.depends_on:
            if dep not in by_id:
                raise DAGValidationError(
                    f"Step '{step.step_id}' depends on unknown step '{dep}'."
                )

    # Topological sort (Kahn's algorithm)
    in_degree = {s.step_id: len(s.depends_on) for s in steps}
    dependents: dict[str, list[str]] = {s.step_id: [] for s in steps}
    for s in steps:
        for dep in s.depends_on:
            dependents[dep].append(s.step_id)

    queue = [s.step_id for s in steps if in_degree[s.step_id] == 0]
    ordered: list[StepSpec] = []
    while queue:
        current = queue.pop(0)
        ordered.append(by_id[current])
        for nxt in dependents[current]:
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                queue.append(nxt)

    if len(ordered) != len(steps):
        raise DAGValidationError("Pipeline dependency graph contains a cycle.")
    return ordered


def _run_step_with_retries(
    spec: StepSpec,
    upstream_outputs: dict[str, dict[str, Any]],
    deadline_monotonic: float,
) -> tuple[ExecutionStatus, int, int, StepOutcome]:
    """Execute a step with per-step timeout and exponential-backoff retries."""
    attempts = 0
    total_prompt_tokens = 0
    total_completion_tokens = 0
    last_outcome = StepOutcome(ok=False, error="Step did not execute.")

    for attempt_idx in range(spec.max_retries + 1):
        attempts = attempt_idx + 1
        remaining_run = deadline_monotonic - time.monotonic()
        if remaining_run <= 0:
            return (
                ExecutionStatus.TIMED_OUT,
                attempts,
                total_prompt_tokens + total_completion_tokens,
                StepOutcome(
                    ok=False,
                    timed_out=True,
                    error=f"Run duration limit reached before executing '{spec.name}'.",
                ),
            )

        effective_timeout = min(spec.timeout_seconds, remaining_run)
        pool = ThreadPoolExecutor(max_workers=1)
        fut = pool.submit(spec.runner, upstream_outputs)
        try:
            outcome = fut.result(timeout=effective_timeout)
            pool.shutdown(wait=False, cancel_futures=True)
        except FuturesTimeoutError:
            fut.cancel()
            pool.shutdown(wait=False, cancel_futures=True)
            last_outcome = StepOutcome(
                ok=False,
                timed_out=True,
                error=f"Step '{spec.name}' timed out after {effective_timeout:.2f}s.",
            )
            logger.warning(
                "Step '%s' timed out on attempt %d/%d",
                spec.step_id,
                attempts,
                spec.max_retries + 1,
            )
        except Exception as exc:  # noqa: BLE001
            pool.shutdown(wait=False, cancel_futures=True)
            last_outcome = StepOutcome(
                ok=False,
                error=f"Unhandled exception in '{spec.name}': {exc}",
            )
            logger.warning(
                "Step '%s' raised %s on attempt %d/%d",
                spec.step_id,
                type(exc).__name__,
                attempts,
                spec.max_retries + 1,
            )
        else:
            total_prompt_tokens += outcome.prompt_tokens
            total_completion_tokens += outcome.completion_tokens
            last_outcome = outcome
            if outcome.ok:
                return (
                    ExecutionStatus.SUCCEEDED,
                    attempts,
                    total_prompt_tokens + total_completion_tokens,
                    outcome,
                )
            logger.warning(
                "Step '%s' failed on attempt %d/%d: %s",
                spec.step_id,
                attempts,
                spec.max_retries + 1,
                outcome.error,
            )

        if attempt_idx < spec.max_retries:
            backoff = min(spec.retry_backoff_seconds * (2**attempt_idx), max(0.0, deadline_monotonic - time.monotonic()))
            if backoff > 0:
                time.sleep(backoff)

    final_status = ExecutionStatus.TIMED_OUT if last_outcome.timed_out else ExecutionStatus.FAILED
    return (
        final_status,
        attempts,
        total_prompt_tokens + total_completion_tokens,
        StepOutcome(
            ok=False,
            timed_out=last_outcome.timed_out,
            prompt_tokens=total_prompt_tokens,
            completion_tokens=total_completion_tokens,
            error=last_outcome.error or f"Step '{spec.name}' failed.",
        ),
    )


def execute_dag(
    steps: list[StepSpec],
    *,
    limits: ExecutionLimits | None = None,
    initial_states: dict[str, StepState] | None = None,
    on_step_update: Callable[[StepState], None] | None = None,
) -> DAGRunResult:
    """Execute a validated DAG with thread pooling, limits, and human approval pauses."""
    cfg = limits or ExecutionLimits()
    ordered_specs = validate_dag(steps, max_steps=cfg.max_steps)

    states: dict[str, StepState] = {}
    for seq, spec in enumerate(ordered_specs, start=1):
        if initial_states and spec.step_id in initial_states:
            existing = initial_states[spec.step_id]
            states[spec.step_id] = existing
        else:
            states[spec.step_id] = StepState(
                step_id=spec.step_id,
                name=spec.name,
                agent_key=spec.agent_key,
                agent_name=spec.agent_name,
                sequence_order=seq,
                depends_on=spec.depends_on,
                status=ExecutionStatus.PENDING,
            )

    def _emit(st_obj: StepState) -> None:
        if on_step_update is not None:
            on_step_update(st_obj)

    for s in states.values():
        if s.status == ExecutionStatus.PENDING:
            _emit(s)

    start_monotonic = time.monotonic()
    deadline_monotonic = start_monotonic + cfg.max_duration_seconds
    total_tokens = sum(s.prompt_tokens + s.completion_tokens for s in states.values())

    active_futures: dict[Future[tuple[ExecutionStatus, int, int, StepOutcome]], tuple[StepSpec, float]] = {}
    paused_for_approval: str | None = None
    limit_error: str | None = None

    with ThreadPoolExecutor(max_workers=max(1, cfg.max_workers)) as pool:
        while True:
            # 1. Propagate upstream failures / cancellations to downstream pending steps
            changed = True
            while changed:
                changed = False
                for spec in ordered_specs:
                    st_obj = states[spec.step_id]
                    if st_obj.status != ExecutionStatus.PENDING:
                        continue
                    failed_deps = [
                        dep
                        for dep in spec.depends_on
                        if states[dep].status
                        in {
                            ExecutionStatus.FAILED,
                            ExecutionStatus.TIMED_OUT,
                            ExecutionStatus.CANCELLED,
                        }
                    ]
                    if failed_deps:
                        st_obj.status = ExecutionStatus.CANCELLED
                        st_obj.error_message = (
                            f"Cancelled because upstream step '{failed_deps[0]}' did not succeed."
                        )
                        st_obj.completed_at = utc_now()
                        _emit(st_obj)
                        changed = True

            # 2. Check global budget limits
            if total_tokens > cfg.max_tokens and limit_error is None:
                limit_error = f"Token limit exceeded ({total_tokens} > {cfg.max_tokens})."
            elif time.monotonic() > deadline_monotonic and limit_error is None:
                limit_error = f"Run exceeded max duration of {cfg.max_duration_seconds:.1f}s."

            if limit_error is not None:
                for spec in ordered_specs:
                    st_obj = states[spec.step_id]
                    if st_obj.status == ExecutionStatus.PENDING:
                        st_obj.status = ExecutionStatus.CANCELLED
                        st_obj.error_message = limit_error
                        st_obj.completed_at = utc_now()
                        _emit(st_obj)

            # 3. Schedule ready steps if not paused and no limit error
            if paused_for_approval is None and limit_error is None:
                for spec in ordered_specs:
                    st_obj = states[spec.step_id]
                    if st_obj.status != ExecutionStatus.PENDING:
                        continue
                    if all(states[dep].status == ExecutionStatus.SUCCEEDED for dep in spec.depends_on):
                        if spec.is_approval_gate:
                            st_obj.status = ExecutionStatus.AWAITING_APPROVAL
                            st_obj.started_at = st_obj.started_at or utc_now()
                            paused_for_approval = spec.step_id
                            _emit(st_obj)
                            break

                        upstream_outputs = {
                            sid: dict(st_item.output_data)
                            for sid, st_item in states.items()
                            if st_item.status == ExecutionStatus.SUCCEEDED
                        }
                        st_obj.status = ExecutionStatus.RUNNING
                        st_obj.started_at = utc_now()
                        _emit(st_obj)
                        fut = pool.submit(
                            _run_step_with_retries,
                            spec,
                            upstream_outputs,
                            deadline_monotonic,
                        )
                        active_futures[fut] = (spec, time.monotonic())

            if not active_futures:
                break

            # Wait for at least one running step to complete
            done_fut = next(iter(active_futures))
            # Poll in completion order safely
            from concurrent.futures import wait, FIRST_COMPLETED

            done_set, _ = wait(active_futures.keys(), return_when=FIRST_COMPLETED)
            for fut in done_set:
                spec, step_started_mono = active_futures.pop(fut)
                st_obj = states[spec.step_id]
                elapsed_ms = max(1, int((time.monotonic() - step_started_mono) * 1000))
                try:
                    final_status, attempts, _, outcome = fut.result()
                except Exception as exc:  # noqa: BLE001
                    final_status = ExecutionStatus.FAILED
                    attempts = 1
                    outcome = StepOutcome(ok=False, error=str(exc))

                st_obj.status = final_status
                st_obj.attempts = attempts
                st_obj.latency_ms = elapsed_ms
                st_obj.prompt_tokens = outcome.prompt_tokens
                st_obj.completion_tokens = outcome.completion_tokens
                st_obj.output_data = dict(outcome.output_data)
                st_obj.output_preview = outcome.output_preview[:1000]
                st_obj.error_message = outcome.error[:1000] if outcome.error else None
                st_obj.completed_at = utc_now()
                total_tokens += outcome.prompt_tokens + outcome.completion_tokens
                _emit(st_obj)

    ordered_states = [states[s.step_id] for s in ordered_specs]
    duration_ms = max(1, int((time.monotonic() - start_monotonic) * 1000))

    if limit_error is not None:
        return DAGRunResult(
            status=ExecutionStatus.TIMED_OUT if "duration" in limit_error.lower() else ExecutionStatus.FAILED,
            steps=ordered_states,
            total_tokens=total_tokens,
            duration_ms=duration_ms,
            error_message=limit_error,
        )

    failed = [s for s in ordered_states if s.status == ExecutionStatus.FAILED]
    timed_out = [s for s in ordered_states if s.status == ExecutionStatus.TIMED_OUT]
    awaiting = [s for s in ordered_states if s.status == ExecutionStatus.AWAITING_APPROVAL]

    if failed:
        reasons = "; ".join(f"{s.name}: {s.error_message}" for s in failed if s.error_message)
        return DAGRunResult(
            status=ExecutionStatus.FAILED,
            steps=ordered_states,
            total_tokens=total_tokens,
            duration_ms=duration_ms,
            error_message=reasons or "One or more steps failed.",
        )
    if timed_out:
        reasons = "; ".join(f"{s.name}: {s.error_message}" for s in timed_out if s.error_message)
        return DAGRunResult(
            status=ExecutionStatus.TIMED_OUT,
            steps=ordered_states,
            total_tokens=total_tokens,
            duration_ms=duration_ms,
            error_message=reasons or "One or more steps timed out.",
        )
    if awaiting:
        return DAGRunResult(
            status=ExecutionStatus.AWAITING_APPROVAL,
            steps=ordered_states,
            total_tokens=total_tokens,
            duration_ms=duration_ms,
            awaiting_step_id=awaiting[0].step_id,
        )

    return DAGRunResult(
        status=ExecutionStatus.SUCCEEDED,
        steps=ordered_states,
        total_tokens=total_tokens,
        duration_ms=duration_ms,
    )
