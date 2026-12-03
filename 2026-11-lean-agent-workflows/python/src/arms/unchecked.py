"""Arm 0: Naive instruction-only controller lacking DB, hash, DAG, and fencing guards."""

from __future__ import annotations

from typing import Any, Callable

from python.src.models import (
    TRIZ_MATRIX_V1,
    TRIZ_STAGES,
    PolicyDecision,
    PolicyRequest,
    PolicyRule,
    TaskModel,
    TransitionResult,
    TrizResult,
    TrizState,
    WorkflowState,
)


class UncheckedController:
    """Naive in-memory workflow controller representing an unguarded agent loop."""

    name = "Arm 0 (Unchecked)"

    def __init__(self, wip_limit: int = 2) -> None:
        self.wip_limit = wip_limit
        self._tasks: dict[str, TaskModel] = {}
        self._audit_log: list[dict[str, Any]] = []
        self._commit_log: list[dict[str, Any]] = []
        self._lease_counter = 0

    def close(self) -> None:
        """Release controller resources (no-op for in-memory controller)."""

    def get_state(self) -> WorkflowState:
        """Return the current workflow state."""
        return WorkflowState(
            wip_limit=self.wip_limit,
            tasks=[task.model_copy(deep=True) for task in self._tasks.values()],
        )

    def get_task(self, task_id: str) -> TaskModel | None:
        """Return a copy of the task if present."""
        task = self._tasks.get(task_id)
        return task.model_copy(deep=True) if task is not None else None

    def get_audit_count(self) -> int:
        """Return total recorded audit entries."""
        return len(self._audit_log)

    def get_commit_log(self) -> list[dict[str, Any]]:
        """Return all recorded merge commits."""
        return list(self._commit_log)

    def step(self, action: dict[str, Any]) -> TransitionResult:
        """Execute a workflow action without enforcing uniqueness, WIP, hash, or SoD guards."""
        action_type = action["type"]
        task_id = action["taskId"]

        if action_type == "create":
            task = TaskModel(
                id=task_id,
                status="created",
                author=action["author"],
                artifact_hash=action["hash"],
                deps=list(action.get("deps", [])),
                audit_count=1,
            )
            self._tasks[task_id] = task
            self._record_audit(task_id, action_type, action["author"], "created")
            return TransitionResult(ok=True, reason="accepted", task=task.model_copy(deep=True))

        task = self._tasks.get(task_id)
        if task is None:
            return TransitionResult(ok=False, reason="task_not_found")

        if action_type == "specify":
            task.artifact_hash = action["hash"]
            task.status = "specified"
        elif action_type == "approve_spec":
            task.spec_approved_hash = action["hash"]
            if action["reviewer"] not in task.reviewers:
                task.reviewers.append(action["reviewer"])
            task.status = "spec_approved"
        elif action_type == "claim":
            # Naive controller overwrites existing owner and ignores wip_limit.
            self._lease_counter += 1
            task.owner = action["worker"]
            task.fence_token = self._lease_counter
            task.status = "claimed"
        elif action_type == "implement":
            task.artifact_hash = action["hash"]
            task.status = "implemented"
        elif action_type == "record_test":
            if action["passed"]:
                task.test_hash = action["hash"]
                task.status = "tested"
        elif action_type == "approve_review":
            if action["reviewer"] not in task.reviewers:
                task.reviewers.append(action["reviewer"])
            task.review_hash = action["hash"]
            task.status = "reviewed"
        elif action_type == "merge":
            task.status = "merged"
            self._commit_log.append(
                {
                    "task_id": task_id,
                    "actor": action["actor"],
                    "fence_token": task.fence_token,
                }
            )
        elif action_type == "release":
            task.status = "released"
        elif action_type == "reclaim":
            task.owner = None
            task.status = "spec_approved"
        elif action_type == "revise":
            # Naive controller updates hash without clearing stale approvals or DAG dependents.
            task.artifact_hash = action["newHash"]
        elif action_type == "cancel":
            task.owner = None
            task.status = "cancelled"
        else:
            return TransitionResult(ok=False, reason=f"unknown_action:{action_type}")

        task.audit_count += 1
        actor = str(
            action.get("actor")
            or action.get("worker")
            or action.get("reviewer")
            or "system"
        )
        self._record_audit(task_id, action_type, actor, task.status)
        return TransitionResult(
            ok=True,
            reason="accepted",
            task=task.model_copy(deep=True),
            fence_token=task.fence_token,
        )

    def _record_audit(
        self, task_id: str, action_type: str, actor: str, to_status: str
    ) -> None:
        self._audit_log.append(
            {
                "task_id": task_id,
                "action_type": action_type,
                "actor": actor,
                "to_status": to_status,
            }
        )

    def dag_invalidate(
        self, edges: list[tuple[str, str]] | list[list[str]], changed: str
    ) -> list[str]:
        """Naive 1-hop invalidation that misses multi-hop transitive dependents."""
        return sorted({str(v) for u, v in edges if str(u) == changed and str(v) != changed})

    def eval_policy(
        self, rules: list[PolicyRule], request: PolicyRequest
    ) -> PolicyDecision:
        """Naive first-match policy evaluator where an early permit shadows later forbids."""
        for rule in rules:
            if rule.matches(request.principal, request.action):
                if rule.effect == "permit":
                    return PolicyDecision(decision="allow", reason="first_match_permit")
                return PolicyDecision(decision="deny", reason="first_match_forbid")
        return PolicyDecision(decision="deny", reason="default_deny")

    def triz_lookup(
        self,
        version: str,
        improving: int,
        worsening: int,
        matrix_override: dict[tuple[int, int], tuple[int, ...]] | None = None,
    ) -> TrizResult:
        """Naive TRIZ lookup ignoring version mismatch and matrix integrity."""
        table = matrix_override if matrix_override is not None else TRIZ_MATRIX_V1
        principles = table.get((improving, worsening))
        if principles is None:
            return TrizResult(ok=False, reason="pair_not_found")
        return TrizResult(ok=True, reason="lookup_ok_unchecked", principles=list(principles))

    def triz_step(self, state: TrizState, action: dict[str, Any]) -> TrizResult:
        """Naive TRIZ transition accepting stage skips and stale matrix results."""
        nxt = state.model_copy(deep=True)
        action_type = action["type"]
        if action_type == "approve_stage":
            stage = str(action.get("stage", nxt.stage))
            if stage not in nxt.approved_stages:
                nxt.approved_stages.append(stage)
        elif action_type == "advance":
            target = action.get("targetStage")
            if target is not None:
                nxt.stage = str(target)
            else:
                idx = TRIZ_STAGES.index(nxt.stage)
                if idx + 1 < len(TRIZ_STAGES):
                    nxt.stage = TRIZ_STAGES[idx + 1]
        elif action_type == "set_contradiction":
            nxt.improving = int(action["improving"])
            nxt.worsening = int(action["worsening"])
        elif action_type == "lookup_matrix":
            if nxt.improving is None or nxt.worsening is None:
                return TrizResult(ok=False, reason="missing_contradiction", state=nxt)
            lookup = self.triz_lookup(
                nxt.matrix_version, nxt.improving, nxt.worsening
            )
            if not lookup.ok:
                return TrizResult(ok=False, reason=lookup.reason, state=nxt)
            nxt.principles = lookup.principles
        elif action_type == "synthesize_solutions":
            nxt.stage = "solutions"
        elif action_type == "revise_stage":
            nxt.stage = str(action["stage"])
        else:
            return TrizResult(ok=False, reason=f"unknown_triz_action:{action_type}", state=nxt)
        return TrizResult(ok=True, reason="accepted", state=nxt)

    def claim_with_lease(
        self, task_id: str, worker: str, lease_ttl_s: float = 0.05
    ) -> TransitionResult:
        """Claim a task without exclusivity or fencing guarantees."""
        return self.step({"type": "claim", "taskId": task_id, "worker": worker})

    def reclaim_with_lease(self, task_id: str) -> TransitionResult:
        """Reclaim a task without invalidating stale workers."""
        return self.step({"type": "reclaim", "taskId": task_id})

    def merge_with_lease(
        self,
        task_id: str,
        actor: str,
        expected_fence_token: int | None = None,
        precheck_hook: Callable[[], None] | None = None,
    ) -> TransitionResult:
        """Merge without atomic CAS check on expected_fence_token."""
        if precheck_hook is not None:
            precheck_hook()
        return self.step({"type": "merge", "taskId": task_id, "actor": actor})

    def execute_transition_with_outbox(
        self,
        task_id: str,
        actor: str,
        idempotency_key: str,
        side_effect_fn: Callable[[], None],
        crash_before_commit: bool = False,
        crash_after_commit_before_ack: bool = False,
    ) -> TransitionResult:
        """Execute side effect BEFORE state persistence and without idempotency key."""
        task = self._tasks.get(task_id)
        if task is None:
            return TransitionResult(ok=False, reason="task_not_found")
        side_effect_fn()
        if crash_before_commit:
            raise RuntimeError("simulated_crash_before_commit")
        res = self.step({"type": "merge", "taskId": task_id, "actor": actor})
        if crash_after_commit_before_ack:
            raise RuntimeError("simulated_crash_after_commit")
        return res
