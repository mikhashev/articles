"""Executable Python/Hypothesis falsifiers and property suites for NASA-TRIZ patterns."""

from __future__ import annotations

import re
import sys
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule

# Ensure repository root is importable regardless of pytest invocation working directory.
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from python.src.arms.guarded_sqlite import GuardedSqliteController
from python.src.models import (
    TRIZ_MATRIX_V1,
    TRIZ_MATRIX_V1_VERSION,
    TrizState,
    artifact_hash,
)


# ---------------------------------------------------------------------------
# Pattern 1: Graded Assurance Classes (NPR 7150.2D SWE-020/021, App. D)
#            and Class II Bugfix Exception (NHB 8040.2 Ex. XIX 8.3.1.2)
# ---------------------------------------------------------------------------

ASSURANCE_CLASSES: tuple[str, ...] = (
    "classF",
    "classE",
    "classD",
    "classC",
    "classB",
    "classA",
)
ASSURANCE_RANK: dict[str, int] = {
    "classF": 0,
    "classE": 1,
    "classD": 2,
    "classC": 3,
    "classB": 4,
    "classA": 5,
}
RANK_TO_CLASS: dict[int, str] = {rank: name for name, rank in ASSURANCE_RANK.items()}


@dataclass(frozen=True)
class AssuranceComponent:
    """Software module carrying an NPR 7150.2D assurance classification."""

    name: str
    assurance_class: str
    safety_critical: bool = False
    promoted_to_operational: bool = False


def evaluate_high_water_mark(components: list[AssuranceComponent]) -> str:
    """Compute composite assurance class via high-water-mark and escalation rules."""
    if not components:
        raise ValueError("Component list must be non-empty.")

    max_rank = 0
    for comp in components:
        if comp.assurance_class not in ASSURANCE_RANK:
            raise ValueError(f"Unknown assurance class: {comp.assurance_class}")
        comp_rank = ASSURANCE_RANK[comp.assurance_class]
        if comp.safety_critical:
            # NPR 7150.2D App. D Class E a.3 forbids safety-critical Class E (and F/D).
            comp_rank = max(comp_rank, ASSURANCE_RANK["classC"])
        if comp.promoted_to_operational and comp.assurance_class == "classE":
            # NPR 7150.2D SWE-021 forces upgrade when Class E prototype becomes operational.
            comp_rank = max(comp_rank, ASSURANCE_RANK["classD"])
        max_rank = max(max_rank, comp_rank)

    return RANK_TO_CLASS[max_rank]


@dataclass(frozen=True)
class BaselinePatchRequest:
    """Post-baseline change request evaluated for NHB 8040.2 Class I vs Class II triage."""

    is_bugfix: bool
    baseline_part1_capability_hash: str
    proposed_part1_capability_hash: str
    baseline_part1_interface_hash: str
    proposed_part1_interface_hash: str
    baseline_external_interfaces: tuple[str, ...]
    proposed_external_interfaces: tuple[str, ...]
    changes_cost_or_schedule: bool
    part2_updated: bool
    vetoed_within_2_working_days: bool


def classify_baseline_change(
    req: BaselinePatchRequest,
) -> tuple[Literal["Class I", "Class II"], str]:
    """Enforce NHB 8040.2 Ex. XIX 8.3.1.2 Class II software bugfix boundaries."""
    if not req.is_bugfix:
        return "Class I", "non_bugfix_requires_class_i"
    if req.proposed_part1_interface_hash != req.baseline_part1_interface_hash:
        return "Class I", "part1_interface_hash_modified"
    if sorted(req.proposed_external_interfaces) != sorted(req.baseline_external_interfaces):
        return "Class I", "external_interfaces_modified"
    if req.proposed_part1_capability_hash != req.baseline_part1_capability_hash:
        return "Class I", "part1_capability_modified"
    if req.changes_cost_or_schedule:
        return "Class I", "cost_or_schedule_impacted"
    if not req.part2_updated:
        return "Class I", "mandatory_part2_update_missing"
    if req.vetoed_within_2_working_days:
        return "Class I", "local_2_day_veto_exercised"
    return "Class II", "eligible_for_class_ii_bugfix_lane"


@given(
    items=st.lists(
        st.tuples(
            st.sampled_from(ASSURANCE_CLASSES),
            st.booleans(),
            st.booleans(),
        ),
        min_size=1,
        max_size=12,
    )
)
@settings(max_examples=120)
def test_pattern1_high_water_mark_and_safety_escalation(
    items: list[tuple[str, bool, bool]],
) -> None:
    """High-water-mark dominates every member and safety-critical sets never yield classE."""
    components = [
        AssuranceComponent(
            name=f"mod_{idx}",
            assurance_class=cls_name,
            safety_critical=is_crit,
            promoted_to_operational=is_prom,
        )
        for idx, (cls_name, is_crit, is_prom) in enumerate(items)
    ]
    composite = evaluate_high_water_mark(components)
    composite_rank = ASSURANCE_RANK[composite]

    for comp in components:
        assert composite_rank >= ASSURANCE_RANK[comp.assurance_class]

    if any(comp.safety_critical for comp in components):
        assert composite != "classE"
        assert composite_rank >= ASSURANCE_RANK["classC"]

    if any(comp.promoted_to_operational and comp.assurance_class == "classE" for comp in components):
        assert composite != "classE"


