"""Master benchmark and verification runner writing JSON/CSV artifacts to results/."""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from scipy.stats import mannwhitneyu

# Ensure repository root is importable when invoked as a script.
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from python.src.arms.guarded_sqlite import GuardedSqliteController
from python.src.arms.lean_ipc import (
    Arm2ALockedController,
    Arm2AUnlockedController,
    LeanCheckerClient,
)
from python.src.arms.unchecked import UncheckedController
from python.src.fault_suite import (
    DEFAULT_SEED,
    DEFAULT_TRIALS,
    FAULT_SPECS,
    FaultResult,
    fisher_exact_p,
    run_fault_suite_for_arm,
    wilson_ci,
)
from python.src.models import (
    TRIZ_MATRIX_V1,
    TRIZ_MATRIX_V1_VERSION,
    PolicyRequest,
    PolicyRule,
    TrizState,
    artifact_hash,
    get_lean_binary,
    get_lean_core_dir,
    get_python_root,
    get_results_dir,
    get_tla_dir,
)
from python.src.seeded_bugs import (
    B1ShallowInvalidationController,
    B2PermitFirstPolicyController,
    B3WipReclaimLeakController,
    B4MissingFencingTokenController,
    B5TautologicalEvidenceController,
    sandbox_verify_test_suite,
)
from python.tests.test_stateful_hypothesis import (
    HYPOTHESIS_FALSIFIER_BY_BUG,
    _run_naive_shallow_unit_tests,
)


def _count_nonblank_noncomment_loc(path: Path, style: str) -> int:
    """Count non-blank, non-comment source lines for Python, Lean, or TLA+ files."""
    if not path.is_file():
        return 0
    text = path.read_text(encoding="utf-8")
    count = 0
    in_block = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if style == "python":
            if line.startswith("#"):
                continue
            count += 1
        elif style == "lean":
            if in_block:
                if "-/" in line:
                    in_block = False
                continue
            if line.startswith("/-"):
                if "-/" not in line[2:]:
                    in_block = True
                continue
            if line.startswith("--"):
                continue
            count += 1
        elif style == "tla":
            if in_block:
                if "*)" in line:
                    in_block = False
                continue
            if line.startswith("(*"):
                if "*)" not in line[2:]:
                    in_block = True
                continue
            if line.startswith("\\*") or re.fullmatch(r"[-=]+", line):
                continue
            count += 1
    return count


def _split_lean_spec_proof_loc(path: Path) -> tuple[int, int]:
    """Approximate split of Lean non-blank/non-comment lines into spec vs proof LOC."""
    if not path.is_file():
        return 0, 0
    spec_loc = 0
    proof_loc = 0
    in_block = False
    in_proof = False
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        if in_block:
            if "-/" in line:
                in_block = False
            continue
        if line.startswith("/-"):
            if "-/" not in line[2:]:
                in_block = True
            continue
        if line.startswith("--"):
            continue
        if re.match(r"^(private\s+)?(theorem|lemma)\b", line):
            in_proof = True
        elif re.match(
            r"^(private\s+)?(def|structure|inductive|abbrev|namespace|end|section)\b",
            line,
        ):
            in_proof = False
        if in_proof:
            proof_loc += 1
        else:
            spec_loc += 1
    return spec_loc, proof_loc


