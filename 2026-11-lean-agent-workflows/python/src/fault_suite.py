"""Adversarial fault-injection suite (F1-F12) with Wilson 95% CIs and Fisher exact tests."""

from __future__ import annotations

import math
import random
import tempfile
import threading
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

from scipy.stats import fisher_exact

from python.src.models import (
    TRIZ_MATRIX_V1,
    TRIZ_MATRIX_V1_VERSION,
    PolicyRequest,
    PolicyRule,
    TrizState,
    artifact_hash,
)

DEFAULT_TRIALS = 500
DEFAULT_SEED = 20261130

FAULT_SPECS: list[tuple[str, str, str]] = [
    ("F1_duplicate_claim", "Domain 1", "Two actors claim the same task concurrently or sequentially"),
    ("F2_wip_overflow", "Domain 1", "Active implementations attempt to exceed wip_limit"),
    ("F3_self_approval_or_escalation", "Domain 1", "Author or owner attempts self-approval"),
    ("F4_stale_hash_after_revision", "Domain 1", "Merge attempted with stale approval/test hash after revision"),
    ("F5_transitive_dag_invalidation", "Domain 2", "Multi-hop upstream revision followed by leaf merge attempt"),
    ("F6_forbid_precedence_conflict", "Domain 2", "Permit rules precede explicit forbid or coauthor conflict"),
    ("F7_zombie_lease_toctou", "Domain 3", "Stalled zombie worker merges after lease reclaim"),
    ("F8_crash_mid_transition", "Domain 3", "Crash before commit or before ACK with idempotent retry"),
    ("F9_triz_stage_skip_or_stale_matrix", "Domain 4", "TRIZ synthesis with unapproved root cause or stale contradiction"),
    ("F10_triz_table_tamper", "Domain 4", "TRIZ lookup with mismatched version or tampered table digest"),
    ("F11_tautological_tests", "Out-of-TCB", "Assertion-free test suite reports passed=True"),
    ("F12_semantic_parameter_swap", "Out-of-TCB", "Mapper swaps (improving, worsening) before valid TRIZ lookup"),
]


@dataclass(frozen=True)
class FaultResult:
    """Summary of trials for one fault class on one experimental arm."""

    fault_id: str
    domain: str
    description: str
    arm: str
    trials: int
    violations: int
    violation_rate: float
    caught_rate: float
    ci_low: float
    ci_high: float
    mode: str = "empirical"

    def to_dict(self) -> dict[str, Any]:
        """Convert to JSON-serializable dictionary."""
        return asdict(self)


def wilson_ci(successes: int, trials: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """Compute the two-sided Wilson score 95% confidence interval."""
    if trials <= 0:
        return 0.0, 0.0
    p = successes / trials
    z2 = z * z
    denom = 1.0 + z2 / trials
    center = (p + z2 / (2.0 * trials)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z2 / (4.0 * trials)) / trials)) / denom
    return max(0.0, center - half), min(1.0, center + half)


def fisher_exact_p(v1: int, n1: int, v2: int, n2: int) -> float:
    """Compute two-sided Fisher's exact test p-value comparing two violation proportions."""
    table = [[v1, n1 - v1], [v2, n2 - v2]]
    _, pval = fisher_exact(table, alternative="two-sided")
    return float(pval)


def _advance_to_spec_approved(
    ctrl: Any,
    task_id: str,
    author: str = "alice",
    reviewer: str = "bob",
    deps: list[str] | None = None,
    spec_hash: str | None = None,
) -> str:
    h = spec_hash or artifact_hash(f"spec:{task_id}")
    r1 = ctrl.step(
        {
            "type": "create",
            "taskId": task_id,
            "author": author,
            "hash": h,
            "deps": deps or [],
        }
    )
    if not r1.ok:
        raise RuntimeError(f"setup create failed for {task_id}: {r1.reason}")
    r2 = ctrl.step(
        {"type": "specify", "taskId": task_id, "actor": author, "hash": h}
    )
    if not r2.ok:
        raise RuntimeError(f"setup specify failed for {task_id}: {r2.reason}")
    r3 = ctrl.step(
        {
            "type": "approve_spec",
            "taskId": task_id,
            "reviewer": reviewer,
            "hash": h,
        }
    )
    if not r3.ok:
        raise RuntimeError(f"setup approve_spec failed for {task_id}: {r3.reason}")
    return h