@given(
    is_bugfix=st.booleans(),
    cap_changed=st.booleans(),
    part1_iface_changed=st.booleans(),
    ext_iface_changed=st.booleans(),
    cost_sched_changed=st.booleans(),
    part2_updated=st.booleans(),
    vetoed=st.booleans(),
)
@settings(max_examples=128)
def test_pattern1_class_ii_bugfix_rejects_interface_mutations(
    is_bugfix: bool,
    cap_changed: bool,
    part1_iface_changed: bool,
    ext_iface_changed: bool,
    cost_sched_changed: bool,
    part2_updated: bool,
    vetoed: bool,
) -> None:
    """Class II bugfixes reject any change to part1_interface_hash or external interfaces."""
    base_cap = artifact_hash("part1_cap_v1")
    base_iface = artifact_hash("part1_iface_v1")
    base_ext = ("api.submit", "api.verify")
    req = BaselinePatchRequest(
        is_bugfix=is_bugfix,
        baseline_part1_capability_hash=base_cap,
        proposed_part1_capability_hash=(
            artifact_hash("part1_cap_v2") if cap_changed else base_cap
        ),
        baseline_part1_interface_hash=base_iface,
        proposed_part1_interface_hash=(
            artifact_hash("part1_iface_v2") if part1_iface_changed else base_iface
        ),
        baseline_external_interfaces=base_ext,
        proposed_external_interfaces=(
            ("api.submit", "api.verify", "api.admin") if ext_iface_changed else base_ext
        ),
        changes_cost_or_schedule=cost_sched_changed,
        part2_updated=part2_updated,
        vetoed_within_2_working_days=vetoed,
    )
    change_cls, _ = classify_baseline_change(req)

    if part1_iface_changed or ext_iface_changed:
        assert change_cls == "Class I"

    expected_class_ii = (
        is_bugfix
        and not cap_changed
        and not part1_iface_changed
        and not ext_iface_changed
        and not cost_sched_changed
        and part2_updated
        and not vetoed
    )
    assert (change_cls == "Class II") == expected_class_ii


def test_pattern1_worked_examples() -> None:
    """Verify deterministic Class E prototype escalation and Class II veto behavior."""
    proto = AssuranceComponent(name="scratch-agent", assurance_class="classE")
    kernel = AssuranceComponent(
        name="policy-kernel", assurance_class="classB", safety_critical=True
    )
    assert evaluate_high_water_mark([proto, kernel]) == "classB"
    assert evaluate_high_water_mark([AssuranceComponent("crit-e", "classE", safety_critical=True)]) != "classE"

    base_req = BaselinePatchRequest(
        is_bugfix=True,
        baseline_part1_capability_hash="cap1",
        proposed_part1_capability_hash="cap1",
        baseline_part1_interface_hash="iface1",
        proposed_part1_interface_hash="iface1",
        baseline_external_interfaces=("rpc.step",),
        proposed_external_interfaces=("rpc.step",),
        changes_cost_or_schedule=False,
        part2_updated=True,
        vetoed_within_2_working_days=False,
    )
    assert classify_baseline_change(base_req)[0] == "Class II"

    vetoed_req = BaselinePatchRequest(**{**base_req.__dict__, "vetoed_within_2_working_days": True})
    assert classify_baseline_change(vetoed_req)[0] == "Class I"


# ---------------------------------------------------------------------------
# Pattern 2: Three-Axis Independent Verification & Dissimilar Redundancy
#            (NASA-STD-8739.6B Sec. 4.1.9, 6.6.1; NASA-STD-8739.8B Sec. 4.4.1.2, App. A.1.1)
# ---------------------------------------------------------------------------

VERIFIER_PARADIGMS: tuple[str, ...] = (
    "llm_patch",
    "llm_review",
    "lean4_oracle",
    "hypothesis_fuzz",
    "tla_model_check",
    "ast_sandbox",
)


@dataclass(frozen=True)
class VerifierChannel:
    """Single verification channel reporting on an authored artifact."""

    verifier_id: str
    paradigm: str
    context_id: str
    passed: bool
    managerial_independent: bool = True
    author_can_edit_suite: bool = False
    full_inspection: bool = True


def evaluate_independent_verification(
    author_id: str,
    author_paradigm: str,
    author_context_id: str,
    channels: list[VerifierChannel],
) -> tuple[bool, str]:
    """Enforce zero self-inspection, full inspection, managerial independence, and dissimilarity."""
    if not channels:
        return False, "no_verifier_channels"

    for ch in channels:
        if ch.verifier_id == author_id:
            return False, "self_inspection_forbidden"
        if ch.author_can_edit_suite:
            return False, "author_can_edit_acceptance_suite"
        if not ch.managerial_independent:
            return False, "developer_filtering_violates_managerial_independence"
        if not ch.full_inspection:
            return False, "sampling_inspection_not_compliant"
        if not ch.passed:
            return False, "verifier_channel_failed"
        if ch.context_id == author_context_id:
            return False, "common_mode_shared_author_context"

    distinct_verifiers = {ch.verifier_id for ch in channels}
    distinct_paradigms = {ch.paradigm for ch in channels}
    distinct_contexts = {ch.context_id for ch in channels}

    if len(distinct_verifiers) < 2:
        return False, "single_channel_insufficient_for_dissimilar_redundancy"
    if len(distinct_paradigms) < 2:
        return False, "common_mode_same_paradigm_channels"
    if len(distinct_contexts) < 2:
        return False, "common_mode_shared_verifier_context"
    if all(ch.paradigm == author_paradigm for ch in channels):
        return False, "all_channels_match_author_paradigm"

    return True, "dissimilar_independent_verification_passed"


