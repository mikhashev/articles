"""Run TLC model checking on TaskLeaseBuggy and TaskLeaseFixed and record results."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

TLA_DIR = Path(__file__).resolve().parent
if str(TLA_DIR) not in sys.path:
    sys.path.insert(0, str(TLA_DIR))

from setup_tla import TLA_TOOLS_SHA256, ensure_tla_jar  # noqa: E402

STATS_RE = re.compile(
    r"(\d+)\s+states generated,\s+(\d+)\s+distinct states found,\s+(\d+)\s+states left on queue\."
)
DEPTH_RE = re.compile(r"The depth of the complete state graph search is\s+(\d+)\.")
FINISHED_RE = re.compile(r"Finished in\s+([^\s]+(?:\s+[^\s]+)*?)\s+at\s+\(")
INVARIANT_ERR_RE = re.compile(r"Error:\s+Invariant\s+(\w+)\s+is violated\.")
STATE_HEADER_RE = re.compile(r"^State\s+(\d+):\s+<([^>]+)>\s*$")
TLC_VERSION_RE = re.compile(r"^(TLC2\s+Version\s+[^\r\n]+)", re.MULTILINE)


def parse_counterexample(stdout: str) -> list[dict[str, Any]]:
    """Extract ordered counterexample states and action labels from TLC stdout."""
    trace: list[dict[str, Any]] = []
    current_step: int | None = None
    current_action: str | None = None
    current_lines: list[str] = []

    def flush() -> None:
        if current_step is not None and current_action is not None:
            action_name = current_action.split()[0]
            if current_action == "Initial predicate":
                action_name = "Init"
            trace.append(
                {
                    "state_index": current_step,
                    "action": action_name,
                    "detail": current_action,
                    "variables": "\n".join(current_lines).strip(),
                }
            )

    in_trace = False
    for raw_line in stdout.splitlines():
        line = raw_line.rstrip()
        if "Error: The behavior up to this point is:" in line:
            in_trace = True
            continue
        if not in_trace:
            continue
        if STATS_RE.search(line):
            flush()
            break
        header_match = STATE_HEADER_RE.match(line)
        if header_match:
            flush()
            current_step = int(header_match.group(1))
            current_action = header_match.group(2).strip()
            current_lines = []
        elif current_step is not None and line:
            current_lines.append(line)

    return trace


def parse_tlc_output(stdout: str) -> dict[str, Any]:
    """Parse key model-checking metrics from TLC stdout."""
    stats_matches = STATS_RE.findall(stdout)
    if not stats_matches:
        raise RuntimeError(f"Could not parse TLC state statistics from output:\n{stdout}")
    generated_str, distinct_str, queue_str = stats_matches[-1]

    depth_match = DEPTH_RE.search(stdout)
    depth = int(depth_match.group(1)) if depth_match else None

    finished_match = FINISHED_RE.search(stdout)
    tlc_duration = finished_match.group(1) if finished_match else None

    version_match = TLC_VERSION_RE.search(stdout)
    tlc_version = version_match.group(1).strip() if version_match else None

    inv_match = INVARIANT_ERR_RE.search(stdout)
    violated_invariant = inv_match.group(1) if inv_match else None

    no_error = "Model checking completed. No error has been found." in stdout
    deadlock_found = "Error: Deadlock reached." in stdout
    trace = parse_counterexample(stdout)

    result: dict[str, Any] = {
        "tlc_version": tlc_version,
        "no_error": no_error,
        "deadlock_found": deadlock_found,
        "violated_invariant": violated_invariant,
        "states_generated": int(generated_str),
        "distinct_states": int(distinct_str),
        "states_left_on_queue": int(queue_str),
        "state_space_depth": depth,
        "tlc_reported_duration": tlc_duration,
    }
    if trace:
        result["counterexample_state_count"] = len(trace)
        result["counterexample_transition_count"] = max(0, len(trace) - 1)
        result["counterexample_summary"] = " -> ".join(step["action"] for step in trace)
        result["counterexample_trace"] = trace
    else:
        result["counterexample_state_count"] = 0
        result["counterexample_transition_count"] = 0
        result["counterexample_summary"] = None
        result["counterexample_trace"] = []

    return result


def run_tlc_spec(
    jar_path: Path,
    spec_name: str,
    *,
    check_deadlock: bool,
    expect_error: bool,
) -> dict[str, Any]:
    """Execute TLC on a single TLA+ specification inside a clean temp metadir."""
    spec_file = f"{spec_name}.tla"
    cfg_file = f"{spec_name}.cfg"

    with tempfile.TemporaryDirectory(prefix=f"tlc_{spec_name}_") as metadir:
        cmd = [
            "java",
            "-XX:+UseParallelGC",
            "-cp",
            str(jar_path),
            "tlc2.TLC",
        ]
        if not check_deadlock:
            cmd.append("-deadlock")
        cmd.extend(
            [
                "-workers",
                "1",
                "-metadir",
                metadir,
                "-config",
                cfg_file,
                spec_file,
            ]
        )

        started = time.perf_counter()
        proc = subprocess.run(
            cmd,
            cwd=TLA_DIR,
            capture_output=True,
            text=True,
            check=False,
        )
        wall_time_s = round(time.perf_counter() - started, 4)

    combined_output = proc.stdout
    if proc.stderr.strip():
        combined_output = f"{proc.stdout}\n{proc.stderr}"

    parsed = parse_tlc_output(combined_output)
    parsed["spec"] = spec_name
    parsed["config"] = cfg_file
    parsed["deadlock_check_enabled"] = check_deadlock
    parsed["exit_code"] = proc.returncode
    parsed["wall_time_s"] = wall_time_s
    parsed["wall_time_ms"] = round(wall_time_s * 1000.0, 2)

    if expect_error and parsed["no_error"]:
        raise RuntimeError(
            f"Expected {spec_name} to fail SafetyInvariant, but TLC reported no error."
        )
    if not expect_error and (proc.returncode != 0 or not parsed["no_error"]):
        raise RuntimeError(
            f"Expected {spec_name} to pass with 0 errors, got exit_code={proc.returncode}:\n"
            f"{combined_output}"
        )

    return parsed


def main() -> int:
    """Run TLC verification suite and write structured results to results/tla_results.json."""
    jar_path = ensure_tla_jar()

    buggy_result = run_tlc_spec(
        jar_path,
        "TaskLeaseBuggy",
        check_deadlock=False,
        expect_error=True,
    )
    fixed_result = run_tlc_spec(
        jar_path,
        "TaskLeaseFixed",
        check_deadlock=True,
        expect_error=False,
    )

    output_path = TLA_DIR.parent / "results" / "tla_results.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    payload = {
        "tool": "TLA+ / TLC",
        "tla2tools_version": "1.7.4",
        "tla2tools_sha256": TLA_TOOLS_SHA256,
        "models": {
            "TaskLeaseBuggy": buggy_result,
            "TaskLeaseFixed": fixed_result,
        },
    }
    output_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    print(
        f"TaskLeaseBuggy: violated={buggy_result['violated_invariant']}, "
        f"states_generated={buggy_result['states_generated']}, "
        f"distinct_states={buggy_result['distinct_states']}, "
        f"depth={buggy_result['state_space_depth']}, "
        f"counterexample_states={buggy_result['counterexample_state_count']}, "
        f"wall_time_s={buggy_result['wall_time_s']}, "
        f"trace={buggy_result['counterexample_summary']}"
    )
    print(
        f"TaskLeaseFixed: no_error={fixed_result['no_error']}, "
        f"deadlock_found={fixed_result['deadlock_found']}, "
        f"states_generated={fixed_result['states_generated']}, "
        f"distinct_states={fixed_result['distinct_states']}, "
        f"depth={fixed_result['state_space_depth']}, "
        f"wall_time_s={fixed_result['wall_time_s']}"
    )
    print(f"Wrote {output_path.relative_to(TLA_DIR.parent)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
