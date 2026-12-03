"""Shared data models, deterministic hashing, TRIZ matrix subset, and path helpers."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

ACTIVE_WIP_STATUSES: frozenset[str] = frozenset(
    {"claimed", "implemented", "tested", "reviewed"}
)
TERMINAL_STATUSES: frozenset[str] = frozenset({"released", "cancelled"})
VALID_STATUSES: frozenset[str] = frozenset(
    {
        "created",
        "specified",
        "spec_approved",
        "claimed",
        "implemented",
        "tested",
        "reviewed",
        "merged",
        "released",
        "cancelled",
    }
)
APPROVAL_ACTIONS: frozenset[str] = frozenset(
    {"approve_spec", "approve_review", "approve", "review"}
)
TRIZ_STAGES: tuple[str, ...] = (
    "intake",
    "functional",
    "root_cause",
    "contradiction",
    "matrix",
    "solutions",
    "validation",
)


def get_repo_root() -> Path:
    """Return the repository root resolved relative to this module."""
    return Path(__file__).resolve().parents[2]


def get_python_root() -> Path:
    """Return the python package root directory."""
    return Path(__file__).resolve().parents[1]


def get_lean_core_dir() -> Path:
    """Return the lean-core project directory."""
    return get_repo_root() / "lean-core"


def get_results_dir() -> Path:
    """Return the experiment output directory."""
    return get_repo_root() / "results"


def get_tla_dir() -> Path:
    """Return the TLA+ specifications directory."""
    return get_repo_root() / "tla"


def get_lean_binary() -> Path:
    """Locate the compiled workflow-checker executable for the current platform."""
    bin_dir = get_lean_core_dir() / ".lake" / "build" / "bin"
    exe_name = "workflow-checker.exe" if os.name == "nt" else "workflow-checker"
    candidate = bin_dir / exe_name
    if candidate.is_file():
        return candidate
    fallback = bin_dir / "workflow-checker"
    if fallback.is_file():
        return fallback
    return candidate


def sha256_text(text: str) -> str:
    """Compute a deterministic lowercase hex SHA-256 digest of a UTF-8 string."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_json(obj: Any) -> str:
    """Compute a canonical SHA-256 digest of any JSON-serializable object."""
    canonical = json.dumps(obj, sort_keys=True, separators=(",", ":"))
    return sha256_text(canonical)


def artifact_hash(content: str) -> str:
    """Compute a short deterministic SHA-256 content hash for workflow artifacts."""
    return sha256_text(content)[:16]


TRIZ_MATRIX_V1_VERSION = "v1"

# Exact subset of Altshuller's 39x39 contradiction matrix matching LeanCore.Triz.matrixV1.
TRIZ_MATRIX_V1: dict[tuple[int, int], tuple[int, ...]] = {
    (1, 9): (2, 8, 15, 38),
    (2, 14): (28, 2, 10, 27),
    (9, 39): (10, 13, 28, 38),
    (10, 14): (35, 10, 14, 27),
    (10, 26): (35, 14),
    (12, 14): (30, 14, 10, 40),
    (14, 27): (11, 3),
    (15, 39): (35, 10, 2, 18),
    (27, 39): (1, 35, 29, 38),
    (33, 39): (15, 1, 28),
    (35, 39): (35, 28, 6, 37),
    (36, 39): (12, 17, 28, 24),
}


def serialize_triz_matrix(
    matrix: dict[tuple[int, int], tuple[int, ...]],
) -> dict[str, list[int]]:
    """Convert tuple-keyed TRIZ matrix into canonical JSON-serializable form."""
    return {
        f"{imp},{wor}": list(principles)
        for (imp, wor), principles in sorted(matrix.items())
    }


TRIZ_MATRIX_V1_DIGEST: str = sha256_json(serialize_triz_matrix(TRIZ_MATRIX_V1))


class TaskModel(BaseModel):
    """Workflow task state matching the Lean workflow_step JSON-RPC contract."""

    id: str
    status: str = "created"
    author: str
    owner: str | None = None
    artifact_hash: str
    spec_approved_hash: str | None = None
    test_hash: str | None = None
    reviewers: list[str] = Field(default_factory=list)
    review_hash: str | None = None
    deps: list[str] = Field(default_factory=list)
    audit_count: int = 1
    fence_token: int = 0

    def to_rpc_dict(self) -> dict[str, Any]:
        """Serialize to the exact camelCase JSON-RPC task object."""
        return {
            "id": self.id,
            "status": self.status,
            "author": self.author,
            "owner": self.owner,
            "artifactHash": self.artifact_hash,
            "specApprovedHash": self.spec_approved_hash,
            "testHash": self.test_hash,
            "reviewers": list(self.reviewers),
            "reviewHash": self.review_hash,
            "deps": list(self.deps),
            "auditCount": self.audit_count,
        }

    @classmethod
    def from_rpc_dict(cls, data: dict[str, Any], fence_token: int = 0) -> TaskModel:
        """Construct a TaskModel from a JSON-RPC task object."""
        return cls(
            id=str(data["id"]),
            status=str(data["status"]),
            author=str(data["author"]),
            owner=data.get("owner"),
            artifact_hash=str(data["artifactHash"]),
            spec_approved_hash=data.get("specApprovedHash"),
            test_hash=data.get("testHash"),
            reviewers=[str(r) for r in data.get("reviewers", [])],
            review_hash=data.get("reviewHash"),
            deps=[str(d) for d in data.get("deps", [])],
            audit_count=int(data.get("auditCount", 0)),
            fence_token=fence_token,
        )