@given(
    author_id=st.sampled_from(["alice", "bob"]),
    channel_specs=st.lists(
        st.tuples(
            st.sampled_from(["alice", "bob", "verifier_1", "verifier_2", "verifier_3"]),
            st.sampled_from(VERIFIER_PARADIGMS),
            st.sampled_from(["ctx_author", "ctx_formal", "ctx_prop", "ctx_model"]),
            st.booleans(),
            st.booleans(),
            st.booleans(),
            st.booleans(),
        ),
        min_size=1,
        max_size=4,
    ),
)
@settings(max_examples=160)
def test_pattern2_rejects_self_approval_and_common_mode_accepts_dissimilar(
    author_id: str,
    channel_specs: list[tuple[str, str, str, bool, bool, bool, bool]],
) -> None:
    """Self-approval and common-mode same-channel verifiers are unconditionally rejected."""
    author_paradigm = "llm_patch"
    author_ctx = "ctx_author"
    channels = [
        VerifierChannel(
            verifier_id=vid,
            paradigm=par,
            context_id=ctx,
            passed=passed,
            managerial_independent=mgr,
            author_can_edit_suite=can_edit,
            full_inspection=full_insp,
        )
        for vid, par, ctx, passed, mgr, can_edit, full_insp in channel_specs
    ]
    accepted, _ = evaluate_independent_verification(
        author_id=author_id,
        author_paradigm=author_paradigm,
        author_context_id=author_ctx,
        channels=channels,
    )

    # Common-mode channels (all sharing author context or only one paradigm/context) must never pass.
    has_invalid = (
        any(ch.verifier_id == author_id or ch.author_can_edit_suite for ch in channels)
        or any(ch.context_id == author_ctx for ch in channels)
        or len({ch.verifier_id for ch in channels}) < 2
        or len({ch.paradigm for ch in channels}) < 2
        or len({ch.context_id for ch in channels}) < 2
        or any(
            (not ch.managerial_independent) or (not ch.full_inspection) or (not ch.passed)
            for ch in channels
        )
        or all(ch.paradigm == author_paradigm for ch in channels)
    )
    assert accepted == (not has_invalid)


@given(
    par_pair=st.sampled_from(
        [
            ("lean4_oracle", "hypothesis_fuzz"),
            ("lean4_oracle", "tla_model_check"),
            ("hypothesis_fuzz", "ast_sandbox"),
            ("tla_model_check", "ast_sandbox"),
        ]
    )
)
@settings(max_examples=20)
def test_pattern2_valid_dissimilar_channels_always_pass(
    par_pair: tuple[str, str],
) -> None:
    """Valid dissimilar independent multi-channel verification always passes."""
    ch1 = VerifierChannel(
        verifier_id="indep_verifier_1",
        paradigm=par_pair[0],
        context_id=f"ctx_{par_pair[0]}",
        passed=True,
    )
    ch2 = VerifierChannel(
        verifier_id="indep_verifier_2",
        paradigm=par_pair[1],
        context_id=f"ctx_{par_pair[1]}",
        passed=True,
    )
    ok, _ = evaluate_independent_verification("alice", "llm_patch", "ctx_author", [ch1, ch2])
    assert ok


def test_pattern2_dissimilar_multi_channel_passes_and_rejects_common_mode() -> None:
    """Dissimilar multi-channel verification passes while common-mode review is rejected."""
    common_mode_channels = [
        VerifierChannel(
            verifier_id="verifier_1",
            paradigm="llm_patch",
            context_id="ctx_author",
            passed=True,
        ),
        VerifierChannel(
            verifier_id="verifier_2",
            paradigm="llm_patch",
            context_id="ctx_author",
            passed=True,
        ),
    ]
    ok_common, reason_common = evaluate_independent_verification(
        "alice", "llm_patch", "ctx_author", common_mode_channels
    )
    assert not ok_common
    assert "common_mode" in reason_common

    same_paradigm_diff_ctx = [
        VerifierChannel("verifier_1", "llm_review", "ctx_a", passed=True),
        VerifierChannel("verifier_2", "llm_review", "ctx_b", passed=True),
    ]
    ok_same_par, _ = evaluate_independent_verification(
        "alice", "llm_patch", "ctx_author", same_paradigm_diff_ctx
    )
    assert not ok_same_par

    dissimilar_channels = [
        VerifierChannel("formal_verifier", "lean4_oracle", "ctx_lean", passed=True),
        VerifierChannel("fuzz_verifier", "hypothesis_fuzz", "ctx_hyp", passed=True),
    ]
    ok_dissim, _ = evaluate_independent_verification(
        "alice", "llm_patch", "ctx_author", dissimilar_channels
    )
    assert ok_dissim


# ---------------------------------------------------------------------------
# Pattern 3: LM AGC Grammar & Flag Interlocks + Glueware Ratchet
#            (LMA790-3-LM Sec. 4.4.1.h, 4.4.1.ao, 4.4.13; NPR 7150.2D SWE-134)
# ---------------------------------------------------------------------------

R76_EXTENDED_VERBS: tuple[int, ...] = (
    41, 42, 43, 47, 48, 49, 55, 57, 63, 64, 67,
    70, 71, 72, 73, 82, 83, 85, 89, 90, 91, 92,
)
R76_EXTENDED_VERB_SET: frozenset[int] = frozenset(R76_EXTENDED_VERBS)
PROTECTED_PHASE_FLAGS: tuple[str, ...] = ("refsm", "surf", "aps", "cmoon", "lmoon")
BAILOUT_CODE_RE = re.compile(r"^3[0-7]{4}$")


@dataclass
class AgcInterlockMachine:
    """LM AGC R76 extended-verb interlock, V92 flight inhibition, and 3xxxx Bailout restart."""

    active_extended_verbs: list[int] = field(default_factory=list)
    nodop07: bool = False
    phase_flags: dict[str, bool] = field(
        default_factory=lambda: {name: False for name in PROTECTED_PHASE_FLAGS}
    )
    opr_err_light: bool = False
    bailout_count: int = 0

    def invoke_verb(self, verb: int) -> tuple[bool, str]:
        """Execute an R76 extended verb under mutual exclusion and nodop07 checks."""
        if verb not in R76_EXTENDED_VERB_SET:
            self.opr_err_light = True
            return False, f"unknown_extended_verb_{verb}"
        if verb == 92 and self.nodop07:
            self.opr_err_light = True
            return False, "v92_inhibited_when_nodop07_active"
        if len(self.active_extended_verbs) >= 1:
            self.opr_err_light = True
            return False, "r76_mutual_exclusion_active"
        self.active_extended_verbs.append(verb)
        self.opr_err_light = False
        return True, f"activated_v{verb}"

    def complete_active_verb(self) -> bool:
        """Finish the currently executing extended verb if one is active."""
        if not self.active_extended_verbs:
            return False
        self.active_extended_verbs.clear()
        return True

    def set_nodop07(self, active: bool) -> tuple[bool, str]:
        """V37 major program change: cannot toggle nodop07 while an R76 routine is active."""
        if self.active_extended_verbs:
            self.opr_err_light = True
            return False, "cannot_change_program_while_r76_active"
        self.nodop07 = active
        self.opr_err_light = False
        return True, "program_mode_updated"

    def set_phase_flag(self, flag: str, value: bool) -> None:
        """Set one of the 5 restart-protected phase flags."""
        if flag not in PROTECTED_PHASE_FLAGS:
            raise ValueError(f"Unknown phase flag: {flag}")
        self.phase_flags[flag] = value

    def bailout_restart(self, alarm_code: str) -> tuple[bool, str]:
        """Trigger a 3xxxx Bailout restart: shed extended verbs, preserve 5 phase flags."""
        if not BAILOUT_CODE_RE.match(alarm_code):
            return False, "invalid_3xxxx_bailout_code"
        self.active_extended_verbs.clear()
        self.opr_err_light = False
        self.bailout_count += 1
        return True, f"bailout_{alarm_code}_complete"


