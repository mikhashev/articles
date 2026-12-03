"""Unified verification orchestrator for Lean 4, TLA+/TLC, and Python/Hypothesis NASA-TRIZ proofs."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

# Ensure repository root is importable regardless of script invocation working directory.
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

STANDARD_LEAN_AXIOMS: frozenset[str] = frozenset(
    {"propext", "Classical.choice", "Quot.sound"}
)
UNIVERSAL_SAFETY_THEOREMS: frozenset[str] = frozenset(
    {
        "LeanCore.NasaTriz.high_water_mark_ge_all",
        "LeanCore.NasaTriz.safety_critical_never_classE",
        "LeanCore.NasaTriz.class2_bugfix_preserves_part1",
        "LeanCore.NasaTriz.admitApproval_preserves_wf",
        "LeanCore.NasaTriz.no_self_or_common_mode_approval",
        "LeanCore.NasaTriz.audit_no_self_or_common_mode_approval",
        "LeanCore.NasaTriz.agc_step_preserves_wf",
        "LeanCore.NasaTriz.agc_trace_preserves_wf",
        "LeanCore.NasaTriz.r76_mutual_exclusion",
        "LeanCore.NasaTriz.v92_inhibited_in_flight",
        "LeanCore.NasaTriz.initBatchState_wf",
        "LeanCore.NasaTriz.batch_step_preserves_wf",
        "LeanCore.NasaTriz.batch_trace_preserves_wf",
        "LeanCore.NasaTriz.retroactive_quarantine_complete",
        "LeanCore.NasaTriz.icd_step_preserves_wf",
        "LeanCore.NasaTriz.icd_trace_preserves_wf",
        "LeanCore.NasaTriz.icd_debt_ceiling_preserved",
        "LeanCore.NasaTriz.n_minus_2_release_history_retained",
    }
)
DEFINITIONAL_AND_WITNESS_THEOREMS: frozenset[str] = frozenset(
    {
        "LeanCore.NasaTriz.r76_verb_count",
        "LeanCore.NasaTriz.bailout_preserves_phase_and_sheds_ext_verb",
        "LeanCore.NasaTriz.syntactic_guard_blind_to_intent",
        "LeanCore.NasaTriz.framing_error_outside_tcb",
    }
)
WORKED_EXAMPLE_THEOREMS: frozenset[str] = frozenset(
    {
        "LeanCore.NasaTriz.swe021_prototype_escalation_example",
        "LeanCore.NasaTriz.nhb8040_class2_vs_class1_example",
        "LeanCore.NasaTriz.common_mode_identical_prompt_rejected",
        "LeanCore.NasaTriz.lm_v92_inhibited_after_v37_example",
        "LeanCore.NasaTriz.fc75_and_pulltest_quarantine_example",
        "LeanCore.NasaTriz.nhb8040_icd_rollup_and_n_minus_2_example",
    }
)
ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*m")
AXIOMS_DEPS_RE = re.compile(r"'([^']+)'\s+depends on axioms:\s*\[([^\]]*)\]")
AXIOMS_NONE_RE = re.compile(r"'([^']+)'\s+does not depend on any axioms")
PYTEST_DURATION_RE = re.compile(r"\bin\s+(\d+(?:\.\d+)?)s\b")


def _build_env() -> dict[str, str]:
    """Build subprocess environment with ~/.elan/bin prepended when present."""
    env = os.environ.copy()
    elan_bin = Path.home() / ".elan" / "bin"
    if elan_bin.is_dir():
        elan_str = str(elan_bin)
        current_path = env.get("PATH", "")
        parts = current_path.split(os.pathsep) if current_path else []
        if elan_str not in parts:
            env["PATH"] = (
                f"{elan_str}{os.pathsep}{current_path}" if current_path else elan_str
            )
    return env


def _scan_lean_sorry_hits(paths: list[Path]) -> list[str]:
    """Scan Lean files for non-comment `sorry` tokens while ignoring line and block comments."""
    hits: list[str] = []
    for path in paths:
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        block_depth = 0
        for lineno, raw in enumerate(text.splitlines(), start=1):
            idx = 0
            n = len(raw)
            code_chars: list[str] = []
            while idx < n:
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
            code_line = "".join(code_chars)
            if re.search(r"\bsorry\b", code_line):
                hits.append(f"{path.name}:{lineno}")
    return hits


def _parse_lean_axioms(output: str) -> list[dict[str, Any]]:
    """Parse theorem names and axiom dependencies from Lean `#print axioms` output."""
    theorems: list[dict[str, Any]] = []
    for line in output.splitlines():
        deps_match = AXIOMS_DEPS_RE.search(line)
        if deps_match:
            name = deps_match.group(1).strip()
            raw_axioms = deps_match.group(2).strip()
            axioms = [ax.strip() for ax in raw_axioms.split(",") if ax.strip()]
            theorems.append({"theorem": name, "axioms": axioms})
            continue
        none_match = AXIOMS_NONE_RE.search(line)
        if none_match:
            name = none_match.group(1).strip()
            theorems.append({"theorem": name, "axioms": []})
    return theorems


def verify_lean_nasa_triz(repo_root: Path, env: dict[str, str]) -> dict[str, Any]:
    """Build LeanCore.NasaTriz, audit VerifyNasaTriz.lean axioms, and verify zero sorry."""
    lean_dir = repo_root / "lean-core"
    lake_cmd = shutil.which("lake", path=env.get("PATH")) or "lake"

    build_start = time.perf_counter()
    try:
        build_proc = subprocess.run(
            [lake_cmd, "build", "LeanCore.NasaTriz"],
            cwd=str(lean_dir),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=300,
        )
        build_rc = build_proc.returncode
        build_out = (build_proc.stdout + "\n" + build_proc.stderr).strip()
    except (OSError, subprocess.SubprocessError) as exc:
        build_rc = -1
        build_out = str(exc)
    build_wall_s = round(time.perf_counter() - build_start, 4)

    verify_start = time.perf_counter()
    if build_rc == 0:
        try:
            verify_proc = subprocess.run(
                [lake_cmd, "env", "lean", "LeanCore/VerifyNasaTriz.lean"],
                cwd=str(lean_dir),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=120,
            )
            verify_rc = verify_proc.returncode
            verify_out = (verify_proc.stdout + "\n" + verify_proc.stderr).strip()
        except (OSError, subprocess.SubprocessError) as exc:
            verify_rc = -1
            verify_out = str(exc)
    else:
        verify_rc = -1
        verify_out = "skipped_because_lake_build_failed"
    verify_wall_s = round(time.perf_counter() - verify_start, 4)

    nasa_file = lean_dir / "LeanCore" / "NasaTriz.lean"
    verify_file = lean_dir / "LeanCore" / "VerifyNasaTriz.lean"
    sorry_hits = _scan_lean_sorry_hits([nasa_file, verify_file])

    theorems = _parse_lean_axioms(verify_out) if verify_rc == 0 else []
    non_standard_axioms: list[dict[str, str]] = []
    for entry in theorems:
        if entry["theorem"] in UNIVERSAL_SAFETY_THEOREMS:
            entry["category"] = "universal_invariant"
        elif entry["theorem"] in DEFINITIONAL_AND_WITNESS_THEOREMS:
            entry["category"] = "definitional_or_witness"
        elif entry["theorem"] in WORKED_EXAMPLE_THEOREMS:
            entry["category"] = "worked_example"
        else:
            entry["category"] = "other"
        for ax in entry["axioms"]:
            if ax not in STANDARD_LEAN_AXIOMS:
                non_standard_axioms.append({"theorem": entry["theorem"], "axiom": ax})

    theorem_names = [entry["theorem"] for entry in theorems]
    has_retained_theorem = "LeanCore.NasaTriz.n_minus_2_release_history_retained" in theorem_names
    has_stale_rollback_name = "LeanCore.NasaTriz.n_minus_2_rollback_preserved" in theorem_names

    taxonomy = {
        "scope": "exploratory",
        "universal_invariants": sum(1 for e in theorems if e["category"] == "universal_invariant"),
        "definitional_and_witness": sum(
            1 for e in theorems if e["category"] == "definitional_or_witness"
        ),
        "worked_examples": sum(1 for e in theorems if e["category"] == "worked_example"),
        "other": sum(1 for e in theorems if e["category"] == "other"),
        "total_audited": len(theorems),
    }

    uses_sorry_ax = (
        "sorryAx" in verify_out
        or "declaration uses 'sorry'" in build_out
        or "declaration uses 'sorry'" in verify_out
        or any("sorryAx" in entry["axioms"] for entry in theorems)
    )

    passed = (
        build_rc == 0
        and verify_rc == 0
        and len(sorry_hits) == 0
        and not uses_sorry_ax
        and len(theorems) > 0
        and len(non_standard_axioms) == 0
        and has_retained_theorem
        and not has_stale_rollback_name
    )

    return {
        "scope": "exploratory",
        "passed": passed,
        "lake_build_returncode": build_rc,
        "lake_build_wall_s": build_wall_s,
        "verify_returncode": verify_rc,
        "verify_wall_s": verify_wall_s,
        "total_wall_s": round(build_wall_s + verify_wall_s, 4),
        "sorry_count": len(sorry_hits),
        "sorry_hits": sorry_hits,
        "uses_sorry_ax": uses_sorry_ax,
        "has_n_minus_2_release_history_retained": has_retained_theorem,
        "has_stale_n_minus_2_rollback_preserved": has_stale_rollback_name,
        "theorem_count": len(theorems),
        "theorem_taxonomy": taxonomy,
        "theorem_names": theorem_names,
        "theorems": theorems,
        "non_standard_axioms": non_standard_axioms,
        "build_output": build_out,
        "axioms_output": verify_out,
    }


def verify_tla_extensions(repo_root: Path, env: dict[str, str]) -> dict[str, Any]:
    """Run TLA+/TLC CanaryQuarantine extension check and validate results/tla_extensions_results.json."""
    uv_cmd = shutil.which("uv", path=env.get("PATH"))
    cmd = (
        [uv_cmd, "run", "python", "tla/run_tlc_extensions.py"]
        if uv_cmd
        else [sys.executable, "tla/run_tlc_extensions.py"]
    )

    started = time.perf_counter()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(repo_root),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=300,
        )
        rc = proc.returncode
        combined_out = (proc.stdout + "\n" + proc.stderr).strip()
    except (OSError, subprocess.SubprocessError) as exc:
        rc = -1
        combined_out = str(exc)
    wall_s = round(time.perf_counter() - started, 4)

    results_path = repo_root / "results" / "tla_extensions_results.json"
    loaded: dict[str, Any] | None = None
    load_error: str | None = None
    model_checks: dict[str, dict[str, Any]] = {}
    all_models_ok = False

    if rc == 0 and results_path.is_file():
        try:
            loaded = json.loads(results_path.read_text(encoding="utf-8"))
            models = loaded.get("models", {}) if isinstance(loaded, dict) else {}
            if not isinstance(models, dict) or len(models) == 0:
                load_error = "missing_or_empty_models_in_tla_extensions_results"
            elif set(models.keys()) != {"CanaryQuarantine"}:
                load_error = f"unexpected_extension_models:{sorted(models.keys())}"
            else:
                info = models["CanaryQuarantine"]
                no_error = bool(info.get("no_error"))
                deadlock_found = bool(info.get("deadlock_found"))
                all_models_ok = no_error and not deadlock_found
                model_checks["CanaryQuarantine"] = {
                    "passed_expectation": all_models_ok,
                    "no_error": no_error,
                    "deadlock_found": deadlock_found,
                    "violated_invariant": info.get("violated_invariant"),
                    "states_generated": info.get("states_generated"),
                    "distinct_states": info.get("distinct_states"),
                    "state_space_depth": info.get("state_space_depth"),
                    "counterexample_summary": info.get("counterexample_summary"),
                    "wall_time_s": info.get("wall_time_s"),
                    "modeling_assumption": (
                        "Assumes calibrated positive/negative canaries detect drift "
                        "(PositiveCanaryPasses == ~driftInjected /\\ NegativeCanaryDetectsSeed == ~driftInjected)"
                    ),
                }
        except (OSError, json.JSONDecodeError) as exc:
            load_error = str(exc)
    elif not results_path.is_file():
        load_error = "results/tla_extensions_results.json not found"

    passed = rc == 0 and loaded is not None and all_models_ok and load_error is None

    return {
        "scope": "exploratory",
        "passed": passed,
        "returncode": rc,
        "wall_time_s": wall_s,
        "results_file": str(results_path.relative_to(repo_root)).replace("\\", "/"),
        "load_error": load_error,
        "model_checks": model_checks,
        "raw_results": loaded,
        "output": combined_out,
    }


def _parse_pytest_summary(output: str) -> dict[str, Any]:
    """Parse exact passed, failed, skipped, error counts and duration from pytest -q output."""
    clean = ANSI_ESCAPE_RE.sub("", output)
    counts = {"passed": 0, "failed": 0, "skipped": 0, "errors": 0}
    duration_s: float | None = None

    summary_line = ""
    for line in reversed(clean.splitlines()):
        stripped = line.strip()
        if re.search(r"\b\d+\s+(?:passed|failed|skipped|errors?)\b", stripped):
            summary_line = stripped
            break

    if summary_line:
        for label in ("passed", "failed", "skipped"):
            m = re.search(rf"\b(\d+)\s+{label}\b", summary_line)
            if m:
                counts[label] = int(m.group(1))
        err_match = re.search(r"\b(\d+)\s+errors?\b", summary_line)
        if err_match:
            counts["errors"] = int(err_match.group(1))
        dur_match = PYTEST_DURATION_RE.search(summary_line)
        if dur_match:
            duration_s = float(dur_match.group(1))

    return {
        "passed_count": counts["passed"],
        "failed_count": counts["failed"],
        "skipped_count": counts["skipped"],
        "error_count": counts["errors"],
        "pytest_reported_duration_s": duration_s,
        "summary_line": summary_line,
    }


def verify_pytest_nasa_triz(repo_root: Path, env: dict[str, str]) -> dict[str, Any]:
    """Run pytest on python/tests/test_nasa_triz_proofs.py -q and parse test outcomes."""
    target_test = "python/tests/test_nasa_triz_proofs.py"
    has_local_deps = (
        importlib.util.find_spec("pytest") is not None
        and importlib.util.find_spec("hypothesis") is not None
    )
    uv_cmd = shutil.which("uv", path=env.get("PATH"))
    if has_local_deps:
        cmd = [sys.executable, "-m", "pytest", target_test, "-q"]
    elif uv_cmd:
        cmd = [uv_cmd, "run", "pytest", target_test, "-q"]
    else:
        cmd = [sys.executable, "-m", "pytest", target_test, "-q"]

    started = time.perf_counter()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(repo_root),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=300,
        )
        rc = proc.returncode
        combined_out = (proc.stdout + "\n" + proc.stderr).strip()
    except (OSError, subprocess.SubprocessError) as exc:
        rc = -1
        combined_out = str(exc)
    wall_s = round(time.perf_counter() - started, 4)

    parsed = _parse_pytest_summary(combined_out)
    passed = (
        rc == 0
        and parsed["passed_count"] > 0
        and parsed["failed_count"] == 0
        and parsed["error_count"] == 0
        and parsed["skipped_count"] == 0
    )

    return {
        "passed": passed,
        "returncode": rc,
        "wall_time_s": wall_s,
        "test_file": target_test,
        **parsed,
        "output": combined_out,
    }


def main() -> int:
    """Execute all three NASA-TRIZ verification legs and write results/nasa_triz_verification.json."""
    repo_root = _REPO_ROOT
    env = _build_env()
    total_started = time.perf_counter()

    lean_res = verify_lean_nasa_triz(repo_root, env)
    tla_res = verify_tla_extensions(repo_root, env)
    pytest_res = verify_pytest_nasa_triz(repo_root, env)

    total_wall_s = round(time.perf_counter() - total_started, 4)
    all_passed = bool(
        lean_res["passed"] and tla_res["passed"] and pytest_res["passed"]
    )

    payload = {
        "scope": "exploratory",
        "all_passed": all_passed,
        "total_wall_time_s": total_wall_s,
        "lean_nasa_triz": lean_res,
        "tla_extensions": tla_res,
        "python_hypothesis_tests": pytest_res,
    }

    out_path = repo_root / "results" / "nasa_triz_verification.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    tax = lean_res["theorem_taxonomy"]
    print(
        f"Lean4 (NasaTriz, exploratory): passed={lean_res['passed']}, "
        f"audited={lean_res['theorem_count']} "
        f"(universal={tax['universal_invariants']}, "
        f"definitional_or_witness={tax['definitional_and_witness']}, "
        f"worked_examples={tax['worked_examples']}), "
        f"sorry_count={lean_res['sorry_count']}, "
        f"uses_sorry_ax={lean_res['uses_sorry_ax']}, "
        f"wall_s={lean_res['total_wall_s']}"
    )
    print(
        f"TLA+/TLC (extensions): passed={tla_res['passed']}, "
        f"models={len(tla_res['model_checks'])}, "
        f"wall_s={tla_res['wall_time_s']}"
    )
    print(
        f"Pytest/Hypothesis: passed={pytest_res['passed']}, "
        f"counts={{passed={pytest_res['passed_count']}, "
        f"failed={pytest_res['failed_count']}, "
        f"skipped={pytest_res['skipped_count']}, "
        f"errors={pytest_res['error_count']}}}, "
        f"wall_s={pytest_res['wall_time_s']}"
    )
    print(f"Overall all_passed={all_passed}; wrote results/nasa_triz_verification.json")
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
