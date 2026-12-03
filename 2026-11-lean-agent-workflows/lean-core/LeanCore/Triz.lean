/-
  Domain 4: TRIZ-Guided Analysis Pipeline.
  Models the 7-stage gated workflow, versioned 39x39 contradiction matrix lookup,
  backward revision invalidation, and disjoint checked vs. open constraint tracking.
-/

namespace LeanCore.Triz

/-- Ordered workflow stages in the TRIZ pipeline. -/
inductive TrizStage where
  | intake
  | functional
  | root_cause
  | contradiction
  | matrix
  | solutions
  | validation
  deriving Repr, DecidableEq

namespace TrizStage

/-- Numeric stage index used for gating and backward-revision truncation. -/
def rank : TrizStage → Nat
  | .intake => 0
  | .functional => 1
  | .root_cause => 2
  | .contradiction => 3
  | .matrix => 4
  | .solutions => 5
  | .validation => 6

/-- Next stage in the sequential TRIZ pipeline. -/
def next : TrizStage → Option TrizStage
  | .intake => some .functional
  | .functional => some .root_cause
  | .root_cause => some .contradiction
  | .contradiction => some .matrix
  | .matrix => some .solutions
  | .solutions => some .validation
  | .validation => none

end TrizStage

/-- Pinned matrix table version identifier. -/
def currentMatrixVersion : String := "v1"

/-- Seeded subset of standard Altshuller 39x39 contradiction matrix cells. -/
def matrixV1 : List ((Nat × Nat) × List Nat) :=
  [ ((1, 9), [2, 8, 15, 38])
  , ((2, 14), [28, 2, 10, 27])
  , ((9, 39), [10, 13, 28, 38])
  , ((10, 14), [35, 10, 14, 27])
  , ((10, 26), [35, 14])
  , ((12, 14), [30, 14, 10, 40])
  , ((14, 27), [11, 3])
  , ((15, 39), [35, 10, 2, 18])
  , ((27, 39), [1, 35, 29, 38])
  , ((33, 39), [15, 1, 28])
  , ((35, 39), [35, 28, 6, 37])
  , ((36, 39), [12, 17, 28, 24])
  ]

/-- Deterministic versioned lookup against the contradiction matrix. -/
def lookupMatrix (version : String) (improving worsening : Nat) : Except String (List Nat) :=
  if version ≠ currentMatrixVersion then
    .error s!"unknown matrix version: {version}"
  else if improving < 1 ∨ improving > 39 ∨ worsening < 1 ∨ worsening > 39 ∨ improving = worsening then
    .error s!"invalid contradiction parameters ({improving}, {worsening})"
  else
    match matrixV1.find? (fun entry => decide (entry.1 = (improving, worsening))) with
    | some (_, principles) => .ok principles
    | none => .error s!"no matrix entry for ({improving}, {worsening}) in {version}"

/-- Pipeline state for a single TRIZ engineering analysis session. -/
structure TrizState where
  stage : TrizStage := .intake
  approvedStages : List TrizStage := []
  rootCause : Option String := none
  contradiction : Option (Nat × Nat) := none
  matrixVersion : String := currentMatrixVersion
  selectedPrinciples : List Nat := []
  solutions : List String := []
  checkedConstraints : List String := []
  openConstraints : List String := []
  deriving Repr, DecidableEq, BEq

/-- Actions supported by the TRIZ pipeline transition machine. -/
inductive TrizAction where
  | advance
  | approve_stage (stage : TrizStage)
  | revise_root_cause (newCause : String)
  | revise_contradiction (improving worsening : Nat)
  | lookup_matrix (version : String) (improving worsening : Nat)
  | propose_solution (solution : String)
  deriving Repr, DecidableEq, BEq

/-- Valid 39x39 contradiction parameter pair predicate. -/
def ValidContradiction (c : Nat × Nat) : Prop :=
  1 ≤ c.1 ∧ c.1 ≤ 39 ∧ 1 ≤ c.2 ∧ c.2 ≤ 39 ∧ c.1 ≠ c.2