class WorkflowState(BaseModel):
    """Complete workflow state matching the Lean workflow_step JSON-RPC contract."""

    wip_limit: int = 2
    tasks: list[TaskModel] = Field(default_factory=list)

    def to_rpc_dict(self) -> dict[str, Any]:
        """Serialize to the exact camelCase JSON-RPC workflow state."""
        return {
            "wipLimit": self.wip_limit,
            "tasks": [task.to_rpc_dict() for task in self.tasks],
        }

    @classmethod
    def from_rpc_dict(cls, data: dict[str, Any]) -> WorkflowState:
        """Construct a WorkflowState from a JSON-RPC response payload."""
        return cls(
            wip_limit=int(data["wipLimit"]),
            tasks=[TaskModel.from_rpc_dict(t) for t in data.get("tasks", [])],
        )

    def active_wip_count(self) -> int:
        """Return count of tasks currently occupying WIP capacity."""
        return sum(1 for task in self.tasks if task.status in ACTIVE_WIP_STATUSES)

    def get_task(self, task_id: str) -> TaskModel | None:
        """Look up a task by identifier."""
        for task in self.tasks:
            if task.id == task_id:
                return task
        return None


class PolicyRule(BaseModel):
    """Authorization rule matching the Lean policy_eval JSON-RPC contract."""

    effect: Literal["permit", "forbid"]
    principal: str | None = None
    action: str | None = None

    def matches(self, principal: str, action: str) -> bool:
        """Return True if rule principal and action match (None acts as wildcard)."""
        principal_ok = self.principal is None or self.principal == principal
        action_ok = self.action is None or self.action == action
        return principal_ok and action_ok

    def to_rpc_dict(self) -> dict[str, Any]:
        """Serialize to JSON-RPC rule dictionary."""
        return {
            "effect": self.effect,
            "principal": self.principal,
            "action": self.action,
        }


class PolicyRequest(BaseModel):
    """Authorization request matching the Lean policy_eval JSON-RPC contract."""

    principal: str
    action: str
    author: str
    coauthors: list[str] = Field(default_factory=list)

    def to_rpc_dict(self) -> dict[str, Any]:
        """Serialize to JSON-RPC request dictionary."""
        return {
            "principal": self.principal,
            "action": self.action,
            "author": self.author,
            "coauthors": list(self.coauthors),
        }


@dataclass(frozen=True)
class PolicyDecision:
    """Result of policy evaluation."""

    decision: Literal["allow", "deny"]
    reason: str


class TrizState(BaseModel):
    """TRIZ workflow state matching the Lean triz_step JSON-RPC contract."""

    stage: str = "intake"
    approved_stages: list[str] = Field(default_factory=list)
    matrix_version: str = TRIZ_MATRIX_V1_VERSION
    improving: int | None = None
    worsening: int | None = None
    principles: list[int] = Field(default_factory=list)
    constraints_checked: list[str] = Field(default_factory=list)
    constraints_open: list[str] = Field(default_factory=list)

    def to_rpc_dict(self) -> dict[str, Any]:
        """Serialize to the exact camelCase JSON-RPC TRIZ state."""
        return {
            "stage": self.stage,
            "approvedStages": list(self.approved_stages),
            "matrixVersion": self.matrix_version,
            "improving": self.improving,
            "worsening": self.worsening,
            "principles": list(self.principles),
            "constraintsChecked": list(self.constraints_checked),
            "constraintsOpen": list(self.constraints_open),
        }

    @classmethod
    def from_rpc_dict(cls, data: dict[str, Any]) -> TrizState:
        """Construct a TrizState from a JSON-RPC TRIZ state dictionary."""
        return cls(
            stage=str(data["stage"]),
            approved_stages=[str(s) for s in data.get("approvedStages", [])],
            matrix_version=str(data.get("matrixVersion", TRIZ_MATRIX_V1_VERSION)),
            improving=data.get("improving"),
            worsening=data.get("worsening"),
            principles=[int(p) for p in data.get("principles", [])],
            constraints_checked=[str(c) for c in data.get("constraintsChecked", [])],
            constraints_open=[str(c) for c in data.get("constraintsOpen", [])],
        )


@dataclass
class TransitionResult:
    """Outcome of a workflow transition attempt."""

    ok: bool
    reason: str
    task: TaskModel | None = None
    state: WorkflowState | None = None
    fence_token: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class TrizResult:
    """Outcome of a TRIZ workflow step or matrix lookup."""

    ok: bool
    reason: str
    state: TrizState | None = None
    principles: list[int] = field(default_factory=list)