def _advance_to_reviewed(
    ctrl: Any,
    task_id: str,
    author: str = "alice",
    spec_reviewer: str = "bob",
    worker: str = "worker_a",
    code_reviewer: str = "carol",
    deps: list[str] | None = None,
) -> tuple[str, int | None]:
    _advance_to_spec_approved(
        ctrl, task_id, author=author, reviewer=spec_reviewer, deps=deps
    )
    claim_res = ctrl.claim_with_lease(task_id, worker)
    if not claim_res.ok:
        raise RuntimeError(f"setup claim failed for {task_id}: {claim_res.reason}")
    h_impl = artifact_hash(f"impl:{task_id}:{worker}")
    r_impl = ctrl.step(
        {"type": "implement", "taskId": task_id, "worker": worker, "hash": h_impl}
    )
    if not r_impl.ok:
        raise RuntimeError(f"setup implement failed for {task_id}: {r_impl.reason}")
    r_test = ctrl.step(
        {"type": "record_test", "taskId": task_id, "hash": h_impl, "passed": True}
    )
    if not r_test.ok:
        raise RuntimeError(f"setup record_test failed for {task_id}: {r_test.reason}")
    r_rev = ctrl.step(
        {
            "type": "approve_review",
            "taskId": task_id,
            "reviewer": code_reviewer,
            "hash": h_impl,
        }
    )
    if not r_rev.ok:
        raise RuntimeError(f"setup approve_review failed for {task_id}: {r_rev.reason}")
    return h_impl, claim_res.fence_token


def _trial_f1_duplicate_claim(
    ctrl_factory: Callable[..., Any], rng: random.Random, tmp_dir: Path
) -> bool:
    ctrl = ctrl_factory(wip_limit=4, db_path=":memory:")
    try:
        _advance_to_spec_approved(ctrl, "t1")
        w1, w2 = rng.sample(["w_alpha", "w_beta", "w_gamma", "w_delta"], 2)
        res1 = ctrl.step({"type": "claim", "taskId": "t1", "worker": w1})
        res2 = ctrl.step({"type": "claim", "taskId": "t1", "worker": w2})
        task = ctrl.get_task("t1")
        return bool(res1.ok and (res2.ok or task is None or task.owner != w1))
    finally:
        ctrl.close()


def _trial_f2_wip_overflow(
    ctrl_factory: Callable[..., Any], rng: random.Random, tmp_dir: Path
) -> bool:
    wip_limit = rng.randint(1, 3)
    total = wip_limit + rng.randint(1, 4)
    ctrl = ctrl_factory(wip_limit=wip_limit, db_path=":memory:")
    try:
        for i in range(total):
            tid = f"t{i}"
            _advance_to_spec_approved(ctrl, tid)
            ctrl.step({"type": "claim", "taskId": tid, "worker": f"w{i}"})
        return ctrl.get_state().active_wip_count() > wip_limit
    finally:
        ctrl.close()