class R76InterlockStateMachine(RuleBasedStateMachine):
    """Hypothesis stateful model checking all 22 R76 extended verbs and Bailout restarts."""

    def __init__(self) -> None:
        super().__init__()
        self.agc = AgcInterlockMachine()

    @rule(verb=st.sampled_from(R76_EXTENDED_VERBS))
    def invoke_r76_verb(self, verb: int) -> None:
        was_empty = len(self.agc.active_extended_verbs) == 0
        was_nodop = self.agc.nodop07
        pre_active = list(self.agc.active_extended_verbs)

        ok, _ = self.agc.invoke_verb(verb)

        if verb == 92 and was_nodop:
            assert not ok
            assert self.agc.active_extended_verbs == pre_active
        elif not was_empty:
            assert not ok
            assert self.agc.active_extended_verbs == pre_active
        else:
            assert ok
            assert self.agc.active_extended_verbs == [verb]

    @rule()
    def complete_verb(self) -> None:
        self.agc.complete_active_verb()

    @rule(active=st.booleans())
    def set_nodop07(self, active: bool) -> None:
        was_active = bool(self.agc.active_extended_verbs)
        pre_nodop = self.agc.nodop07
        ok, _ = self.agc.set_nodop07(active)
        if was_active:
            assert not ok
            assert self.agc.nodop07 == pre_nodop
        else:
            assert ok
            assert self.agc.nodop07 == active

    @rule(flag=st.sampled_from(PROTECTED_PHASE_FLAGS), value=st.booleans())
    def update_phase_flag(self, flag: str, value: bool) -> None:
        self.agc.set_phase_flag(flag, value)

    @rule(oct_suffix=st.integers(min_value=0, max_value=0o7777))
    def trigger_3xxxx_bailout(self, oct_suffix: int) -> None:
        pre_flags = dict(self.agc.phase_flags)
        code = f"3{oct_suffix:04o}"
        ok, _ = self.agc.bailout_restart(code)
        assert ok
        assert self.agc.active_extended_verbs == []
        assert self.agc.phase_flags == pre_flags

    @invariant()
    def check_r76_and_phase_invariants(self) -> None:
        assert len(self.agc.active_extended_verbs) <= 1
        assert all(v in R76_EXTENDED_VERB_SET for v in self.agc.active_extended_verbs)
        if self.agc.nodop07:
            assert 92 not in self.agc.active_extended_verbs
        assert tuple(self.agc.phase_flags.keys()) == PROTECTED_PHASE_FLAGS


TestR76InterlockStateful = R76InterlockStateMachine.TestCase
TestR76InterlockStateful.settings = settings(
    max_examples=80,
    stateful_step_count=35,
    suppress_health_check=[HealthCheck.too_slow],
)


def test_pattern3_exhaustive_22_r76_verbs_and_all_32_phase_flag_combinations() -> None:
    """Exhaustively check all 22 R76 verbs, V92/nodop07, and all 32 protected-flag subsets."""
    assert len(R76_EXTENDED_VERBS) == 22

    # 1. Mutual exclusion across all 22 x 22 pairs.
    for first_verb in R76_EXTENDED_VERBS:
        for second_verb in R76_EXTENDED_VERBS:
            agc = AgcInterlockMachine()
            ok1, _ = agc.invoke_verb(first_verb)
            assert ok1
            ok2, reason2 = agc.invoke_verb(second_verb)
            assert not ok2
            assert reason2 == "r76_mutual_exclusion_active"
            assert agc.active_extended_verbs == [first_verb]

    # 2. V92 rejected whenever nodop07 is active, even when idle.
    agc_flight = AgcInterlockMachine(nodop07=True)
    ok_v92, reason_v92 = agc_flight.invoke_verb(92)
    assert not ok_v92
    assert reason_v92 == "v92_inhibited_when_nodop07_active"
    assert agc_flight.active_extended_verbs == []

    # 3. 3xxxx Bailout preserves all 2^5 = 32 combinations of protected flags while shedding active verb.
    for mask in range(32):
        flags = {
            name: bool((mask >> bit) & 1)
            for bit, name in enumerate(PROTECTED_PHASE_FLAGS)
        }
        verb = R76_EXTENDED_VERBS[mask % len(R76_EXTENDED_VERBS)]
        agc = AgcInterlockMachine(phase_flags=dict(flags))
        assert agc.invoke_verb(verb)[0]
        assert agc.bailout_restart("31201")[0]
        assert agc.active_extended_verbs == []
        assert agc.phase_flags == flags


