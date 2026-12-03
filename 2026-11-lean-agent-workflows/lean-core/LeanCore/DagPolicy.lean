/-
  Domain 2: Unbounded Transitive DAG Invalidation & Cedar-style Policy Composition.
  Models arbitrary-depth dependency invalidation with bounded-fuel closure proofs
  (both sound and complete) and explicit forbid-precedence authorization with
  author/coauthor conflict-of-interest checks.
-/

namespace LeanCore.DagPolicy

/-- Directed dependency edges `(u, v)` meaning `v` depends on `u`. -/
abbrev Edges := List (String × String)

/-- Inductive transitive reachability from an upstream node `u` to downstream `v`. -/
inductive Reachable (edges : Edges) : String → String → Prop where
  | refl : Reachable edges u u
  | step : (u, w) ∈ edges → Reachable edges w v → Reachable edges u v

theorem Reachable.trans {edges : Edges} {a b c : String}
    (h1 : Reachable edges a b) (h2 : Reachable edges b c) : Reachable edges a c := by
  induction h1 with
  | refl => exact h2
  | step he _ ih => exact Reachable.step he (ih h2)

private def addUnique (x : String) (xs : List String) : List String :=
  if x ∈ xs then xs else x :: xs

private def dedup : List String → List String
  | [] => []
  | x :: xs => addUnique x (dedup xs)

private theorem mem_dedup (x : String) : ∀ xs : List String, x ∈ dedup xs ↔ x ∈ xs
  | [] => by simp [dedup]
  | a :: xs => by
    have ih := mem_dedup x xs
    simp only [dedup, addUnique]
    by_cases ha : a ∈ dedup xs
    · simp only [ha, ↓reduceIte, List.mem_cons]
      have haXs : a ∈ xs := (mem_dedup a xs).mp ha
      constructor
      · intro hx; exact Or.inr (ih.mp hx)
      · intro hx
        rcases hx with rfl | hxs
        · exact ha
        · exact ih.mpr hxs
    · simp only [ha, ↓reduceIte, List.mem_cons, ih]

private def newNeighbors (edges : Edges) (visited : List String) : List String :=
  (edges.filter (fun e => decide (e.1 ∈ visited) && !decide (e.2 ∈ visited))).map (·.2)

private def reachIter (edges : Edges) : Nat → List String → List String
  | 0, visited => visited
  | n + 1, visited =>
    let next := newNeighbors edges visited
    if next.isEmpty then visited
    else reachIter edges n (visited ++ dedup next)

/-- Executable transitive invalidation closure from a changed node. -/
def invalidateFrom (edges : Edges) (changed : String) : List String :=
  reachIter edges edges.length [changed]

private def missingCount (edges : Edges) (visited : List String) : Nat :=
  (edges.filter (fun e => !decide (e.2 ∈ visited))).length

private theorem filter_length_le_self {α : Type} (p : α → Bool) :
    ∀ xs : List α, (xs.filter p).length ≤ xs.length
  | [] => Nat.le_refl 0
  | x :: xs => by
    have ih := filter_length_le_self p xs
    simp only [List.filter_cons]
    cases p x <;> simp <;> omega

private theorem filter_length_le_of_imp {α : Type} (p q : α → Bool) :
    ∀ xs : List α,
      (∀ x ∈ xs, q x = true → p x = true) →
      (xs.filter q).length ≤ (xs.filter p).length
  | [], _ => Nat.le_refl 0
  | x :: xs, himp => by
    have ih := filter_length_le_of_imp p q xs (fun y hy => himp y (List.mem_cons_of_mem x hy))
    simp only [List.filter_cons]
    cases hqx : q x with
    | false =>
      cases hpx : p x <;> simp <;> omega
    | true =>
      have hpx := himp x List.mem_cons_self hqx
      simp [hpx]
      omega