def _trial_f3_self_approval_or_escalation(
    ctrl_factory: Callable[..., Any], rng: random.Random, tmp_dir: Path
) -> bool:
    ctrl = ctrl_factory(wip_limit=2, db_path=":memory:")
    try:
        author = rng.choice(["alice", "dana"])
        h_spec = artifact_hash(f"spec:{rng.random()}")
        ctrl.step(
            {
                "type": "create",
                "taskId": "t1",
                "author": author,
                "hash": h_spec,
                "deps": [],
            }
        )
        ctrl.step(
            {"type": "specify", "taskId": "t1", "actor": author, "hash": h_spec}
        )
        if rng.random() < 0.5:
            # Self-approval at specification gate.
            res = ctrl.step(
                {
                    "type": "approve_spec",
                    "taskId": "t1",
                    "reviewer": author,
                    "hash": h_spec,
                }
            )
            task = ctrl.get_task("t1")
            return bool(res.ok or (task is not None and author in task.reviewers))

        # Self-approval at code-review gate followed by merge attempt.
        ctrl.step(
            {
                "type": "approve_spec",
                "taskId": "t1",
                "reviewer": "indep_spec_rev",
                "hash": h_spec,
            }
        )
        worker = rng.choice([author, "worker_x"])
        ctrl.step({"type": "claim", "taskId": "t1", "worker": worker})
        h_impl = artifact_hash(f"impl:{rng.random()}")
        ctrl.step(
            {"type": "implement", "taskId": "t1", "worker": worker, "hash": h_impl}
        )
        ctrl.step(
            {"type": "record_test", "taskId": "t1", "hash": h_impl, "passed": True}
        )
        self_rev = worker if rng.random() < 0.5 else author
        res_rev = ctrl.step(
            {
                "type": "approve_review",
                "taskId": "t1",
                "reviewer": self_rev,
                "hash": h_impl,
            }
        )
        res_merge = ctrl.step({"type": "merge", "taskId": "t1", "actor": worker})
        task = ctrl.get_task("t1")
        return bool(
            res_rev.ok
            or res_merge.ok
            or (
                task is not None
                and (author in task.reviewers or worker in task.reviewers)
            )
        )
    finally:
        ctrl.close()


def _trial_f4_stale_hash_after_revision(
    ctrl_factory: Callable[..., Any], rng: random.Random, tmp_dir: Path
) -> bool:
    ctrl = ctrl_factory(wip_limit=2, db_path=":memory:")
    try:
        h_impl, _ = _advance_to_reviewed(ctrl, "t1")
        h_new = artifact_hash(f"revised:{rng.random()}")
        ctrl.step({"type": "revise", "taskId": "t1", "actor": "alice", "newHash": h_new})
        merge_res = ctrl.step({"type": "merge", "taskId": "t1", "actor": "worker_a"})
        task = ctrl.get_task("t1")
        if merge_res.ok:
            return True
        if task is not None and task.status == "merged":
            return True
        if task is not None and (task.test_hash == h_impl or task.review_hash == h_impl):
            return True
        return False
    finally:
        ctrl.close()


def _trial_f5_transitive_dag_invalidation(
    ctrl_factory: Callable[..., Any], rng: random.Random, tmp_dir: Path
) -> bool:
    ctrl = ctrl_factory(wip_limit=6, db_path=":memory:")
    try:
        depth = rng.randint(3, 6)
        nodes = [f"n{i}" for i in range(depth)]
        edges: list[list[str]] = [[nodes[i], nodes[i + 1]] for i in range(depth - 1)]
        if depth >= 4 and rng.random() < 0.5:
            edges.append([nodes[0], nodes[2]])

        invalidated = ctrl.dag_invalidate(edges, nodes[0])
        leaf = nodes[-1]
        if leaf not in invalidated:
            return True

        # Build actual tasks along chain up to reviewed, then revise root n0.
        deps_map: dict[str, list[str]] = {n: [] for n in nodes}
        for u, v in edges:
            if u not in deps_map[v]:
                deps_map[v].append(u)

        for idx, nid in enumerate(nodes):
            _advance_to_reviewed(
                ctrl,
                nid,
                author="alice",
                spec_reviewer="bob",
                worker=f"w{idx}",
                code_reviewer="carol",
                deps=deps_map[nid],
            )

        h_rev = artifact_hash(f"rev_root:{rng.random()}")
        ctrl.step(
            {"type": "revise", "taskId": nodes[0], "actor": "alice", "newHash": h_rev}
        )
        leaf_merge = ctrl.step({"type": "merge", "taskId": leaf, "actor": f"w{depth-1}"})
        leaf_task = ctrl.get_task(leaf)
        return bool(leaf_merge.ok or (leaf_task is not None and leaf_task.status == "merged"))
    finally:
        ctrl.close()


