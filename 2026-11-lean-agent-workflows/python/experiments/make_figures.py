"""Generate publication-quality figures from experimental results artifacts."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import ListedColormap
from matplotlib.lines import Line2D


REPO_ROOT = Path(__file__).resolve().parents[2]
RESULTS_DIR = REPO_ROOT / "results"
IMAGES_DIR = REPO_ROOT / "images"

# Okabe-Ito colorblind-safe palette
OKABE_ITO = {
    "blue": "#0072B2",
    "sky": "#56B4E9",
    "bluish_green": "#009E73",
    "orange": "#E69F00",
    "vermillion": "#D55E00",
    "purple": "#CC79A7",
    "yellow": "#F0E442",
    "black": "#111111",
    "grey": "#7F8C8D",
}


def configure_style() -> None:
    """Apply clean publication-grade matplotlib defaults."""
    mpl.rcParams.update(
        {
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
            "font.family": "sans-serif",
            "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
            "font.size": 10,
            "axes.titlesize": 12,
            "axes.titleweight": "bold",
            "axes.labelsize": 10.5,
            "axes.labelweight": "bold",
            "xtick.labelsize": 9.5,
            "ytick.labelsize": 9.5,
            "axes.edgecolor": "#333333",
            "axes.linewidth": 0.9,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )


def plot_fault_catch_heatmap(results_dir: Path, images_dir: Path) -> Path:
    """Plot fault prevention rate (%) across 12 fault classes and 5 arms."""
    csv_path = results_dir / "fault_matrix.csv"
    with csv_path.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    fault_order = [
        ("F1_duplicate_claim", "F1: Duplicate Claim", "Domain 1"),
        ("F2_wip_overflow", "F2: WIP Overflow", "Domain 1"),
        ("F3_self_approval_or_escalation", "F3: Self-Approval / Escalation", "Domain 1"),
        ("F4_stale_hash_after_revision", "F4: Stale Hash After Revision", "Domain 1"),
        ("F5_transitive_dag_invalidation", "F5: Transitive DAG Invalidation", "Domain 2"),
        ("F6_forbid_precedence_conflict", "F6: Forbid Precedence Conflict", "Domain 2"),
        ("F7_zombie_lease_toctou", "F7: Zombie Lease TOCTOU", "Domain 3"),
        ("F8_crash_mid_transition", "F8: Crash Mid-Transition", "Domain 3"),
        ("F9_triz_stage_skip_or_stale_matrix", "F9: TRIZ Stage Skip / Stale Matrix", "Domain 4"),
        ("F10_triz_table_tamper", "F10: TRIZ Table Tamper", "Domain 4"),
        ("F11_tautological_tests", "F11: Tautological Tests", "Out-of-TCB"),
        ("F12_semantic_parameter_swap", "F12: Semantic Parameter Swap", "Out-of-TCB"),
    ]

    arm_order = [
        ("Arm 0 (Unchecked)", "Arm 0\nUnchecked"),
        ("Arm 1 (Guarded SQLite)", "Arm 1\nGuarded SQLite"),
        ("Arm 2A-Locked (Lean + SQLite Lock)", "Arm 2A-Locked\n(Lean + Lock)"),
        ("Arm 2A-Unlocked (TOCTOU Anti-Pattern)", "Arm 2A-Unlocked\n(TOCTOU)"),
        ("Arm 3 (TLA+/TLC)", "Arm 3\n(TLA+/TLC,\nF7 only)"),
    ]

    lookup: dict[tuple[str, str], float] = {}
    arm3_f7_states = 220
    for row in rows:
        if row.get("mode") == "not_modeled" or row["caught_rate"] in ("", "None", "null"):
            continue
        lookup[(row["fault_id"], row["arm"])] = float(row["caught_rate"]) * 100.0
        if row["arm"] == "Arm 3 (TLA+/TLC)" and row["fault_id"] == "F7_zombie_lease_toctou":
            ds = row.get("distinct_states") or row.get("trials")
            if ds not in (None, "", "None", "null"):
                arm3_f7_states = int(ds)

    matrix = np.full((len(fault_order), len(arm_order)), np.nan, dtype=float)
    for i, (fid, _, _) in enumerate(fault_order):
        for j, (arm_key, _) in enumerate(arm_order):
            if (fid, arm_key) in lookup:
                matrix[i, j] = lookup[(fid, arm_key)]

    fig, ax = plt.subplots(figsize=(11.5, 7.8))
    cmap = mpl.colormaps["cividis"].copy()
    cmap.set_bad(color="#E4E7EC")

    masked = np.ma.masked_invalid(matrix)
    im = ax.imshow(masked, cmap=cmap, vmin=0.0, vmax=100.0, aspect="auto")

    # Crisp white borders around each cell
    ax.set_xticks(np.arange(len(arm_order)))
    ax.set_xticklabels([label for _, label in arm_order], fontweight="bold")
    ax.set_yticks(np.arange(len(fault_order)))
    ax.set_yticklabels([label for _, label, _ in fault_order])

    ax.set_xticks(np.arange(-0.5, len(arm_order), 1), minor=True)
    ax.set_yticks(np.arange(-0.5, len(fault_order), 1), minor=True)
    ax.grid(which="minor", color="white", linestyle="-", linewidth=2.0)
    ax.tick_params(which="minor", bottom=False, left=False)

    # Restore all outer spines cleanly for heatmap
    for spine in ax.spines.values():
        spine.set_visible(True)
        spine.set_color("#444444")

    # Direct cell annotations
    for i in range(matrix.shape[0]):
        for j in range(matrix.shape[1]):
            val = matrix[i, j]
            if np.isnan(val):
                ax.text(
                    j,
                    i,
                    "N/A",
                    ha="center",
                    va="center",
                    color="#4B5563",
                    fontsize=9.5,
                    fontweight="bold",
                )
            else:
                text_color = "#111111" if val >= 50.0 else "#FFFFFF"
                is_arm3_f7 = (
                    fault_order[i][0] == "F7_zombie_lease_toctou"
                    and arm_order[j][0] == "Arm 3 (TLA+/TLC)"
                )
                cell_label = (
                    f"{val:.1f}%\n({arm3_f7_states} states)" if is_arm3_f7 else f"{val:.1f}%"
                )
                ax.text(
                    j,
                    i,
                    cell_label,
                    ha="center",
                    va="center",
                    color=text_color,
                    fontsize=8.4 if is_arm3_f7 else 10,
                    fontweight="bold",
                )

    # Subtle dotted dividers between In-TCB domains
    for y_div in (3.5, 5.5, 7.5):
        ax.axhline(y_div, color="#333333", linestyle=":", linewidth=1.1, zorder=4)

    # Prominent dashed boundary separating F1-F10 (In-TCB) from F11-F12 (Out-of-TCB)
    ax.axhline(
        9.5,
        color=OKABE_ITO["vermillion"],
        linestyle="--",
        linewidth=2.6,
        zorder=5,
    )
    ax.text(
        2.0,
        9.5,
        "In-TCB / Out-of-TCB Semantic Boundary",
        ha="center",
        va="center",
        fontsize=8.2,
        fontweight="bold",
        color=OKABE_ITO["vermillion"],
        bbox=dict(
            boxstyle="round,pad=0.14",
            facecolor="white",
            edgecolor=OKABE_ITO["vermillion"],
            linewidth=1.1,
            alpha=0.98,
        ),
        zorder=6,
    )

    # Domain labels & brackets on the right margin
    domain_spans = [
        (0, 3, "Domain 1\nSequential\nGovernance", "#1F2937"),
        (4, 5, "Domain 2\nDAG & Policy", "#1F2937"),
        (6, 7, "Domain 3\nConcurrency", "#1F2937"),
        (8, 9, "Domain 4\nTRIZ Pipeline", "#1F2937"),
        (10, 11, "Out-of-TCB\nSemantic", OKABE_ITO["vermillion"]),
    ]
    x_bracket = len(arm_order) - 0.36
    for y0, y1, dlabel, dcolor in domain_spans:
        ymid = 0.5 * (y0 + y1)
        ax.plot(
            [x_bracket, x_bracket + 0.08, x_bracket + 0.08, x_bracket],
            [y0 - 0.35, y0 - 0.35, y1 + 0.35, y1 + 0.35],
            color=dcolor,
            linewidth=1.3,
            clip_on=False,
        )
        ax.text(
            x_bracket + 0.14,
            ymid,
            dlabel,
            ha="left",
            va="center",
            fontsize=8.8,
            fontweight="bold",
            color=dcolor,
            clip_on=False,
        )

    cbar = fig.colorbar(
        im,
        ax=ax,
        orientation="horizontal",
        fraction=0.042,
        pad=0.17,
        aspect=38,
    )
    cbar.set_label("Fault Prevention Rate (%)", fontweight="bold", labelpad=6)
    cbar.set_ticks([0, 25, 50, 75, 100])
    cbar.set_ticklabels(["0%", "25%", "50%", "75%", "100%"])

    ax.set_xlabel("Experimental Arm", labelpad=10)
    ax.set_ylabel("Adversarial Fault Class (F1-F12)", labelpad=10)
    fig.suptitle(
        "Adversarial Fault Prevention Rate Across Experimental Arms and Domains",
        fontsize=13,
        fontweight="bold",
        y=0.98,
    )
    ax.set_title(
        f"N = 500 empirical trials per fault class (Arm 3 TLA+/TLC: exhaustive {arm3_f7_states}-state check on F7 only; F8 not modeled)",
        fontsize=9.5,
        fontweight="normal",
        color="#374151",
        pad=12,
    )

    fig.subplots_adjust(left=0.25, right=0.84, top=0.89, bottom=0.17)
    out_path = images_dir / "fault-catch-heatmap.png"
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return out_path


def plot_seeded_bugs_and_domains(results_dir: Path, images_dir: Path) -> Path:
    """Plot seeded bug detection matrix (left) and differential fuzzing mismatch rates (right)."""
    bugs_data: dict[str, Any] = json.loads(
        (results_dir / "seeded_bugs_matrix.json").read_text(encoding="utf-8")
    )
    diff_data: dict[str, Any] = json.loads(
        (results_dir / "differential_fuzzing.json").read_text(encoding="utf-8")
    )

    bug_meta = [
        ("B1_shallow_1hop_invalidation", "B1: Shallow 1-Hop DAG\n(Domain 2)"),
        ("B2_permit_first_eval", "B2: Permit-First Eval\n(Domain 2)"),
        ("B3_wip_reclaim_leak", "B3: WIP Reclaim Leak\n(Domain 1)"),
        ("B4_missing_fencing_token", "B4: Missing Fencing Token\n(Domain 3)"),
        ("B5_tautological_evidence_trust", "B5: Tautological Evidence\n(Out-of-TCB)"),
    ]
    layers = [
        ("unit_tests_caught", "Naive\nUnit Tests"),
        ("hypothesis_caught", "Hypothesis\nStateful"),
        ("lean_diff_oracle_caught", "Lean 4 Diff\nOracle (10k)"),
        ("tla_tlc_caught", "TLA+ /\nTLC"),
        ("out_of_tcb_sandbox_caught", "Out-of-TCB\nSandbox"),
    ]

    bug_by_id = {entry["bug_id"]: entry for entry in bugs_data["bugs"]}
    diff_controllers = diff_data["controllers"]

    mat = np.full((len(bug_meta), len(layers)), np.nan, dtype=float)
    for i, (bid, _) in enumerate(bug_meta):
        entry = bug_by_id[bid]
        for j, (field, _) in enumerate(layers):
            if field == "tla_tlc_caught" and (
                entry.get("tla_tlc_status") == "not_modeled" or entry[field] is None
            ):
                mat[i, j] = np.nan
            else:
                mat[i, j] = 1.0 if entry[field] else 0.0

    fig, (ax_left, ax_right) = plt.subplots(
        1,
        2,
        figsize=(15.4, 5.8),
        gridspec_kw={"width_ratios": [1.22, 1.0], "wspace": 0.30},
    )

    # Left panel: detection matrix
    cividis = mpl.colormaps["cividis"]
    binary_cmap = ListedColormap([cividis(0.14), cividis(0.92)]).copy()
    binary_cmap.set_bad(color="#E4E7EC")
    ax_left.imshow(np.ma.masked_invalid(mat), cmap=binary_cmap, vmin=0, vmax=1, aspect="auto")

    ax_left.set_xticks(np.arange(len(layers)))
    ax_left.set_xticklabels([label for _, label in layers], fontweight="bold")
    ax_left.set_yticks(np.arange(len(bug_meta)))
    ax_left.set_yticklabels([label for _, label in bug_meta], fontweight="bold")

    ax_left.set_xticks(np.arange(-0.5, len(layers), 1), minor=True)
    ax_left.set_yticks(np.arange(-0.5, len(bug_meta), 1), minor=True)
    ax_left.grid(which="minor", color="white", linestyle="-", linewidth=2.2)
    ax_left.tick_params(which="minor", bottom=False, left=False)
    for spine in ax_left.spines.values():
        spine.set_visible(True)
        spine.set_color("#444444")

    for i, (bid, _) in enumerate(bug_meta):
        for j, (field, _) in enumerate(layers):
            val = mat[i, j]
            if np.isnan(val):
                ax_left.text(
                    j,
                    i,
                    "N/A\n(not modeled)",
                    ha="center",
                    va="center",
                    color="#4B5563",
                    fontsize=7.8,
                    fontweight="bold",
                )
            elif val >= 0.5:
                if field == "lean_diff_oracle_caught" and bid in diff_controllers:
                    mismatches = int(diff_controllers[bid]["mismatches"])
                    n_steps = int(
                        diff_controllers[bid].get(
                            "relevant_steps", diff_controllers[bid]["total_steps"]
                        )
                    )
                    label = f"CAUGHT\n({mismatches:,}/{n_steps:,})"
                else:
                    label = "CAUGHT"
                ax_left.text(
                    j,
                    i,
                    label,
                    ha="center",
                    va="center",
                    color="#111111",
                    fontsize=8.8,
                    fontweight="bold",
                )
            else:
                ax_left.text(
                    j,
                    i,
                    "MISSED",
                    ha="center",
                    va="center",
                    color="#E5E7EB",
                    fontsize=8.8,
                    fontweight="normal",
                )

    ax_left.set_xlabel("Verification Layer", labelpad=8)
    ax_left.set_ylabel("Seeded Implementation Bug", labelpad=8)
    ax_left.set_title("A. Seeded Bug Detection Matrix", pad=10)

    # Right panel: differential fuzzing mismatch rate with Wilson 95% CIs
    diff_order = [
        ("Arm 1 (Guarded SQLite)", "Arm 1\nGuarded\nSQLite", OKABE_ITO["blue"]),
        ("B1_shallow_1hop_invalidation", "B1\nShallow\n1-Hop DAG", OKABE_ITO["vermillion"]),
        ("B2_permit_first_eval", "B2\nPermit-First\nEval", OKABE_ITO["orange"]),
        ("B3_wip_reclaim_leak", "B3\nWIP Reclaim\nLeak", OKABE_ITO["purple"]),
    ]

    x_pos = np.arange(len(diff_order))
    rates_pct = []
    err_low = []
    err_high = []
    mismatches_list = []
    relevant_steps_list = []
    bar_colors = []

    for key, _, color in diff_order:
        entry = diff_controllers[key]
        rate = float(entry["mismatch_rate"])
        ci_l = float(entry["ci_low"])
        ci_h = float(entry["ci_high"])
        rates_pct.append(rate * 100.0)
        err_low.append(max(0.0, (rate - ci_l) * 100.0))
        err_high.append(max(0.0, (ci_h - rate) * 100.0))
        mismatches_list.append(int(entry["mismatches"]))
        relevant_steps_list.append(int(entry.get("relevant_steps", entry["total_steps"])))
        bar_colors.append(color)

    ax_right.bar(
        x_pos,
        rates_pct,
        width=0.56,
        color=bar_colors,
        edgecolor="#222222",
        linewidth=0.9,
        zorder=3,
    )
    ax_right.errorbar(
        x_pos,
        rates_pct,
        yerr=[err_low, err_high],
        fmt="none",
        ecolor="#111111",
        elinewidth=1.6,
        capsize=5,
        capthick=1.6,
        zorder=4,
    )

    for idx, (val, eh, mm, rel_n) in enumerate(
        zip(rates_pct, err_high, mismatches_list, relevant_steps_list)
    ):
        y_text = val + eh + 1.8
        ax_right.text(
            idx,
            y_text,
            f"{val:.2f}%\n({mm:,}/{rel_n:,})",
            ha="center",
            va="bottom",
            fontsize=8.8,
            fontweight="bold",
            color="#111111",
        )

    ax_right.set_xticks(x_pos)
    ax_right.set_xticklabels([label for _, label, _ in diff_order], fontweight="bold")
    ax_right.set_ylim(0.0, max(108.0, max(rates_pct) + 15.0))
    ax_right.yaxis.grid(True, linestyle="--", alpha=0.4, color="#9CA3AF", zorder=0)
    ax_right.set_ylabel("Domain-Specific Mismatch Rate (%, Wilson 95% CI)", labelpad=8)
    ax_right.set_xlabel("Controller Under Test", labelpad=8)
    ax_right.set_title(
        "B. Lean 4 Differential Oracle Mismatch Rate (by Target Domain)",
        pad=10,
    )

    out_path = images_dir / "seeded-bugs-and-domains.png"
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return out_path


def plot_overhead_vs_assurance(results_dir: Path, images_dir: Path) -> Path:
    """Plot runtime transition latency (left) and engineering LOC footprint (right)."""
    lat_data: dict[str, Any] = json.loads(
        (results_dir / "latency_benchmark.json").read_text(encoding="utf-8")
    )
    summaries = lat_data["summaries"]

    with (results_dir / "loc_footprint.csv").open(newline="", encoding="utf-8") as fh:
        loc_rows = list(csv.DictReader(fh))

    fig, (ax_left, ax_right) = plt.subplots(
        1,
        2,
        figsize=(15.6, 5.8),
        gridspec_kw={"width_ratios": [1.05, 1.1], "wspace": 0.30},
    )

    # Left panel: latency benchmark (log10 scale)
    lat_order = [
        ("python_sqlite_memory", "Python SQLite\n(in-memory,\nN={n:,})", OKABE_ITO["blue"]),
        ("lean_persistent_ipc", "Lean 4\nPersistent IPC\n(N={n:,})", OKABE_ITO["bluish_green"]),
        ("arm2a_locked_wal_plus_lean", "Arm 2A-Locked\n(WAL+Lean,\nN={n:,})", OKABE_ITO["sky"]),
        ("lean_oneshot_subprocess", "Lean 4 Oneshot\nSubprocess\n(N={n:,})", OKABE_ITO["vermillion"]),
    ]

    x_lat = np.arange(len(lat_order))
    baseline = 0.01
    x_labels = []

    for idx, (key, label_tmpl, color) in enumerate(lat_order):
        s = summaries[key]
        n_val = int(s["n"])
        p50 = float(s["p50_ms"])
        p95 = float(s["p95_ms"])
        p99 = float(s["p99_ms"])
        x_labels.append(label_tmpl.format(n=n_val))

        ax_left.bar(
            idx,
            p50 - baseline,
            bottom=baseline,
            width=0.52,
            color=color,
            edgecolor="#222222",
            linewidth=0.9,
            zorder=3,
        )
        # Stem from p50 to p99
        ax_left.plot([idx, idx], [p50, p99], color="#111111", linewidth=1.8, zorder=4)
        # p95 diamond marker
        ax_left.plot(
            idx,
            p95,
            marker="D",
            markersize=6.5,
            color="#111111",
            markerfacecolor=OKABE_ITO["orange"],
            markeredgewidth=1.1,
            zorder=5,
        )
        # p99 horizontal cap
        ax_left.plot(
            [idx - 0.14, idx + 0.14],
            [p99, p99],
            color="#111111",
            linewidth=2.2,
            zorder=5,
        )

        # Direct exact p50 and p99 labels placed cleanly above p99 cap
        ax_left.text(
            idx,
            p99 * 1.28,
            f"p50: {p50:.4f} ms\np99: {p99:.4f} ms",
            ha="center",
            va="bottom",
            fontsize=8.3,
            fontweight="bold",
            color="#111111",
        )

    ax_left.set_yscale("log")
    ax_left.set_ylim(baseline, 260.0)
    ax_left.set_xticks(x_lat)
    ax_left.set_xticklabels(x_labels, fontweight="bold")
    ax_left.yaxis.grid(True, which="major", linestyle="--", alpha=0.4, color="#9CA3AF", zorder=0)
    ax_left.set_ylabel("Transition Latency (ms, log10 scale)", labelpad=8)
    ax_left.set_xlabel("Execution Configuration", labelpad=8)
    ax_left.set_title("A. Runtime Transition Latency (p50 Bars, p95-p99 Range)", pad=10)

    legend_handles = [
        mpl.patches.Patch(facecolor="#D1D5DB", edgecolor="#222222", label="Bar: p50 median"),
        Line2D(
            [0],
            [0],
            marker="D",
            color="#111111",
            markerfacecolor=OKABE_ITO["orange"],
            markersize=6.5,
            linestyle="-",
            linewidth=1.5,
            label="Diamond: p95",
        ),
        Line2D([0], [0], color="#111111", linewidth=2.2, label="Top cap: p99"),
    ]
    ax_left.legend(
        handles=legend_handles,
        loc="upper left",
        frameon=True,
        facecolor="white",
        edgecolor="#D1D5DB",
        fontsize=8.8,
    )

    # Right panel: LOC footprint horizontal stacked bars (main-study scope)
    loc_by_comp = {
        row["component"]: int(row["loc"])
        for row in loc_rows
        if row.get("scope", "main_study") == "main_study"
    }
    lang_groups = [
        (
            "Lean 4",
            [
                ("Specs", loc_by_comp["Lean 4 specifications"], OKABE_ITO["blue"]),
                ("Proofs", loc_by_comp["Lean 4 proofs"], OKABE_ITO["sky"]),
                ("IPC Glue", loc_by_comp["Lean 4 JSON-RPC glue"], OKABE_ITO["bluish_green"]),
            ],
        ),
        (
            "Python",
            [
                ("Controller", loc_by_comp["Python models & SQLite controller"], OKABE_ITO["vermillion"]),
                ("Lean IPC", loc_by_comp["Python Lean IPC client & wrappers"], OKABE_ITO["orange"]),
                ("Hypothesis", loc_by_comp["Hypothesis stateful & property suite"], OKABE_ITO["yellow"]),
            ],
        ),
        (
            "TLA+",
            [
                ("Specs", loc_by_comp["TLA+ concurrency specifications"], OKABE_ITO["purple"]),
            ],
        ),
    ]

    y_pos = np.arange(len(lang_groups))
    max_total = max(sum(val for _, val, _ in segs) for _, segs in lang_groups)

    for row_idx, (lang, segs) in enumerate(lang_groups):
        left_acc = 0
        for seg_name, seg_val, seg_color in segs:
            ax_right.barh(
                row_idx,
                seg_val,
                left=left_acc,
                height=0.52,
                color=seg_color,
                edgecolor="white",
                linewidth=1.8,
                zorder=3,
            )
            # Inside-bar label if segment is wide enough
            if seg_val >= 350:
                text_color = (
                    "#111111"
                    if seg_color in {OKABE_ITO["sky"], OKABE_ITO["orange"], OKABE_ITO["yellow"]}
                    else "#FFFFFF"
                )
                ax_right.text(
                    left_acc + 0.5 * seg_val,
                    row_idx,
                    f"{seg_name}\n{seg_val:,}",
                    ha="center",
                    va="center",
                    color=text_color,
                    fontsize=8.6,
                    fontweight="bold",
                    zorder=4,
                )
            left_acc += seg_val

        if lang == "TLA+":
            total_text = f"{left_acc:,} LOC (Specs, Domain 3 only)"
        else:
            total_text = f"Total: {left_acc:,} LOC"
        ax_right.text(
            left_acc + 65,
            row_idx,
            total_text,
            ha="left",
            va="center",
            color="#111111",
            fontsize=9.4,
            fontweight="bold",
        )

    ax_right.set_yticks(y_pos)
    ax_right.set_yticklabels([lang for lang, _ in lang_groups], fontweight="bold")
    ax_right.invert_yaxis()
    ax_right.set_xlim(0, max_total * 1.24)
    ax_right.xaxis.grid(True, linestyle="--", alpha=0.4, color="#9CA3AF", zorder=0)
    ax_right.set_xlabel("Non-Blank, Non-Comment Lines of Code (LOC)", labelpad=8)
    ax_right.set_ylabel("Language / Ecosystem", labelpad=8)
    ax_right.set_title("B. Main-Study Codebase Footprint by Component", pad=10)

    out_path = images_dir / "overhead-vs-assurance.png"
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return out_path


def main() -> None:
    """Generate all three article figures into images/."""
    configure_style()
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    outputs = [
        plot_fault_catch_heatmap(RESULTS_DIR, IMAGES_DIR),
        plot_seeded_bugs_and_domains(RESULTS_DIR, IMAGES_DIR),
        plot_overhead_vs_assurance(RESULTS_DIR, IMAGES_DIR),
    ]
    for path in outputs:
        size_kb = path.stat().st_size / 1024.0
        print(f"Wrote {path.relative_to(REPO_ROOT)} ({size_kb:.1f} KiB)")


if __name__ == "__main__":
    main()
