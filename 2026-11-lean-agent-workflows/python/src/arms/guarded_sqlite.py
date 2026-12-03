"""Arm 1: Guarded Python + SQLite controller with constraints, CAS fencing, triggers, and outbox."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from collections import deque
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator

from python.src.models import (
    ACTIVE_WIP_STATUSES,
    TERMINAL_STATUSES,
    TRIZ_MATRIX_V1,
    TRIZ_MATRIX_V1_DIGEST,
    TRIZ_MATRIX_V1_VERSION,
    TRIZ_STAGES,
    PolicyDecision,
    PolicyRequest,
    PolicyRule,
    TaskModel,
    TransitionResult,
    TrizResult,
    TrizState,
    WorkflowState,
    serialize_triz_matrix,
    sha256_json,
)

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS config (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    status TEXT NOT NULL CHECK (status IN (
        'created', 'specified', 'spec_approved', 'claimed',
        'implemented', 'tested', 'reviewed', 'merged', 'released', 'cancelled'
    )),
    author TEXT NOT NULL CHECK (length(trim(author)) > 0),
    owner TEXT,
    artifact_hash TEXT NOT NULL CHECK (length(trim(artifact_hash)) > 0),
    spec_approved_hash TEXT,
    test_hash TEXT,
    review_hash TEXT,
    fence_token INTEGER NOT NULL DEFAULT 0 CHECK (fence_token >= 0),
    audit_count INTEGER NOT NULL DEFAULT 0 CHECK (audit_count >= 0),
    UNIQUE (id, owner)
);

CREATE TABLE IF NOT EXISTS active_claims (
    task_id TEXT PRIMARY KEY REFERENCES tasks(id) ON DELETE CASCADE,
    worker TEXT NOT NULL CHECK (length(trim(worker)) > 0),
    fence_token INTEGER NOT NULL CHECK (fence_token > 0),
    acquired_at REAL NOT NULL,
    expires_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS approvals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('spec', 'review')),
    approver TEXT NOT NULL CHECK (length(trim(approver)) > 0),
    author TEXT NOT NULL,
    owner TEXT,
    artifact_hash TEXT NOT NULL,
    UNIQUE (task_id, kind, approver, artifact_hash),
    CHECK (approver != author),
    CHECK (owner IS NULL OR approver != owner)
);

CREATE TABLE IF NOT EXISTS task_deps (
    task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    dep_id TEXT NOT NULL REFERENCES tasks(id),
    PRIMARY KEY (task_id, dep_id),
    CHECK (task_id != dep_id)
);

CREATE TABLE IF NOT EXISTS audit_log (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL,
    action_type TEXT NOT NULL,
    actor TEXT NOT NULL,
    from_status TEXT,
    to_status TEXT NOT NULL,
    artifact_hash TEXT,
    fence_token INTEGER NOT NULL DEFAULT 0,
    detail_json TEXT NOT NULL
);

CREATE TRIGGER IF NOT EXISTS audit_no_update
BEFORE UPDATE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log is append-only: UPDATE forbidden');
END;

CREATE TRIGGER IF NOT EXISTS audit_no_delete
BEFORE DELETE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log is append-only: DELETE forbidden');
END;

CREATE TABLE IF NOT EXISTS outbox (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    idempotency_key TEXT NOT NULL UNIQUE,
    task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    dispatched INTEGER NOT NULL DEFAULT 0 CHECK (dispatched IN (0, 1))
);

CREATE TABLE IF NOT EXISTS commit_log (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL UNIQUE REFERENCES tasks(id) ON DELETE CASCADE,
    actor TEXT NOT NULL,
    fence_token INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS triz_matrices (
    version TEXT PRIMARY KEY,
    matrix_json TEXT NOT NULL,
    sha256_digest TEXT NOT NULL
);
"""


