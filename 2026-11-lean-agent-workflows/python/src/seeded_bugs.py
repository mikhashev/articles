"""Five realistic planted implementation bugs (B1-B5) for diagnostic-power evaluation."""

from __future__ import annotations

import ast
import sqlite3
from pathlib import Path
from typing import Any, Callable

from python.src.arms.guarded_sqlite import GuardedSqliteController
from python.src.models import (
    PolicyDecision,
    PolicyRequest,
    PolicyRule,
    TaskModel,
    TransitionResult,
)


class B1ShallowInvalidationController(GuardedSqliteController):
    """B1 (Domain 2): Invalidates only 1-hop dependents instead of transitive closure."""

    bug_id = "B1_shallow_1hop_invalidation"

    @staticmethod
    def _bfs_dag_invalidate(
        edges: list[tuple[str, str]] | list[list[str]], changed: str
    ) -> list[str]:
        return sorted(
            {str(edge[1]) for edge in edges if str(edge[0]) == changed and str(edge[1]) != changed}
        )

    def dag_invalidate(
        self, edges: list[tuple[str, str]] | list[list[str]], changed: str
    ) -> list[str]:
        """Buggy 1-hop invalidation missing multi-hop transitive dependents."""
        return self._bfs_dag_invalidate(edges, changed)


class B2PermitFirstPolicyController(GuardedSqliteController):
    """B2 (Domain 2): Returns allow on first matching permit before scanning forbids."""

    bug_id = "B2_permit_first_eval"

    def eval_policy(
        self, rules: list[PolicyRule], request: PolicyRequest
    ) -> PolicyDecision:
        """Buggy evaluator short-circuiting on first permit without forbid precedence."""
        for rule in rules:
            if rule.matches(request.principal, request.action):
                if rule.effect == "permit":
                    return PolicyDecision(decision="allow", reason="permit_first_bug")
                return PolicyDecision(decision="deny", reason="explicit_forbid")
        return PolicyDecision(decision="deny", reason="default_deny")


class B3WipReclaimLeakController(GuardedSqliteController):
    """B3 (Domain 1): Cached WIP counter forgets to decrement on lease reclaim."""

    bug_id = "B3_wip_reclaim_leak"

    def __init__(
        self, wip_limit: int = 2, db_path: Path | str = ":memory:"
    ) -> None:
        self._cached_active_wip = 0
        super().__init__(wip_limit=wip_limit, db_path=db_path)

    def _active_wip_in_tx(self, conn: sqlite3.Connection) -> int:
        return self._cached_active_wip

    def _handle_claim(
        self,
        conn: sqlite3.Connection,
        task: TaskModel,
        action: dict[str, Any],
        lease_ttl_s: float,
    ) -> TransitionResult:
        res = super()._handle_claim(conn, task, action, lease_ttl_s)
        if res.ok:
            self._cached_active_wip += 1
        return res

    def _handle_merge(
        self,
        conn: sqlite3.Connection,
        task: TaskModel,
        action: dict[str, Any],
        expected_fence_token: int | None,
    ) -> TransitionResult:
        res = super()._handle_merge(conn, task, action, expected_fence_token)
        if res.ok and self._cached_active_wip > 0:
            self._cached_active_wip -= 1
        return res

    def _handle_cancel(
        self, conn: sqlite3.Connection, task: TaskModel, action: dict[str, Any]
    ) -> TransitionResult:
        was_active = task.status in {"claimed", "implemented", "tested", "reviewed"}
        res = super()._handle_cancel(conn, task, action)
        if res.ok and was_active and self._cached_active_wip > 0:
            self._cached_active_wip -= 1
        return res

    def _handle_revise(
        self, conn: sqlite3.Connection, task: TaskModel, action: dict[str, Any]
    ) -> TransitionResult:
        res = super()._handle_revise(conn, task, action)
        if res.ok:
            # Re-sync on revise, leaving reclaim as the isolated leak path.
            self._cached_active_wip = super()._active_wip_in_tx(conn)
        return res

    def _handle_reclaim(
        self, conn: sqlite3.Connection, task: TaskModel
    ) -> TransitionResult:
        # Bug: delegates reclaim without decrementing self._cached_active_wip.
        return super()._handle_reclaim(conn, task)