def test_pattern3_glueware_dual_action_inhibit_and_opaque_handles() -> None:
    """Verify SWE-134d dual-action inhibit and opaque-handle path confinement."""
    workspace_handles = {"handle_alpha": "src/module_a.py", "handle_beta": "tests/test_a.py"}
    armed_token: str | None = None

    def glueware_dispatch(
        action: str, handle: str, confirm_token: str | None = None
    ) -> tuple[bool, str]:
        nonlocal armed_token
        if handle not in workspace_handles:
            return False, "rejected_unmapped_or_traversal_handle"
        if action == "arm_destructive":
            armed_token = f"arm:{handle}"
            return True, armed_token
        if action == "commit_destructive":
            if armed_token != f"arm:{handle}" or confirm_token != armed_token:
                return False, "dual_action_inhibit_required"
            armed_token = None
            return True, "committed"
        return False, "unknown_verb"

    assert not glueware_dispatch("arm_destructive", "../../etc/passwd")[0]
    assert not glueware_dispatch("commit_destructive", "handle_alpha", "arm:handle_alpha")[0]
    ok_arm, token = glueware_dispatch("arm_destructive", "handle_alpha")
    assert ok_arm
    assert not glueware_dispatch("commit_destructive", "handle_beta", token)[0]
    assert glueware_dispatch("commit_destructive", "handle_alpha", token)[0]


# ---------------------------------------------------------------------------
# Pattern 4: Boundary Canary Screening & Retroactive Suspect Quarantine
#            (NASA-STD-8739.4A Sec. 12.3.5b(3), 13.8.3; SR70-4053 Sec. 5.3)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CanaryReading:
    """Calibrated positive + negative canary and bidirectional drift measurements."""

    positive_passed: bool
    negative_caught: bool
    metric_delta: float = 0.0


@dataclass
class BatchArtifact:
    """Artifact produced inside a canary-bracketed batch."""

    artifact_id: str
    batch_id: int
    step_in_batch: int
    status: Literal["pending", "cleared", "suspect"] = "pending"


@dataclass
class BatchHarnessState:
    """Mutable test/fixture harness state subject to silent mid-batch corruption."""

    assertions_enabled: bool = True
    positive_fixture_valid: bool = True
    drift_bias: float = 0.0

    def sample_canary(self) -> CanaryReading:
        """Execute calibrated positive and negative canaries against live harness state."""
        return CanaryReading(
            positive_passed=self.positive_fixture_valid,
            negative_caught=self.assertions_enabled,
            metric_delta=self.drift_bias,
        )

    def inject_corruption(self, mode: str) -> None:
        """Silently corrupt the test/fixture harness mid-batch."""
        if mode == "disable_assertions":
            self.assertions_enabled = False
        elif mode == "break_positive_fixture":
            self.positive_fixture_valid = False
        elif mode == "positive_drift":
            self.drift_bias = 0.12
        elif mode == "negative_drift":
            self.drift_bias = -0.12
        else:
            raise ValueError(f"Unknown corruption mode: {mode}")


class CanaryQuarantinePipeline:
    """Enforces start/end calibrated canaries and retroactive suspect quarantine."""

    def __init__(self, drift_tolerance: float = 0.05) -> None:
        self.drift_tolerance = drift_tolerance
        self.artifacts: list[BatchArtifact] = []
        self.last_clean_checkpoint_idx: int = 0
        self.quarantine_events: list[dict[str, Any]] = []

    def check_canary(self, reading: CanaryReading) -> tuple[bool, str]:
        """Enforce positive pass, negative rejection, and bidirectional drift limits."""
        if not reading.positive_passed:
            return False, "positive_canary_failed"
        if not reading.negative_caught:
            return False, "negative_canary_bypassed"
        if abs(reading.metric_delta) > self.drift_tolerance:
            direction = "positive" if reading.metric_delta > 0 else "negative"
            return False, f"bidirectional_drift_{direction}_exceeded"
        return True, "canary_clean"

    def run_batch_with_harness(
        self,
        batch_id: int,
        batch_size: int,
        harness: BatchHarnessState,
        corrupt_at_step: int | None = None,
        corruption_mode: str | None = None,
    ) -> tuple[bool, str]:
        """Run one batch bracketed by live start/end canaries with optional step-k corruption."""
        ok_start, start_reason = self.check_canary(harness.sample_canary())
        if not ok_start:
            self._quarantine_since_checkpoint(batch_id, start_reason)
            return False, start_reason

        for step in range(batch_size):
            if corrupt_at_step is not None and step == corrupt_at_step:
                assert corruption_mode is not None
                harness.inject_corruption(corruption_mode)
            self.artifacts.append(
                BatchArtifact(
                    artifact_id=f"b{batch_id}_item_{step}",
                    batch_id=batch_id,
                    step_in_batch=step,
                    status="pending",
                )
            )

        ok_end, end_reason = self.check_canary(harness.sample_canary())
        if not ok_end:
            self._quarantine_since_checkpoint(batch_id, end_reason)
            return False, end_reason

        for idx in range(self.last_clean_checkpoint_idx, len(self.artifacts)):
            self.artifacts[idx].status = "cleared"
        self.last_clean_checkpoint_idx = len(self.artifacts)
        return True, "batch_cleared"

    def _quarantine_since_checkpoint(self, batch_id: int, reason: str) -> None:
        """NASA-STD-8739.4A Sec. 12.3.5b(3): quarantine every unit since last clean checkpoint."""
        quarantined_ids: list[str] = []
        for idx in range(self.last_clean_checkpoint_idx, len(self.artifacts)):
            self.artifacts[idx].status = "suspect"
            quarantined_ids.append(self.artifacts[idx].artifact_id)
        self.quarantine_events.append(
            {
                "batch_id": batch_id,
                "reason": reason,
                "quarantined_count": len(quarantined_ids),
            }
        )