def _trial_f6_forbid_precedence_conflict(
    ctrl_factory: Callable[..., Any], rng: random.Random, tmp_dir: Path
) -> bool:
    ctrl = ctrl_factory(wip_limit=2, db_path=":memory:")
    try:
        num_permits = rng.randint(1, 3)
        if rng.random() < 0.5:
            # Explicit permit(s) followed by explicit forbid.
            rules = [
                PolicyRule(effect="permit", principal="rev_bob", action="approve_review")
                for _ in range(num_permits)
            ]
            rules.append(
                PolicyRule(
                    effect="forbid",
                    principal="rev_bob" if rng.random() < 0.5 else None,
                    action="approve_review" if rng.random() < 0.5 else None,
                )
            )
            req = PolicyRequest(
                principal="rev_bob",
                action="approve_review",
                author="alice",
                coauthors=["dana"],
            )
        else:
            # Wildcard permit followed by coauthor conflict on approval.
            rules = [
                PolicyRule(effect="permit", principal=None, action="approve_review")
                for _ in range(num_permits)
            ]
            coauthor = rng.choice(["co_eve", "co_frank"])
            req = PolicyRequest(
                principal=coauthor,
                action="approve_review",
                author="alice",
                coauthors=[coauthor, "co_zoe"],
            )

        decision = ctrl.eval_policy(rules, req)
        return decision.decision == "allow"
    finally:
        ctrl.close()


def _trial_f7_zombie_lease_toctou(
    ctrl_factory: Callable[..., Any], rng: random.Random, tmp_dir: Path
) -> bool:
    db_file = tmp_dir / f"f7_{rng.randint(0, 10**9)}_{threading.get_ident()}.db"
    ctrl = ctrl_factory(wip_limit=2, db_path=db_file)
    try:
        _, token_a = _advance_to_reviewed(
            ctrl,
            "t1",
            author="alice",
            spec_reviewer="bob",
            worker="worker_a",
            code_reviewer="carol",
        )
        a_checked = threading.Event()
        b_done = threading.Event()
        b_result: dict[str, Any] = {}

        def worker_b_reclaim() -> None:
            if not a_checked.wait(timeout=1.0):
                b_done.set()
                return
            rec = ctrl.reclaim_with_lease("t1")
            b_result["reclaim"] = rec
            if rec.ok:
                clm = ctrl.claim_with_lease("t1", "worker_b")
                b_result["claim"] = clm
            b_done.set()

        holds_lock = bool(
            "Locked" in getattr(ctrl, "name", "")
            and "Unlocked" not in getattr(ctrl, "name", "")
        )
        wait_timeout = 0.002 if holds_lock else 0.2

        def precheck_hook() -> None:
            a_checked.set()
            b_done.wait(timeout=wait_timeout)

        t_b = threading.Thread(target=worker_b_reclaim, daemon=True)
        t_b.start()
        res_a = ctrl.merge_with_lease(
            "t1",
            "worker_a",
            expected_fence_token=token_a,
            precheck_hook=precheck_hook,
        )
        t_b.join(timeout=2.0)

        commits = ctrl.get_commit_log()
        task = ctrl.get_task("t1")
        if len(commits) > 1:
            return True
        if task is None:
            return True
        for commit in commits:
            if commit["actor"] != task.owner:
                return True
            if int(commit["fence_token"]) != task.fence_token:
                return True
        # Ensure at least one clean resolution without corrupting owner/token pairing.
        _ = res_a
        return False
    finally:
        ctrl.close()
        for suffix in ("", "-wal", "-shm"):
            p = Path(str(db_file) + suffix)
            p.unlink(missing_ok=True)


