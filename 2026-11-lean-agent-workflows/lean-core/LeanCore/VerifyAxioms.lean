import LeanCore.Workflow
import LeanCore.DagPolicy
import LeanCore.Triz

/-
  Axiom audit script verifying that all headline theorems depend solely
  on standard Lean axioms (or zero axioms), with zero `sorryAx` or custom axioms.
-/

#print axioms LeanCore.Workflow.init_wf
#print axioms LeanCore.Workflow.step_preserves_wf
#print axioms LeanCore.Workflow.trace_preserves_wf
#print axioms LeanCore.Workflow.no_self_approval_reachable
#print axioms LeanCore.Workflow.wip_never_exceeded
#print axioms LeanCore.Workflow.merge_requires_exact_hash_evidence

#print axioms LeanCore.DagPolicy.invalidate_complete
#print axioms LeanCore.DagPolicy.invalidate_sound
#print axioms LeanCore.DagPolicy.forbid_trumps_permit
#print axioms LeanCore.DagPolicy.conflict_of_interest_denied
#print axioms LeanCore.DagPolicy.default_deny

#print axioms LeanCore.Triz.triz_step_preserves_wf
#print axioms LeanCore.Triz.triz_revision_clears_stale_solutions
#print axioms LeanCore.Triz.triz_lookup_deterministic