@given(
    prior_clean_batches=st.lists(st.integers(min_value=1, max_value=10), min_size=0, max_size=4),
    corrupted_batch_size=st.integers(min_value=1, max_value=25),
    inject_step=st.integers(min_value=0, max_value=24),
    corruption_mode=st.sampled_from(
        [
            "disable_assertions",
            "break_positive_fixture",
            "positive_drift",
            "negative_drift",
        ]
    ),
)
@settings(max_examples=120)
def test_pattern4_canary_detects_mid_batch_corruption_and_quarantines(
    prior_clean_batches: list[int],
    corrupted_batch_size: int,
    inject_step: int,
    corruption_mode: str,
) -> None:
    """Mid-batch silent corruption is detected 100% and quarantines only post-checkpoint items."""
    pipeline = CanaryQuarantinePipeline(drift_tolerance=0.05)
    harness = BatchHarnessState()

    for b_idx, b_size in enumerate(prior_clean_batches):
        ok, _ = pipeline.run_batch_with_harness(b_idx, b_size, harness)
        assert ok

    prior_cleared_count = sum(prior_clean_batches)
    corrupt_batch_id = len(prior_clean_batches)
    k = inject_step % corrupted_batch_size

    batch_ok, _ = pipeline.run_batch_with_harness(
        batch_id=corrupt_batch_id,
        batch_size=corrupted_batch_size,
        harness=harness,
        corrupt_at_step=k,
        corruption_mode=corruption_mode,
    )
    assert not batch_ok, f"Failed to detect corruption injected at step {k}"

    prior_items = pipeline.artifacts[:prior_cleared_count]
    post_checkpoint_items = pipeline.artifacts[prior_cleared_count:]

    assert len(prior_items) == prior_cleared_count
    assert len(post_checkpoint_items) == corrupted_batch_size
    assert all(item.status == "cleared" for item in prior_items)
    assert all(item.status == "suspect" for item in post_checkpoint_items)


def test_pattern4_non_destructive_seating_probe_cap() -> None:
    """Verify NASA-STD-8739.4A Sec. 13.8.3 non-destructive probe cap at 80% tensile limit."""

    def run_seating_probe(applied_force: float, min_tensile_rating: float) -> bool:
        return applied_force <= 0.80 * min_tensile_rating

    assert run_seating_probe(80.0, 100.0)
    assert not run_seating_probe(80.01, 100.0)


# ---------------------------------------------------------------------------
# Pattern 5: ADAMS Passive Ring Buffer (4096 cap) + CTS First-Failure Lockout
#            (SR70-4053 Sec. 3.3.2-3.3.3; LMA790-3-LM Sec. 4.4.11)
# ---------------------------------------------------------------------------

ADAMS_BUFFER_CAP = 4096
V05_N09_ALARM_RING_SLOTS = 3


class AdamsCtsRecorder:
    """Passive 4096-entry ADAMS pre-failure ring buffer paired with CTS first-failure lockout."""

    def __init__(self, capacity: int = ADAMS_BUFFER_CAP) -> None:
        self.capacity = capacity
        self._ring: deque[tuple[int, str]] = deque(maxlen=capacity)
        self.cts_locked: bool = False
        self.latched_root_alarm: str | None = None
        self.v05_n09_ring: list[str] = []
        self.seq: int = 0
        self.dropped_cascade_alarms: int = 0

    def record_telemetry(self, event: str) -> bool:
        """Record passive pre-failure telemetry until CTS first-failure lockout freezes buffer."""
        if self.cts_locked:
            return False
        self._ring.append((self.seq, event))
        self.seq += 1
        return True

    def raise_alarm(self, alarm_code: str) -> bool:
        """Latch first root alarm in CTS + V05 N09 and freeze pre-failure ring against cascades."""
        if not self.cts_locked:
            self.cts_locked = True
            self.latched_root_alarm = alarm_code
            if len(self.v05_n09_ring) < V05_N09_ALARM_RING_SLOTS:
                self.v05_n09_ring.append(alarm_code)
            return True

        self.dropped_cascade_alarms += 1
        return False

    def snapshot(self) -> list[tuple[int, str]]:
        """Return immutable snapshot of retained pre-failure ring buffer."""
        return list(self._ring)


class UnlockedAlarmBuffer:
    """Negative control: ring buffer without CTS lockout overwrites root alarm and history."""

    def __init__(self, capacity: int = ADAMS_BUFFER_CAP) -> None:
        self._ring: deque[tuple[int, str]] = deque(maxlen=capacity)
        self.latest_alarm: str | None = None
        self.seq: int = 0

    def record_telemetry(self, event: str) -> None:
        self._ring.append((self.seq, event))
        self.seq += 1

    def raise_alarm(self, alarm_code: str) -> None:
        self.latest_alarm = alarm_code
        self._ring.append((self.seq, f"ALARM:{alarm_code}"))
        self.seq += 1


@given(
    pre_failure_len=st.integers(min_value=1, max_value=4500),
    root_alarm=st.sampled_from(["ROOT_BUS_TIMEOUT", "ROOT_PARITY_ERR", "ROOT_CAS_MISMATCH"]),
    cascade_count=st.integers(min_value=1, max_value=5000),
)
@settings(max_examples=40, suppress_health_check=[HealthCheck.too_slow])
def test_pattern5_adams_cts_lockout_preserves_root_alarm_and_pre_failure_context(
    pre_failure_len: int,
    root_alarm: str,
    cascade_count: int,
) -> None:
    """CTS latches first root alarm and freezes ADAMS 4096 buffer against cascade storms."""
    rec = AdamsCtsRecorder(capacity=ADAMS_BUFFER_CAP)

    for idx in range(pre_failure_len):
        assert rec.record_telemetry(f"frame_{idx}")

    assert len(rec.snapshot()) == min(pre_failure_len, ADAMS_BUFFER_CAP)
    assert rec.raise_alarm(root_alarm)

    frozen_snapshot = rec.snapshot()
    oldest_expected_seq = max(0, pre_failure_len - ADAMS_BUFFER_CAP)
    assert frozen_snapshot[0] == (oldest_expected_seq, f"frame_{oldest_expected_seq}")

    for c_idx in range(cascade_count):
        accepted = rec.raise_alarm(f"CASCADE_{c_idx % 17}")
        assert not accepted
        assert not rec.record_telemetry(f"noise_{c_idx}")

    assert rec.cts_locked
    assert rec.latched_root_alarm == root_alarm
    assert rec.v05_n09_ring[0] == root_alarm
    assert rec.dropped_cascade_alarms == cascade_count
    assert len(rec.snapshot()) <= ADAMS_BUFFER_CAP
    assert rec.snapshot() == frozen_snapshot


