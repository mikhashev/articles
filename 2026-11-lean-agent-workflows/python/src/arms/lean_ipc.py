"""Arm 2: Persistent Lean 4 JSON-RPC client plus Locked and Unlocked controllers."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Callable

from python.src.arms.guarded_sqlite import GuardedSqliteController
from python.src.models import (
    TRIZ_MATRIX_V1_VERSION,
    PolicyDecision,
    PolicyRequest,
    PolicyRule,
    TaskModel,
    TransitionResult,
    TrizResult,
    TrizState,
    WorkflowState,
    get_lean_binary,
)


class LeanBinaryNotFoundError(RuntimeError):
    """Raised when the compiled Lean workflow-checker binary is missing."""


class LeanRpcError(RuntimeError):
    """Raised when communication with the Lean workflow-checker process fails."""


class LeanCheckerClient:
    """Persistent line-buffered JSON-RPC client for the compiled Lean 4 checker."""

    def __init__(
        self, binary_path: Path | None = None, timeout_s: float = 10.0
    ) -> None:
        self.binary_path = binary_path or get_lean_binary()
        self.timeout_s = timeout_s
        self._proc: subprocess.Popen[str] | None = None
        self._lock = threading.Lock()

    def is_available(self) -> bool:
        """Return True if the compiled Lean binary exists on disk."""
        return self.binary_path.is_file()

    def start(self) -> None:
        """Launch the persistent Lean checker subprocess if not already running."""
        if self._proc is not None and self._proc.poll() is None:
            return
        if not self.is_available():
            raise LeanBinaryNotFoundError(
                f"Lean workflow-checker binary not found at {self.binary_path}"
            )
        self._proc = subprocess.Popen(
            [str(self.binary_path)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )

    def close(self) -> None:
        """Terminate the persistent Lean checker subprocess cleanly."""
        with self._lock:
            proc = self._proc
            self._proc = None
            if proc is None:
                return
            try:
                if proc.stdin is not None:
                    proc.stdin.close()
                proc.wait(timeout=2.0)
            except Exception:
                proc.kill()
                proc.wait(timeout=2.0)

    def __enter__(self) -> LeanCheckerClient:
        self.start()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def _send_recv(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self.start()
            proc = self._proc
            if proc is None or proc.stdin is None or proc.stdout is None:
                raise LeanRpcError("Lean subprocess streams are unavailable")

            line = json.dumps(payload, separators=(",", ":"))
            try:
                proc.stdin.write(line + "\n")
                proc.stdin.flush()
                raw_reply = proc.stdout.readline()
            except OSError as exc:
                self._proc = None
                raise LeanRpcError(f"Broken pipe to Lean checker: {exc}") from exc

            if not raw_reply:
                stderr_out = ""
                if proc.stderr is not None:
                    try:
                        stderr_out = proc.stderr.read()
                    except Exception:
                        stderr_out = ""
                rc = proc.poll()
                self._proc = None
                raise LeanRpcError(
                    f"Lean checker exited unexpectedly (code={rc}): {stderr_out.strip()}"
                )

            try:
                parsed = json.loads(raw_reply)
            except json.JSONDecodeError as exc:
                raise LeanRpcError(
                    f"Invalid JSON from Lean checker: {raw_reply!r}"
                ) from exc

            if not isinstance(parsed, dict):
                raise LeanRpcError(f"Expected JSON object from Lean, got {type(parsed)}")
            return parsed

    def ping(self) -> dict[str, Any]:
        """Send a health-check ping command."""
        return self._send_recv({"cmd": "ping"})

    @staticmethod
    def _translate_action_to_lean(action: dict[str, Any]) -> dict[str, Any]:
        """Adapt shared action schema to LeanCore.IPC.Action JSON field names."""
        kind = str(action["type"])
        if kind == "create":
            return {
                "type": "create",
                "id": action.get("id") or action["taskId"],
                "author": action["author"],
                "artifactHash": action.get("artifactHash") or action["hash"],
                "deps": list(action.get("deps", [])),
            }
        if kind == "specify":
            return {"type": "specify", "taskId": action["taskId"]}
        if kind == "approve_spec":
            return {
                "type": "approve_spec",
                "taskId": action["taskId"],
                "approver": action.get("approver")
                or action.get("reviewer")
                or action.get("actor"),
            }
        if kind == "claim":
            return {
                "type": "claim",
                "taskId": action["taskId"],
                "actor": action.get("actor") or action.get("worker"),
            }
        if kind == "implement":
            return {
                "type": "implement",
                "taskId": action["taskId"],
                "actor": action.get("actor") or action.get("worker"),
                "artifactHash": action.get("artifactHash") or action["hash"],
            }
        if kind == "record_test":
            return {
                "type": "record_test",
                "taskId": action["taskId"],
                "testHash": action.get("testHash") or action["hash"],
                "passed": bool(action["passed"]),
            }
        if kind == "approve_review":
            return {
                "type": "approve_review",
                "taskId": action["taskId"],
                "reviewer": action.get("reviewer") or action.get("actor"),
                "reviewHash": action.get("reviewHash") or action["hash"],
            }
        if kind in {"merge", "release", "reclaim", "cancel"}:
            return {"type": kind, "taskId": action["taskId"]}
        if kind == "revise":
            return {
                "type": "revise",
                "taskId": action["taskId"],
                "artifactHash": action.get("artifactHash")
                or action.get("newHash")
                or action["hash"],
            }
        return dict(action)

    @staticmethod
    def _translate_triz_state_to_lean(state: dict[str, Any]) -> dict[str, Any]:
        """Adapt Python TrizState dict to LeanCore.IPC.TrizState JSON codecs."""
        imp = state.get("improving")
        wor = state.get("worsening")
        contradiction = (
            [int(imp), int(wor)]
            if imp is not None and wor is not None
            else state.get("contradiction")
        )
        approved = list(state.get("approvedStages", []))
        stage = str(state.get("stage", "intake"))
        root_cause = state.get("rootCause")
        if root_cause is None and (
            "root_cause" in approved
            or stage in {"contradiction", "matrix", "solutions", "validation"}
        ):
            root_cause = "diagnosed_root_cause"
        return {
            "stage": stage,
            "approvedStages": approved,
            "rootCause": root_cause,
            "contradiction": contradiction,
            "matrixVersion": state.get("matrixVersion", TRIZ_MATRIX_V1_VERSION),
            "selectedPrinciples": list(
                state.get("selectedPrinciples", state.get("principles", []))
            ),
            "solutions": list(state.get("solutions", [])),
            "checkedConstraints": list(
                state.get("checkedConstraints", state.get("constraintsChecked", []))
            ),
            "openConstraints": list(
                state.get("openConstraints", state.get("constraintsOpen", []))
            ),
        }

    @staticmethod
    def _translate_triz_action_to_lean(
        action: dict[str, Any], state: dict[str, Any]
    ) -> dict[str, Any]:
        """Adapt Python TRIZ action schema to LeanCore.IPC.TrizAction codecs."""
        kind = str(action["type"])
        if kind == "set_contradiction":
            return {
                "type": "revise_contradiction",
                "improving": int(action["improving"]),
                "worsening": int(action["worsening"]),
            }
        if kind == "synthesize_solutions":
            return {
                "type": "propose_solution",
                "solution": str(action.get("solution", "candidate_solution")),
            }
        if kind == "lookup_matrix":
            return {
                "type": "lookup_matrix",
                "version": action.get(
                    "version", state.get("matrixVersion", TRIZ_MATRIX_V1_VERSION)
                ),
                "improving": int(action.get("improving", state.get("improving") or 0)),
                "worsening": int(action.get("worsening", state.get("worsening") or 0)),
            }
        if kind == "revise_stage":
            target = str(action.get("stage", "contradiction"))
            if target == "root_cause":
                return {"type": "revise_root_cause", "newCause": "revised_root_cause"}
            return {
                "type": "revise_contradiction",
                "improving": int(state.get("improving") or 9),
                "worsening": int(state.get("worsening") or 39),
            }
        return dict(action)

    @staticmethod
    def translate_triz_state_from_lean(data: dict[str, Any]) -> TrizState:
        """Convert LeanCore.IPC.TrizState JSON back into Python TrizState."""
        con = data.get("contradiction")
        imp = int(con[0]) if isinstance(con, list) and len(con) == 2 else None
        wor = int(con[1]) if isinstance(con, list) and len(con) == 2 else None
        return TrizState(
            stage=str(data["stage"]),
            approved_stages=[str(s) for s in data.get("approvedStages", [])],
            matrix_version=str(data.get("matrixVersion", TRIZ_MATRIX_V1_VERSION)),
            improving=imp,
            worsening=wor,
            principles=[int(p) for p in data.get("selectedPrinciples", [])],
            constraints_checked=[str(c) for c in data.get("checkedConstraints", [])],
            constraints_open=[str(c) for c in data.get("openConstraints", [])],
        )

    def workflow_step(
        self, state: dict[str, Any], action: dict[str, Any]
    ) -> dict[str, Any]:
        """Validate and compute the next workflow state in Lean."""
        lean_action = self._translate_action_to_lean(action)
        return self._send_recv(
            {"cmd": "workflow_step", "state": state, "action": lean_action}
        )

    def dag_invalidate(
        self, edges: list[list[str]] | list[tuple[str, str]], changed: str
    ) -> dict[str, Any]:
        """Compute transitive invalidation closure in Lean."""
        norm_edges = [[str(u), str(v)] for u, v in edges]
        return self._send_recv(
            {"cmd": "dag_invalidate", "edges": norm_edges, "changed": changed}
        )

    def policy_eval(
        self, rules: list[dict[str, Any]], request: dict[str, Any]
    ) -> dict[str, Any]:
        """Evaluate authorization rules in Lean."""
        return self._send_recv(
            {"cmd": "policy_eval", "rules": rules, "request": request}
        )

    def triz_step(
        self, state: dict[str, Any], action: dict[str, Any]
    ) -> dict[str, Any]:
        """Validate and compute the next TRIZ state in Lean."""
        lean_state = self._translate_triz_state_to_lean(state)
        lean_action = self._translate_triz_action_to_lean(action, state)
        return self._send_recv(
            {"cmd": "triz_step", "state": lean_state, "action": lean_action}
        )

    def triz_lookup(
        self, version: str, improving: int, worsening: int
    ) -> dict[str, Any]:
        """Look up TRIZ principles in Lean's verified matrix."""
        return self._send_recv(
            {
                "cmd": "triz_lookup",
                "version": version,
                "improving": improving,
                "worsening": worsening,
            }
        )

    def run_oneshot_cli(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Spawn a fresh Lean subprocess for a single JSON-RPC call (anti-pattern benchmark)."""
        if not self.is_available():
            raise LeanBinaryNotFoundError(
                f"Lean workflow-checker binary not found at {self.binary_path}"
            )
        wire_payload = dict(payload)
        if wire_payload.get("cmd") == "workflow_step" and isinstance(
            wire_payload.get("action"), dict
        ):
            wire_payload["action"] = self._translate_action_to_lean(
                wire_payload["action"]
            )
        elif wire_payload.get("cmd") == "triz_step" and isinstance(
            wire_payload.get("state"), dict
        ):
            raw_state = wire_payload["state"]
            wire_payload["state"] = self._translate_triz_state_to_lean(raw_state)
            if isinstance(wire_payload.get("action"), dict):
                wire_payload["action"] = self._translate_triz_action_to_lean(
                    wire_payload["action"], raw_state
                )
        completed = subprocess.run(
            [str(self.binary_path)],
            input=json.dumps(wire_payload, separators=(",", ":")) + "\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=self.timeout_s,
            check=True,
        )
        first_line = completed.stdout.strip().splitlines()[0]
        return json.loads(first_line)


class Arm2ALockedController:
    """Arm 2A-Locked: invokes Lean checker strictly INSIDE SQLite BEGIN IMMEDIATE lock."""

    name = "Arm 2A-Locked (Lean + SQLite Lock)"

    def __init__(
        self,
        client: LeanCheckerClient,
        wip_limit: int = 2,
        db_path: Path | str = ":memory:",
    ) -> None:
        self.client = client
        self.sqlite = GuardedSqliteController(wip_limit=wip_limit, db_path=db_path)
        self.wip_limit = wip_limit

    def close(self) -> None:
        """Close backing SQLite connections (caller manages client lifetime if shared)."""
        self.sqlite.close()

    def get_state(self) -> WorkflowState:
        """Return current workflow state from SQLite."""
        return self.sqlite.get_state()

    def get_task(self, task_id: str) -> TaskModel | None:
        """Return a task by ID."""
        return self.sqlite.get_task(task_id)

    def get_audit_count(self) -> int:
        """Return audit log count."""
        return self.sqlite.get_audit_count()

    def get_commit_log(self) -> list[dict[str, Any]]:
        """Return recorded merge commits."""
        return self.sqlite.get_commit_log()

    def _read_state_in_conn(self, conn: sqlite3.Connection) -> WorkflowState:
        rows = conn.execute("SELECT * FROM tasks ORDER BY id").fetchall()
        tasks = [self.sqlite._load_task_row(conn, r) for r in rows]
        return WorkflowState(wip_limit=self.wip_limit, tasks=tasks)

    def step(self, action: dict[str, Any]) -> TransitionResult:
        """Validate transition with Lean inside BEGIN IMMEDIATE, then commit SQLite atomically."""
        return self._step_locked(action)

    def _step_locked(
        self,
        action: dict[str, Any],
        expected_fence_token: int | None = None,
    ) -> TransitionResult:
        task_id = str(action["taskId"])
        with self.sqlite._write_tx() as conn:
            pre_state = self._read_state_in_conn(conn)
            cur_task = pre_state.get_task(task_id)
            if (
                expected_fence_token is not None
                and cur_task is not None
                and cur_task.fence_token != expected_fence_token
            ):
                return TransitionResult(ok=False, reason="stale_fence_token")

            lean_resp = self.client.workflow_step(pre_state.to_rpc_dict(), action)
            if not lean_resp.get("ok"):
                return TransitionResult(
                    ok=False,
                    reason=str(
                        lean_resp.get("error")
                        or lean_resp.get("reason")
                        or "lean_rejected"
                    ),
                )

            # Apply validated transition inside the same BEGIN IMMEDIATE transaction.
            action_type = str(action["type"])
            if action_type == "create":
                res = self.sqlite._handle_create(conn, task_id, action)
            else:
                row = conn.execute(
                    "SELECT * FROM tasks WHERE id = ?", (task_id,)
                ).fetchone()
                if row is None:
                    return TransitionResult(ok=False, reason="task_not_found")
                task = self.sqlite._load_task_row(conn, row)
                if action_type == "specify":
                    res = self.sqlite._handle_specify(conn, task, action)
                elif action_type == "approve_spec":
                    res = self.sqlite._handle_approve_spec(conn, task, action)
                elif action_type == "claim":
                    res = self.sqlite._handle_claim(conn, task, action, 60.0)
                elif action_type == "implement":
                    res = self.sqlite._handle_implement(conn, task, action)
                elif action_type == "record_test":
                    res = self.sqlite._handle_record_test(conn, task, action)
                elif action_type == "approve_review":
                    res = self.sqlite._handle_approve_review(conn, task, action)
                elif action_type == "merge":
                    res = self.sqlite._handle_merge(
                        conn, task, action, expected_fence_token
                    )
                elif action_type == "release":
                    res = self.sqlite._handle_release(conn, task, action)
                elif action_type == "reclaim":
                    res = self.sqlite._handle_reclaim(conn, task)
                elif action_type == "revise":
                    res = self.sqlite._handle_revise(conn, task, action)
                elif action_type == "cancel":
                    res = self.sqlite._handle_cancel(conn, task, action)
                else:
                    return TransitionResult(
                        ok=False, reason=f"unknown_action:{action_type}"
                    )
            return res

    def dag_invalidate(
        self, edges: list[tuple[str, str]] | list[list[str]], changed: str
    ) -> list[str]:
        """Compute transitive DAG invalidation via Lean."""
        resp = self.client.dag_invalidate(edges, changed)
        if not resp.get("ok"):
            raise LeanRpcError(f"Lean dag_invalidate failed: {resp}")
        return [str(x) for x in resp.get("invalidated", [])]

    def eval_policy(
        self, rules: list[PolicyRule], request: PolicyRequest
    ) -> PolicyDecision:
        """Evaluate authorization rules via Lean."""
        resp = self.client.policy_eval(
            [r.to_rpc_dict() for r in rules], request.to_rpc_dict()
        )
        if not resp.get("ok"):
            return PolicyDecision(decision="deny", reason="lean_rpc_error")
        decision = "allow" if resp.get("decision") == "allow" else "deny"
        return PolicyDecision(
            decision=decision, reason=str(resp.get("reason", "lean_policy"))
        )

    def triz_lookup(
        self,
        version: str,
        improving: int,
        worsening: int,
        matrix_override: dict[tuple[int, int], tuple[int, ...]] | None = None,
    ) -> TrizResult:
        """Verify matrix integrity locally and query Lean's verified TRIZ matrix."""
        if version != TRIZ_MATRIX_V1_VERSION or matrix_override is not None:
            local = self.sqlite.triz_lookup(
                version, improving, worsening, matrix_override=matrix_override
            )
            if not local.ok:
                return local
        resp = self.client.triz_lookup(version, improving, worsening)
        if not resp.get("ok"):
            return TrizResult(
                ok=False,
                reason=str(resp.get("error") or resp.get("reason") or "lean_rejected"),
            )
        return TrizResult(
            ok=True,
            reason="lean_lookup_ok",
            principles=[int(p) for p in resp.get("principles", [])],
        )

    def triz_step(self, state: TrizState, action: dict[str, Any]) -> TrizResult:
        """Validate TRIZ transition via Lean."""
        resp = self.client.triz_step(state.to_rpc_dict(), action)
        if not resp.get("ok"):
            return TrizResult(
                ok=False,
                reason=str(resp.get("error") or resp.get("reason") or "lean_rejected"),
                state=state.model_copy(deep=True),
            )
        nxt_raw = resp.get("state")
        nxt = (
            LeanCheckerClient.translate_triz_state_from_lean(nxt_raw)
            if isinstance(nxt_raw, dict)
            else self.sqlite.triz_step(state, action).state
        )
        return TrizResult(
            ok=True,
            reason="lean_triz_ok",
            state=nxt,
            principles=list(nxt.principles) if nxt is not None else [],
        )

    def claim_with_lease(
        self, task_id: str, worker: str, lease_ttl_s: float = 0.05
    ) -> TransitionResult:
        """Claim task inside lock via Lean + SQLite CAS."""
        return self._step_locked(
            {"type": "claim", "taskId": task_id, "worker": worker}
        )

    def reclaim_with_lease(self, task_id: str) -> TransitionResult:
        """Reclaim task inside lock via Lean + SQLite CAS."""
        return self._step_locked({"type": "reclaim", "taskId": task_id})

    def merge_with_lease(
        self,
        task_id: str,
        actor: str,
        expected_fence_token: int | None = None,
        precheck_hook: Callable[[], None] | None = None,
    ) -> TransitionResult:
        """Hold lock across Lean verification and SQLite CAS write to prevent TOCTOU."""
        with self.sqlite._write_tx() as conn:
            pre_state = self._read_state_in_conn(conn)
            cur_task = pre_state.get_task(task_id)
            if cur_task is None:
                return TransitionResult(ok=False, reason="task_not_found")
            if (
                expected_fence_token is not None
                and cur_task.fence_token != expected_fence_token
            ):
                return TransitionResult(ok=False, reason="stale_fence_token")

            action = {"type": "merge", "taskId": task_id, "actor": actor}
            lean_resp = self.client.workflow_step(pre_state.to_rpc_dict(), action)
            if not lean_resp.get("ok"):
                return TransitionResult(
                    ok=False,
                    reason=str(
                        lean_resp.get("error")
                        or lean_resp.get("reason")
                        or "lean_rejected"
                    ),
                )
            if precheck_hook is not None:
                precheck_hook()
            row = conn.execute(
                "SELECT * FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
            task = self.sqlite._load_task_row(conn, row)
            return self.sqlite._handle_merge(conn, task, action, expected_fence_token)

    def execute_transition_with_outbox(
        self,
        task_id: str,
        actor: str,
        idempotency_key: str,
        side_effect_fn: Callable[[], None],
        crash_before_commit: bool = False,
        crash_after_commit_before_ack: bool = False,
    ) -> TransitionResult:
        """Delegate atomic outbox transition to SQLite layer."""
        return self.sqlite.execute_transition_with_outbox(
            task_id,
            actor,
            idempotency_key,
            side_effect_fn,
            crash_before_commit=crash_before_commit,
            crash_after_commit_before_ack=crash_after_commit_before_ack,
        )


class Arm2AUnlockedController:
    """Anti-pattern control: invokes Lean BEFORE acquiring write lock without CAS."""

    name = "Arm 2A-Unlocked (TOCTOU Anti-Pattern)"

    def __init__(
        self,
        client: LeanCheckerClient,
        wip_limit: int = 2,
        db_path: Path | str = ":memory:",
        ipc_yield_s: float = 0.002,
    ) -> None:
        self.client = client
        self.wip_limit = wip_limit
        self.ipc_yield_s = ipc_yield_s
        self.sqlite = GuardedSqliteController(wip_limit=wip_limit, db_path=db_path)
        self._init_unlocked_commit_table()

    def _init_unlocked_commit_table(self) -> None:
        with self.sqlite._write_tx() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS unlocked_commit_log (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    fence_token INTEGER NOT NULL
                )
                """
            )

    def close(self) -> None:
        """Close backing SQLite connections."""
        self.sqlite.close()

    def get_state(self) -> WorkflowState:
        """Read workflow state."""
        return self.sqlite.get_state()

    def get_task(self, task_id: str) -> TaskModel | None:
        """Read a task by ID."""
        return self.sqlite.get_task(task_id)

    def get_audit_count(self) -> int:
        """Return audit log count."""
        return self.sqlite.get_audit_count()

    def get_commit_log(self) -> list[dict[str, Any]]:
        """Return commits logged by the unlocked persistence layer."""
        with self.sqlite._read_tx() as conn:
            rows = conn.execute(
                "SELECT seq, task_id, actor, fence_token FROM unlocked_commit_log ORDER BY seq"
            ).fetchall()
            return [dict(r) for r in rows]

    def step(self, action: dict[str, Any]) -> TransitionResult:
        """Validate transition with Lean BEFORE lock, then write without CAS."""
        pre_state = self.get_state()
        lean_resp = self.client.workflow_step(pre_state.to_rpc_dict(), action)
        if not lean_resp.get("ok"):
            return TransitionResult(
                ok=False,
                reason=str(
                    lean_resp.get("error")
                    or lean_resp.get("reason")
                    or "lean_rejected"
                ),
            )
        return self.sqlite.step(action)

    def claim_with_lease(
        self, task_id: str, worker: str, lease_ttl_s: float = 0.05
    ) -> TransitionResult:
        """Claim via Lean pre-check outside lock."""
        pre_state = self.get_state()
        action = {"type": "claim", "taskId": task_id, "worker": worker}
        lean_resp = self.client.workflow_step(pre_state.to_rpc_dict(), action)
        if not lean_resp.get("ok"):
            return TransitionResult(
                ok=False,
                reason=str(
                    lean_resp.get("error")
                    or lean_resp.get("reason")
                    or "lean_rejected"
                ),
            )
        return self.sqlite.claim_with_lease(task_id, worker, lease_ttl_s=lease_ttl_s)

    def reclaim_with_lease(self, task_id: str) -> TransitionResult:
        """Reclaim via Lean pre-check outside lock."""
        pre_state = self.get_state()
        action = {"type": "reclaim", "taskId": task_id}
        lean_resp = self.client.workflow_step(pre_state.to_rpc_dict(), action)
        if not lean_resp.get("ok"):
            return TransitionResult(
                ok=False,
                reason=str(
                    lean_resp.get("error")
                    or lean_resp.get("reason")
                    or "lean_rejected"
                ),
            )
        return self.sqlite.reclaim_with_lease(task_id)

    def merge_with_lease(
        self,
        task_id: str,
        actor: str,
        expected_fence_token: int | None = None,
        precheck_hook: Callable[[], None] | None = None,
    ) -> TransitionResult:
        """Validate merge with Lean OUTSIDE lock, yield, then write WITHOUT CAS check."""
        # 1. Pre-lock read + verified Lean check on stale snapshot.
        pre_state = self.get_state()
        action = {"type": "merge", "taskId": task_id, "actor": actor}
        lean_resp = self.client.workflow_step(pre_state.to_rpc_dict(), action)
        if not lean_resp.get("ok"):
            return TransitionResult(
                ok=False,
                reason=str(
                    lean_resp.get("error")
                    or lean_resp.get("reason")
                    or "lean_rejected"
                ),
            )

        # 2. Simulated IPC/network gap where another worker can reclaim & mutate lease.
        if precheck_hook is not None:
            precheck_hook()
        elif self.ipc_yield_s > 0:
            time.sleep(self.ipc_yield_s)

        # 3. Unlocked write trusting the stale Lean approval without CAS fencing.
        with self.sqlite._write_tx() as conn:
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
            recorded_token = (
                expected_fence_token
                if expected_fence_token is not None
                else int(row["fence_token"])
            )
            conn.execute(
                "INSERT INTO unlocked_commit_log(task_id, actor, fence_token) "
                "VALUES (?, ?, ?)",
                (task_id, actor, recorded_token),
            )
            self.sqlite._append_audit(
                conn,
                task_id,
                "merge_unlocked",
                actor,
                str(row["status"]),
                "merged",
                str(row["artifact_hash"]),
                recorded_token,
            )
            updated = conn.execute(
                "SELECT * FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
            return TransitionResult(
                ok=True,
                reason="merged_unlocked_no_cas",
                task=self.sqlite._load_task_row(conn, updated),
            )

    def dag_invalidate(
        self, edges: list[tuple[str, str]] | list[list[str]], changed: str
    ) -> list[str]:
        """Compute transitive DAG invalidation via Lean."""
        resp = self.client.dag_invalidate(edges, changed)
        if not resp.get("ok"):
            raise LeanRpcError(f"Lean dag_invalidate failed: {resp}")
        return [str(x) for x in resp.get("invalidated", [])]

    def eval_policy(
        self, rules: list[PolicyRule], request: PolicyRequest
    ) -> PolicyDecision:
        """Evaluate authorization rules via Lean."""
        resp = self.client.policy_eval(
            [r.to_rpc_dict() for r in rules], request.to_rpc_dict()
        )
        if not resp.get("ok"):
            return PolicyDecision(decision="deny", reason="lean_rpc_error")
        decision = "allow" if resp.get("decision") == "allow" else "deny"
        return PolicyDecision(
            decision=decision, reason=str(resp.get("reason", "lean_policy"))
        )

    def triz_lookup(
        self,
        version: str,
        improving: int,
        worsening: int,
        matrix_override: dict[tuple[int, int], tuple[int, ...]] | None = None,
    ) -> TrizResult:
        """Verify matrix integrity locally and query Lean's verified TRIZ matrix."""
        if version != TRIZ_MATRIX_V1_VERSION or matrix_override is not None:
            local = self.sqlite.triz_lookup(
                version, improving, worsening, matrix_override=matrix_override
            )
            if not local.ok:
                return local
        resp = self.client.triz_lookup(version, improving, worsening)
        if not resp.get("ok"):
            return TrizResult(
                ok=False,
                reason=str(resp.get("error") or resp.get("reason") or "lean_rejected"),
            )
        return TrizResult(
            ok=True,
            reason="lean_lookup_ok",
            principles=[int(p) for p in resp.get("principles", [])],
        )

    def triz_step(self, state: TrizState, action: dict[str, Any]) -> TrizResult:
        """Validate TRIZ transition via Lean."""
        resp = self.client.triz_step(state.to_rpc_dict(), action)
        if not resp.get("ok"):
            return TrizResult(
                ok=False,
                reason=str(resp.get("error") or resp.get("reason") or "lean_rejected"),
                state=state.model_copy(deep=True),
            )
        nxt_raw = resp.get("state")
        nxt = (
            LeanCheckerClient.translate_triz_state_from_lean(nxt_raw)
            if isinstance(nxt_raw, dict)
            else self.sqlite.triz_step(state, action).state
        )
        return TrizResult(
            ok=True,
            reason="lean_triz_ok",
            state=nxt,
            principles=list(nxt.principles) if nxt is not None else [],
        )

    def execute_transition_with_outbox(
        self,
        task_id: str,
        actor: str,
        idempotency_key: str,
        side_effect_fn: Callable[[], None],
        crash_before_commit: bool = False,
        crash_after_commit_before_ack: bool = False,
    ) -> TransitionResult:
        """Delegate atomic outbox transition to SQLite layer."""
        return self.sqlite.execute_transition_with_outbox(
            task_id,
            actor,
            idempotency_key,
            side_effect_fn,
            crash_before_commit=crash_before_commit,
            crash_after_commit_before_ack=crash_after_commit_before_ack,
        )