private def validContradictionB (i w : Nat) : Bool :=
  decide (1 ≤ i ∧ i ≤ 39 ∧ 1 ≤ w ∧ w ≤ 39 ∧ i ≠ w)

/-- Pipeline invariant enforcing stage gating, matrix provenance, and stale-data erasure. -/
def TrizWellFormed (s : TrizState) : Prop :=
  s.matrixVersion = currentMatrixVersion ∧
  (∀ st ∈ s.approvedStages, st.rank ≤ s.stage.rank) ∧
  (s.stage.rank ≥ 1 → .intake ∈ s.approvedStages) ∧
  (s.stage.rank ≥ 2 → .functional ∈ s.approvedStages) ∧
  (s.stage.rank ≥ 3 → .root_cause ∈ s.approvedStages ∧ s.rootCause.isSome = true) ∧
  (s.stage.rank ≥ 4 →
    .contradiction ∈ s.approvedStages ∧
    ∃ c, s.contradiction = some c ∧ ValidContradiction c) ∧
  (s.stage.rank ≥ 5 →
    .matrix ∈ s.approvedStages ∧
    s.selectedPrinciples ≠ [] ∧
    ∃ c, s.contradiction = some c ∧ lookupMatrix s.matrixVersion c.1 c.2 = .ok s.selectedPrinciples) ∧
  (s.stage.rank ≥ 6 → .solutions ∈ s.approvedStages ∧ s.solutions ≠ []) ∧
  (.root_cause ∈ s.approvedStages → s.rootCause.isSome = true) ∧
  (.contradiction ∈ s.approvedStages → ∃ c, s.contradiction = some c ∧ ValidContradiction c) ∧
  (.matrix ∈ s.approvedStages →
    s.selectedPrinciples ≠ [] ∧
    ∃ c, s.contradiction = some c ∧ lookupMatrix s.matrixVersion c.1 c.2 = .ok s.selectedPrinciples) ∧
  (.solutions ∈ s.approvedStages → s.solutions ≠ []) ∧
  (s.solutions ≠ [] →
    s.stage.rank ≥ 5 ∧
    .root_cause ∈ s.approvedStages ∧
    .contradiction ∈ s.approvedStages ∧
    .matrix ∈ s.approvedStages) ∧
  (s.selectedPrinciples ≠ [] →
    s.stage.rank ≥ 4 ∧
    .root_cause ∈ s.approvedStages ∧
    .contradiction ∈ s.approvedStages) ∧
  (∀ c ∈ s.checkedConstraints, c ∉ s.openConstraints)

/-- Default initial TRIZ state at the `intake` stage. -/
def initTrizState : TrizState := {}

private def checkStageGate (s : TrizState) : Except String Unit :=
  match s.stage with
  | .intake | .functional | .validation => .ok ()
  | .root_cause =>
    if s.rootCause.isSome then .ok ()
    else .error "cannot approve root_cause before setting rootCause"
  | .contradiction =>
    match s.contradiction with
    | some (i, w) =>
      if validContradictionB i w then .ok ()
      else .error "invalid contradiction coordinates"
    | none => .error "cannot approve contradiction before setting parameters"
  | .matrix =>
    match s.contradiction with
    | none => .error "missing contradiction for matrix approval"
    | some (i, w) =>
      match lookupMatrix s.matrixVersion i w with
      | .error e => .error e
      | .ok ps =>
        if s.selectedPrinciples = ps ∧ !ps.isEmpty then .ok ()
        else .error "selectedPrinciples must match current matrix lookup"
  | .solutions =>
    if !s.solutions.isEmpty then .ok ()
    else .error "cannot approve solutions stage with empty solutions"