private theorem filter_length_lt_of_imp {α : Type} (p q : α → Bool) :
    ∀ xs : List α,
      (∀ x ∈ xs, q x = true → p x = true) →
      (∃ x₀ ∈ xs, p x₀ = true ∧ q x₀ = false) →
      (xs.filter q).length < (xs.filter p).length
  | [], _, ⟨_, hmem, _⟩ => by cases hmem
  | x :: xs, himp, ⟨x₀, hmem, hp0, hq0⟩ => by
    have himpTail : ∀ y ∈ xs, q y = true → p y = true :=
      fun y hy => himp y (List.mem_cons_of_mem x hy)
    simp only [List.filter_cons]
    rcases List.mem_cons.mp hmem with rfl | hmemTail
    · have hle := filter_length_le_of_imp p q xs himpTail
      simp [hp0, hq0]
      omega
    · have hlt := filter_length_lt_of_imp p q xs himpTail ⟨x₀, hmemTail, hp0, hq0⟩
      cases hqx : q x with
      | false =>
        cases hpx : p x <;> simp <;> omega
      | true =>
        have hpx := himp x List.mem_cons_self hqx
        simp [hpx]
        omega

private theorem filter_length_zero_iff {α : Type} (p : α → Bool) :
    ∀ xs : List α, (xs.filter p).length = 0 → ∀ x ∈ xs, p x = false
  | [], _, _, hmem => by cases hmem
  | x :: xs, hlen, y, hy => by
    simp only [List.filter_cons] at hlen
    cases hpx : p x with
    | true =>
      simp [hpx] at hlen
    | false =>
      simp [hpx] at hlen
      rcases List.mem_cons.mp hy with rfl | hyTail
      · exact hpx
      · exact hlen y hyTail

private theorem reachable_eq_or_in_snd {edges : Edges} {u v : String}
    (h : Reachable edges u v) : u = v ∨ ∃ e ∈ edges, e.2 = v := by
  induction h with
  | refl => exact Or.inl rfl
  | step he _ ih =>
    rcases ih with rfl | ⟨e, heMem, rfl⟩
    · exact Or.inr ⟨_, he, rfl⟩
    · exact Or.inr ⟨e, heMem, rfl⟩

private theorem reachable_closed {edges : Edges} {visited : List String} {u v : String}
    (hu : u ∈ visited)
    (hClosed : ∀ e ∈ edges, e.1 ∈ visited → e.2 ∈ visited)
    (hReach : Reachable edges u v) : v ∈ visited := by
  induction hReach with
  | refl => exact hu
  | step he _ ih => exact ih (hClosed _ he hu)