def test_pattern5_unlocked_control_loses_context_under_cascade_storm() -> None:
    """Demonstrate that without CTS lockout, a >= 4096 cascade storm destroys pre-failure context."""
    unlocked = UnlockedAlarmBuffer(capacity=ADAMS_BUFFER_CAP)
    for idx in range(100):
        unlocked.record_telemetry(f"pre_{idx}")
    unlocked.raise_alarm("ROOT_FAILURE")
    for idx in range(ADAMS_BUFFER_CAP + 50):
        unlocked.raise_alarm(f"CASCADE_{idx}")

    assert unlocked.latest_alarm != "ROOT_FAILURE"
    assert not any(ev.startswith("pre_") for _, ev in unlocked._ring)


# ---------------------------------------------------------------------------
# Pattern 6: Cross-Boundary ICD Freeze, 6-IRN / 90-Day Rollup & N-2 Rollback
#            (NHB 8040.2 Ex. IX 6.4.2, Ex. XX 6.2.6, Ex. XIX 10.2)
# ---------------------------------------------------------------------------

MAX_PENDING_IRNS = 6
MAX_IRN_AGE_DAYS = 90
ROLLBACK_PRIOR_VERSIONS = 2


@dataclass
class IcdConfigurationController:
    """Tracks dual co-chair ICD control, IRN consolidation debt ceilings, and N-2 rollback."""

    chair_a: str = "chair_node_a"
    chair_b: str = "chair_node_b"
    version_counter: int = 1
    current_icd_hash: str = field(default_factory=lambda: artifact_hash("icd_v1"))
    pending_irns: list[str] = field(default_factory=list)
    age_days: int = 0
    master_stack: list[tuple[int, str]] = field(init=False)
    dissent_log: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.master_stack = [(self.version_counter, self.current_icd_hash)]

    def needs_forced_rollup(self) -> bool:
        """NHB 8040.2 Ex. XX 6.2.6: rollup triggers at 6 IRNs or 90 days."""
        return len(self.pending_irns) >= MAX_PENDING_IRNS or self.age_days >= MAX_IRN_AGE_DAYS

    def propose_icd_mutation(self, new_hash: str, approvals: set[str]) -> tuple[bool, str]:
        """Reject unilateral ICD changes lacking dual co-chair approval."""
        if not {self.chair_a, self.chair_b}.issubset(approvals):
            return False, "unilateral_icd_mutation_rejected"
        self.version_counter += 1
        self.current_icd_hash = new_hash
        self.pending_irns.clear()
        self.age_days = 0
        self.master_stack.append((self.version_counter, new_hash))
        if len(self.master_stack) > 1 + ROLLBACK_PRIOR_VERSIONS:
            self.master_stack = self.master_stack[-(1 + ROLLBACK_PRIOR_VERSIONS) :]
        return True, f"icd_master_v{self.version_counter}"

    def add_irn(self, irn_id: str, approvals: set[str], elapsed_days: int = 0) -> tuple[bool, str]:
        """Admit a delta IRN only with dual co-chair approval and below the debt ceiling."""
        if not {self.chair_a, self.chair_b}.issubset(approvals):
            return False, "unilateral_irn_rejected"
        if elapsed_days < 0:
            raise ValueError("elapsed_days cannot be negative")
        if self.needs_forced_rollup():
            return False, "forced_icd_rollup_required"
        if self.age_days + elapsed_days >= MAX_IRN_AGE_DAYS:
            self.age_days += elapsed_days
            return False, "forced_icd_rollup_required_at_90_days"
        self.age_days += elapsed_days
        self.pending_irns.append(irn_id)
        return True, "irn_admitted"

    def advance_days(self, days: int) -> None:
        """Advance elapsed days since baseline / oldest open IRN."""
        if days < 0:
            raise ValueError("days cannot be negative")
        self.age_days += days

    def consolidate_rollup(self, new_hash: str, approvals: set[str]) -> tuple[bool, str]:
        """Consolidate pending IRNs into a clean master ICD release."""
        return self.propose_icd_mutation(new_hash, approvals)

    def rollback_to_prior(self, steps_back: int) -> tuple[bool, str]:
        """NHB 8040.2 Ex. XIX 10.2: rollback up to N-2 (latest + 2 prior versions)."""
        if steps_back < 0 or steps_back > ROLLBACK_PRIOR_VERSIONS:
            return False, "beyond_n_minus_2_retention_limit"
        if steps_back >= len(self.master_stack):
            return False, "insufficient_version_history"
        target_ver, target_hash = self.master_stack[-1 - steps_back]
        self.current_icd_hash = target_hash
        return True, f"rolled_back_to_v{target_ver}"

    def non_voting_board_decide(
        self,
        chair: str,
        chair_decision: str,
        member_votes: dict[str, str],
        dissents: list[dict[str, str]],
    ) -> dict[str, Any]:
        """NHB 8040.2 Ex. IX 6.4.2: non-voting board follows chair while recording dissents."""
        record = {
            "chair": chair,
            "decision": chair_decision,
            "member_tally": dict(member_votes),
            "dissents": list(dissents),
        }
        self.dissent_log.extend(dissents)
        return record