/-- Execute one guarded step of the TRIZ pipeline state machine. -/
def trizStep (s : TrizState) (a : TrizAction) : Except String TrizState :=
  match a with
  | .approve_stage st =>
    if s.stage = st then
      match checkStageGate s with
      | .error e => .error e
      | .ok () =>
        let approved' := if st ∈ s.approvedStages then s.approvedStages else st :: s.approvedStages
        .ok { s with approvedStages := approved' }
    else
      .error s!"stage mismatch: current stage is {reprStr s.stage}"

  | .advance =>
    if s.stage ∈ s.approvedStages then
      match s.stage.next with
      | none => .error "already at final validation stage"
      | some nxt => .ok { s with stage := nxt }
    else
      .error s!"current stage {reprStr s.stage} must be approved before advancing"

  | .revise_root_cause newCause =>
    if s.stage.rank ≥ 2 then
      .ok {
        s with
        stage := .root_cause
        approvedStages := s.approvedStages.filter (fun st => decide (st.rank < 2))
        rootCause := some newCause
        contradiction := none
        selectedPrinciples := []
        solutions := []
      }
    else
      .error "cannot revise root cause before reaching root_cause stage"

  | .revise_contradiction improving worsening =>
    if s.stage.rank ≥ 3 then
      if validContradictionB improving worsening then
        .ok {
          s with
          stage := .contradiction
          approvedStages := s.approvedStages.filter (fun st => decide (st.rank < 3))
          contradiction := some (improving, worsening)
          selectedPrinciples := []
          solutions := []
        }
      else
        .error s!"invalid contradiction parameters ({improving}, {worsening})"
    else
      .error "cannot revise contradiction before reaching contradiction stage"

  | .lookup_matrix version improving worsening =>
    if s.stage = .matrix then
      if version = s.matrixVersion then
        if s.contradiction = some (improving, worsening) then
          match lookupMatrix version improving worsening with
          | .error e => .error e
          | .ok ps =>
            if !ps.isEmpty then
              .ok {
                s with
                selectedPrinciples := ps
                approvedStages := s.approvedStages.filter (fun st => decide (st.rank < 4))
                solutions := []
              }
            else
              .error "matrix returned empty principle set"
        else
          .error "lookup parameters do not match active contradiction"
      else
        .error s!"matrix version mismatch: expected {s.matrixVersion}, got {version}"
    else
      .error s!"lookup_matrix requires matrix stage, got {reprStr s.stage}"

  | .propose_solution solution =>
    if s.stage = .solutions ∧
       .root_cause ∈ s.approvedStages ∧
       .contradiction ∈ s.approvedStages ∧
       .matrix ∈ s.approvedStages ∧
       s.rootCause.isSome ∧
       s.contradiction.isSome ∧
       !s.selectedPrinciples.isEmpty then
      .ok { s with solutions := s.solutions ++ [solution] }
    else
      .error s!"propose_solution requires approved root_cause, contradiction, and matrix at solutions stage"

/-! ### Headline TRIZ Theorems -/

/-- The default initial TRIZ state is well-formed. -/
theorem triz_init_wf : TrizWellFormed initTrizState := by
  simp [TrizWellFormed, initTrizState, TrizStage.rank, currentMatrixVersion]

private theorem checkStageGate_sound {s : TrizState} (h : checkStageGate s = .ok ()) :
    (s.stage = .root_cause → s.rootCause.isSome = true) ∧
    (s.stage = .contradiction → ∃ c, s.contradiction = some c ∧ ValidContradiction c) ∧
    (s.stage = .matrix →
      s.selectedPrinciples ≠ [] ∧
      ∃ c, s.contradiction = some c ∧ lookupMatrix s.matrixVersion c.1 c.2 = .ok s.selectedPrinciples) ∧
    (s.stage = .solutions → s.solutions ≠ []) := by
  refine ⟨?_, ?_, ?_, ?_⟩
  · intro hSt
    simp only [checkStageGate, hSt] at h
    split at h
    · assumption
    · simp at h
  · intro hSt
    simp only [checkStageGate, hSt] at h
    cases hCon : s.contradiction with
    | none => simp [hCon] at h
    | some iw =>
      rcases iw with ⟨i, w⟩
      simp only [hCon] at h
      split at h
      · next hValid =>
        refine ⟨(i, w), rfl, ?_⟩
        unfold ValidContradiction
        simpa [validContradictionB] using hValid
      · simp at h
  · intro hSt
    simp only [checkStageGate, hSt] at h
    cases hCon : s.contradiction with
    | none => simp [hCon] at h
    | some iw =>
      rcases iw with ⟨i, w⟩
      simp only [hCon] at h
      cases hLuk : lookupMatrix s.matrixVersion i w with
      | error e => simp [hLuk] at h
      | ok ps =>
        simp only [hLuk] at h
        split at h
        · next hCond =>
          rcases hCond with ⟨hSelEq, hPsNe⟩
          have hSelNe : s.selectedPrinciples ≠ [] := by
            intro hNil; rw [← hSelEq, hNil] at hPsNe; simp at hPsNe
          exact ⟨hSelNe, (i, w), rfl, by rw [hSelEq]; exact hLuk⟩
        · simp at h
  · intro hSt
    simp only [checkStageGate, hSt] at h
    split at h
    · next hSolNeB =>
      intro hNil; rw [hNil] at hSolNeB; simp at hSolNeB
    · simp at h

/-- Every successful TRIZ transition preserves `TrizWellFormed`. -/
theorem triz_step_preserves_wf {s s' : TrizState} {a : TrizAction}
    (hWf : TrizWellFormed s) (hStep : trizStep s a = .ok s') :
    TrizWellFormed s' := by
  rcases hWf with
    ⟨hVer, hRankLe, hG1, hG2, hG3, hG4, hG5, hG6,
     hA2, hA3, hA4, hA5, hSol, hPrin, hDisj⟩
  cases a with
  | approve_stage st =>
    simp only [trizStep] at hStep
    split at hStep
    · next hEqSt =>
      subst hEqSt
      cases hGate : checkStageGate s with
      | error e => simp [hGate] at hStep
      | ok u =>
        simp only [hGate, Except.ok.injEq] at hStep
        subst hStep
        have ⟨hGrc, hGcon, hGmat, hGsol⟩ := checkStageGate_sound hGate
        have hSub : ∀ x ∈ s.approvedStages,
            x ∈ (if s.stage ∈ s.approvedStages then s.approvedStages else s.stage :: s.approvedStages) := by
          intro x hx
          by_cases hc : s.stage ∈ s.approvedStages <;> simp [hc, hx]
        have hCases : ∀ x,
            x ∈ (if s.stage ∈ s.approvedStages then s.approvedStages else s.stage :: s.approvedStages) →
            x = s.stage ∨ x ∈ s.approvedStages := by
          intro x hx
          by_cases hc : s.stage ∈ s.approvedStages <;> simp [hc] at hx ⊢
          · exact Or.inr hx
          · exact hx
        have hRankLe' : ∀ x ∈ (if s.stage ∈ s.approvedStages then s.approvedStages else s.stage :: s.approvedStages),
            x.rank ≤ s.stage.rank := by
          intro x hx
          rcases hCases x hx with rfl | hxOld
          · exact Nat.le_refl _
          · exact hRankLe x hxOld
        refine ⟨hVer, hRankLe',
          fun hr => hSub _ (hG1 hr),
          fun hr => hSub _ (hG2 hr),
          fun hr => hG3 hr |>.imp (hSub _) id,
          fun hr => hG4 hr |>.imp (hSub _) id,
          fun hr => hG5 hr |>.imp (hSub _) id,
          fun hr => hG6 hr |>.imp (hSub _) id,
          ?_, ?_, ?_, ?_, ?_, ?_, hDisj⟩
        · intro h; dsimp only at h ⊢
          rcases hCases _ h with hEq | hOld
          · exact hGrc hEq.symm
          · exact hA2 hOld
        · intro h; dsimp only at h ⊢
          rcases hCases _ h with hEq | hOld
          · exact hGcon hEq.symm
          · exact hA3 hOld
        · intro h; dsimp only at h ⊢
          rcases hCases _ h with hEq | hOld
          · exact hGmat hEq.symm
          · exact hA4 hOld
        · intro h; dsimp only at h ⊢
          rcases hCases _ h with hEq | hOld
          · exact hGsol hEq.symm
          · exact hA5 hOld
        · intro h; dsimp only at h ⊢; have ⟨a1, a2, a3, a4⟩ := hSol h; exact ⟨a1, hSub _ a2, hSub _ a3, hSub _ a4⟩
        · intro h; dsimp only at h ⊢; have ⟨a1, a2, a3⟩ := hPrin h; exact ⟨a1, hSub _ a2, hSub _ a3⟩
    · simp at hStep

  | advance =>
    simp only [trizStep] at hStep
    split at hStep
    · next hApp =>
      cases hCur : s.stage with
      | validation => simp [hCur, TrizStage.next] at hStep
      | intake =>
        simp only [hCur, TrizStage.next, Except.ok.injEq] at hStep; subst hStep
        rw [hCur] at hApp
        refine ⟨hVer, fun st hst => Nat.le_trans (hRankLe st hst) (by simp [hCur, TrizStage.rank]),
          fun _ => hApp, fun h => by simp [TrizStage.rank] at h,
          fun h => by simp [TrizStage.rank] at h, fun h => by simp [TrizStage.rank] at h,
          fun h => by simp [TrizStage.rank] at h, fun h => by simp [TrizStage.rank] at h,
          hA2, hA3, hA4, hA5,
          fun h => by have ⟨hR, _⟩ := hSol h; simp [hCur, TrizStage.rank] at hR,
          fun h => by have ⟨hR, _⟩ := hPrin h; simp [hCur, TrizStage.rank] at hR, hDisj⟩
      | functional =>
        simp only [hCur, TrizStage.next, Except.ok.injEq] at hStep; subst hStep
        rw [hCur] at hApp
        refine ⟨hVer, fun st hst => Nat.le_trans (hRankLe st hst) (by simp [hCur, TrizStage.rank]),
          fun _ => hG1 (by simp [hCur, TrizStage.rank]), fun _ => hApp,
          fun h => by simp [TrizStage.rank] at h, fun h => by simp [TrizStage.rank] at h,
          fun h => by simp [TrizStage.rank] at h, fun h => by simp [TrizStage.rank] at h,
          hA2, hA3, hA4, hA5,
          fun h => by have ⟨hR, _⟩ := hSol h; simp [hCur, TrizStage.rank] at hR,
          fun h => by have ⟨hR, _⟩ := hPrin h; simp [hCur, TrizStage.rank] at hR, hDisj⟩
      | root_cause =>
        simp only [hCur, TrizStage.next, Except.ok.injEq] at hStep; subst hStep
        rw [hCur] at hApp
        refine ⟨hVer, fun st hst => Nat.le_trans (hRankLe st hst) (by simp [hCur, TrizStage.rank]),
          fun _ => hG1 (by simp [hCur, TrizStage.rank]),
          fun _ => hG2 (by simp [hCur, TrizStage.rank]),
          fun _ => ⟨hApp, hA2 hApp⟩,
          fun h => by simp [TrizStage.rank] at h,
          fun h => by simp [TrizStage.rank] at h, fun h => by simp [TrizStage.rank] at h,
          hA2, hA3, hA4, hA5,
          fun h => by have ⟨hR, _⟩ := hSol h; simp [hCur, TrizStage.rank] at hR,
          fun h => by have ⟨hR, _⟩ := hPrin h; simp [hCur, TrizStage.rank] at hR, hDisj⟩
      | contradiction =>
        simp only [hCur, TrizStage.next, Except.ok.injEq] at hStep; subst hStep
        rw [hCur] at hApp
        refine ⟨hVer, fun st hst => Nat.le_trans (hRankLe st hst) (by simp [hCur, TrizStage.rank]),
          fun _ => hG1 (by simp [hCur, TrizStage.rank]),
          fun _ => hG2 (by simp [hCur, TrizStage.rank]),
          fun _ => hG3 (by simp [hCur, TrizStage.rank]),
          fun _ => ⟨hApp, hA3 hApp⟩,
          fun h => by simp [TrizStage.rank] at h, fun h => by simp [TrizStage.rank] at h,
          hA2, hA3, hA4, hA5,
          fun h => by have ⟨hR, _⟩ := hSol h; simp [hCur, TrizStage.rank] at hR,
          fun h => by have ⟨hR, _⟩ := hPrin h; simp [hCur, TrizStage.rank] at hR, hDisj⟩
      | matrix =>
        simp only [hCur, TrizStage.next, Except.ok.injEq] at hStep; subst hStep
        rw [hCur] at hApp
        have ⟨hSelNe, hMat⟩ := hA4 hApp
        refine ⟨hVer, fun st hst => Nat.le_trans (hRankLe st hst) (by simp [hCur, TrizStage.rank]),
          fun _ => hG1 (by simp [hCur, TrizStage.rank]),
          fun _ => hG2 (by simp [hCur, TrizStage.rank]),
          fun _ => hG3 (by simp [hCur, TrizStage.rank]),
          fun _ => hG4 (by simp [hCur, TrizStage.rank]),
          fun _ => ⟨hApp, hSelNe, hMat⟩,
          fun h => by simp [TrizStage.rank] at h,
          hA2, hA3, hA4, hA5,
          fun h => by have ⟨hR, _⟩ := hSol h; simp [hCur, TrizStage.rank] at hR,
          fun h => by have ⟨_, h2, h3⟩ := hPrin h; exact ⟨by simp [TrizStage.rank], h2, h3⟩, hDisj⟩
      | solutions =>
        simp only [hCur, TrizStage.next, Except.ok.injEq] at hStep; subst hStep
        rw [hCur] at hApp
        refine ⟨hVer, fun st hst => Nat.le_trans (hRankLe st hst) (by simp [hCur, TrizStage.rank]),
          fun _ => hG1 (by simp [hCur, TrizStage.rank]),
          fun _ => hG2 (by simp [hCur, TrizStage.rank]),
          fun _ => hG3 (by simp [hCur, TrizStage.rank]),
          fun _ => hG4 (by simp [hCur, TrizStage.rank]),
          fun _ => hG5 (by simp [hCur, TrizStage.rank]),
          fun _ => ⟨hApp, hA5 hApp⟩,
          hA2, hA3, hA4, hA5,
          fun h => by
            have ⟨_, h2, h3, h4⟩ := hSol h
            exact ⟨by simp [TrizStage.rank], h2, h3, h4⟩,
          fun h => by
            have ⟨_, h2, h3⟩ := hPrin h
            exact ⟨by simp [TrizStage.rank], h2, h3⟩, hDisj⟩
    · simp at hStep

  | revise_root_cause newCause =>
    simp only [trizStep] at hStep
    split at hStep
    · next hGe2 =>
      simp only [Except.ok.injEq] at hStep; subst hStep
      refine ⟨hVer, ?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_, hDisj⟩
      · intro st hst
        simp only [List.mem_filter, decide_eq_true_eq] at hst
        exact Nat.le_of_lt hst.2
      · intro _
        simp only [List.mem_filter, decide_eq_true_eq]
        exact ⟨hG1 (Nat.le_trans (by decide) hGe2), by simp [TrizStage.rank]⟩
      · intro _
        simp only [List.mem_filter, decide_eq_true_eq]
        exact ⟨hG2 hGe2, by simp [TrizStage.rank]⟩
      · intro h; simp [TrizStage.rank] at h
      · intro h; simp [TrizStage.rank] at h
      · intro h; simp [TrizStage.rank] at h
      · intro h; simp [TrizStage.rank] at h
      · intro _; rfl
      · intro h; simp only [List.mem_filter, TrizStage.rank] at h; simp at h
      · intro h; simp only [List.mem_filter, TrizStage.rank] at h; simp at h
      · intro h; simp only [List.mem_filter, TrizStage.rank] at h; simp at h
      · intro h; exact absurd rfl h
      · intro h; exact absurd rfl h
    · simp at hStep

  | revise_contradiction improving worsening =>
    simp only [trizStep] at hStep
    split at hStep
    · next hGe3 =>
      split at hStep
      · next hValid =>
        simp only [Except.ok.injEq] at hStep; subst hStep
        have hValidP : ValidContradiction (improving, worsening) := by
          unfold ValidContradiction
          simpa [validContradictionB] using hValid
        have ⟨hRcApp, hRcSome⟩ := hG3 hGe3
        refine ⟨hVer, ?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_, hDisj⟩
        · intro st hst
          simp only [List.mem_filter, decide_eq_true_eq] at hst
          exact Nat.le_of_lt hst.2
        · intro _
          simp only [List.mem_filter, decide_eq_true_eq]
          exact ⟨hG1 (Nat.le_trans (by decide) hGe3), by simp [TrizStage.rank]⟩
        · intro _
          simp only [List.mem_filter, decide_eq_true_eq]
          exact ⟨hG2 (Nat.le_trans (by decide) hGe3), by simp [TrizStage.rank]⟩
        · intro _
          refine ⟨?_, hRcSome⟩
          simp only [List.mem_filter, decide_eq_true_eq]
          exact ⟨hRcApp, by simp [TrizStage.rank]⟩
        · intro h; simp [TrizStage.rank] at h
        · intro h; simp [TrizStage.rank] at h
        · intro h; simp [TrizStage.rank] at h
        · intro _; exact hRcSome
        · intro h; simp only [List.mem_filter, TrizStage.rank] at h; simp at h
        · intro h; simp only [List.mem_filter, TrizStage.rank] at h; simp at h
        · intro h; simp only [List.mem_filter, TrizStage.rank] at h; simp at h
        · intro h; exact absurd rfl h
        · intro h; exact absurd rfl h
      · simp at hStep
    · simp at hStep

  | lookup_matrix version improving worsening =>
    simp only [trizStep] at hStep
    split at hStep
    · next hSt =>
      split at hStep
      · next hVerEq =>
        split at hStep
        · next hConEq =>
          cases hLuk : lookupMatrix version improving worsening with
          | error e => simp [hLuk] at hStep
          | ok ps =>
            simp only [hLuk] at hStep
            split at hStep
            · next hPsNe =>
              simp only [Except.ok.injEq] at hStep; subst hStep
              have hGe4 : s.stage.rank ≥ 4 := by simp [hSt, TrizStage.rank]
              have ⟨hRcApp, hRcSome⟩ := hG3 (Nat.le_trans (by decide) hGe4)
              have ⟨hConApp, hConEx⟩ := hG4 hGe4
              have hSubLt4 : ∀ st ∈ s.approvedStages, st.rank < 4 → st ∈ s.approvedStages.filter (fun x => decide (x.rank < 4)) := by
                intro st hst hlt
                simp only [List.mem_filter, decide_eq_true_eq]
                exact ⟨hst, hlt⟩
              refine ⟨hVer, ?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_, hDisj⟩
              · intro st hst
                simp only [List.mem_filter, decide_eq_true_eq] at hst
                simpa [hSt, TrizStage.rank] using Nat.le_of_lt hst.2
              · intro _; exact hSubLt4 .intake (hG1 (Nat.le_trans (by decide) hGe4)) (by simp [TrizStage.rank])
              · intro _; exact hSubLt4 .functional (hG2 (Nat.le_trans (by decide) hGe4)) (by simp [TrizStage.rank])
              · intro _; exact ⟨hSubLt4 .root_cause hRcApp (by simp [TrizStage.rank]), hRcSome⟩
              · intro _; exact ⟨hSubLt4 .contradiction hConApp (by simp [TrizStage.rank]), hConEx⟩
              · intro h; simp [hSt, TrizStage.rank] at h
              · intro h; simp [hSt, TrizStage.rank] at h
              · intro _; exact hRcSome
              · intro _; exact hConEx
              · intro h; simp only [List.mem_filter, TrizStage.rank] at h; simp at h
              · intro h; simp only [List.mem_filter, TrizStage.rank] at h; simp at h
              · intro h; exact absurd rfl h
              · intro _
                exact ⟨by simp [hSt, TrizStage.rank],
                  hSubLt4 .root_cause hRcApp (by simp [TrizStage.rank]),
                  hSubLt4 .contradiction hConApp (by simp [TrizStage.rank])⟩
            · simp at hStep
        · simp at hStep
      · simp at hStep
    · simp at hStep

  | propose_solution solution =>
    simp only [trizStep] at hStep
    split at hStep
    · next hCond =>
      have hSt : s.stage = .solutions := hCond.1
      simp only [Except.ok.injEq] at hStep; subst hStep
      have hGe5 : s.stage.rank ≥ 5 := by simp [hSt, TrizStage.rank]
      have ⟨hRcApp, _⟩ := hG3 (Nat.le_trans (by decide) hGe5)
      have ⟨hConApp, _⟩ := hG4 (Nat.le_trans (by decide) hGe5)
      have ⟨hMatApp, _⟩ := hG5 hGe5
      refine ⟨hVer, hRankLe, hG1, hG2, hG3, hG4, hG5,
        fun h => by simp [hSt, TrizStage.rank] at h,
        hA2, hA3, hA4, ?_, ?_, hPrin, hDisj⟩
      · intro _; simp
      · intro _; exact ⟨hGe5, hRcApp, hConApp, hMatApp⟩
    · simp at hStep

/-- Revising root cause or contradiction always clears stale solutions, principles, and downstream approvals. -/
theorem triz_revision_clears_stale_solutions
    {s s' : TrizState} {a : TrizAction}
    (hRev : (∃ c, a = .revise_root_cause c) ∨ (∃ i w, a = .revise_contradiction i w))
    (hStep : trizStep s a = .ok s') :
    s'.solutions = [] ∧
    s'.selectedPrinciples = [] ∧
    .matrix ∉ s'.approvedStages ∧
    .solutions ∉ s'.approvedStages := by
  rcases hRev with ⟨c, rfl⟩ | ⟨i, w, rfl⟩
  · simp only [trizStep] at hStep
    split at hStep
    · simp only [Except.ok.injEq] at hStep; subst hStep
      refine ⟨rfl, rfl, ?_, ?_⟩
      · simp [TrizStage.rank]
      · simp [TrizStage.rank]
    · simp at hStep
  · simp only [trizStep] at hStep
    split at hStep
    · split at hStep
      · simp only [Except.ok.injEq] at hStep; subst hStep
        refine ⟨rfl, rfl, ?_, ?_⟩
        · simp [TrizStage.rank]
        · simp [TrizStage.rank]
      · simp at hStep
    · simp at hStep

/-- Matrix lookup is deterministic: identical coordinates and version always yield identical principles. -/
theorem triz_lookup_deterministic :
    ∀ (version : String) (improving worsening : Nat) (p1 p2 : List Nat),
      lookupMatrix version improving worsening = .ok p1 →
      lookupMatrix version improving worsening = .ok p2 →
      p1 = p2 := by
  intro version improving worsening p1 p2 h1 h2
  rw [h1] at h2
  exact Except.ok.inj h2

end LeanCore.Triz
