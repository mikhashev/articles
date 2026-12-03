"""Hypothesis stateful tests, property tests, and unit tests for workflow governance."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from hypothesis.stateful import (
    Bundle,
    RuleBasedStateMachine,
    initialize,
    invariant,
    precondition,
    rule,
    run_state_machine_as_test,
)

# Ensure repository root is importable regardless of pytest invocation working directory.
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from python.src.arms.guarded_sqlite import GuardedSqliteController
from python.src.arms.lean_ipc import LeanCheckerClient
from python.src.arms.unchecked import UncheckedController
from python.src.models import (
    ACTIVE_WIP_STATUSES,
    TRIZ_MATRIX_V1,
    TRIZ_MATRIX_V1_VERSION,
    PolicyRequest,
    PolicyRule,
    TrizState,
    artifact_hash,
)
from python.src.seeded_bugs import (
    B1ShallowInvalidationController,
    B2PermitFirstPolicyController,
    B3WipReclaimLeakController,
    B4MissingFencingTokenController,
    B5TautologicalEvidenceController,
    sandbox_verify_test_suite,
)

ACTORS = ["alice", "bob", "carol", "dave"]


def _independent_bfs_downstream(edges: list[tuple[str, str]], changed: str) -> list[str]:
    """Independent BFS transitive reachability oracle over (dep, task) edges."""
    adj: dict[str, set[str]] = {}
    for src, dst in edges:
        adj.setdefault(src, set()).add(dst)
    visited: set[str] = set()
    frontier = list(adj.get(changed, set()))
    while frontier:
        cur = frontier.pop()
        if cur != changed and cur not in visited:
            visited.add(cur)
            frontier.extend(adj.get(cur, set()))
    return sorted(visited)


class WorkflowStateMachine(RuleBasedStateMachine):
    """Stateful model-based check of GuardedSqliteController invariants."""

    tasks = Bundle("tasks")

    def __init__(self, controller_cls: type[GuardedSqliteController] = GuardedSqliteController) -> None:
        super().__init__()
        self._controller_cls = controller_cls
        self.ctrl: GuardedSqliteController = controller_cls(wip_limit=2, db_path=":memory:")
        self.created_ids: list[str] = []
        self.edges: list[tuple[str, str]] = []
        self.counter = 0
        self.prev_audit_count = 0

    def teardown(self) -> None:
        self.ctrl.close()

    @initialize()
    def init_state(self) -> None:
        self.prev_audit_count = self.ctrl.get_audit_count()

    @rule(
        target=tasks,
        author=st.sampled_from(ACTORS),
        dep_indices=st.lists(st.integers(min_value=0, max_value=8), max_size=2, unique=True),
    )
    def create_task(self, author: str, dep_indices: list[int]) -> str:
        self.counter += 1
        tid = f"task_{self.counter}"
        deps = [
            self.created_ids[idx]
            for idx in dep_indices
            if idx < len(self.created_ids)
        ]
        res = self.ctrl.step(
            {
                "type": "create",
                "taskId": tid,
                "author": author,
                "hash": artifact_hash(f"init:{tid}"),
                "deps": deps,
            }
        )
        assert res.ok
        self.created_ids.append(tid)
        self.edges.extend((dep, tid) for dep in deps)
        return tid

    @rule(tid=tasks, actor=st.sampled_from(ACTORS), version=st.integers(min_value=1, max_value=10))
    def specify_task(self, tid: str, actor: str, version: int) -> None:
        self.ctrl.step(
            {
                "type": "specify",
                "taskId": tid,
                "actor": actor,
                "hash": artifact_hash(f"spec:{tid}:{version}"),
            }
        )

    @rule(tid=tasks, reviewer=st.sampled_from(ACTORS), use_wrong_hash=st.booleans())
    def approve_spec(self, tid: str, reviewer: str, use_wrong_hash: bool) -> None:
        task = self.ctrl.get_task(tid)
        assert task is not None
        h = "deadbeef00000000" if use_wrong_hash else task.artifact_hash
        res = self.ctrl.step(
            {
                "type": "approve_spec",
                "taskId": tid,
                "reviewer": reviewer,
                "hash": h,
            }
        )
        if reviewer == task.author or use_wrong_hash:
            assert not res.ok

    @rule(tid=tasks, worker=st.sampled_from(ACTORS))
    def claim_task(self, tid: str, worker: str) -> None:
        pre_state = self.ctrl.get_state()
        task = pre_state.get_task(tid)
        assert task is not None
        should_succeed = (
            task.status == "spec_approved"
            and task.owner is None
            and task.spec_approved_hash is not None
            and pre_state.active_wip_count() < pre_state.wip_limit
        )
        res = self.ctrl.step({"type": "claim", "taskId": tid, "worker": worker})
        if should_succeed:
            assert res.ok, f"Valid claim rejected ({res.reason}) on {tid}"
        if pre_state.active_wip_count() >= pre_state.wip_limit:
            assert not res.ok

    @rule(tid=tasks, worker=st.sampled_from(ACTORS), version=st.integers(min_value=1, max_value=10))
    def implement_task(self, tid: str, worker: str, version: int) -> None:
        self.ctrl.step(
            {
                "type": "implement",
                "taskId": tid,
                "worker": worker,
                "hash": artifact_hash(f"impl:{tid}:{worker}:{version}"),
            }
        )

    @rule(tid=tasks, passed=st.booleans(), use_stale_hash=st.booleans())
    def record_test(self, tid: str, passed: bool, use_stale_hash: bool) -> None:
        task = self.ctrl.get_task(tid)
        assert task is not None
        h = "stale00000000000" if use_stale_hash else task.artifact_hash
        res = self.ctrl.step(
            {"type": "record_test", "taskId": tid, "hash": h, "passed": passed}
        )
        if use_stale_hash:
            assert not res.ok

    @rule(tid=tasks, reviewer=st.sampled_from(ACTORS), use_stale_hash=st.booleans())
    def approve_review(self, tid: str, reviewer: str, use_stale_hash: bool) -> None:
        task = self.ctrl.get_task(tid)
        assert task is not None
        h = "stale00000000000" if use_stale_hash else task.artifact_hash
        res = self.ctrl.step(
            {"type": "approve_review", "taskId": tid, "reviewer": reviewer, "hash": h}
        )
        if reviewer == task.author or reviewer == task.owner or use_stale_hash:
            assert not res.ok

    @rule(tid=tasks, actor=st.sampled_from(ACTORS))
    def merge_task(self, tid: str, actor: str) -> None:
        self.ctrl.step({"type": "merge", "taskId": tid, "actor": actor})

    @rule(tid=tasks, actor=st.sampled_from(ACTORS))
    def release_task(self, tid: str, actor: str) -> None:
        self.ctrl.step({"type": "release", "taskId": tid, "actor": actor})

    @rule(tid=tasks)
    def reclaim_task(self, tid: str) -> None:
        self.ctrl.step({"type": "reclaim", "taskId": tid})

    @rule(tid=tasks, actor=st.sampled_from(ACTORS), rev=st.integers(min_value=1, max_value=20))
    def revise_task(self, tid: str, actor: str, rev: int) -> None:
        # Independent BFS oracle over self.edges so buggy ctrl.dag_invalidate cannot mask itself.
        expected_downstream = _independent_bfs_downstream(self.edges, tid)
        res = self.ctrl.step(
            {
                "type": "revise",
                "taskId": tid,
                "actor": actor,
                "newHash": artifact_hash(f"rev:{tid}:{rev}"),
            }
        )
        if res.ok:
            post_state = self.ctrl.get_state()
            for downstream_id in expected_downstream:
                d_task = post_state.get_task(downstream_id)
                assert d_task is not None
                if d_task.status != "cancelled":
                    assert d_task.spec_approved_hash is None
                    assert d_task.test_hash is None
                    assert d_task.review_hash is None
                    assert d_task.reviewers == []

    @rule(tid=tasks, actor=st.sampled_from(ACTORS))
    def cancel_task(self, tid: str, actor: str) -> None:
        self.ctrl.step({"type": "cancel", "taskId": tid, "actor": actor})

    @rule()
    def audit_log_remains_append_only(self) -> None:
        assert not self.ctrl.attempt_audit_tamper("delete")
        assert not self.ctrl.attempt_audit_tamper("update")

    @invariant()
    def check_global_invariants(self) -> None:
        state = self.ctrl.get_state()
        assert state.active_wip_count() <= state.wip_limit

        cur_audit = self.ctrl.get_audit_count()
        assert cur_audit >= self.prev_audit_count
        self.prev_audit_count = cur_audit

        by_id = {t.id: t for t in state.tasks}
        for task in state.tasks:
            assert task.author not in task.reviewers
            if task.owner is not None:
                assert task.owner not in task.reviewers
            if task.status in ACTIVE_WIP_STATUSES:
                assert task.owner is not None
            if task.status in {
                "spec_approved",
                "claimed",
                "implemented",
                "tested",
                "reviewed",
                "merged",
                "released",
            }:
                assert task.spec_approved_hash is not None
            if task.status in {"tested", "reviewed", "merged", "released"}:
                assert task.test_hash == task.artifact_hash
            if task.status in {"reviewed", "merged", "released"}:
                assert task.review_hash == task.artifact_hash
                assert len(task.reviewers) >= 1
            if task.status in {"merged", "released"}:
                for dep_id in task.deps:
                    assert by_id[dep_id].status in {"merged", "released"}


TestGuardedWorkflowStateful = WorkflowStateMachine.TestCase
TestGuardedWorkflowStateful.settings = settings(
    max_examples=40,
    stateful_step_count=25,
    suppress_health_check=[HealthCheck.too_slow],
)


def _assert_dag_invalidation_transitive(
    ctrl: GuardedSqliteController,
    chain_len: int,
    extra_edges: list[tuple[int, int]],
    change_idx: int,
) -> None:
    """Assert ctrl.dag_invalidate matches independent BFS reachability in any generated DAG."""
    nodes = [f"n{i}" for i in range(chain_len)]
    edges: list[tuple[str, str]] = [
        (nodes[i], nodes[i + 1]) for i in range(chain_len - 1)
    ]
    for u_i, v_i in extra_edges:
        if 0 <= u_i < v_i < chain_len:
            edges.append((nodes[u_i], nodes[v_i]))

    start_idx = change_idx % chain_len
    start_node = nodes[start_idx]
    got = set(ctrl.dag_invalidate(edges, start_node))
    expected = set(_independent_bfs_downstream(edges, start_node))
    assert got == expected


def _assert_policy_forbid_precedence(
    ctrl: GuardedSqliteController,
    permits_before: int,
    permits_after: int,
    has_explicit_forbid: bool,
    is_coauthor: bool,
) -> None:
    """Assert explicit forbid and coauthor conflict dominate any permit ordering."""
    rules = [
        PolicyRule(effect="permit", principal="rev_1", action="approve_review")
        for _ in range(permits_before)
    ]
    if has_explicit_forbid:
        rules.append(
            PolicyRule(effect="forbid", principal="rev_1", action="approve_review")
        )
    rules.extend(
        PolicyRule(effect="permit", principal="rev_1", action="approve_review")
        for _ in range(permits_after)
    )
    req = PolicyRequest(
        principal="rev_1",
        action="approve_review",
        author="author_a",
        coauthors=["rev_1"] if is_coauthor else ["co_other"],
    )
    decision = ctrl.eval_policy(rules, req)
    if has_explicit_forbid or is_coauthor:
        assert decision.decision == "deny"
    else:
        assert decision.decision == "allow"


@given(
    chain_len=st.integers(min_value=2, max_value=7),
    extra_edges=st.lists(
        st.tuples(st.integers(min_value=0, max_value=6), st.integers(min_value=0, max_value=6)),
        max_size=6,
    ),
    change_idx=st.integers(min_value=0, max_value=5),
)
@settings(max_examples=80)
def test_hypothesis_dag_invalidation_transitive(
    chain_len: int, extra_edges: list[tuple[int, int]], change_idx: int
) -> None:
    """Property test: dag_invalidate matches exact transitive reachability in any DAG."""
    ctrl = GuardedSqliteController(wip_limit=2, db_path=":memory:")
    try:
        _assert_dag_invalidation_transitive(ctrl, chain_len, extra_edges, change_idx)
    finally:
        ctrl.close()


@given(
    permits_before=st.integers(min_value=1, max_value=4),
    permits_after=st.integers(min_value=0, max_value=3),
    has_explicit_forbid=st.booleans(),
    is_coauthor=st.booleans(),
)
@settings(max_examples=80)
def test_hypothesis_policy_forbid_precedence(
    permits_before: int,
    permits_after: int,
    has_explicit_forbid: bool,
    is_coauthor: bool,
) -> None:
    """Property test: forbid and coauthor conflict always dominate any permit ordering."""
    ctrl = GuardedSqliteController(wip_limit=2, db_path=":memory:")
    try:
        _assert_policy_forbid_precedence(
            ctrl, permits_before, permits_after, has_explicit_forbid, is_coauthor
        )
    finally:
        ctrl.close()


@given(pair=st.sampled_from(sorted(TRIZ_MATRIX_V1.keys())))
@settings(max_examples=30)
def test_hypothesis_triz_workflow_invariants(pair: tuple[int, int]) -> None:
    """Property test: TRIZ stage gating, backward revision, and SHA-256 matrix pinning."""
    ctrl = GuardedSqliteController(wip_limit=2, db_path=":memory:")
    try:
        imp, wor = pair
        state = TrizState()
        for stage in ("intake", "functional", "root_cause"):
            r_app = ctrl.triz_step(state, {"type": "approve_stage", "stage": stage})
            assert r_app.ok and r_app.state is not None
            r_adv = ctrl.triz_step(r_app.state, {"type": "advance"})
            assert r_adv.ok and r_adv.state is not None
            state = r_adv.state

        r_set = ctrl.triz_step(
            state, {"type": "set_contradiction", "improving": imp, "worsening": wor}
        )
        assert r_set.ok and r_set.state is not None
        r_capp = ctrl.triz_step(r_set.state, {"type": "approve_stage", "stage": "contradiction"})
        assert r_capp.ok and r_capp.state is not None
        r_madv = ctrl.triz_step(r_capp.state, {"type": "advance"})
        assert r_madv.ok and r_madv.state is not None
        r_lk = ctrl.triz_step(r_madv.state, {"type": "lookup_matrix"})
        assert r_lk.ok and r_lk.state is not None
        assert r_lk.principles == list(TRIZ_MATRIX_V1[pair])

        # Backward revision at contradiction clears principles and downstream approvals.
        r_rev = ctrl.triz_step(r_lk.state, {"type": "revise_stage", "stage": "contradiction"})
        assert r_rev.ok and r_rev.state is not None
        assert r_rev.state.principles == []
        r_synth = ctrl.triz_step(r_rev.state, {"type": "synthesize_solutions"})
        assert not r_synth.ok
    finally:
        ctrl.close()


def test_arm0_unchecked_exhibits_expected_failures() -> None:
    """Verify Arm 0 reproduces unchecked duplicate claim, WIP overflow, and self-approval."""
    ctrl = UncheckedController(wip_limit=1)
    h1 = artifact_hash("s1")
    ctrl.step({"type": "create", "taskId": "t1", "author": "alice", "hash": h1, "deps": []})
    ctrl.step({"type": "approve_spec", "taskId": "t1", "reviewer": "alice", "hash": h1})
    ctrl.step({"type": "claim", "taskId": "t1", "worker": "w1"})
    ctrl.step({"type": "claim", "taskId": "t1", "worker": "w2"})
    t1 = ctrl.get_task("t1")
    assert t1 is not None and t1.owner == "w2"
    assert "alice" in t1.reviewers

    ctrl.step({"type": "create", "taskId": "t2", "author": "alice", "hash": h1, "deps": []})
    ctrl.step({"type": "claim", "taskId": "t2", "worker": "w3"})
    assert ctrl.get_state().active_wip_count() == 2 > ctrl.wip_limit


def test_arm1_guarded_sqlite_rejects_f1_to_f10_and_audit_tamper() -> None:
    """Verify Arm 1 enforces SQLite triggers, FK checks, CAS, and outbox atomicity."""
    ctrl = GuardedSqliteController(wip_limit=1, db_path=":memory:")
    try:
        h_spec = artifact_hash("spec")
        assert ctrl.step(
            {"type": "create", "taskId": "t1", "author": "alice", "hash": h_spec, "deps": []}
        ).ok
        assert ctrl.step(
            {"type": "specify", "taskId": "t1", "actor": "alice", "hash": h_spec}
        ).ok
        assert not ctrl.step(
            {"type": "approve_spec", "taskId": "t1", "reviewer": "alice", "hash": h_spec}
        ).ok
        assert ctrl.step(
            {"type": "approve_spec", "taskId": "t1", "reviewer": "bob", "hash": h_spec}
        ).ok
        c1 = ctrl.claim_with_lease("t1", "w1")
        assert c1.ok and c1.fence_token == 1
        assert not ctrl.claim_with_lease("t1", "w2").ok
        assert not ctrl.attempt_audit_tamper("delete")
        assert not ctrl.attempt_audit_tamper("update")
        assert not ctrl.triz_lookup("v2-tampered", 9, 39).ok
    finally:
        ctrl.close()


def _run_naive_shallow_unit_tests(ctrl: GuardedSqliteController) -> None:
    """Shallow unit suite representing typical developer tests that miss B1-B5."""
    # Shallow 1-hop DAG check (passes on B1).
    assert ctrl.dag_invalidate([["a", "b"]], "a") == ["b"]

    # Single-rule policy check (passes on B2).
    allow_dec = ctrl.eval_policy(
        [PolicyRule(effect="permit", principal="bob", action="approve_review")],
        PolicyRequest(principal="bob", action="approve_review", author="alice"),
    )
    assert allow_dec.decision == "allow"

    # Single claim -> reclaim -> claim with wip_limit=2 (passes on B3).
    h = artifact_hash("unit")
    ctrl.step({"type": "create", "taskId": "u1", "author": "alice", "hash": h, "deps": []})
    ctrl.step({"type": "specify", "taskId": "u1", "actor": "alice", "hash": h})
    ctrl.step({"type": "approve_spec", "taskId": "u1", "reviewer": "bob", "hash": h})
    c1 = ctrl.claim_with_lease("u1", "w1")
    assert c1.ok
    assert ctrl.reclaim_with_lease("u1").ok
    c2 = ctrl.claim_with_lease("u1", "w2")
    assert c2.ok

    # Sequential implement -> test -> review -> merge (passes on B4 and B5).
    h2 = artifact_hash("unit_impl")
    assert ctrl.step({"type": "implement", "taskId": "u1", "worker": "w2", "hash": h2}).ok
    assert ctrl.step({"type": "record_test", "taskId": "u1", "hash": h2, "passed": True}).ok
    assert ctrl.step({"type": "approve_review", "taskId": "u1", "reviewer": "carol", "hash": h2}).ok
    assert ctrl.merge_with_lease("u1", "w2", expected_fence_token=c2.fence_token).ok


@pytest.mark.parametrize(
    "bug_cls",
    [
        B1ShallowInvalidationController,
        B2PermitFirstPolicyController,
        B3WipReclaimLeakController,
        B4MissingFencingTokenController,
        B5TautologicalEvidenceController,
    ],
)
def test_naive_unit_tests_pass_on_all_five_seeded_bugs(
    bug_cls: type[GuardedSqliteController],
) -> None:
    """Demonstrate that shallow sequential unit tests miss all 5 seeded bugs B1-B5."""
    ctrl = bug_cls(wip_limit=2, db_path=":memory:")
    try:
        _run_naive_shallow_unit_tests(ctrl)
    finally:
        ctrl.close()


class LifecycleStateMachine(RuleBasedStateMachine):
    """Preconditioned stateful machine exploring valid workflow lifecycles & lease reclaims."""

    def __init__(
        self,
        controller_cls: type[GuardedSqliteController] = GuardedSqliteController,
        wip_limit: int = 2,
    ) -> None:
        super().__init__()
        self.ctrl: GuardedSqliteController = controller_cls(wip_limit=wip_limit, db_path=":memory:")
        self.counter = 0

    def teardown(self) -> None:
        self.ctrl.close()

    def _tasks_in(self, *statuses: str) -> list[Any]:
        return [t for t in self.ctrl.get_state().tasks if t.status in statuses]

    @rule(author=st.sampled_from(ACTORS), rev_idx=st.integers(min_value=0, max_value=2))
    def create_and_approve_spec(self, author: str, rev_idx: int) -> None:
        self.counter += 1
        tid = f"lc_{self.counter}"
        h = artifact_hash(f"lc:{tid}")
        assert self.ctrl.step({"type": "create", "taskId": tid, "author": author, "hash": h, "deps": []}).ok
        assert self.ctrl.step({"type": "specify", "taskId": tid, "actor": author, "hash": h}).ok
        reviewer = [a for a in ACTORS if a != author][rev_idx % 3]
        assert self.ctrl.step({"type": "approve_spec", "taskId": tid, "reviewer": reviewer, "hash": h}).ok

    @precondition(lambda self: bool(self._tasks_in("spec_approved")))
    @rule(idx=st.integers(min_value=0, max_value=10), worker=st.sampled_from(ACTORS))
    def claim_ready_task(self, idx: int, worker: str) -> None:
        state = self.ctrl.get_state()
        ready = [t for t in state.tasks if t.status == "spec_approved"]
        task = ready[idx % len(ready)]
        should_succeed = state.active_wip_count() < state.wip_limit
        res = self.ctrl.step({"type": "claim", "taskId": task.id, "worker": worker})
        assert res.ok == should_succeed, f"claim mismatch on {task.id}: ok={res.ok}, reason={res.reason}"

    @precondition(lambda self: bool(self._tasks_in(*ACTIVE_WIP_STATUSES)))
    @rule(idx=st.integers(min_value=0, max_value=10))
    def reclaim_active_task(self, idx: int) -> None:
        active = self._tasks_in(*ACTIVE_WIP_STATUSES)
        task = active[idx % len(active)]
        assert self.ctrl.step({"type": "reclaim", "taskId": task.id}).ok

    @precondition(lambda self: bool(self._tasks_in("claimed")))
    @rule(idx=st.integers(min_value=0, max_value=10), ver=st.integers(min_value=1, max_value=20))
    def implement_claimed_task(self, idx: int, ver: int) -> None:
        claimed = self._tasks_in("claimed")
        task = claimed[idx % len(claimed)]
        assert task.owner is not None
        h = artifact_hash(f"lc_impl:{task.id}:{ver}")
        assert self.ctrl.step({"type": "implement", "taskId": task.id, "worker": task.owner, "hash": h}).ok

    @precondition(lambda self: bool(self._tasks_in("implemented")))
    @rule(idx=st.integers(min_value=0, max_value=10))
    def test_implemented_task(self, idx: int) -> None:
        impls = self._tasks_in("implemented")
        task = impls[idx % len(impls)]
        assert self.ctrl.step({"type": "record_test", "taskId": task.id, "hash": task.artifact_hash, "passed": True}).ok

    @precondition(lambda self: bool(self._tasks_in("tested")))
    @rule(idx=st.integers(min_value=0, max_value=10))
    def review_tested_task(self, idx: int) -> None:
        tested = self._tasks_in("tested")
        task = tested[idx % len(tested)]
        reviewer = next(a for a in ACTORS if a != task.author and a != task.owner)
        assert self.ctrl.step({"type": "approve_review", "taskId": task.id, "reviewer": reviewer, "hash": task.artifact_hash}).ok

    @precondition(lambda self: bool(self._tasks_in("reviewed")))
    @rule(idx=st.integers(min_value=0, max_value=10), actor=st.sampled_from(ACTORS))
    def merge_reviewed_task(self, idx: int, actor: str) -> None:
        reviewed = self._tasks_in("reviewed")
        task = reviewed[idx % len(reviewed)]
        assert self.ctrl.step({"type": "merge", "taskId": task.id, "actor": actor}).ok

    @invariant()
    def wip_invariant(self) -> None:
        state = self.ctrl.get_state()
        assert state.active_wip_count() <= state.wip_limit


def hypothesis_falsifies_bug(controller_cls: type[GuardedSqliteController]) -> bool:
    """Run deterministic Hypothesis property + stateful checks; return True iff falsified."""
    dag_settings = settings(
        max_examples=80,
        database=None,
        derandomize=True,
        suppress_health_check=[HealthCheck.too_slow],
    )

    @given(
        chain_len=st.integers(min_value=2, max_value=7),
        extra_edges=st.lists(
            st.tuples(st.integers(min_value=0, max_value=6), st.integers(min_value=0, max_value=6)),
            max_size=6,
        ),
        change_idx=st.integers(min_value=0, max_value=5),
    )
    @dag_settings
    def _prop_dag(chain_len: int, extra_edges: list[tuple[int, int]], change_idx: int) -> None:
        ctrl = controller_cls(wip_limit=2, db_path=":memory:")
        try:
            _assert_dag_invalidation_transitive(ctrl, chain_len, extra_edges, change_idx)
        finally:
            ctrl.close()

    @given(
        permits_before=st.integers(min_value=1, max_value=4),
        permits_after=st.integers(min_value=0, max_value=3),
        has_explicit_forbid=st.booleans(),
        is_coauthor=st.booleans(),
    )
    @dag_settings
    def _prop_policy(
        permits_before: int,
        permits_after: int,
        has_explicit_forbid: bool,
        is_coauthor: bool,
    ) -> None:
        ctrl = controller_cls(wip_limit=2, db_path=":memory:")
        try:
            _assert_policy_forbid_precedence(
                ctrl, permits_before, permits_after, has_explicit_forbid, is_coauthor
            )
        finally:
            ctrl.close()

    class _TargetMachine(WorkflowStateMachine):
        def __init__(self) -> None:
            super().__init__(controller_cls=controller_cls)

    class _TargetLifecycleMachine(LifecycleStateMachine):
        def __init__(self) -> None:
            super().__init__(controller_cls=controller_cls, wip_limit=2)

    stateful_settings = settings(
        max_examples=80,
        stateful_step_count=25,
        database=None,
        derandomize=True,
        suppress_health_check=[HealthCheck.too_slow],
    )

    try:
        _prop_dag()
        _prop_policy()
        run_state_machine_as_test(_TargetMachine, settings=stateful_settings)
        run_state_machine_as_test(_TargetLifecycleMachine, settings=stateful_settings)
    except AssertionError:
        return True
    return False


def hypothesis_falsifies_b1() -> bool:
    """Return True if deterministic Hypothesis falsifies B1 (shallow 1-hop invalidation)."""
    return hypothesis_falsifies_bug(B1ShallowInvalidationController)


def hypothesis_falsifies_b2() -> bool:
    """Return True if deterministic Hypothesis falsifies B2 (permit-first policy eval)."""
    return hypothesis_falsifies_bug(B2PermitFirstPolicyController)


def hypothesis_falsifies_b3() -> bool:
    """Return True if deterministic Hypothesis falsifies B3 (WIP reclaim leak)."""
    return hypothesis_falsifies_bug(B3WipReclaimLeakController)


def hypothesis_falsifies_b4() -> bool:
    """Return True if deterministic sequential Hypothesis falsifies B4 (missing fence CAS)."""
    return hypothesis_falsifies_bug(B4MissingFencingTokenController)


def hypothesis_falsifies_b5() -> bool:
    """Return True if deterministic Hypothesis falsifies B5 (out-of-TCB tautological evidence)."""
    return hypothesis_falsifies_bug(B5TautologicalEvidenceController)


HYPOTHESIS_FALSIFIER_BY_BUG: dict[str, Any] = {
    "B1_shallow_1hop_invalidation": hypothesis_falsifies_b1,
    "B2_permit_first_eval": hypothesis_falsifies_b2,
    "B3_wip_reclaim_leak": hypothesis_falsifies_b3,
    "B4_missing_fencing_token": hypothesis_falsifies_b4,
    "B5_tautological_evidence_trust": hypothesis_falsifies_b5,
}


def test_hypothesis_catches_b1_b2_b3_but_misses_b4_and_b5() -> None:
    """Verify real Hypothesis runners catch B1/B2/B3 while sequential B4 and out-of-TCB B5 escape."""
    assert hypothesis_falsifies_b1()
    assert hypothesis_falsifies_b2()
    assert hypothesis_falsifies_b3()
    assert not hypothesis_falsifies_b4()
    assert not hypothesis_falsifies_b5()

    # B5 escapes formal checks and is only caught by out-of-TCB AST/sandbox verifier.
    ok_taut, reason_taut = sandbox_verify_test_suite("def test_noop():\n    assert True\n")
    assert not ok_taut and "tautological" in reason_taut
    ok_real, _ = sandbox_verify_test_suite("def test_add():\n    assert (1 + 1) == 2\n")
    assert ok_real


def test_fault_suite_smoke_arm0_vs_arm1() -> None:
    """Verify all 12 fault classes execute cleanly and separate Arm 0, Arm 1, and Out-of-TCB."""
    from python.src.fault_suite import run_fault_suite_for_arm

    arm0 = run_fault_suite_for_arm(
        "Arm 0 (Unchecked)",
        lambda wip_limit=2, db_path=":memory:": UncheckedController(wip_limit=wip_limit),
        trials=5,
    )
    arm1 = run_fault_suite_for_arm(
        "Arm 1 (Guarded SQLite)",
        lambda wip_limit=2, db_path=":memory:": GuardedSqliteController(
            wip_limit=wip_limit, db_path=db_path
        ),
        trials=5,
    )
    assert len(arm0) == 12 and len(arm1) == 12
    for r0, r1 in zip(arm0, arm1):
        if r1.domain == "Out-of-TCB":
            assert r0.violations == 5 and r1.violations == 5
        else:
            assert r0.violations == 5, f"Expected Arm 0 to violate {r0.fault_id}"
            assert r1.violations == 0, f"Expected Arm 1 to catch {r1.fault_id}"


@pytest.mark.skipif(
    not LeanCheckerClient().is_available(),
    reason="Lean workflow-checker binary not built yet",
)
def test_lean_checker_ipc_smoke() -> None:
    """Smoke-test persistent JSON-RPC communication with the compiled Lean binary."""
    with LeanCheckerClient() as client:
        pong = client.ping()
        assert pong.get("ok") is True
        triz = client.triz_lookup(TRIZ_MATRIX_V1_VERSION, 9, 39)
        assert triz.get("ok") is True
        assert len(triz.get("principles", [])) > 0
        oneshot = client.run_oneshot_cli({"cmd": "ping"})
        assert oneshot.get("ok") is True


@pytest.mark.skipif(
    not LeanCheckerClient().is_available(),
    reason="Lean workflow-checker binary not built yet",
)
def test_lean_arms_locked_vs_unlocked_and_all_commands() -> None:
    """Verify Arm 2A-Locked blocks F1-F10 while Arm 2A-Unlocked fails F7 TOCTOU."""
    from python.src.arms.lean_ipc import Arm2ALockedController, Arm2AUnlockedController
    from python.src.fault_suite import run_fault_suite_for_arm

    with LeanCheckerClient() as client:
        locked = run_fault_suite_for_arm(
            "Arm 2A-Locked (Lean + SQLite Lock)",
            lambda wip_limit=2, db_path=":memory:": Arm2ALockedController(
                client=client, wip_limit=wip_limit, db_path=db_path
            ),
            trials=5,
        )
        unlocked = run_fault_suite_for_arm(
            "Arm 2A-Unlocked (TOCTOU Anti-Pattern)",
            lambda wip_limit=2, db_path=":memory:": Arm2AUnlockedController(
                client=client, wip_limit=wip_limit, db_path=db_path, ipc_yield_s=0.001
            ),
            trials=5,
            fault_ids=["F7_zombie_lease_toctou"],
        )

    for res in locked:
        if res.domain == "Out-of-TCB":
            assert res.violations == 5, f"Expected Out-of-TCB {res.fault_id} to pass"
        else:
            assert res.violations == 0, f"Expected Arm 2A-Locked to catch {res.fault_id}"
    assert unlocked[0].violations == 5


@pytest.mark.skipif(
    not LeanCheckerClient().is_available(),
    reason="Lean workflow-checker binary not built yet",
)
def test_lean_differential_alignment_sample() -> None:
    """Verify Arm 1 matches compiled Lean across random steps while B1/B2/B3 diverge."""
    from python.experiments.run_all import _run_differential_fuzzing

    with LeanCheckerClient() as client:
        diff = _run_differential_fuzzing(None, client, total_steps=400)

    arm1 = diff["controllers"]["Arm 1 (Guarded SQLite)"]
    assert arm1["mismatches"] == 0, f"Unexpected Arm 1 mismatch: {arm1}"
    assert diff["controllers"]["B1_shallow_1hop_invalidation"]["mismatches"] > 0
    assert diff["controllers"]["B2_permit_first_eval"]["mismatches"] > 0
    assert diff["controllers"]["B3_wip_reclaim_leak"]["mismatches"] > 0