class B4MissingFencingTokenController(GuardedSqliteController):
    """B4 (Domain 3): Sequential checks pass, but concurrent merge omits CAS fence check."""

    bug_id = "B4_missing_fencing_token"

    def _init_schema(self) -> None:
        super()._init_schema()
        with self._write_tx() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS buggy_commit_log (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    fence_token INTEGER NOT NULL
                )
                """
            )

    def get_commit_log(self) -> list[dict[str, Any]]:
        """Return commits recorded by the non-fenced merge path."""
        with self._read_tx() as conn:
            rows = conn.execute(
                "SELECT seq, task_id, actor, fence_token FROM buggy_commit_log ORDER BY seq"
            ).fetchall()
            return [dict(r) for r in rows]

    def merge_with_lease(
        self,
        task_id: str,
        actor: str,
        expected_fence_token: int | None = None,
        precheck_hook: Callable[[], None] | None = None,
    ) -> TransitionResult:
        """Bug: validates task before gap, then merges without WHERE fence_token = ?."""
        pre_task = self.get_task(task_id)
        if pre_task is None:
            return TransitionResult(ok=False, reason="task_not_found")
        if pre_task.status != "reviewed":
            return TransitionResult(
                ok=False, reason=f"invalid_status_for_merge:{pre_task.status}"
            )
        if precheck_hook is not None:
            precheck_hook()

        with self._write_tx() as conn:
            row = conn.execute(
                "SELECT * FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
            if row is None:
                return TransitionResult(ok=False, reason="task_not_found")
            conn.execute(
                "UPDATE tasks SET status = 'merged', audit_count = audit_count + 1 "
                "WHERE id = ?",
                (task_id,),
            )
            conn.execute("DELETE FROM active_claims WHERE task_id = ?", (task_id,))
            token_used = (
                expected_fence_token
                if expected_fence_token is not None
                else int(row["fence_token"])
            )
            conn.execute(
                "INSERT INTO buggy_commit_log(task_id, actor, fence_token) VALUES (?, ?, ?)",
                (task_id, actor, token_used),
            )
            updated = conn.execute(
                "SELECT * FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
            return TransitionResult(
                ok=True,
                reason="merged_without_fencing_cas",
                task=self._load_task_row(conn, updated),
            )


class B5TautologicalEvidenceController(GuardedSqliteController):
    """B5 (Out-of-TCB): Trusts passed=True without checking test suite assertions."""

    bug_id = "B5_tautological_evidence_trust"


def sandbox_verify_test_suite(source_code: str) -> tuple[bool, str]:
    """Out-of-TCB AST verifier that rejects assertion-free or tautological test suites."""
    try:
        tree = ast.parse(source_code)
    except SyntaxError as exc:
        return False, f"syntax_error:{exc.msg}"

    test_funcs = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
    ]
    if not test_funcs:
        return False, "no_test_functions"

    meaningful_assertions = 0
    for fn in test_funcs:
        for node in ast.walk(fn):
            if isinstance(node, ast.Assert):
                if isinstance(node.test, ast.Constant) and node.test.value is True:
                    continue
                meaningful_assertions += 1
            elif isinstance(node, ast.Compare):
                meaningful_assertions += 1

    if meaningful_assertions == 0:
        return False, "tautological_or_assertion_free_tests"
    return True, "verified_non_tautological_tests"


SEEDED_BUG_CLASSES: dict[str, type[GuardedSqliteController]] = {
    "B1_shallow_1hop_invalidation": B1ShallowInvalidationController,
    "B2_permit_first_eval": B2PermitFirstPolicyController,
    "B3_wip_reclaim_leak": B3WipReclaimLeakController,
    "B4_missing_fencing_token": B4MissingFencingTokenController,
    "B5_tautological_evidence_trust": B5TautologicalEvidenceController,
}