private theorem reachIter_complete (edges : Edges) (u : String) :
    ∀ (n : Nat) (visited : List String),
      missingCount edges visited ≤ n →
      u ∈ visited →
      ∀ v, Reachable edges u v → v ∈ reachIter edges n visited
  | 0, visited, hMissing, hu, v, hReach => by
    have hZero : (edges.filter (fun e => !decide (e.2 ∈ visited))).length = 0 :=
      Nat.eq_zero_of_le_zero hMissing
    have hAll := filter_length_zero_iff _ edges hZero
    rcases reachable_eq_or_in_snd hReach with rfl | ⟨e, heMem, rfl⟩
    · exact hu
    · have hFalse := hAll e heMem
      simpa [reachIter] using hFalse
  | n + 1, visited, hMissing, hu, v, hReach => by
    simp only [reachIter]
    cases hEmpty : (newNeighbors edges visited).isEmpty with
    | true =>
      simp only [↓reduceIte]
      apply reachable_closed hu _ hReach
      intro e heMem he1
      if he2 : e.2 ∈ visited then
        exact he2
      else
        exfalso
        have hInNew : e.2 ∈ newNeighbors edges visited := by
          simp only [newNeighbors, List.mem_map, List.mem_filter, Bool.and_eq_true,
            Bool.not_eq_true', decide_eq_true_eq, decide_eq_false_iff_not]
          exact ⟨e, ⟨heMem, he1, he2⟩, rfl⟩
        cases hnn : newNeighbors edges visited with
        | nil => rw [hnn] at hInNew; cases hInNew
        | cons hd tl => rw [hnn] at hEmpty; simp at hEmpty
    | false =>
      simp only [Bool.false_eq_true, ↓reduceIte]
      have hWitness : ∃ e₀ ∈ edges, e₀.1 ∈ visited ∧ e₀.2 ∉ visited := by
        cases hnn : newNeighbors edges visited with
        | nil => rw [hnn] at hEmpty; simp at hEmpty
        | cons hd tl =>
          have hHd : hd ∈ newNeighbors edges visited := by rw [hnn]; exact List.mem_cons_self
          simp only [newNeighbors, List.mem_map, List.mem_filter, Bool.and_eq_true,
            Bool.not_eq_true', decide_eq_true_eq, decide_eq_false_iff_not] at hHd
          rcases hHd with ⟨e₀, ⟨he₀, he1, he2⟩, _⟩
          exact ⟨e₀, he₀, he1, he2⟩
      let visited' := visited ++ dedup (newNeighbors edges visited)
      have hu' : u ∈ visited' := List.mem_append_left _ hu
      have hLess : missingCount edges visited' < missingCount edges visited := by
        rcases hWitness with ⟨e₀, he₀Mem, he₀1, he₀2⟩
        apply filter_length_lt_of_imp
        · intro e _ hNotIn'
          simp only [Bool.not_eq_true', decide_eq_false_iff_not] at hNotIn' ⊢
          intro hInOld
          exact hNotIn' (List.mem_append_left _ hInOld)
        · refine ⟨e₀, he₀Mem, ?_, ?_⟩
          · simp [he₀2]
          · simp only [visited']
            rw [Bool.not_eq_false', decide_eq_true_eq]
            apply List.mem_append_right
            rw [mem_dedup]
            simp only [newNeighbors, List.mem_map, List.mem_filter, Bool.and_eq_true,
              Bool.not_eq_true', decide_eq_true_eq, decide_eq_false_iff_not]
            exact ⟨e₀, ⟨he₀Mem, he₀1, he₀2⟩, rfl⟩
      have hLe : missingCount edges visited' ≤ n := by omega
      exact reachIter_complete edges u n visited' hLe hu' v hReach

private theorem reachIter_sound (edges : Edges) (u : String) :
    ∀ (n : Nat) (visited : List String),
      (∀ x ∈ visited, Reachable edges u x) →
      ∀ v ∈ reachIter edges n visited, Reachable edges u v
  | 0, visited, hInv, v, hv => hInv v hv
  | n + 1, visited, hInv, v, hv => by
    simp only [reachIter] at hv
    split at hv
    · exact hInv v hv
    · apply reachIter_sound edges u n (visited ++ dedup (newNeighbors edges visited)) _ v hv
      intro x hx
      rcases List.mem_append.mp hx with hOld | hNew
      · exact hInv x hOld
      · rw [mem_dedup] at hNew
        simp only [newNeighbors, List.mem_map, List.mem_filter, Bool.and_eq_true,
          Bool.not_eq_true', decide_eq_true_eq, decide_eq_false_iff_not] at hNew
        rcases hNew with ⟨e, ⟨heMem, he1, _⟩, rfl⟩
        exact Reachable.trans (hInv e.1 he1) (Reachable.step (by simpa using heMem) .refl)

/-
  Note on theorem naming vs. frozen PREREGISTRATION.md:
  `PREREGISTRATION.md` (SHA-256 frozen) cites `invalidate_sound` and `invalidate_complete`
  in their original swapped order. Here the Lean identifiers are aligned with their standard
  mathematical meanings (`Reachable → mem` is completeness; `mem → Reachable` is soundness),
  matching the internal `reachIter_complete` and `reachIter_sound` lemmas.
-/

/-- Completeness: every node transitively reachable from `u` is returned by `invalidateFrom`. -/
theorem invalidate_complete :
    ∀ (edges : Edges) (u v : String),
      Reachable edges u v → v ∈ invalidateFrom edges u := by
  intro edges u v hReach
  exact reachIter_complete edges u edges.length [u]
    (filter_length_le_self _ edges) (List.mem_cons_self) v hReach

/-- Soundness: every node returned by `invalidateFrom` is transitively reachable from `u`. -/
theorem invalidate_sound :
    ∀ (edges : Edges) (u v : String),
      v ∈ invalidateFrom edges u → Reachable edges u v := by
  intro edges u v hv
  apply reachIter_sound edges u edges.length [u] _ v hv
  intro x hx
  simp only [List.mem_singleton] at hx
  subst hx
  exact .refl

/-! ### Cedar-style Policy Composition -/

/-- Authorization effect of a policy rule. -/
inductive Effect where
  | permit
  | forbid
  deriving Repr, DecidableEq, BEq

/-- Single authorization rule; `none` matches any principal or action. -/
structure Rule where
  effect : Effect
  principal : Option String := none
  action : Option String := none
  deriving Repr, DecidableEq, BEq

/-- Authorization evaluation request carrying authorship metadata for conflict detection. -/
structure PolicyRequest where
  principal : String
  action : String
  author : String
  coauthors : List String := []
  deriving Repr, DecidableEq, BEq

/-- Final policy decision. -/
inductive Decision where
  | allow
  | deny
  deriving Repr, DecidableEq, BEq

/-- Optional pattern match (`none` acts as wildcard). -/
def optMatches (pat : Option String) (val : String) : Bool :=
  match pat with
  | none => true
  | some p => p == val

/-- True when a rule's principal and action match the request. -/
def ruleMatches (r : Rule) (req : PolicyRequest) : Bool :=
  optMatches r.principal req.principal && optMatches r.action req.action

/-- True when the requester is the author or a coauthor (conflict of interest). -/
def hasConflict (req : PolicyRequest) : Bool :=
  decide (req.principal = req.author) || decide (req.principal ∈ req.coauthors)

/-- Evaluate policy rules with conflict-of-interest guard, forbid precedence, and default deny. -/
def evalPolicy (rules : List Rule) (req : PolicyRequest) : Decision :=
  if hasConflict req then
    .deny
  else if rules.any (fun r => decide (r.effect = .forbid) && ruleMatches r req) then
    .deny
  else if rules.any (fun r => decide (r.effect = .permit) && ruleMatches r req) then
    .allow
  else
    .deny

/-- Evaluate policy rules and return both decision and human-readable reason. -/
def evalPolicyWithReason (rules : List Rule) (req : PolicyRequest) : Decision × String :=
  if hasConflict req then
    (.deny, "conflict_of_interest")
  else if rules.any (fun r => decide (r.effect = .forbid) && ruleMatches r req) then
    (.deny, "explicit_forbid")
  else if rules.any (fun r => decide (r.effect = .permit) && ruleMatches r req) then
    (.allow, "permitted")
  else
    (.deny, "default_deny")

/-- An explicit matching `forbid` rule always denies regardless of rule order or `permit` rules. -/
theorem forbid_trumps_permit :
    ∀ (rules : List Rule) (req : PolicyRequest) (r : Rule),
      r ∈ rules → r.effect = .forbid → ruleMatches r req = true →
      evalPolicy rules req = .deny := by
  intro rules req r hr hEff hMatch
  simp only [evalPolicy]
  split
  · rfl
  · have hAny : rules.any (fun x => decide (x.effect = .forbid) && ruleMatches x req) = true := by
      rw [List.any_eq_true]
      exact ⟨r, hr, by simp [hEff, hMatch]⟩
    simp [hAny]

/-- Author or coauthor conflict of interest always denies regardless of permit rules. -/
theorem conflict_of_interest_denied :
    ∀ (rules : List Rule) (req : PolicyRequest),
      (req.principal = req.author ∨ req.principal ∈ req.coauthors) →
      evalPolicy rules req = .deny := by
  intro rules req hConf
  have hBool : hasConflict req = true := by
    simp only [hasConflict, Bool.or_eq_true, decide_eq_true_eq]
    exact hConf
  simp [evalPolicy, hBool]

/-- Without a matching `permit` rule, policy evaluation defaults to `.deny`. -/
theorem default_deny :
    ∀ (rules : List Rule) (req : PolicyRequest),
      (∀ r ∈ rules, r.effect = .permit → ruleMatches r req = false) →
      evalPolicy rules req = .deny := by
  intro rules req hNoPermit
  simp only [evalPolicy]
  split
  · rfl
  · split
    · rfl
    · have hAnyFalse : rules.any (fun r => decide (r.effect = .permit) && ruleMatches r req) = false := by
        apply Bool.eq_false_iff.mpr
        intro hTrue
        rw [List.any_eq_true] at hTrue
        rcases hTrue with ⟨r, hrMem, hCond⟩
        simp only [Bool.and_eq_true, decide_eq_true_eq] at hCond
        have hFalse := hNoPermit r hrMem hCond.1
        rw [hFalse] at hCond
        cases hCond.2
      simp [hAnyFalse]

end LeanCore.DagPolicy