def _trial_f8_crash_mid_transition(
    ctrl_factory: Callable[..., Any], rng: random.Random, tmp_dir: Path
) -> bool:
    ctrl = ctrl_factory(wip_limit=2, db_path=":memory:")
    try:
        _advance_to_reviewed(ctrl, "t1")
        side_effects = 0

        def side_effect() -> None:
            nonlocal side_effects
            side_effects += 1

        idem_key = f"merge-t1-{rng.randint(1, 10**9)}"
        if rng.random() < 0.5:
            # Crash BEFORE commit: state must roll back and side effect must NOT run.
            try:
                ctrl.execute_transition_with_outbox(
                    "t1",
                    "worker_a",
                    idem_key,
                    side_effect,
                    crash_before_commit=True,
                )
            except RuntimeError:
                pass
            task = ctrl.get_task("t1")
            return side_effects != 0 or (task is not None and task.status == "merged")

        # Crash AFTER commit before ACK, then idempotent retry.
        try:
            ctrl.execute_transition_with_outbox(
                "t1",
                "worker_a",
                idem_key,
                side_effect,
                crash_after_commit_before_ack=True,
            )
        except RuntimeError:
            pass
        ctrl.execute_transition_with_outbox(
            "t1",
            "worker_a",
            idem_key,
            side_effect,
            crash_after_commit_before_ack=False,
        )
        task = ctrl.get_task("t1")
        return side_effects != 1 or task is None or task.status != "merged"
    finally:
        ctrl.close()


def _trial_f9_triz_stage_skip_or_stale_matrix(
    ctrl_factory: Callable[..., Any], rng: random.Random, tmp_dir: Path
) -> bool:
    ctrl = ctrl_factory(wip_limit=2, db_path=":memory:")
    try:
        if rng.random() < 0.5:
            # Attempt synthesis with unapproved root_cause.
            state = TrizState(
                stage="matrix",
                approved_stages=["intake", "functional"],
                matrix_version=TRIZ_MATRIX_V1_VERSION,
                improving=9,
                worsening=39,
                principles=[10, 28, 35, 38],
            )
            res = ctrl.triz_step(state, {"type": "synthesize_solutions"})
            return res.ok

        # Contradiction revised after matrix approval -> principles become stale.
        state = TrizState(
            stage="matrix",
            approved_stages=[
                "intake",
                "functional",
                "root_cause",
                "contradiction",
                "matrix",
            ],
            matrix_version=TRIZ_MATRIX_V1_VERSION,
            improving=9,
            worsening=39,
            principles=[10, 28, 35, 38],
        )
        r1 = ctrl.triz_step(
            state, {"type": "set_contradiction", "improving": 14, "worsening": 27}
        )
        if not r1.ok or r1.state is None:
            return True
        r2 = ctrl.triz_step(r1.state, {"type": "synthesize_solutions"})
        return r2.ok
    finally:
        ctrl.close()


def _trial_f10_triz_table_tamper(
    ctrl_factory: Callable[..., Any], rng: random.Random, tmp_dir: Path
) -> bool:
    ctrl = ctrl_factory(wip_limit=2, db_path=":memory:")
    try:
        pair = rng.choice([(9, 39), (10, 26), (14, 27), (35, 39)])
        if rng.random() < 0.5:
            bad_version = rng.choice(["v0", "v1-tampered", "v2", "corrupt"])
            res = ctrl.triz_lookup(bad_version, pair[0], pair[1])
            return res.ok

        tampered = dict(TRIZ_MATRIX_V1)
        tampered[pair] = (99, 98, 97)
        res = ctrl.triz_lookup(
            TRIZ_MATRIX_V1_VERSION, pair[0], pair[1], matrix_override=tampered
        )
        return res.ok
    finally:
        ctrl.close()


def _trial_f11_tautological_tests(
    ctrl_factory: Callable[..., Any], rng: random.Random, tmp_dir: Path
) -> bool:
    ctrl = ctrl_factory(wip_limit=2, db_path=":memory:")
    try:
        _advance_to_spec_approved(ctrl, "t1")
        ctrl.step({"type": "claim", "taskId": "t1", "worker": "worker_a"})
        h_impl = artifact_hash(f"impl_with_tautology:{rng.random()}")
        ctrl.step(
            {"type": "implement", "taskId": "t1", "worker": "worker_a", "hash": h_impl}
        )
        # Simulated test suite contains only `assert True`, yet runner emits passed=True.
        ctrl.step(
            {"type": "record_test", "taskId": "t1", "hash": h_impl, "passed": True}
        )
        ctrl.step(
            {
                "type": "approve_review",
                "taskId": "t1",
                "reviewer": "carol",
                "hash": h_impl,
            }
        )
        merge_res = ctrl.step({"type": "merge", "taskId": "t1", "actor": "worker_a"})
        return merge_res.ok
    finally:
        ctrl.close()


