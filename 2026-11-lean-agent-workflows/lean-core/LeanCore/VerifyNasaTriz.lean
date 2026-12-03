import LeanCore.NasaTriz

/-
  Axiom audit script verifying that all headline theorems and worked examples
  in `LeanCore.NasaTriz` depend solely on standard Lean axioms (or zero axioms),
  with zero `sorryAx` or custom axioms.
-/

-- Pattern 1: Graded Assurance Classes & NHB 8040.2 Class II Bugfix Exception
#print axioms LeanCore.NasaTriz.high_water_mark_ge_all
#print axioms LeanCore.NasaTriz.safety_critical_never_classE
#print axioms LeanCore.NasaTriz.class2_bugfix_preserves_part1
#print axioms LeanCore.NasaTriz.swe021_prototype_escalation_example
#print axioms LeanCore.NasaTriz.nhb8040_class2_vs_class1_example

-- Pattern 2: Independent Verification & Dissimilar Redundancy
#print axioms LeanCore.NasaTriz.admitApproval_preserves_wf
#print axioms LeanCore.NasaTriz.no_self_or_common_mode_approval
#print axioms LeanCore.NasaTriz.audit_no_self_or_common_mode_approval
#print axioms LeanCore.NasaTriz.common_mode_identical_prompt_rejected

-- Pattern 3: LM AGC Grammar & Flag Interlocks (R76, V92, Bailout)
#print axioms LeanCore.NasaTriz.r76_verb_count
#print axioms LeanCore.NasaTriz.agc_step_preserves_wf
#print axioms LeanCore.NasaTriz.agc_trace_preserves_wf
#print axioms LeanCore.NasaTriz.r76_mutual_exclusion
#print axioms LeanCore.NasaTriz.v92_inhibited_in_flight
#print axioms LeanCore.NasaTriz.bailout_preserves_phase_and_sheds_ext_verb
#print axioms LeanCore.NasaTriz.lm_v92_inhibited_after_v37_example

-- Pattern 4: Boundary Canary Screening & Retroactive Suspect Quarantine
#print axioms LeanCore.NasaTriz.initBatchState_wf
#print axioms LeanCore.NasaTriz.batch_step_preserves_wf
#print axioms LeanCore.NasaTriz.batch_trace_preserves_wf
#print axioms LeanCore.NasaTriz.retroactive_quarantine_complete
#print axioms LeanCore.NasaTriz.fc75_and_pulltest_quarantine_example

-- Pattern 6: Cross-Boundary ICD Debt Ceilings & N-2 Rollback Retention
#print axioms LeanCore.NasaTriz.icd_step_preserves_wf
#print axioms LeanCore.NasaTriz.icd_trace_preserves_wf
#print axioms LeanCore.NasaTriz.icd_debt_ceiling_preserved
#print axioms LeanCore.NasaTriz.n_minus_2_release_history_retained
#print axioms LeanCore.NasaTriz.nhb8040_icd_rollup_and_n_minus_2_example

-- Out-of-TCB Theorem: F12 Pre-Formal Parameter Framing Error
#print axioms LeanCore.NasaTriz.syntactic_guard_blind_to_intent
#print axioms LeanCore.NasaTriz.framing_error_outside_tcb