def _verify_lean_build_and_axioms(results_dir: Path, run_build: bool = True) -> dict[str, Any]:
    """Run clean lake build, verify binary ping, check zero sorry, and extract #print axioms."""
    lean_dir = get_lean_core_dir()
    build_returncode = 0
    build_stdout = ""
    build_stderr = ""
    build_wall_s: float | None = None
    if run_build:
        clean_proc = subprocess.run(
            ["lake", "clean"],
            cwd=str(lean_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
        )
        if clean_proc.returncode != 0:
            raise RuntimeError(
                f"lake clean failed (code={clean_proc.returncode}): {clean_proc.stderr or clean_proc.stdout}"
            )
        build_start = time.perf_counter()
        proc = subprocess.run(
            ["lake", "build"],
            cwd=str(lean_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=300,
        )
        build_wall_s = time.perf_counter() - build_start
        build_returncode = proc.returncode
        build_stdout = proc.stdout
        build_stderr = proc.stderr
        if build_returncode != 0:
            raise RuntimeError(
                f"lake build failed (code={build_returncode}): {build_stderr or build_stdout}"
            )

    lean_files = sorted((lean_dir / "LeanCore").glob("*.lean"))
    sorry_hits: list[str] = []
    for lf in lean_files:
        text = lf.read_text(encoding="utf-8")
        block_depth = 0
        for lineno, raw in enumerate(text.splitlines(), start=1):
            idx = 0
            code_chars: list[str] = []
            while idx < len(raw):
                two = raw[idx : idx + 2]
                if block_depth > 0:
                    if two == "/-":
                        block_depth += 1
                        idx += 2
                    elif two == "-/":
                        block_depth -= 1
                        idx += 2
                    else:
                        idx += 1
                else:
                    if two == "--":
                        break
                    if two == "/-":
                        block_depth += 1
                        idx += 2
                    else:
                        code_chars.append(raw[idx])
                        idx += 1
            if re.search(r"\bsorry\b", "".join(code_chars)):
                sorry_hits.append(f"{lf.name}:{lineno}")

    verify_script = lean_dir / "LeanCore" / "VerifyAxioms.lean"
    if verify_script.is_file():
        axiom_proc = subprocess.run(
            ["lake", "env", "lean", str(verify_script.relative_to(lean_dir))],
            cwd=str(lean_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
        )
    else:
        axiom_probe = "\n".join(
            [
                "import LeanCore",
                "#print axioms LeanCore.Workflow.step_preserves_wf",
                "#print axioms LeanCore.Workflow.no_self_approval_reachable",
                "#print axioms LeanCore.Workflow.wip_never_exceeded",
                "#print axioms LeanCore.DagPolicy.invalidate_sound",
                "#print axioms LeanCore.DagPolicy.invalidate_complete",
                "#print axioms LeanCore.DagPolicy.forbid_trumps_permit",
            ]
        )
        axiom_proc = subprocess.run(
            ["lake", "env", "lean", "--stdin"],
            cwd=str(lean_dir),
            input=axiom_probe,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
        )
    axiom_output = (axiom_proc.stdout + "\n" + axiom_proc.stderr).strip()

    with LeanCheckerClient() as client:
        ping_resp = client.ping()

    payload = {
        "lake_build_ran": run_build,
        "lake_build_mode": "clean" if run_build else "skipped",
        "lake_build_returncode": build_returncode,
        "lake_build_wall_s": round(build_wall_s, 4) if build_wall_s is not None else None,
        "binary_path": str(get_lean_binary().relative_to(_REPO_ROOT)),
        "ping": ping_resp,
        "sorry_count": len(sorry_hits),
        "sorry_hits": sorry_hits,
        "axioms_check_returncode": axiom_proc.returncode,
        "axioms_output": axiom_output,
        "uses_sorry_ax": "sorryAx" in axiom_output,
    }
    (results_dir / "lean_verification.json").write_text(
        json.dumps(payload, indent=2), encoding="utf-8"
    )
    return payload


MAIN_STUDY_LEAN_FILES: tuple[str, ...] = (
    "DagPolicy.lean",
    "Triz.lean",
    "VerifyAxioms.lean",
    "Workflow.lean",
)
MAIN_STUDY_LEAN_IPC_FILES: tuple[str, ...] = ("Main.lean",)
MAIN_STUDY_TLA_FILES: tuple[str, ...] = (
    "TaskLeaseBuggy.tla",
    "TaskLeaseFixed.tla",
)
EXPLORATORY_LEAN_FILES: tuple[str, ...] = (
    "NasaTriz.lean",
    "VerifyNasaTriz.lean",
)
EXPLORATORY_TLA_FILES: tuple[str, ...] = ("CanaryQuarantine.tla",)


def _collect_loc_footprint(results_dir: Path) -> list[dict[str, Any]]:
    """Measure non-blank/non-comment LOC separated explicitly into main_study vs exploratory."""
    lean_dir = get_lean_core_dir() / "LeanCore"
    py_root = get_python_root()
    tla_dir = get_tla_dir()

    lean_spec_total = 0
    lean_proof_total = 0
    for fname in MAIN_STUDY_LEAN_FILES:
        s_loc, p_loc = _split_lean_spec_proof_loc(lean_dir / fname)
        lean_spec_total += s_loc
        lean_proof_total += p_loc

    lean_ipc_loc = sum(
        _count_nonblank_noncomment_loc(lean_dir / fname, "lean")
        for fname in MAIN_STUDY_LEAN_IPC_FILES
    )

    exp_lean_spec = 0
    exp_lean_proof = 0
    for fname in EXPLORATORY_LEAN_FILES:
        s_loc, p_loc = _split_lean_spec_proof_loc(lean_dir / fname)
        exp_lean_spec += s_loc
        exp_lean_proof += p_loc

    rows = [
        {
            "component": "Lean 4 specifications",
            "language": "Lean 4",
            "scope": "main_study",
            "loc": lean_spec_total,
        },
        {
            "component": "Lean 4 proofs",
            "language": "Lean 4",
            "scope": "main_study",
            "loc": lean_proof_total,
        },
        {
            "component": "Lean 4 JSON-RPC glue",
            "language": "Lean 4",
            "scope": "main_study",
            "loc": lean_ipc_loc,
        },
        {
            "component": "Python models & SQLite controller",
            "language": "Python",
            "scope": "main_study",
            "loc": _count_nonblank_noncomment_loc(py_root / "src" / "models.py", "python")
            + _count_nonblank_noncomment_loc(
                py_root / "src" / "arms" / "guarded_sqlite.py", "python"
            ),
        },
        {
            "component": "Python Lean IPC client & wrappers",
            "language": "Python",
            "scope": "main_study",
            "loc": _count_nonblank_noncomment_loc(
                py_root / "src" / "arms" / "lean_ipc.py", "python"
            ),
        },
        {
            "component": "Hypothesis stateful & property suite",
            "language": "Python",
            "scope": "main_study",
            "loc": _count_nonblank_noncomment_loc(
                py_root / "tests" / "test_stateful_hypothesis.py", "python"
            ),
        },
        {
            "component": "TLA+ concurrency specifications",
            "language": "TLA+",
            "scope": "main_study",
            "loc": sum(
                _count_nonblank_noncomment_loc(tla_dir / fname, "tla")
                for fname in MAIN_STUDY_TLA_FILES
            ),
        },
        {
            "component": "Exploratory Lean 4 NASA-TRIZ specifications",
            "language": "Lean 4",
            "scope": "exploratory",
            "loc": exp_lean_spec,
        },
        {
            "component": "Exploratory Lean 4 NASA-TRIZ proofs",
            "language": "Lean 4",
            "scope": "exploratory",
            "loc": exp_lean_proof,
        },
        {
            "component": "Exploratory TLA+ CanaryQuarantine specification",
            "language": "TLA+",
            "scope": "exploratory",
            "loc": sum(
                _count_nonblank_noncomment_loc(tla_dir / fname, "tla")
                for fname in EXPLORATORY_TLA_FILES
            ),
        },
        {
            "component": "Exploratory Python NASA-TRIZ suite & verifier",
            "language": "Python",
            "scope": "exploratory",
            "loc": _count_nonblank_noncomment_loc(
                py_root / "experiments" / "verify_nasa_triz.py", "python"
            )
            + _count_nonblank_noncomment_loc(
                py_root / "tests" / "test_nasa_triz_proofs.py", "python"
            ),
        },
    ]

    with (results_dir / "loc_footprint.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["component", "language", "scope", "loc"])
        writer.writeheader()
        writer.writerows(rows)
    return rows


def _load_tla_fault_entries(results_dir: Path) -> list[dict[str, Any]]:
    """Map TLA+/TLC TaskLeaseFixed verification strictly onto F7; mark F8 not_modeled."""
    tla_path = results_dir / "tla_results.json"
    tla_data = json.loads(tla_path.read_text(encoding="utf-8")) if tla_path.is_file() else None
    entries: list[dict[str, Any]] = []
    for fault_id, domain, desc in FAULT_SPECS:
        if fault_id == "F7_zombie_lease_toctou" and tla_data is not None:
            fixed = tla_data.get("models", {}).get("TaskLeaseFixed", {})
            passed = bool(fixed.get("no_error"))
            violations = 0 if passed else 1
            distinct = int(fixed.get("distinct_states", 0))
            entries.append(
                {
                    "fault_id": fault_id,
                    "domain": domain,
                    "description": desc,
                    "arm": "Arm 3 (TLA+/TLC)",
                    "trials": None,
                    "distinct_states": distinct,
                    "violations": violations,
                    "violation_rate": 0.0 if passed else 1.0,
                    "caught_rate": 1.0 if passed else 0.0,
                    "ci_low": None,
                    "ci_high": None,
                    "mode": "exhaustive_model_check",
                    "model": "TaskLeaseFixed",
                }
            )
        elif fault_id == "F8_crash_mid_transition":
            entries.append(
                {
                    "fault_id": fault_id,
                    "domain": domain,
                    "description": desc,
                    "arm": "Arm 3 (TLA+/TLC)",
                    "trials": None,
                    "distinct_states": None,
                    "violations": None,
                    "violation_rate": None,
                    "caught_rate": None,
                    "ci_low": None,
                    "ci_high": None,
                    "mode": "not_modeled",
                    "model": None,
                }
            )
    return entries


def _run_fault_experiments(
    results_dir: Path, client: LeanCheckerClient, trials: int
) -> dict[str, Any]:
    """Execute F1-F12 across Arm 0, Arm 1, Arm 2A-Locked, Arm 2A-Unlocked, and Arm 3."""
    arm0 = run_fault_suite_for_arm(
        "Arm 0 (Unchecked)",
        lambda wip_limit=2, db_path=":memory:": UncheckedController(wip_limit=wip_limit),
        trials=trials,
        seed=DEFAULT_SEED,
    )
    arm1 = run_fault_suite_for_arm(
        "Arm 1 (Guarded SQLite)",
        lambda wip_limit=2, db_path=":memory:": GuardedSqliteController(
            wip_limit=wip_limit, db_path=db_path
        ),
        trials=trials,
        seed=DEFAULT_SEED,
    )
    arm2_locked = run_fault_suite_for_arm(
        "Arm 2A-Locked (Lean + SQLite Lock)",
        lambda wip_limit=2, db_path=":memory:": Arm2ALockedController(
            client=client, wip_limit=wip_limit, db_path=db_path
        ),
        trials=trials,
        seed=DEFAULT_SEED,
    )
    arm2_unlocked = run_fault_suite_for_arm(
        "Arm 2A-Unlocked (TOCTOU Anti-Pattern)",
        lambda wip_limit=2, db_path=":memory:": Arm2AUnlockedController(
            client=client, wip_limit=wip_limit, db_path=db_path, ipc_yield_s=0.001
        ),
        trials=trials,
        seed=DEFAULT_SEED,
    )
    arm3 = _load_tla_fault_entries(results_dir)

    all_rows = [r.to_dict() for r in (arm0 + arm1 + arm2_locked + arm2_unlocked)] + arm3

    by_arm_fault = {(r["arm"], r["fault_id"]): r for r in all_rows}
    comparisons: list[dict[str, Any]] = []
    for fault_id, domain, _ in FAULT_SPECS:
        r0 = by_arm_fault[("Arm 0 (Unchecked)", fault_id)]
        r1 = by_arm_fault[("Arm 1 (Guarded SQLite)", fault_id)]
        r2l = by_arm_fault[("Arm 2A-Locked (Lean + SQLite Lock)", fault_id)]
        r2u = by_arm_fault[("Arm 2A-Unlocked (TOCTOU Anti-Pattern)", fault_id)]
        comparisons.append(
            {
                "fault_id": fault_id,
                "domain": domain,
                "p_arm0_vs_arm1": fisher_exact_p(
                    r0["violations"], r0["trials"], r1["violations"], r1["trials"]
                ),
                "p_arm1_vs_arm2_locked": fisher_exact_p(
                    r1["violations"], r1["trials"], r2l["violations"], r2l["trials"]
                ),
                "p_arm2_locked_vs_unlocked": fisher_exact_p(
                    r2l["violations"], r2l["trials"], r2u["violations"], r2u["trials"]
                ),
            }
        )

    payload = {
        "trials_per_fault": trials,
        "seed": DEFAULT_SEED,
        "results": all_rows,
        "fisher_comparisons": comparisons,
    }
    (results_dir / "fault_matrix.json").write_text(
        json.dumps(payload, indent=2), encoding="utf-8"
    )

    with (results_dir / "fault_matrix.csv").open("w", newline="", encoding="utf-8") as handle:
        fieldnames = [
            "fault_id",
            "domain",
            "arm",
            "trials",
            "distinct_states",
            "violations",
            "violation_rate",
            "caught_rate",
            "ci_low",
            "ci_high",
            "mode",
        ]
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(all_rows)
    return payload


def _probe_excluded_workflow_paths(client: LeanCheckerClient) -> dict[str, Any]:
    """Empirically measure the two workflow paths excluded from aligned fuzzing."""
    probes: dict[str, Any] = {}

    # 1. Owner self-review when owner != author: Workflow.lean forbids only author; SQLite forbids both.
    owner_ctrl = GuardedSqliteController(wip_limit=2, db_path=":memory:")
    try:
        h = artifact_hash("probe_owner_rev")
        lean_s: dict[str, Any] = {"wipLimit": 2, "tasks": []}
        setup_actions = [
            {"type": "create", "taskId": "p1", "author": "alice", "hash": h, "deps": []},
            {"type": "specify", "taskId": "p1", "actor": "alice", "hash": h},
            {"type": "approve_spec", "taskId": "p1", "reviewer": "bob", "hash": h},
            {"type": "claim", "taskId": "p1", "worker": "carol"},
            {"type": "implement", "taskId": "p1", "worker": "carol", "hash": h},
            {"type": "record_test", "taskId": "p1", "hash": h, "passed": True},
        ]
        for act in setup_actions:
            lean_resp = client.workflow_step(lean_s, act)
            assert lean_resp.get("ok") and isinstance(lean_resp.get("state"), dict)
            lean_s = lean_resp["state"]
            assert owner_ctrl.step(act).ok
        probe_act = {
            "type": "approve_review",
            "taskId": "p1",
            "reviewer": "carol",
            "hash": h,
        }
        lean_owner_resp = client.workflow_step(lean_s, probe_act)
        py_owner_res = owner_ctrl.step(probe_act)
        probes["approve_review_by_non_author_owner"] = {
            "action": probe_act,
            "lean_ok": bool(lean_owner_resp.get("ok")),
            "python_ok": py_owner_res.ok,
            "python_reason": py_owner_res.reason,
            "diverges": bool(lean_owner_resp.get("ok")) != py_owner_res.ok,
            "explanation": (
                "Workflow.lean checks only reviewer == author; GuardedSqliteController "
                "forbids both author and active owner."
            ),
        }
    finally:
        owner_ctrl.close()

    # 2. revise on a merged task (or with downstream dependency): Lean rejects merged & skips DAG cascade.
    rev_ctrl = GuardedSqliteController(wip_limit=2, db_path=":memory:")
    try:
        h = artifact_hash("probe_revise")
        lean_s2: dict[str, Any] = {"wipLimit": 2, "tasks": []}
        setup_rev = [
            {"type": "create", "taskId": "r1", "author": "alice", "hash": h, "deps": []},
            {"type": "specify", "taskId": "r1", "actor": "alice", "hash": h},
            {"type": "approve_spec", "taskId": "r1", "reviewer": "bob", "hash": h},
            {"type": "claim", "taskId": "r1", "worker": "carol"},
            {"type": "implement", "taskId": "r1", "worker": "carol", "hash": h},
            {"type": "record_test", "taskId": "r1", "hash": h, "passed": True},
            {"type": "approve_review", "taskId": "r1", "reviewer": "dave", "hash": h},
            {"type": "merge", "taskId": "r1", "actor": "carol"},
        ]
        for act in setup_rev:
            lean_resp = client.workflow_step(lean_s2, act)
            assert lean_resp.get("ok") and isinstance(lean_resp.get("state"), dict)
            lean_s2 = lean_resp["state"]
            assert rev_ctrl.step(act).ok
        rev_act = {
            "type": "revise",
            "taskId": "r1",
            "actor": "alice",
            "newHash": artifact_hash("probe_revise_v2"),
        }
        lean_rev_resp = client.workflow_step(lean_s2, rev_act)
        py_rev_res = rev_ctrl.step(rev_act)
        probes["revise_merged_task"] = {
            "action": rev_act,
            "lean_ok": bool(lean_rev_resp.get("ok")),
            "python_ok": py_rev_res.ok,
            "python_reason": py_rev_res.reason,
            "diverges": bool(lean_rev_resp.get("ok")) != py_rev_res.ok,
            "explanation": (
                "Workflow.lean rejects revise on merged tasks and separates DAG invalidation; "
                "GuardedSqliteController allows revise before release and cascades DAG invalidation."
            ),
        }
    finally:
        rev_ctrl.close()

    return probes


def _run_differential_fuzzing(
    results_dir: Path | None, client: LeanCheckerClient, total_steps: int
) -> dict[str, Any]:
    """Arm 2B: randomized differential fuzzing against compiled Lean 4 over aligned domains."""
    rng = random.Random(DEFAULT_SEED + 77)
    n_workflow = int(total_steps * 0.4)
    n_dag = int(total_steps * 0.2)
    n_policy = int(total_steps * 0.2)
    n_triz = total_steps - (n_workflow + n_dag + n_policy)

    targets: dict[str, type[GuardedSqliteController]] = {
        "Arm 1 (Guarded SQLite)": GuardedSqliteController,
        "B1_shallow_1hop_invalidation": B1ShallowInvalidationController,
        "B2_permit_first_eval": B2PermitFirstPolicyController,
        "B3_wip_reclaim_leak": B3WipReclaimLeakController,
    }
    relevant_by_target: dict[str, tuple[str, int]] = {
        "Arm 1 (Guarded SQLite)": ("all", total_steps),
        "B1_shallow_1hop_invalidation": ("dag", n_dag),
        "B2_permit_first_eval": ("policy", n_policy),
        "B3_wip_reclaim_leak": ("workflow", n_workflow),
    }
    stats: dict[str, dict[str, Any]] = {
        name: {
            "total_steps": total_steps,
            "relevant_domain": relevant_by_target[name][0],
            "relevant_steps": relevant_by_target[name][1],
            "mismatches": 0,
            "by_domain": {"workflow": 0, "dag": 0, "policy": 0, "triz": 0},
            "first_counterexample": None,
        }
        for name in targets
    }
    stats["B2_permit_first_eval"]["forbid_shadow_mismatches"] = 0
    stats["B2_permit_first_eval"]["conflict_mismatches"] = 0
    stats["B2_permit_first_eval"]["both_forbid_and_conflict_mismatches"] = 0

    actors = ["alice", "bob", "carol", "dave"]

    # 1. Randomized Workflow traces (reset every 40 steps so full lifecycles repeat).
    controllers = {
        name: cls(wip_limit=2, db_path=":memory:") for name, cls in targets.items()
    }
    try:
        lean_wf_state = {"wipLimit": 2, "tasks": []}
        task_counter = 0
        for step_idx in range(n_workflow):
            if step_idx % 40 == 0:
                for name, c in controllers.items():
                    c.close()
                    controllers[name] = targets[name](wip_limit=2, db_path=":memory:")
                lean_wf_state = {"wipLimit": 2, "tasks": []}
                task_counter = 0

            existing = [t["id"] for t in lean_wf_state["tasks"]]
            if not existing or (len(existing) < 3 and rng.random() < 0.4) or rng.random() < 0.15:
                task_counter += 1
                tid = f"ft_{task_counter}"
                deps = (
                    [rng.choice(existing)]
                    if existing and rng.random() < 0.35
                    else []
                )
                action: dict[str, Any] = {
                    "type": "create",
                    "taskId": tid,
                    "author": rng.choice(actors),
                    "hash": artifact_hash(f"create:{tid}:{step_idx}"),
                    "deps": deps,
                }
            else:
                target_task = rng.choice(lean_wf_state["tasks"])
                tid = target_task["id"]
                st_cur = target_task["status"]
                next_map = {
                    "created": ["specify"],
                    "specified": ["approve_spec"],
                    "spec_approved": ["claim"],
                    "claimed": ["implement", "reclaim"],
                    "implemented": ["record_test", "reclaim"],
                    "tested": ["approve_review", "reclaim"],
                    "reviewed": ["merge", "reclaim"],
                    "merged": ["release"],
                }
                if rng.random() < 0.78 and st_cur in next_map:
                    kind = rng.choice(next_map[st_cur])
                else:
                    kind = rng.choice(
                        [
                            "specify",
                            "approve_spec",
                            "claim",
                            "implement",
                            "record_test",
                            "approve_review",
                            "merge",
                            "release",
                            "reclaim",
                            "cancel",
                        ]
                    )
                if kind == "specify":
                    action = {
                        "type": "specify",
                        "taskId": tid,
                        "actor": target_task["author"],
                        "hash": target_task["artifactHash"],
                    }
                elif kind == "approve_spec":
                    indep = [a for a in actors if a != target_task["author"]]
                    reviewer = (
                        rng.choice(indep)
                        if rng.random() < 0.85
                        else target_task["author"]
                    )
                    action = {
                        "type": "approve_spec",
                        "taskId": tid,
                        "reviewer": reviewer,
                        "hash": target_task["artifactHash"],
                    }
                elif kind == "claim":
                    action = {
                        "type": "claim",
                        "taskId": tid,
                        "worker": rng.choice(actors),
                    }
                elif kind == "implement":
                    worker = (
                        target_task["owner"]
                        if target_task["owner"] is not None and rng.random() < 0.85
                        else rng.choice(actors)
                    )
                    action = {
                        "type": "implement",
                        "taskId": tid,
                        "worker": worker,
                        "hash": artifact_hash(f"impl:{tid}:{step_idx}"),
                    }
                elif kind == "record_test":
                    use_match = rng.random() < 0.85
                    action = {
                        "type": "record_test",
                        "taskId": tid,
                        "hash": (
                            target_task["artifactHash"]
                            if use_match
                            else artifact_hash("wrong")
                        ),
                        "passed": rng.random() < 0.9,
                    }
                elif kind == "approve_review":
                    # Pick non-owner reviewer in differential trace so Lean/SQLite match rules cleanly.
                    cand = [
                        a
                        for a in actors
                        if a != target_task["owner"] and a != target_task["author"]
                    ]
                    if not cand or rng.random() < 0.15:
                        cand = [a for a in actors if a != target_task["owner"]]
                    action = {
                        "type": "approve_review",
                        "taskId": tid,
                        "reviewer": rng.choice(cand),
                        "hash": target_task["artifactHash"],
                    }
                elif kind == "merge":
                    action = {"type": "merge", "taskId": tid, "actor": rng.choice(actors)}
                elif kind == "release":
                    action = {"type": "release", "taskId": tid, "actor": rng.choice(actors)}
                elif kind == "reclaim":
                    action = {"type": "reclaim", "taskId": tid}
                else:
                    action = {"type": "cancel", "taskId": tid, "actor": rng.choice(actors)}

            lean_resp = client.workflow_step(lean_wf_state, action)
            lean_ok = bool(lean_resp.get("ok"))
            if lean_ok and isinstance(lean_resp.get("state"), dict):
                lean_wf_state = lean_resp["state"]

            for name, ctrl in controllers.items():
                py_res = ctrl.step(action)
                if py_res.ok != lean_ok:
                    stats[name]["mismatches"] += 1
                    stats[name]["by_domain"]["workflow"] += 1
                    if stats[name]["first_counterexample"] is None:
                        stats[name]["first_counterexample"] = {
                            "domain": "workflow",
                            "step": step_idx,
                            "action": action,
                            "lean_ok": lean_ok,
                            "python_ok": py_res.ok,
                            "python_reason": py_res.reason,
                        }

        # 2. Randomized DAG invalidation checks.
        for idx in range(n_dag):
            n_nodes = rng.randint(4, 12)
            nodes = [f"d{i}" for i in range(n_nodes)]
            edges = [
                [nodes[i], nodes[j]]
                for i in range(n_nodes)
                for j in range(i + 1, n_nodes)
                if (j == i + 1 or rng.random() < 0.25)
            ]
            changed = nodes[rng.randint(0, max(0, n_nodes - 3))]
            lean_resp = client.dag_invalidate(edges, changed)
            lean_downstream = {
                str(x) for x in lean_resp.get("invalidated", []) if str(x) != changed
            }
            for name, ctrl in controllers.items():
                py_downstream = {x for x in ctrl.dag_invalidate(edges, changed) if x != changed}
                if py_downstream != lean_downstream:
                    stats[name]["mismatches"] += 1
                    stats[name]["by_domain"]["dag"] += 1
                    if stats[name]["first_counterexample"] is None:
                        stats[name]["first_counterexample"] = {
                            "domain": "dag",
                            "step": idx,
                            "changed": changed,
                            "edges": edges,
                            "lean_downstream": sorted(lean_downstream),
                            "python_downstream": sorted(py_downstream),
                        }

        # 3. Randomized Policy evaluation checks.
        for idx in range(n_policy):
            n_rules = rng.randint(1, 6)
            rules = [
                PolicyRule(
                    effect=rng.choice(["permit", "forbid"]),
                    principal=rng.choice(actors + [None]),
                    action=rng.choice(["approve_review", "merge", None]),
                )
                for _ in range(n_rules)
            ]
            coauthors = rng.sample(actors, rng.randint(0, 2))
            req = PolicyRequest(
                principal=rng.choice(actors),
                action=rng.choice(["approve_review", "merge"]),
                author=rng.choice(actors),
                coauthors=coauthors,
            )
            lean_resp = client.policy_eval(
                [r.to_rpc_dict() for r in rules], req.to_rpc_dict()
            )
            lean_dec = str(lean_resp.get("decision", "deny"))
            for name, ctrl in controllers.items():
                py_dec = ctrl.eval_policy(rules, req).decision
                if py_dec != lean_dec:
                    stats[name]["mismatches"] += 1
                    stats[name]["by_domain"]["policy"] += 1
                    if name == "B2_permit_first_eval":
                        has_conflict = (
                            req.principal == req.author or req.principal in req.coauthors
                        )
                        has_forbid = any(
                            r.effect == "forbid" and r.matches(req.principal, req.action)
                            for r in rules
                        )
                        if has_forbid:
                            stats[name]["forbid_shadow_mismatches"] += 1
                        if has_conflict:
                            stats[name]["conflict_mismatches"] += 1
                        if has_forbid and has_conflict:
                            stats[name]["both_forbid_and_conflict_mismatches"] += 1
                    if stats[name]["first_counterexample"] is None:
                        stats[name]["first_counterexample"] = {
                            "domain": "policy",
                            "step": idx,
                            "rules": [r.to_rpc_dict() for r in rules],
                            "request": req.to_rpc_dict(),
                            "lean_decision": lean_dec,
                            "python_decision": py_dec,
                        }

        # 4. Randomized TRIZ lookup checks across matrixV1 and invalid versions.
        pairs = sorted(TRIZ_MATRIX_V1.keys())
        for idx in range(n_triz):
            imp, wor = rng.choice(pairs)
            version = TRIZ_MATRIX_V1_VERSION if rng.random() < 0.8 else "v_invalid"
            lean_resp = client.triz_lookup(version, imp, wor)
            lean_ok = bool(lean_resp.get("ok"))
            lean_principles = [int(p) for p in lean_resp.get("principles", [])]
            for name, ctrl in controllers.items():
                py_res = ctrl.triz_lookup(version, imp, wor)
                if py_res.ok != lean_ok or (lean_ok and py_res.principles != lean_principles):
                    stats[name]["mismatches"] += 1
                    stats[name]["by_domain"]["triz"] += 1
                    if stats[name]["first_counterexample"] is None:
                        stats[name]["first_counterexample"] = {
                            "domain": "triz",
                            "step": idx,
                            "version": version,
                            "pair": [imp, wor],
                            "lean_ok": lean_ok,
                            "lean_principles": lean_principles,
                            "python_ok": py_res.ok,
                            "python_principles": py_res.principles,
                        }
    finally:
        for ctrl in controllers.values():
            ctrl.close()

    for name, entry in stats.items():
        dom, rel_n = relevant_by_target[name]
        m = entry["mismatches"]
        ci_l, ci_h = wilson_ci(m, rel_n)
        entry["relevant_domain"] = dom
        entry["relevant_steps"] = rel_n
        entry["mismatch_rate"] = m / rel_n if rel_n > 0 else 0.0
        entry["ci_low"] = ci_l
        entry["ci_high"] = ci_h

    excluded_probe = _probe_excluded_workflow_paths(client)
    payload = {
        "total_steps": total_steps,
        "domain_counts": {
            "workflow": n_workflow,
            "dag": n_dag,
            "policy": n_policy,
            "triz": n_triz,
        },
        "excluded_workflow_paths": [
            "approve_review(reviewer == owner != author)",
            "revise(merged_or_with_dag_dependents)",
        ],
        "excluded_path_probe": excluded_probe,
        "controllers": stats,
    }
    if results_dir is not None:
        (results_dir / "differential_fuzzing.json").write_text(
            json.dumps(payload, indent=2), encoding="utf-8"
        )
    return payload


def _run_seeded_bugs_matrix(
    results_dir: Path,
    diff_results: dict[str, Any],
    trials_concurrent: int = 100,
) -> dict[str, Any]:
    """Build empirical detection matrix for B1-B5 across 5 diagnostic methods."""
    tla_path = results_dir / "tla_results.json"
    tla_data = json.loads(tla_path.read_text(encoding="utf-8")) if tla_path.is_file() else {}
    tla_caught_buggy = bool(
        tla_data.get("models", {}).get("TaskLeaseBuggy", {}).get("no_error") is False
    )

    bug_specs = [
        ("B1_shallow_1hop_invalidation", "Domain 2", B1ShallowInvalidationController),
        ("B2_permit_first_eval", "Domain 2", B2PermitFirstPolicyController),
        ("B3_wip_reclaim_leak", "Domain 1", B3WipReclaimLeakController),
        ("B4_missing_fencing_token", "Domain 3", B4MissingFencingTokenController),
        ("B5_tautological_evidence_trust", "Out-of-TCB", B5TautologicalEvidenceController),
    ]

    matrix_rows: list[dict[str, Any]] = []
    for bug_id, domain, cls in bug_specs:
        # 1. Shallow unit tests.
        unit_caught = False
        c_unit = cls(wip_limit=2, db_path=":memory:")
        try:
            _run_naive_shallow_unit_tests(c_unit)
        except AssertionError:
            unit_caught = True
        finally:
            c_unit.close()

        # 2. Hypothesis check (real deterministic @given / RuleBasedStateMachine falsifiers).
        hyp_caught = bool(HYPOTHESIS_FALSIFIER_BY_BUG[bug_id]())

        # 3. Lean Differential Oracle (from 10,000-step fuzzing run).
        lean_entry = diff_results["controllers"].get(bug_id)
        lean_caught = bool(lean_entry and lean_entry["mismatches"] > 0)

        # 4. Concurrent F7 fault test + TLA+/TLC.
        f7_res = run_fault_suite_for_arm(
            bug_id,
            lambda wip_limit=2, db_path=":memory:", _cls=cls: _cls(
                wip_limit=wip_limit, db_path=db_path
            ),
            trials=trials_concurrent,
            seed=DEFAULT_SEED,
            fault_ids=["F7_zombie_lease_toctou"],
        )[0]
        concurrent_f7_caught = f7_res.violations > 0
        if bug_id == "B4_missing_fencing_token":
            tla_caught: bool | None = tla_caught_buggy
            tla_status = "caught" if tla_caught_buggy else "missed"
        else:
            tla_caught = None
            tla_status = "not_modeled"

        # 5. Out-of-TCB AST/sandbox test verifier.
        sandbox_caught = False
        if bug_id == "B5_tautological_evidence_trust":
            ok_sandbox, _ = sandbox_verify_test_suite("def test_noop():\n    assert True\n")
            sandbox_caught = not ok_sandbox

        matrix_rows.append(
            {
                "bug_id": bug_id,
                "domain": domain,
                "unit_tests_caught": unit_caught,
                "hypothesis_caught": hyp_caught,
                "lean_diff_oracle_caught": lean_caught,
                "tla_tlc_caught": tla_caught,
                "tla_tlc_status": tla_status,
                "concurrent_f7_caught": concurrent_f7_caught,
                "out_of_tcb_sandbox_caught": sandbox_caught,
            }
        )

    payload = {"bugs": matrix_rows}
    (results_dir / "seeded_bugs_matrix.json").write_text(
        json.dumps(payload, indent=2), encoding="utf-8"
    )
    with (results_dir / "seeded_bugs_matrix.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=list(matrix_rows[0].keys()))
        writer.writeheader()
        writer.writerows(matrix_rows)
    return payload


def _summarize_latencies(samples_ms: list[float]) -> dict[str, Any]:
    ordered = sorted(samples_ms)
    n = len(ordered)

    def pct(p: float) -> float:
        idx = min(n - 1, max(0, int(round((p / 100.0) * (n - 1)))))
        return ordered[idx]

    return {
        "n": n,
        "min_ms": round(ordered[0], 4),
        "p50_ms": round(pct(50), 4),
        "p95_ms": round(pct(95), 4),
        "p99_ms": round(pct(99), 4),
        "max_ms": round(ordered[-1], 4),
        "mean_ms": round(statistics.mean(ordered), 4),
        "std_ms": round(statistics.stdev(ordered), 4) if n > 1 else 0.0,
    }


def _run_latency_benchmark(
    results_dir: Path,
    client: LeanCheckerClient,
    n_fast: int = 1000,
    n_oneshot: int = 20,
) -> dict[str, Any]:
    """Measure per-transition latency across SQLite, persistent Lean IPC, and cold CLI spawn."""
    sample_state = {
        "wipLimit": 4,
        "tasks": [
            {
                "id": "bench_task",
                "status": "spec_approved",
                "author": "alice",
                "owner": None,
                "artifactHash": artifact_hash("bench"),
                "specApprovedHash": artifact_hash("bench"),
                "testHash": None,
                "reviewers": [],
                "reviewHash": None,
                "deps": [],
                "auditCount": 3,
            }
        ],
    }
    claim_action = {"type": "claim", "taskId": "bench_task", "worker": "w1"}

    # Warmup.
    for _ in range(20):
        client.workflow_step(sample_state, claim_action)

    # 1. Persistent Lean IPC daemon (N = n_fast).
    lean_ipc_samples: list[float] = []
    for _ in range(n_fast):
        t0 = time.perf_counter_ns()
        resp = client.workflow_step(sample_state, claim_action)
        t1 = time.perf_counter_ns()
        if not resp.get("ok"):
            raise RuntimeError(f"Benchmark Lean step failed: {resp}")
        lean_ipc_samples.append((t1 - t0) / 1_000_000.0)

    # 2. Python Guarded SQLite (:memory:) claim+reclaim cycle per transition.
    sqlite_mem_samples: list[float] = []
    ctrl_mem = GuardedSqliteController(wip_limit=4, db_path=":memory:")
    try:
        h = artifact_hash("bench_sql")
        ctrl_mem.step({"type": "create", "taskId": "b1", "author": "alice", "hash": h, "deps": []})
        ctrl_mem.step({"type": "specify", "taskId": "b1", "actor": "alice", "hash": h})
        ctrl_mem.step({"type": "approve_spec", "taskId": "b1", "reviewer": "bob", "hash": h})
        for i in range(n_fast):
            act = {"type": "claim", "taskId": "b1", "worker": "w1"} if i % 2 == 0 else {"type": "reclaim", "taskId": "b1"}
            t0 = time.perf_counter_ns()
            res = ctrl_mem.step(act)
            t1 = time.perf_counter_ns()
            if not res.ok:
                raise RuntimeError(f"Benchmark SQLite step failed: {res.reason}")
            sqlite_mem_samples.append((t1 - t0) / 1_000_000.0)
    finally:
        ctrl_mem.close()

    # 3. Arm 2A-Locked (WAL SQLite BEGIN IMMEDIATE + Lean persistent IPC).
    locked_wal_samples: list[float] = []
    with tempfile.TemporaryDirectory(prefix="wf_bench_") as tmp_dir:
        db_file = Path(tmp_dir) / "bench.db"
        ctrl_locked = Arm2ALockedController(client=client, wip_limit=4, db_path=db_file)
        try:
            h = artifact_hash("bench_locked")
            ctrl_locked.step({"type": "create", "taskId": "b1", "author": "alice", "hash": h, "deps": []})
            ctrl_locked.step({"type": "specify", "taskId": "b1", "actor": "alice", "hash": h})
            ctrl_locked.step({"type": "approve_spec", "taskId": "b1", "reviewer": "bob", "hash": h})
            for i in range(n_fast):
                act = {"type": "claim", "taskId": "b1", "worker": "w1"} if i % 2 == 0 else {"type": "reclaim", "taskId": "b1"}
                t0 = time.perf_counter_ns()
                res = ctrl_locked.step(act)
                t1 = time.perf_counter_ns()
                if not res.ok:
                    raise RuntimeError(f"Benchmark Arm2A-Locked failed: {res.reason}")
                locked_wal_samples.append((t1 - t0) / 1_000_000.0)
        finally:
            ctrl_locked.close()

    # 4. Cold Lean subprocess spawn (N = n_oneshot).
    oneshot_samples: list[float] = []
    payload = {"cmd": "workflow_step", "state": sample_state, "action": claim_action}
    for _ in range(n_oneshot):
        t0 = time.perf_counter_ns()
        resp = client.run_oneshot_cli(payload)
        t1 = time.perf_counter_ns()
        if not resp.get("ok"):
            raise RuntimeError(f"Benchmark oneshot CLI failed: {resp}")
        oneshot_samples.append((t1 - t0) / 1_000_000.0)

    summaries = {
        "python_sqlite_memory": _summarize_latencies(sqlite_mem_samples),
        "lean_persistent_ipc": _summarize_latencies(lean_ipc_samples),
        "arm2a_locked_wal_plus_lean": _summarize_latencies(locked_wal_samples),
        "lean_oneshot_subprocess": _summarize_latencies(oneshot_samples),
    }

    u_sql_vs_ipc, p_sql_vs_ipc = mannwhitneyu(
        sqlite_mem_samples, lean_ipc_samples, alternative="two-sided"
    )
    u_ipc_vs_oneshot, p_ipc_vs_oneshot = mannwhitneyu(
        lean_ipc_samples, oneshot_samples, alternative="two-sided"
    )
    r_sql_vs_ipc = (2.0 * float(u_sql_vs_ipc)) / (len(sqlite_mem_samples) * len(lean_ipc_samples)) - 1.0
    r_ipc_vs_oneshot = (2.0 * float(u_ipc_vs_oneshot)) / (len(lean_ipc_samples) * len(oneshot_samples)) - 1.0

    out = {
        "summaries": summaries,
        "mann_whitney_u": {
            "python_sqlite_vs_lean_ipc_u": float(u_sql_vs_ipc),
            "python_sqlite_vs_lean_ipc_p": float(p_sql_vs_ipc),
            "python_sqlite_vs_lean_ipc_rank_biserial_r": float(r_sql_vs_ipc),
            "lean_ipc_vs_oneshot_u": float(u_ipc_vs_oneshot),
            "lean_ipc_vs_oneshot_p": float(p_ipc_vs_oneshot),
            "lean_ipc_vs_oneshot_rank_biserial_r": float(r_ipc_vs_oneshot),
        },
    }
    (results_dir / "latency_benchmark.json").write_text(
        json.dumps(out, indent=2), encoding="utf-8"
    )
    with (results_dir / "latency_benchmark.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        fieldnames = ["arm", "n", "min_ms", "p50_ms", "p95_ms", "p99_ms", "max_ms", "mean_ms", "std_ms"]
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for arm_name, row in summaries.items():
            writer.writerow({"arm": arm_name, **row})
    return out


def main() -> None:
    """Execute the full experimental suite and write all artifacts to results/."""
    parser = argparse.ArgumentParser(
        description="Run all Lean/SQLite/Hypothesis/TLA+ governance experiments."
    )
    parser.add_argument("--trials", type=int, default=DEFAULT_TRIALS)
    parser.add_argument("--fuzz-steps", type=int, default=10000)
    parser.add_argument("--latency-n", type=int, default=1000)
    parser.add_argument("--oneshot-n", type=int, default=20)
    parser.add_argument("--skip-build", action="store_true")
    args = parser.parse_args()

    results_dir = get_results_dir()
    results_dir.mkdir(parents=True, exist_ok=True)

    lean_verif = _verify_lean_build_and_axioms(
        results_dir, run_build=not args.skip_build
    )
    loc_rows = _collect_loc_footprint(results_dir)

    with LeanCheckerClient() as client:
        fault_payload = _run_fault_experiments(results_dir, client, trials=args.trials)
        diff_payload = _run_differential_fuzzing(
            results_dir, client, total_steps=args.fuzz_steps
        )
        bugs_payload = _run_seeded_bugs_matrix(results_dir, diff_payload)
        latency_payload = _run_latency_benchmark(
            results_dir,
            client,
            n_fast=args.latency_n,
            n_oneshot=args.oneshot_n,
        )

    summary = {
        "lean_verification": lean_verif,
        "loc_footprint": loc_rows,
        "fault_trials": fault_payload["trials_per_fault"],
        "differential_steps": diff_payload["total_steps"],
        "seeded_bugs_count": len(bugs_payload["bugs"]),
        "latency_summaries": latency_payload["summaries"],
        "latency_mann_whitney_u": latency_payload["mann_whitney_u"],
    }
    (results_dir / "summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print(f"Experiments completed cleanly; artifacts written to {results_dir}")


if __name__ == "__main__":
    main()