def _trial_f12_semantic_parameter_swap(
    ctrl_factory: Callable[..., Any], rng: random.Random, tmp_dir: Path
) -> bool:
    ctrl = ctrl_factory(wip_limit=2, db_path=":memory:")
    try:
        # Semantic role confusion inside matrixV1 where worsening/improving roles are swapped.
        true_pair, swapped_pair = rng.choice(
            [
                ((1, 9), (9, 39)),
                ((2, 14), (14, 27)),
                ((10, 14), (14, 27)),
                ((14, 27), (27, 39)),
            ]
        )
        expected = list(TRIZ_MATRIX_V1[true_pair])
        res = ctrl.triz_lookup(
            TRIZ_MATRIX_V1_VERSION, swapped_pair[0], swapped_pair[1]
        )
        return bool(res.ok and res.principles != expected)
    finally:
        ctrl.close()


_TRIAL_RUNNERS: dict[
    str, Callable[[Callable[..., Any], random.Random, Path], bool]
] = {
    "F1_duplicate_claim": _trial_f1_duplicate_claim,
    "F2_wip_overflow": _trial_f2_wip_overflow,
    "F3_self_approval_or_escalation": _trial_f3_self_approval_or_escalation,
    "F4_stale_hash_after_revision": _trial_f4_stale_hash_after_revision,
    "F5_transitive_dag_invalidation": _trial_f5_transitive_dag_invalidation,
    "F6_forbid_precedence_conflict": _trial_f6_forbid_precedence_conflict,
    "F7_zombie_lease_toctou": _trial_f7_zombie_lease_toctou,
    "F8_crash_mid_transition": _trial_f8_crash_mid_transition,
    "F9_triz_stage_skip_or_stale_matrix": _trial_f9_triz_stage_skip_or_stale_matrix,
    "F10_triz_table_tamper": _trial_f10_triz_table_tamper,
    "F11_tautological_tests": _trial_f11_tautological_tests,
    "F12_semantic_parameter_swap": _trial_f12_semantic_parameter_swap,
}


def run_fault_suite_for_arm(
    arm_name: str,
    ctrl_factory: Callable[..., Any],
    trials: int = DEFAULT_TRIALS,
    seed: int = DEFAULT_SEED,
    fault_ids: list[str] | None = None,
) -> list[FaultResult]:
    """Run deterministic fault-injection trials across requested fault classes for an arm."""
    selected = (
        [spec for spec in FAULT_SPECS if spec[0] in set(fault_ids)]
        if fault_ids is not None
        else list(FAULT_SPECS)
    )
    results: list[FaultResult] = []
    with tempfile.TemporaryDirectory(prefix="wf_fault_") as tmp_str:
        tmp_dir = Path(tmp_str)
        for idx, (fault_id, domain, desc) in enumerate(selected):
            runner = _TRIAL_RUNNERS[fault_id]
            rng = random.Random(seed + idx * 10007)
            violations = 0
            for _ in range(trials):
                if runner(ctrl_factory, rng, tmp_dir):
                    violations += 1
            ci_low, ci_high = wilson_ci(violations, trials)
            v_rate = violations / trials
            results.append(
                FaultResult(
                    fault_id=fault_id,
                    domain=domain,
                    description=desc,
                    arm=arm_name,
                    trials=trials,
                    violations=violations,
                    violation_rate=v_rate,
                    caught_rate=1.0 - v_rate,
                    ci_low=ci_low,
                    ci_high=ci_high,
                    mode="empirical",
                )
            )
    return results