class GuardedSqliteController:
    """Production-style SQLite workflow controller with triggers, CAS, and outbox."""

    name = "Arm 1 (Guarded SQLite)"

    def __init__(
        self, wip_limit: int = 2, db_path: Path | str = ":memory:"
    ) -> None:
        if wip_limit < 1:
            raise ValueError("wip_limit must be >= 1")
        self.wip_limit = int(wip_limit)
        self._db_target = str(db_path)
        self._is_memory = self._db_target == ":memory:"
        self._memory_conn: sqlite3.Connection | None = None
        self._memory_lock = threading.RLock()
        self._local = threading.local()
        self._all_conns: list[sqlite3.Connection] = []
        self._conns_lock = threading.Lock()
        self._init_schema()

    def _configure_conn(self, conn: sqlite3.Connection) -> sqlite3.Connection:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 30000")
        if not self._is_memory:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA synchronous = NORMAL")
        return conn

    def _get_conn(self) -> sqlite3.Connection:
        if self._is_memory:
            if self._memory_conn is None:
                self._memory_conn = self._configure_conn(
                    sqlite3.connect(
                        ":memory:",
                        timeout=30.0,
                        isolation_level=None,
                        check_same_thread=False,
                    )
                )
            return self._memory_conn

        conn: sqlite3.Connection | None = getattr(self._local, "conn", None)
        if conn is None:
            conn = self._configure_conn(
                sqlite3.connect(
                    self._db_target,
                    timeout=30.0,
                    isolation_level=None,
                    check_same_thread=False,
                )
            )
            self._local.conn = conn
            with self._conns_lock:
                self._all_conns.append(conn)
        return conn

    @contextmanager
    def _tx_on_conn(self, conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
            if conn.in_transaction:
                conn.execute("COMMIT")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise

    @contextmanager
    def _write_tx(self) -> Iterator[sqlite3.Connection]:
        """Acquire a SQLite BEGIN IMMEDIATE write lock and commit or roll back atomically."""
        if self._is_memory:
            with self._memory_lock:
                with self._tx_on_conn(self._get_conn()) as conn:
                    yield conn
            return

        with self._tx_on_conn(self._get_conn()) as conn:
            yield conn

    @contextmanager
    def _read_tx(self) -> Iterator[sqlite3.Connection]:
        """Run a consistent read transaction."""
        if self._is_memory:
            with self._memory_lock:
                yield self._get_conn()
            return
        yield self._get_conn()

    def _init_schema(self) -> None:
        # executescript issues an implicit COMMIT, so run DDL before BEGIN IMMEDIATE.
        with self._read_tx() as conn:
            conn.executescript(_SCHEMA_SQL)
        with self._write_tx() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO config(key, value) VALUES ('wip_limit', ?)",
                (str(self.wip_limit),),
            )
            canonical_matrix = serialize_triz_matrix(TRIZ_MATRIX_V1)
            conn.execute(
                "INSERT OR REPLACE INTO triz_matrices(version, matrix_json, sha256_digest) "
                "VALUES (?, ?, ?)",
                (
                    TRIZ_MATRIX_V1_VERSION,
                    json.dumps(canonical_matrix, sort_keys=True, separators=(",", ":")),
                    TRIZ_MATRIX_V1_DIGEST,
                ),
            )

    def close(self) -> None:
        """Close all open SQLite connections."""
        if self._memory_conn is not None:
            self._memory_conn.close()
            self._memory_conn = None
        with self._conns_lock:
            for conn in self._all_conns:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass
            self._all_conns.clear()
        if hasattr(self._local, "conn"):
            delattr(self._local, "conn")

    def _load_task_row(
        self, conn: sqlite3.Connection, row: sqlite3.Row
    ) -> TaskModel:
        task_id = str(row["id"])
        deps = [
            str(r["dep_id"])
            for r in conn.execute(
                "SELECT dep_id FROM task_deps WHERE task_id = ? ORDER BY dep_id",
                (task_id,),
            ).fetchall()
        ]
        reviewers: list[str] = []
        for r in conn.execute(
            "SELECT approver FROM approvals WHERE task_id = ? AND kind = 'review' ORDER BY id",
            (task_id,),
        ).fetchall():
            approver = str(r["approver"])
            if approver not in reviewers:
                reviewers.append(approver)
        return TaskModel(
            id=task_id,
            status=str(row["status"]),
            author=str(row["author"]),
            owner=row["owner"],
            artifact_hash=str(row["artifact_hash"]),
            spec_approved_hash=row["spec_approved_hash"],
            test_hash=row["test_hash"],
            reviewers=reviewers,
            review_hash=row["review_hash"],
            deps=deps,
            audit_count=int(row["audit_count"]),
            fence_token=int(row["fence_token"]),
        )

    def get_state(self) -> WorkflowState:
        """Read a consistent snapshot of the full workflow state."""
        with self._read_tx() as conn:
            rows = conn.execute("SELECT * FROM tasks ORDER BY id").fetchall()
            tasks = [self._load_task_row(conn, r) for r in rows]
            return WorkflowState(wip_limit=self.wip_limit, tasks=tasks)

    def get_task(self, task_id: str) -> TaskModel | None:
        """Return a task by ID if it exists."""
        with self._read_tx() as conn:
            row = conn.execute(
                "SELECT * FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
            return self._load_task_row(conn, row) if row is not None else None

    def get_audit_count(self) -> int:
        """Return total number of immutable rows in audit_log."""
        with self._read_tx() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM audit_log").fetchone()
            return int(row["cnt"])

    def get_commit_log(self) -> list[dict[str, Any]]:
        """Return all committed merges recorded in commit_log."""
        with self._read_tx() as conn:
            rows = conn.execute(
                "SELECT seq, task_id, actor, fence_token FROM commit_log ORDER BY seq"
            ).fetchall()
            return [dict(r) for r in rows]

    def get_outbox_rows(self) -> list[dict[str, Any]]:
        """Return all rows in the transactional outbox."""
        with self._read_tx() as conn:
            rows = conn.execute(
                "SELECT id, idempotency_key, task_id, event_type, payload_json, dispatched "
                "FROM outbox ORDER BY id"
            ).fetchall()
            return [dict(r) for r in rows]

    def attempt_audit_tamper(self, mode: str = "delete") -> bool:
        """Attempt to mutate audit_log directly; returns True only if a row was modified."""
        with self._write_tx() as conn:
            before_changes = conn.total_changes
            try:
                if mode == "delete":
                    conn.execute("DELETE FROM audit_log")
                elif mode == "update":
                    conn.execute(
                        "UPDATE audit_log SET action_type = 'tampered' WHERE seq = 1"
                    )
                else:
                    raise ValueError(f"Unknown tamper mode: {mode}")
                return conn.total_changes > before_changes
            except sqlite3.DatabaseError:
                return False

    def _append_audit(
        self,
        conn: sqlite3.Connection,
        task_id: str,
        action_type: str,
        actor: str,
        from_status: str | None,
        to_status: str,
        artifact_hash: str | None,
        fence_token: int,
        detail: dict[str, Any] | None = None,
    ) -> None:
        conn.execute(
            "INSERT INTO audit_log("
            "task_id, action_type, actor, from_status, to_status, "
            "artifact_hash, fence_token, detail_json"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                task_id,
                action_type,
                actor,
                from_status,
                to_status,
                artifact_hash,
                fence_token,
                json.dumps(detail or {}, sort_keys=True),
            ),
        )

    def _active_wip_in_tx(self, conn: sqlite3.Connection) -> int:
        placeholders = ",".join("?" for _ in ACTIVE_WIP_STATUSES)
        row = conn.execute(
            f"SELECT COUNT(*) AS cnt FROM tasks WHERE status IN ({placeholders})",
            tuple(ACTIVE_WIP_STATUSES),
        ).fetchone()
        return int(row["cnt"])

    def step(self, action: dict[str, Any]) -> TransitionResult:
        """Validate and atomically commit a workflow transition inside BEGIN IMMEDIATE."""
        return self._step_internal(action)

    def _step_internal(
        self,
        action: dict[str, Any],
        expected_fence_token: int | None = None,
        lease_ttl_s: float = 60.0,
    ) -> TransitionResult:
        action_type = str(action["type"])
        task_id = str(action["taskId"])

        with self._write_tx() as conn:
            if action_type == "create":
                return self._handle_create(conn, task_id, action)

            row = conn.execute(
                "SELECT * FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
            if row is None:
                return TransitionResult(ok=False, reason="task_not_found")

            task = self._load_task_row(conn, row)

            if action_type == "specify":
                return self._handle_specify(conn, task, action)
            if action_type == "approve_spec":
                return self._handle_approve_spec(conn, task, action)
            if action_type == "claim":
                return self._handle_claim(conn, task, action, lease_ttl_s)
            if action_type == "implement":
                return self._handle_implement(conn, task, action)
            if action_type == "record_test":
                return self._handle_record_test(conn, task, action)
            if action_type == "approve_review":
                return self._handle_approve_review(conn, task, action)
            if action_type == "merge":
                return self._handle_merge(conn, task, action, expected_fence_token)
            if action_type == "release":
                return self._handle_release(conn, task, action)
            if action_type == "reclaim":
                return self._handle_reclaim(conn, task)
            if action_type == "revise":
                return self._handle_revise(conn, task, action)
            if action_type == "cancel":
                return self._handle_cancel(conn, task, action)
            return TransitionResult(ok=False, reason=f"unknown_action:{action_type}")

    def _handle_create(
        self, conn: sqlite3.Connection, task_id: str, action: dict[str, Any]
    ) -> TransitionResult:
        author = str(action.get("author", "")).strip()
        art_hash = str(action.get("hash", "")).strip()
        deps = [str(d) for d in action.get("deps", [])]

        if not task_id.strip() or not author or not art_hash:
            return TransitionResult(ok=False, reason="invalid_create_fields")
        if task_id in deps:
            return TransitionResult(ok=False, reason="self_dependency_forbidden")
        if len(set(deps)) != len(deps):
            return TransitionResult(ok=False, reason="duplicate_dependency")

        existing = conn.execute(
            "SELECT 1 FROM tasks WHERE id = ?", (task_id,)
        ).fetchone()
        if existing is not None:
            return TransitionResult(ok=False, reason="duplicate_task_id")

        for dep_id in deps:
            dep_row = conn.execute(
                "SELECT 1 FROM tasks WHERE id = ?", (dep_id,)
            ).fetchone()
            if dep_row is None:
                return TransitionResult(ok=False, reason=f"missing_dependency:{dep_id}")

        conn.execute(
            "INSERT INTO tasks(id, status, author, owner, artifact_hash, fence_token, audit_count) "
            "VALUES (?, 'created', ?, NULL, ?, 0, 1)",
            (task_id, author, art_hash),
        )
        for dep_id in deps:
            conn.execute(
                "INSERT INTO task_deps(task_id, dep_id) VALUES (?, ?)",
                (task_id, dep_id),
            )
        self._append_audit(
            conn, task_id, "create", author, None, "created", art_hash, 0, {"deps": deps}
        )
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return TransitionResult(
            ok=True, reason="created", task=self._load_task_row(conn, row)
        )

    def _handle_specify(
        self, conn: sqlite3.Connection, task: TaskModel, action: dict[str, Any]
    ) -> TransitionResult:
        actor = str(action.get("actor", "")).strip()
        art_hash = str(action.get("hash", "")).strip()
        if not actor or not art_hash:
            return TransitionResult(ok=False, reason="invalid_specify_fields")
        if task.status != "created":
            return TransitionResult(
                ok=False, reason=f"invalid_status_for_specify:{task.status}"
            )
        res = conn.execute(
            "UPDATE tasks SET status = 'specified', artifact_hash = ?, "
            "spec_approved_hash = NULL, test_hash = NULL, review_hash = NULL, "
            "audit_count = audit_count + 1 WHERE id = ? AND fence_token = ?",
            (art_hash, task.id, task.fence_token),
        )
        if res.rowcount != 1:
            return TransitionResult(ok=False, reason="cas_conflict")
        conn.execute("DELETE FROM approvals WHERE task_id = ?", (task.id,))
        self._append_audit(
            conn,
            task.id,
            "specify",
            actor,
            task.status,
            "specified",
            art_hash,
            task.fence_token,
        )
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task.id,)).fetchone()
        return TransitionResult(
            ok=True, reason="specified", task=self._load_task_row(conn, row)
        )

    def _handle_approve_spec(
        self, conn: sqlite3.Connection, task: TaskModel, action: dict[str, Any]
    ) -> TransitionResult:
        reviewer = str(action.get("reviewer", "")).strip()
        art_hash = str(action.get("hash", "")).strip()
        if not reviewer:
            return TransitionResult(ok=False, reason="invalid_reviewer")
        if task.status != "specified":
            return TransitionResult(
                ok=False, reason=f"invalid_status_for_approve_spec:{task.status}"
            )
        if reviewer == task.author:
            return TransitionResult(ok=False, reason="self_approval_forbidden")
        if art_hash != task.artifact_hash:
            return TransitionResult(ok=False, reason="stale_or_mismatched_spec_hash")

        conn.execute(
            "INSERT OR IGNORE INTO approvals("
            "task_id, kind, approver, author, owner, artifact_hash"
            ") VALUES (?, 'spec', ?, ?, ?, ?)",
            (task.id, reviewer, task.author, task.owner, art_hash),
        )
        res = conn.execute(
            "UPDATE tasks SET status = 'spec_approved', spec_approved_hash = ?, "
            "audit_count = audit_count + 1 WHERE id = ? AND fence_token = ?",
            (art_hash, task.id, task.fence_token),
        )
        if res.rowcount != 1:
            return TransitionResult(ok=False, reason="cas_conflict")
        self._append_audit(
            conn,
            task.id,
            "approve_spec",
            reviewer,
            task.status,
            "spec_approved",
            art_hash,
            task.fence_token,
        )
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task.id,)).fetchone()
        return TransitionResult(
            ok=True, reason="spec_approved", task=self._load_task_row(conn, row)
        )

    def _handle_claim(
        self,
        conn: sqlite3.Connection,
        task: TaskModel,
        action: dict[str, Any],
        lease_ttl_s: float,
    ) -> TransitionResult:
        worker = str(action.get("worker", "")).strip()
        if not worker:
            return TransitionResult(ok=False, reason="invalid_worker")
        if task.status != "spec_approved" or task.owner is not None:
            return TransitionResult(
                ok=False, reason=f"invalid_status_or_owner_for_claim:{task.status}"
            )
        if task.spec_approved_hash is None:
            return TransitionResult(ok=False, reason="spec_not_approved")
        if self._active_wip_in_tx(conn) >= self.wip_limit:
            return TransitionResult(ok=False, reason="wip_limit_reached")

        new_token = task.fence_token + 1
        now = time.monotonic()
        try:
            conn.execute(
                "INSERT INTO active_claims(task_id, worker, fence_token, acquired_at, expires_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (task.id, worker, new_token, now, now + lease_ttl_s),
            )
        except sqlite3.IntegrityError:
            return TransitionResult(ok=False, reason="duplicate_active_claim")

        res = conn.execute(
            "UPDATE tasks SET status = 'claimed', owner = ?, fence_token = ?, "
            "audit_count = audit_count + 1 "
            "WHERE id = ? AND fence_token = ? AND owner IS NULL",
            (worker, new_token, task.id, task.fence_token),
        )
        if res.rowcount != 1:
            raise sqlite3.IntegrityError("CAS failure on claim")

        self._append_audit(
            conn,
            task.id,
            "claim",
            worker,
            task.status,
            "claimed",
            task.artifact_hash,
            new_token,
        )
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task.id,)).fetchone()
        return TransitionResult(
            ok=True,
            reason="claimed",
            task=self._load_task_row(conn, row),
            fence_token=new_token,
        )

    def _handle_implement(
        self, conn: sqlite3.Connection, task: TaskModel, action: dict[str, Any]
    ) -> TransitionResult:
        worker = str(action.get("worker", "")).strip()
        art_hash = str(action.get("hash", "")).strip()
        if not art_hash:
            return TransitionResult(ok=False, reason="invalid_artifact_hash")
        if task.status != "claimed":
            return TransitionResult(
                ok=False, reason=f"invalid_status_for_implement:{task.status}"
            )
        if task.owner != worker:
            return TransitionResult(ok=False, reason="not_active_owner")
        if task.spec_approved_hash is None:
            return TransitionResult(ok=False, reason="spec_not_approved")

        conn.execute(
            "DELETE FROM approvals WHERE task_id = ? AND kind = 'review'",
            (task.id,),
        )
        res = conn.execute(
            "UPDATE tasks SET status = 'implemented', artifact_hash = ?, "
            "test_hash = NULL, review_hash = NULL, audit_count = audit_count + 1 "
            "WHERE id = ? AND fence_token = ?",
            (art_hash, task.id, task.fence_token),
        )
        if res.rowcount != 1:
            return TransitionResult(ok=False, reason="cas_conflict")

        self._append_audit(
            conn,
            task.id,
            "implement",
            worker,
            task.status,
            "implemented",
            art_hash,
            task.fence_token,
        )
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task.id,)).fetchone()
        return TransitionResult(
            ok=True, reason="implemented", task=self._load_task_row(conn, row)
        )

    def _handle_record_test(
        self, conn: sqlite3.Connection, task: TaskModel, action: dict[str, Any]
    ) -> TransitionResult:
        art_hash = str(action.get("hash", "")).strip()
        passed = bool(action.get("passed"))
        if task.status != "implemented":
            return TransitionResult(
                ok=False, reason=f"invalid_status_for_record_test:{task.status}"
            )
        if task.owner is None or task.spec_approved_hash is None:
            return TransitionResult(ok=False, reason="missing_owner_or_spec_approval")
        if not passed:
            return TransitionResult(ok=False, reason="failing_test_evidence_rejected")
        if art_hash != task.artifact_hash:
            return TransitionResult(ok=False, reason="stale_or_mismatched_test_hash")

        new_status = "tested"
        new_test_hash = art_hash

        res = conn.execute(
            "UPDATE tasks SET status = ?, test_hash = ?, review_hash = NULL, "
            "audit_count = audit_count + 1 WHERE id = ? AND fence_token = ?",
            (new_status, new_test_hash, task.id, task.fence_token),
        )
        if res.rowcount != 1:
            return TransitionResult(ok=False, reason="cas_conflict")

        self._append_audit(
            conn,
            task.id,
            "record_test",
            task.owner,
            task.status,
            new_status,
            art_hash,
            task.fence_token,
            {"passed": passed},
        )
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task.id,)).fetchone()
        return TransitionResult(
            ok=True, reason=new_status, task=self._load_task_row(conn, row)
        )

    def _handle_approve_review(
        self, conn: sqlite3.Connection, task: TaskModel, action: dict[str, Any]
    ) -> TransitionResult:
        reviewer = str(action.get("reviewer", "")).strip()
        art_hash = str(action.get("hash", "")).strip()
        if not reviewer:
            return TransitionResult(ok=False, reason="invalid_reviewer")
        if task.status not in {"tested", "reviewed"}:
            return TransitionResult(
                ok=False, reason=f"invalid_status_for_review:{task.status}"
            )
        if task.spec_approved_hash is None:
            return TransitionResult(ok=False, reason="spec_not_approved")
        if art_hash != task.artifact_hash or task.test_hash != task.artifact_hash:
            return TransitionResult(ok=False, reason="stale_or_untested_hash")
        if reviewer == task.author or reviewer == task.owner:
            return TransitionResult(ok=False, reason="self_approval_forbidden")

        conn.execute(
            "INSERT OR IGNORE INTO approvals("
            "task_id, kind, approver, author, owner, artifact_hash"
            ") VALUES (?, 'review', ?, ?, ?, ?)",
            (task.id, reviewer, task.author, task.owner, art_hash),
        )
        res = conn.execute(
            "UPDATE tasks SET status = 'reviewed', review_hash = ?, "
            "audit_count = audit_count + 1 WHERE id = ? AND fence_token = ?",
            (art_hash, task.id, task.fence_token),
        )
        if res.rowcount != 1:
            return TransitionResult(ok=False, reason="cas_conflict")

        self._append_audit(
            conn,
            task.id,
            "approve_review",
            reviewer,
            task.status,
            "reviewed",
            art_hash,
            task.fence_token,
        )
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task.id,)).fetchone()
        return TransitionResult(
            ok=True, reason="reviewed", task=self._load_task_row(conn, row)
        )

    def _handle_merge(
        self,
        conn: sqlite3.Connection,
        task: TaskModel,
        action: dict[str, Any],
        expected_fence_token: int | None,
    ) -> TransitionResult:
        actor = str(action.get("actor", "")).strip()
        if not actor:
            return TransitionResult(ok=False, reason="invalid_actor")
        if (
            expected_fence_token is not None
            and task.fence_token != expected_fence_token
        ):
            return TransitionResult(ok=False, reason="stale_fence_token")
        if task.status != "reviewed":
            return TransitionResult(
                ok=False, reason=f"invalid_status_for_merge:{task.status}"
            )
        if task.spec_approved_hash is None:
            return TransitionResult(ok=False, reason="spec_not_approved")
        if task.test_hash != task.artifact_hash:
            return TransitionResult(ok=False, reason="stale_test_hash")
        if task.review_hash != task.artifact_hash:
            return TransitionResult(ok=False, reason="stale_review_hash")

        review_rows = conn.execute(
            "SELECT approver FROM approvals "
            "WHERE task_id = ? AND kind = 'review' AND artifact_hash = ?",
            (task.id, task.artifact_hash),
        ).fetchall()
        review_approvers = [str(r["approver"]) for r in review_rows]
        if not review_approvers:
            return TransitionResult(ok=False, reason="missing_review_approval")
        if task.author in review_approvers or (
            task.owner is not None and task.owner in review_approvers
        ):
            return TransitionResult(ok=False, reason="self_approval_detected")

        for dep_id in task.deps:
            dep_row = conn.execute(
                "SELECT status, test_hash, review_hash, artifact_hash FROM tasks WHERE id = ?",
                (dep_id,),
            ).fetchone()
            if dep_row is None:
                return TransitionResult(ok=False, reason=f"missing_dep:{dep_id}")
            if str(dep_row["status"]) not in {"merged", "released"}:
                return TransitionResult(ok=False, reason=f"unmerged_dep:{dep_id}")
            if (
                dep_row["test_hash"] != dep_row["artifact_hash"]
                or dep_row["review_hash"] != dep_row["artifact_hash"]
            ):
                return TransitionResult(ok=False, reason=f"stale_dep:{dep_id}")

        token_guard = (
            expected_fence_token
            if expected_fence_token is not None
            else task.fence_token
        )
        res = conn.execute(
            "UPDATE tasks SET status = 'merged', audit_count = audit_count + 1 "
            "WHERE id = ? AND fence_token = ? AND status = 'reviewed'",
            (task.id, token_guard),
        )
        if res.rowcount != 1:
            return TransitionResult(ok=False, reason="cas_merge_conflict")

        conn.execute("DELETE FROM active_claims WHERE task_id = ?", (task.id,))
        try:
            conn.execute(
                "INSERT INTO commit_log(task_id, actor, fence_token) VALUES (?, ?, ?)",
                (task.id, actor, token_guard),
            )
        except sqlite3.IntegrityError:
            return TransitionResult(ok=False, reason="duplicate_commit_blocked")

        self._append_audit(
            conn,
            task.id,
            "merge",
            actor,
            task.status,
            "merged",
            task.artifact_hash,
            token_guard,
        )
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task.id,)).fetchone()
        return TransitionResult(
            ok=True, reason="merged", task=self._load_task_row(conn, row)
        )

    def _handle_release(
        self, conn: sqlite3.Connection, task: TaskModel, action: dict[str, Any]
    ) -> TransitionResult:
        actor = str(action.get("actor", "")).strip()
        if not actor:
            return TransitionResult(ok=False, reason="invalid_actor")
        if task.status != "merged":
            return TransitionResult(
                ok=False, reason=f"invalid_status_for_release:{task.status}"
            )
        if (
            task.spec_approved_hash is None
            or task.test_hash != task.artifact_hash
            or task.review_hash != task.artifact_hash
        ):
            return TransitionResult(ok=False, reason="incomplete_provenance")

        res = conn.execute(
            "UPDATE tasks SET status = 'released', audit_count = audit_count + 1 "
            "WHERE id = ? AND fence_token = ?",
            (task.id, task.fence_token),
        )
        if res.rowcount != 1:
            return TransitionResult(ok=False, reason="cas_conflict")

        self._append_audit(
            conn,
            task.id,
            "release",
            actor,
            task.status,
            "released",
            task.artifact_hash,
            task.fence_token,
        )
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task.id,)).fetchone()
        return TransitionResult(
            ok=True, reason="released", task=self._load_task_row(conn, row)
        )

    def _handle_reclaim(
        self, conn: sqlite3.Connection, task: TaskModel
    ) -> TransitionResult:
        if task.status not in ACTIVE_WIP_STATUSES or task.owner is None:
            return TransitionResult(
                ok=False, reason=f"invalid_status_for_reclaim:{task.status}"
            )
        new_token = task.fence_token + 1
        conn.execute("DELETE FROM active_claims WHERE task_id = ?", (task.id,))
        conn.execute(
            "DELETE FROM approvals WHERE task_id = ? AND kind = 'review'",
            (task.id,),
        )
        res = conn.execute(
            "UPDATE tasks SET status = 'spec_approved', owner = NULL, "
            "test_hash = NULL, review_hash = NULL, fence_token = ?, "
            "audit_count = audit_count + 1 WHERE id = ? AND fence_token = ?",
            (new_token, task.id, task.fence_token),
        )
        if res.rowcount != 1:
            return TransitionResult(ok=False, reason="cas_conflict")

        self._append_audit(
            conn,
            task.id,
            "reclaim",
            "lease_reclaimer",
            task.status,
            "spec_approved",
            task.artifact_hash,
            new_token,
        )
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task.id,)).fetchone()
        return TransitionResult(
            ok=True,
            reason="reclaimed",
            task=self._load_task_row(conn, row),
            fence_token=new_token,
        )

    def _dag_invalidate_from_db(
        self, conn: sqlite3.Connection, changed: str
    ) -> list[str]:
        rows = conn.execute("SELECT dep_id, task_id FROM task_deps").fetchall()
        edges = [(str(r["dep_id"]), str(r["task_id"])) for r in rows]
        return self._bfs_dag_invalidate(edges, changed)

    def _handle_revise(
        self, conn: sqlite3.Connection, task: TaskModel, action: dict[str, Any]
    ) -> TransitionResult:
        actor = str(action.get("actor", "")).strip()
        new_hash = str(action.get("newHash", "")).strip()
        if not actor or not new_hash:
            return TransitionResult(ok=False, reason="invalid_revise_fields")
        if task.status in TERMINAL_STATUSES:
            return TransitionResult(
                ok=False, reason=f"cannot_revise_terminal:{task.status}"
            )

        downstream = self._dag_invalidate_from_db(conn, task.id)
        for dep_task_id in downstream:
            dep_row = conn.execute(
                "SELECT status FROM tasks WHERE id = ?", (dep_task_id,)
            ).fetchone()
            if dep_row is not None and str(dep_row["status"]) == "released":
                return TransitionResult(
                    ok=False,
                    reason=f"cannot_revise_upstream_of_released:{dep_task_id}",
                )

        new_token = task.fence_token + 1
        conn.execute("DELETE FROM active_claims WHERE task_id = ?", (task.id,))
        conn.execute("DELETE FROM approvals WHERE task_id = ?", (task.id,))
        conn.execute("DELETE FROM commit_log WHERE task_id = ?", (task.id,))
        res = conn.execute(
            "UPDATE tasks SET status = 'specified', owner = NULL, artifact_hash = ?, "
            "spec_approved_hash = NULL, test_hash = NULL, review_hash = NULL, "
            "fence_token = ?, audit_count = audit_count + 1 "
            "WHERE id = ? AND fence_token = ?",
            (new_hash, new_token, task.id, task.fence_token),
        )
        if res.rowcount != 1:
            return TransitionResult(ok=False, reason="cas_conflict")

        self._append_audit(
            conn,
            task.id,
            "revise",
            actor,
            task.status,
            "specified",
            new_hash,
            new_token,
            {"invalidated": downstream},
        )

        for dep_task_id in downstream:
            d_row = conn.execute(
                "SELECT * FROM tasks WHERE id = ?", (dep_task_id,)
            ).fetchone()
            if d_row is None or str(d_row["status"]) == "cancelled":
                continue
            old_d_status = str(d_row["status"])
            new_d_status = "created" if old_d_status == "created" else "specified"
            d_token = int(d_row["fence_token"]) + 1
            conn.execute(
                "DELETE FROM active_claims WHERE task_id = ?", (dep_task_id,)
            )
            conn.execute("DELETE FROM approvals WHERE task_id = ?", (dep_task_id,))
            conn.execute("DELETE FROM commit_log WHERE task_id = ?", (dep_task_id,))
            conn.execute(
                "UPDATE tasks SET status = ?, owner = NULL, "
                "spec_approved_hash = NULL, test_hash = NULL, review_hash = NULL, "
                "fence_token = ?, audit_count = audit_count + 1 WHERE id = ?",
                (new_d_status, d_token, dep_task_id),
            )
            self._append_audit(
                conn,
                dep_task_id,
                "dag_invalidate",
                actor,
                old_d_status,
                new_d_status,
                str(d_row["artifact_hash"]),
                d_token,
                {"upstream": task.id},
            )

        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task.id,)).fetchone()
        return TransitionResult(
            ok=True,
            reason="revised",
            task=self._load_task_row(conn, row),
            extra={"invalidated": downstream},
        )

    def _handle_cancel(
        self, conn: sqlite3.Connection, task: TaskModel, action: dict[str, Any]
    ) -> TransitionResult:
        actor = str(action.get("actor", "")).strip()
        if not actor:
            return TransitionResult(ok=False, reason="invalid_actor")
        if task.status in {"merged", "released", "cancelled"}:
            return TransitionResult(
                ok=False, reason=f"cannot_cancel_terminal:{task.status}"
            )
        new_token = task.fence_token + 1
        conn.execute("DELETE FROM active_claims WHERE task_id = ?", (task.id,))
        conn.execute(
            "DELETE FROM approvals WHERE task_id = ? AND kind = 'review'",
            (task.id,),
        )
        res = conn.execute(
            "UPDATE tasks SET status = 'cancelled', owner = NULL, "
            "test_hash = NULL, review_hash = NULL, fence_token = ?, "
            "audit_count = audit_count + 1 WHERE id = ? AND fence_token = ?",
            (new_token, task.id, task.fence_token),
        )
        if res.rowcount != 1:
            return TransitionResult(ok=False, reason="cas_conflict")

        self._append_audit(
            conn,
            task.id,
            "cancel",
            actor,
            task.status,
            "cancelled",
            task.artifact_hash,
            new_token,
        )
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task.id,)).fetchone()
        return TransitionResult(
            ok=True, reason="cancelled", task=self._load_task_row(conn, row)
        )

    @staticmethod
    def _bfs_dag_invalidate(
        edges: list[tuple[str, str]] | list[list[str]], changed: str
    ) -> list[str]:
        adj: dict[str, list[str]] = {}
        for edge in edges:
            u, v = str(edge[0]), str(edge[1])
            adj.setdefault(u, []).append(v)

        visited: set[str] = set()
        queue: deque[str] = deque([changed])
        while queue:
            cur = queue.popleft()
            for nxt in adj.get(cur, []):
                if nxt != changed and nxt not in visited:
                    visited.add(nxt)
                    queue.append(nxt)
        return sorted(visited)

    def dag_invalidate(
        self, edges: list[tuple[str, str]] | list[list[str]], changed: str
    ) -> list[str]:
        """Compute the exact transitive closure of downstream nodes invalidated by changed."""
        return self._bfs_dag_invalidate(edges, changed)

    def eval_policy(
        self, rules: list[PolicyRule], request: PolicyRequest
    ) -> PolicyDecision:
        """Evaluate rules with conflict-of-interest guard, forbid precedence, and default deny."""
        if (
            request.principal == request.author
            or request.principal in request.coauthors
        ):
            return PolicyDecision(decision="deny", reason="conflict_of_interest")

        for rule in rules:
            if rule.effect == "forbid" and rule.matches(
                request.principal, request.action
            ):
                return PolicyDecision(decision="deny", reason="explicit_forbid")

        for rule in rules:
            if rule.effect == "permit" and rule.matches(
                request.principal, request.action
            ):
                return PolicyDecision(decision="allow", reason="permitted")

        return PolicyDecision(decision="deny", reason="default_deny")

    def triz_lookup(
        self,
        version: str,
        improving: int,
        worsening: int,
        matrix_override: dict[tuple[int, int], tuple[int, ...]] | None = None,
    ) -> TrizResult:
        """Look up contradiction matrix principles after verifying version and SHA-256 digest."""
        if version != TRIZ_MATRIX_V1_VERSION:
            return TrizResult(ok=False, reason=f"matrix_version_mismatch:{version}")

        with self._read_tx() as conn:
            row = conn.execute(
                "SELECT matrix_json, sha256_digest FROM triz_matrices WHERE version = ?",
                (version,),
            ).fetchone()
        if row is None:
            return TrizResult(ok=False, reason="matrix_not_found")

        if matrix_override is not None:
            candidate_payload = serialize_triz_matrix(matrix_override)
        else:
            candidate_payload = json.loads(str(row["matrix_json"]))

        computed_digest = sha256_json(candidate_payload)
        if (
            computed_digest != str(row["sha256_digest"])
            or computed_digest != TRIZ_MATRIX_V1_DIGEST
        ):
            return TrizResult(ok=False, reason="matrix_sha256_mismatch")

        key = f"{improving},{worsening}"
        principles = candidate_payload.get(key)
        if principles is None:
            return TrizResult(ok=False, reason="pair_not_found")
        return TrizResult(ok=True, reason="lookup_ok", principles=list(principles))

    def triz_step(self, state: TrizState, action: dict[str, Any]) -> TrizResult:
        """Execute a stage-gated TRIZ workflow step with backward invalidation."""
        nxt = state.model_copy(deep=True)
        action_type = str(action["type"])

        if not set(nxt.constraints_checked).isdisjoint(set(nxt.constraints_open)):
            return TrizResult(ok=False, reason="constraint_partition_violated", state=nxt)

        if action_type == "approve_stage":
            stage = str(action.get("stage", nxt.stage))
            if stage != nxt.stage:
                return TrizResult(ok=False, reason="can_only_approve_current_stage", state=nxt)
            if stage not in TRIZ_STAGES:
                return TrizResult(ok=False, reason="unknown_stage", state=nxt)
            if stage == "contradiction" and (
                nxt.improving is None
                or nxt.worsening is None
                or nxt.improving == nxt.worsening
            ):
                return TrizResult(ok=False, reason="contradiction_not_set", state=nxt)
            if stage == "matrix" and not nxt.principles:
                return TrizResult(ok=False, reason="matrix_principles_empty", state=nxt)
            if stage not in nxt.approved_stages:
                nxt.approved_stages.append(stage)
            return TrizResult(ok=True, reason="stage_approved", state=nxt)

        if action_type == "advance":
            if nxt.stage not in nxt.approved_stages:
                return TrizResult(
                    ok=False, reason=f"current_stage_unapproved:{nxt.stage}", state=nxt
                )
            cur_idx = TRIZ_STAGES.index(nxt.stage)
            target = action.get("targetStage")
            if target is not None:
                target_str = str(target)
                if target_str not in TRIZ_STAGES:
                    return TrizResult(ok=False, reason="unknown_target_stage", state=nxt)
                target_idx = TRIZ_STAGES.index(target_str)
                if target_idx != cur_idx + 1:
                    return TrizResult(ok=False, reason="stage_skip_forbidden", state=nxt)
                nxt.stage = target_str
            else:
                if cur_idx + 1 >= len(TRIZ_STAGES):
                    return TrizResult(ok=False, reason="already_at_final_stage", state=nxt)
                nxt.stage = TRIZ_STAGES[cur_idx + 1]
            if nxt.stage == "validation" and nxt.constraints_open:
                return TrizResult(ok=False, reason="open_constraints_remain", state=nxt)
            return TrizResult(ok=True, reason="advanced", state=nxt)

        if action_type == "set_contradiction":
            if "root_cause" not in nxt.approved_stages:
                return TrizResult(ok=False, reason="root_cause_unapproved", state=nxt)
            imp = int(action["improving"])
            wor = int(action["worsening"])
            if not (1 <= imp <= 39 and 1 <= wor <= 39) or imp == wor:
                return TrizResult(ok=False, reason="invalid_contradiction_params", state=nxt)
            nxt.improving = imp
            nxt.worsening = wor
            nxt.principles = []
            nxt.approved_stages = [
                s
                for s in nxt.approved_stages
                if s in {"intake", "functional", "root_cause"}
            ]
            if nxt.stage in {"matrix", "solutions", "validation"}:
                nxt.stage = "contradiction"
            return TrizResult(ok=True, reason="contradiction_set", state=nxt)

        if action_type == "lookup_matrix":
            if "root_cause" not in nxt.approved_stages or "contradiction" not in nxt.approved_stages:
                return TrizResult(ok=False, reason="prerequisites_unapproved", state=nxt)
            if nxt.improving is None or nxt.worsening is None:
                return TrizResult(ok=False, reason="contradiction_not_set", state=nxt)
            lookup = self.triz_lookup(
                nxt.matrix_version, nxt.improving, nxt.worsening
            )
            if not lookup.ok:
                return TrizResult(ok=False, reason=lookup.reason, state=nxt)
            nxt.principles = lookup.principles
            return TrizResult(
                ok=True,
                reason="matrix_looked_up",
                state=nxt,
                principles=lookup.principles,
            )

        if action_type == "synthesize_solutions":
            required = {"intake", "functional", "root_cause", "contradiction", "matrix"}
            if not required.issubset(set(nxt.approved_stages)):
                return TrizResult(ok=False, reason="missing_required_stage_approvals", state=nxt)
            if not nxt.principles:
                return TrizResult(ok=False, reason="stale_or_missing_principles", state=nxt)
            if nxt.stage not in {"matrix", "solutions"}:
                return TrizResult(ok=False, reason="invalid_stage_for_synthesis", state=nxt)
            nxt.stage = "solutions"
            return TrizResult(ok=True, reason="solutions_synthesized", state=nxt)

        if action_type == "revise_stage":
            target = str(action["stage"])
            if target not in TRIZ_STAGES:
                return TrizResult(ok=False, reason="unknown_stage", state=nxt)
            cut_idx = TRIZ_STAGES.index(target)
            kept = set(TRIZ_STAGES[:cut_idx])
            nxt.approved_stages = [s for s in nxt.approved_stages if s in kept]
            if cut_idx <= TRIZ_STAGES.index("contradiction"):
                nxt.principles = []
            nxt.stage = target
            return TrizResult(ok=True, reason="stage_revised", state=nxt)

        if action_type == "check_constraint":
            cname = str(action["constraint"])
            if cname in nxt.constraints_open:
                nxt.constraints_open = [c for c in nxt.constraints_open if c != cname]
            if cname not in nxt.constraints_checked:
                nxt.constraints_checked.append(cname)
            return TrizResult(ok=True, reason="constraint_checked", state=nxt)

        return TrizResult(ok=False, reason=f"unknown_triz_action:{action_type}", state=nxt)

    def claim_with_lease(
        self, task_id: str, worker: str, lease_ttl_s: float = 0.05
    ) -> TransitionResult:
        """Claim a task and return a monotonic fencing token."""
        return self._step_internal(
            {"type": "claim", "taskId": task_id, "worker": worker},
            lease_ttl_s=lease_ttl_s,
        )

    def reclaim_with_lease(self, task_id: str) -> TransitionResult:
        """Reclaim an expired lease and bump the fencing token to fence off zombies."""
        return self._step_internal({"type": "reclaim", "taskId": task_id})

    def merge_with_lease(
        self,
        task_id: str,
        actor: str,
        expected_fence_token: int | None = None,
        precheck_hook: Callable[[], None] | None = None,
    ) -> TransitionResult:
        """Merge under BEGIN IMMEDIATE with atomic CAS validation on fence_token."""
        if precheck_hook is not None:
            precheck_hook()
        return self._step_internal(
            {"type": "merge", "taskId": task_id, "actor": actor},
            expected_fence_token=expected_fence_token,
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
        """Persist state transition and outbox row atomically before dispatching side effect."""
        committed_new = False
        with self._write_tx() as conn:
            existing_outbox = conn.execute(
                "SELECT id, dispatched FROM outbox WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
            if existing_outbox is not None:
                row = conn.execute(
                    "SELECT * FROM tasks WHERE id = ?", (task_id,)
                ).fetchone()
                task_obj = self._load_task_row(conn, row) if row is not None else None
                if int(existing_outbox["dispatched"]) == 1:
                    return TransitionResult(
                        ok=True,
                        reason="idempotent_replay",
                        task=task_obj,
                        extra={"replayed": True},
                    )
            else:
                row = conn.execute(
                    "SELECT * FROM tasks WHERE id = ?", (task_id,)
                ).fetchone()
                if row is None:
                    return TransitionResult(ok=False, reason="task_not_found")
                task = self._load_task_row(conn, row)
                if task.status != "reviewed":
                    return TransitionResult(
                        ok=False, reason=f"invalid_status_for_merge:{task.status}"
                    )
                if (
                    task.spec_approved_hash is None
                    or task.test_hash != task.artifact_hash
                    or task.review_hash != task.artifact_hash
                ):
                    return TransitionResult(ok=False, reason="stale_hashes")

                res = conn.execute(
                    "UPDATE tasks SET status = 'merged', audit_count = audit_count + 1 "
                    "WHERE id = ? AND fence_token = ? AND status = 'reviewed'",
                    (task.id, task.fence_token),
                )
                if res.rowcount != 1:
                    return TransitionResult(ok=False, reason="cas_conflict")
                conn.execute("DELETE FROM active_claims WHERE task_id = ?", (task.id,))
                conn.execute(
                    "INSERT INTO commit_log(task_id, actor, fence_token) VALUES (?, ?, ?)",
                    (task.id, actor, task.fence_token),
                )
                self._append_audit(
                    conn,
                    task.id,
                    "merge",
                    actor,
                    task.status,
                    "merged",
                    task.artifact_hash,
                    task.fence_token,
                    {"idempotency_key": idempotency_key},
                )
                conn.execute(
                    "INSERT INTO outbox(idempotency_key, task_id, event_type, payload_json, dispatched) "
                    "VALUES (?, ?, 'task_merged', ?, 0)",
                    (
                        idempotency_key,
                        task.id,
                        json.dumps({"task_id": task.id, "actor": actor}, sort_keys=True),
                    ),
                )
                if crash_before_commit:
                    raise RuntimeError("simulated_crash_before_commit")
                committed_new = True

        # Dispatch outbox event ONLY after SQLite COMMIT has succeeded.
        with self._write_tx() as conn:
            outbox_row = conn.execute(
                "SELECT id, dispatched FROM outbox WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
            if outbox_row is not None and int(outbox_row["dispatched"]) == 0:
                if crash_after_commit_before_ack and committed_new:
                    raise RuntimeError("simulated_crash_after_commit_before_dispatch")
                side_effect_fn()
                conn.execute(
                    "UPDATE outbox SET dispatched = 1 WHERE id = ?",
                    (int(outbox_row["id"]),),
                )
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            return TransitionResult(
                ok=True,
                reason="merged_with_outbox",
                task=self._load_task_row(conn, row) if row is not None else None,
            )
