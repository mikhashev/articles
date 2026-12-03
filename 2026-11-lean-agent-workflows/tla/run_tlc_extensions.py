"""Run TLC model checking on the CanaryQuarantine extension."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

TLA_DIR = Path(__file__).resolve().parent
if str(TLA_DIR) not in sys.path:
    sys.path.insert(0, str(TLA_DIR))

from run_tlc import TLA_TOOLS_SHA256, ensure_tla_jar, run_tlc_spec  # noqa: E402

EXTENSION_SPECS: tuple[tuple[str, bool, bool], ...] = (
    ("CanaryQuarantine", True, False),
)


def format_summary(spec_name: str, result: dict[str, Any], *, expect_error: bool) -> str:
    """Format a concise single-line summary of one TLC run."""
    if expect_error:
        return (
            f"{spec_name}: violated={result['violated_invariant']}, "
            f"states_generated={result['states_generated']}, "
            f"distinct_states={result['distinct_states']}, "
            f"depth={result['state_space_depth']}, "
            f"counterexample_states={result['counterexample_state_count']}, "
            f"wall_time_s={result['wall_time_s']}, "
            f"trace={result['counterexample_summary']}"
        )
    return (
        f"{spec_name}: no_error={result['no_error']}, "
        f"deadlock_found={result['deadlock_found']}, "
        f"states_generated={result['states_generated']}, "
        f"distinct_states={result['distinct_states']}, "
        f"depth={result['state_space_depth']}, "
        f"wall_time_s={result['wall_time_s']}"
    )


def main() -> int:
    """Run all extension TLC specifications and record structured JSON results."""
    jar_path = ensure_tla_jar()
    models: dict[str, dict[str, Any]] = {}

    for spec_name, check_deadlock, expect_error in EXTENSION_SPECS:
        result = run_tlc_spec(
            jar_path,
            spec_name,
            check_deadlock=check_deadlock,
            expect_error=expect_error,
        )
        models[spec_name] = result
        print(format_summary(spec_name, result, expect_error=expect_error))

    output_path = TLA_DIR.parent / "results" / "tla_extensions_results.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    payload = {
        "tool": "TLA+ / TLC",
        "tla2tools_version": "1.7.4",
        "tla2tools_sha256": TLA_TOOLS_SHA256,
        "models": models,
    }
    output_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {output_path.relative_to(TLA_DIR.parent)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