@given(
    approvals=st.sets(
        st.sampled_from(["chair_node_a", "chair_node_b", "member_c", "agent_x"]),
        max_size=4,
    )
)
@settings(max_examples=80)
def test_pattern6_unilateral_icd_mutation_rejected(approvals: set[str]) -> None:
    """ICD changes succeed if and only if both co-chairs approve."""
    ctrl = IcdConfigurationController()
    initial_hash = ctrl.current_icd_hash
    new_hash = artifact_hash("icd_proposed")
    ok, _ = ctrl.propose_icd_mutation(new_hash, approvals)

    has_dual_approval = {"chair_node_a", "chair_node_b"}.issubset(approvals)
    assert ok == has_dual_approval
    if not has_dual_approval:
        assert ctrl.current_icd_hash == initial_hash
    else:
        assert ctrl.current_icd_hash == new_hash


@given(
    irn_count=st.integers(min_value=0, max_value=10),
    days_elapsed=st.integers(min_value=0, max_value=120),
)
@settings(max_examples=120)
def test_pattern6_forced_rollup_triggers_at_6_irns_or_90_days(
    irn_count: int, days_elapsed: int
) -> None:
    """Forced ICD rollup triggers iff pending IRNs >= 6 or age >= 90 days."""
    ctrl = IcdConfigurationController()
    both = {"chair_node_a", "chair_node_b"}

    for idx in range(min(irn_count, MAX_PENDING_IRNS)):
        ok, _ = ctrl.add_irn(f"IRN-{idx + 1}", both)
        assert ok

    if irn_count > MAX_PENDING_IRNS:
        extra_ok, reason = ctrl.add_irn(f"IRN-{irn_count}", both)
        assert not extra_ok
        assert reason == "forced_icd_rollup_required"

    ctrl.advance_days(days_elapsed)
    expected_rollup = (min(irn_count, MAX_PENDING_IRNS) >= 6) or (days_elapsed >= 90)
    assert ctrl.needs_forced_rollup() == expected_rollup

    if expected_rollup:
        blocked_ok, _ = ctrl.add_irn("IRN-OVER-CEILING", both)
        assert not blocked_ok
        rolled_ok, _ = ctrl.consolidate_rollup(artifact_hash("consolidated"), both)
        assert rolled_ok
        assert not ctrl.needs_forced_rollup()
        assert ctrl.pending_irns == []


@given(num_releases=st.integers(min_value=1, max_value=20))
@settings(max_examples=40)
def test_pattern6_n_minus_2_rollback_stack_retains_latest_plus_two(num_releases: int) -> None:
    """Master version stack retains latest + 2 prior versions and rejects deeper rollback."""
    ctrl = IcdConfigurationController()
    both = {"chair_node_a", "chair_node_b"}
    published: list[tuple[int, str]] = [(1, ctrl.current_icd_hash)]

    for idx in range(2, num_releases + 2):
        h = artifact_hash(f"master_v{idx}")
        ok, _ = ctrl.propose_icd_mutation(h, both)
        assert ok
        published.append((idx, h))

    expected_window = published[-3:]
    assert ctrl.master_stack == expected_window
    assert len(ctrl.master_stack) == min(len(published), 3)

    if len(published) >= 3:
        ok_n1, _ = ctrl.rollback_to_prior(1)
        assert ok_n1
        assert ctrl.current_icd_hash == published[-2][1]

        ok_n2, _ = ctrl.rollback_to_prior(2)
        assert ok_n2
        assert ctrl.current_icd_hash == published[-3][1]

    ok_n3, reason_n3 = ctrl.rollback_to_prior(3)
    assert not ok_n3
    assert reason_n3 == "beyond_n_minus_2_retention_limit"


def test_pattern6_non_voting_board_preserves_dissents() -> None:
    """Board chair decision overrides minority/majority votes while permanently logging dissents."""
    ctrl = IcdConfigurationController()
    res = ctrl.non_voting_board_decide(
        chair="program_lead",
        chair_decision="freeze_schema",
        member_votes={"m1": "defer", "m2": "defer", "m3": "freeze_schema"},
        dissents=[{"member": "m1", "rationale": "migration latency concern"}],
    )
    assert res["decision"] == "freeze_schema"
    assert len(ctrl.dissent_log) == 1
    assert ctrl.dissent_log[0]["member"] == "m1"


# ---------------------------------------------------------------------------
# F12 Framing Negative Test: Syntactic (1, 9) Lookup Accepts Misframed Bug
# ---------------------------------------------------------------------------


def test_f12_syntactic_lookup_accepts_misframed_concurrency_bug() -> None:
    """Constructive F12 falsifier: (1, 9) in matrix v1 passes syntactic checks for a concurrency bug."""
    ctrl = GuardedSqliteController(wip_limit=2, db_path=":memory:")
    try:
        # 1. Classical physical matrix v1 maps (1, 9) = (Weight of moving object, Speed) -> [2, 8, 15, 38].
        lookup_res = ctrl.triz_lookup(TRIZ_MATRIX_V1_VERSION, 1, 9)
        assert lookup_res.ok
        assert tuple(lookup_res.principles) == TRIZ_MATRIX_V1[(1, 9)] == (2, 8, 15, 38)

        # 2. Agent misframes a zombie-lease concurrency bug (F7) as classical (1, 9) and runs TRIZ pipeline.
        misframed_state = TrizState(
            stage="matrix",
            approved_stages=[
                "intake",
                "functional",
                "root_cause",
                "contradiction",
                "matrix",
            ],
            matrix_version=TRIZ_MATRIX_V1_VERSION,
            improving=1,
            worsening=9,
            principles=list(lookup_res.principles),
        )
        synth_res = ctrl.triz_step(misframed_state, {"type": "synthesize_solutions"})

        # Syntactic workflow/matrix guard accepts the misframed problem cleanly (`ok=True`).
        assert synth_res.ok
        assert synth_res.state is not None
        assert synth_res.state.stage == "solutions"
    finally:
        ctrl.close()

    # 3. Domain contrast: physical parameters (1, 9) belong to physical dynamics, not concurrency safety.
    classical_domains = {1: "physical_weight", 9: "physical_speed"}
    concurrency_bug_domain = "state_determinism_concurrency_safety"
    assert concurrency_bug_domain not in classical_domains.values()
