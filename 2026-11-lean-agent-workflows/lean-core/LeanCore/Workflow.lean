/-
  Domain 1: Sequential Delivery Governance.
  Models the task lifecycle, WIP limits, hash-bound evidence,
  no self-approval, dependency readiness, and revision/reclaim resets.

  Modeling Scope & Abstractions:
  - `WorkflowState` does NOT model an explicit audit log, spec hash, or
    provenance chain beyond `author`, `owner`, `artifactHash`, `testHash`,
    `reviewHash`, and `reviewers`.
  - Conflict-of-interest checks in `approve_review` prohibit `reviewer = t.author`,
    but do NOT check `t.owner = some reviewer`.
  - `.revise` resets only the revised task's own evidence/reviewers; transitive
    downstream DAG invalidation is modeled separately in `LeanCore.DagPolicy`.
  - `TaskStatus.blocked` is a placeholder status with no transition producing it
    in `step`.
-/

namespace LeanCore.Workflow

/-- Lifecycle statuses for a governed delivery task. -/
inductive TaskStatus where
  | created
  | specified
  | spec_approved
  | claimed
  | implemented
  | tested
  | reviewed
  | merged
  | released
  | blocked -- Reserved terminal-like status; no `Action` in `step` transitions into `.blocked`.
  | cancelled
  deriving Repr, DecidableEq, BEq

namespace TaskStatus

/-- Active statuses count toward the WIP limit and require an assigned owner. -/
def isActive : TaskStatus → Bool
  | .claimed | .implemented | .tested | .reviewed => true
  | _ => false

/-- Terminal delivery statuses require verified test/review hashes and merged dependencies. -/
def isDone : TaskStatus → Bool
  | .merged | .released => true
  | _ => false

@[simp]
theorem isActive_iff (st : TaskStatus) :
    st.isActive = true ↔
      st = .claimed ∨ st = .implemented ∨ st = .tested ∨ st = .reviewed := by
  cases st <;> simp [isActive]

@[simp]
theorem isDone_iff (st : TaskStatus) :
    st.isDone = true ↔ st = .merged ∨ st = .released := by
  cases st <;> simp [isDone]

end TaskStatus

/-- Governed task record with provenance, evidence hashes, and dependencies. -/
structure Task where
  id : String
  author : String
  owner : Option String := none
  status : TaskStatus := .created
  artifactHash : String
  testHash : Option String := none
  reviewHash : Option String := none
  reviewers : List String := []
  deps : List String := []
  deriving Repr, DecidableEq, BEq

/-- Global workflow state containing the configured WIP limit and task table. -/
structure WorkflowState where
  wipLimit : Nat
  tasks : List Task
  deriving Repr, DecidableEq, BEq

/-- Transition actions accepted by the sequential governance state machine. -/
inductive Action where
  | create (id author artifactHash : String) (deps : List String)
  | specify (taskId : String)
  | approve_spec (taskId approver : String)
  | claim (taskId actor : String)
  | implement (taskId actor artifactHash : String)
  | record_test (taskId testHash : String) (passed : Bool)
  | approve_review (taskId reviewer reviewHash : String)
  | merge (taskId : String)
  | release (taskId : String)
  | reclaim (taskId : String)
  | revise (taskId artifactHash : String)
  | cancel (taskId : String)
  deriving Repr, DecidableEq, BEq

/-- Count of tasks currently occupying active WIP states. -/
def activeCount : List Task → Nat
  | [] => 0
  | t :: ts => (if t.status.isActive then 1 else 0) + activeCount ts

/-- Per-task structural and governance invariants. -/
def TaskWellFormed (tasks : List Task) (t : Task) : Prop :=
  t.author ∉ t.reviewers ∧
  (t.status.isActive = true → t.owner.isSome = true) ∧
  (t.status.isDone = true →
    t.testHash = some t.artifactHash ∧
    t.reviewHash = some t.artifactHash ∧
    t.reviewers ≠ [] ∧
    t.author ∉ t.reviewers ∧
    ∀ d ∈ t.deps, ∃ dep ∈ tasks, dep.id = d ∧ dep.status.isDone = true) ∧
  (t.reviewHash.isSome = true → t.reviewers ≠ [] ∧ t.author ∉ t.reviewers)

/-- State-level governance invariant preserved across every valid step. -/
def WellFormed (s : WorkflowState) : Prop :=
  (s.tasks.map (·.id)).Nodup ∧
  activeCount s.tasks ≤ s.wipLimit ∧
  ∀ t ∈ s.tasks, TaskWellFormed s.tasks t

/-- Look up a task by its unique identifier. -/
def findTask (tasks : List Task) (taskId : String) : Option Task :=
  tasks.find? (fun t => t.id == taskId)

/-- Replace the matching task record while preserving list order. -/
def replaceTask (tasks : List Task) (taskId : String) (f : Task → Task) : List Task :=
  tasks.map (fun t => if t.id == taskId then f t else t)

private def updateTask (s : WorkflowState) (taskId : String) (f : Task → Task) : WorkflowState :=
  { s with tasks := replaceTask s.tasks taskId f }

private def depsReady (tasks : List Task) (deps : List String) : Bool :=
  deps.all (fun d => tasks.any (fun dep => dep.id == d && dep.status.isDone))

/-- Execute one guarded transition step on the workflow state. -/
def step (s : WorkflowState) (a : Action) : Except String WorkflowState :=
  match a with
  | .create id author artifactHash deps =>
    match findTask s.tasks id with
    | some _ => .error s!"task already exists: {id}"
    | none =>
      let newTask : Task := {
        id := id
        author := author
        owner := none
        status := .created
        artifactHash := artifactHash
        testHash := none
        reviewHash := none
        reviewers := []
        deps := deps
      }
      .ok { s with tasks := s.tasks ++ [newTask] }

  | .specify taskId =>
    match findTask s.tasks taskId with
    | none => .error s!"unknown task: {taskId}"
    | some t =>
      if t.status = .created then
        .ok (updateTask s taskId fun x => { x with status := .specified })
      else
        .error s!"cannot specify task in status {reprStr t.status}"

  | .approve_spec taskId approver =>
    match findTask s.tasks taskId with
    | none => .error s!"unknown task: {taskId}"
    | some t =>
      if t.status = .specified then
        if approver = t.author then
          .error "author cannot approve own specification"
        else
          .ok (updateTask s taskId fun x => { x with status := .spec_approved })
      else
        .error s!"cannot approve spec in status {reprStr t.status}"

  | .claim taskId actor =>
    match findTask s.tasks taskId with
    | none => .error s!"unknown task: {taskId}"
    | some t =>
      if t.status = .spec_approved then
        if t.owner.isSome then
          .error "task already has an owner"
        else if activeCount s.tasks < s.wipLimit then
          .ok (updateTask s taskId fun x => { x with owner := some actor, status := .claimed })
        else
          .error "wip limit reached"
      else
        .error s!"cannot claim task in status {reprStr t.status}"

  | .implement taskId actor artifactHash =>
    match findTask s.tasks taskId with
    | none => .error s!"unknown task: {taskId}"
    | some t =>
      if t.status = .claimed then
        if t.owner = some actor then
          .ok (updateTask s taskId fun x =>
            { x with
              artifactHash := artifactHash
              status := .implemented
              testHash := none
              reviewHash := none
              reviewers := [] })
        else
          .error "only the task owner may submit an implementation"
      else
        .error s!"cannot implement task in status {reprStr t.status}"

  | .record_test taskId testHash passed =>
    match findTask s.tasks taskId with
    | none => .error s!"unknown task: {taskId}"
    | some t =>
      if t.status = .implemented then
        if passed then
          if testHash = t.artifactHash then
            .ok (updateTask s taskId fun x =>
              { x with testHash := some testHash, status := .tested })
          else
            .error "test evidence hash does not match current artifact"
        else
          .error "failing test evidence cannot advance task"
      else
        .error s!"cannot record test in status {reprStr t.status}"

  | .approve_review taskId reviewer reviewHash =>
    match findTask s.tasks taskId with
    | none => .error s!"unknown task: {taskId}"
    | some t =>
      if t.status = .tested ∨ t.status = .reviewed then
        -- Scope note: guards against `t.author` self-approval only; does not forbid `t.owner = some reviewer`.
        if reviewer = t.author then
          .error "author cannot approve own task"
        else if t.testHash = some t.artifactHash then
          if reviewHash = t.artifactHash then
            .ok (updateTask s taskId fun x =>
              { x with
                reviewHash := some reviewHash
                reviewers := if reviewer ∈ x.reviewers then x.reviewers else reviewer :: x.reviewers
                status := .reviewed })
          else
            .error "review hash does not match current artifact"
        else
          .error "missing matching test evidence for current artifact"
      else
        .error s!"cannot review task in status {reprStr t.status}"

  | .merge taskId =>
    match findTask s.tasks taskId with
    | none => .error s!"unknown task: {taskId}"
    | some t =>
      if t.status = .reviewed then
        if t.testHash = some t.artifactHash then
          if t.reviewHash = some t.artifactHash then
            if !t.reviewers.isEmpty then
              if t.author ∈ t.reviewers then
                .error "self-approval forbidden on merge"
              else if depsReady s.tasks t.deps then
                .ok (updateTask s taskId fun x => { x with status := .merged })
              else
                .error "dependencies must be merged or released before merge"
            else
              .error "merge requires at least one reviewer"
          else
            .error "merge requires matching review hash"
        else
          .error "merge requires matching test hash"
      else
        .error s!"cannot merge task in status {reprStr t.status}"

  | .release taskId =>
    match findTask s.tasks taskId with
    | none => .error s!"unknown task: {taskId}"
    | some t =>
      if t.status = .merged then
        .ok (updateTask s taskId fun x => { x with status := .released })
      else
        .error s!"cannot release task in status {reprStr t.status}"

  | .reclaim taskId =>
    match findTask s.tasks taskId with
    | none => .error s!"unknown task: {taskId}"
    | some t =>
      if t.status.isActive then
        .ok (updateTask s taskId fun x =>
          { x with
            owner := none
            status := .spec_approved
            testHash := none
            reviewers := []
            reviewHash := none })
      else
        .error s!"cannot reclaim task in non-active status {reprStr t.status}"

  | .revise taskId newHash =>
    -- Scope note: resets only this task's evidence/reviewers; downstream DAG invalidation is modeled separately in `LeanCore.DagPolicy`.
    match findTask s.tasks taskId with
    | none => .error s!"unknown task: {taskId}"
    | some t =>
      match t.status with
      | .created | .specified | .spec_approved =>
        .ok (updateTask s taskId fun x =>
          { x with
            artifactHash := newHash
            testHash := none
            reviewers := []
            reviewHash := none })
      | .claimed | .implemented | .tested | .reviewed =>
        .ok (updateTask s taskId fun x =>
          { x with
            artifactHash := newHash
            status := .claimed
            testHash := none
            reviewers := []
            reviewHash := none })
      | .merged | .released | .blocked | .cancelled =>
        .error s!"cannot revise task in status {reprStr t.status}"

  | .cancel taskId =>
    match findTask s.tasks taskId with
    | none => .error s!"unknown task: {taskId}"
    | some t =>
      if t.status = .merged ∨ t.status = .released ∨ t.status = .cancelled then
        .error s!"cannot cancel task in status {reprStr t.status}"
      else
        .ok (updateTask s taskId fun x =>
          { x with
            owner := none
            status := .cancelled
            testHash := none
            reviewers := []
            reviewHash := none })

/-- Execute a finite sequence of governance actions from an initial state. -/
def runTrace (s : WorkflowState) : List Action → Except String WorkflowState
  | [] => .ok s
  | a :: rest => do
    let s' ← step s a
    runTrace s' rest

/-! ### Helper lemmas for WellFormed preservation -/

private theorem findTask_none_not_mem_id :
    ∀ {tasks : List Task} {id : String},
      findTask tasks id = none → id ∉ tasks.map (·.id)
  | [], _, _ => by simp
  | t :: ts, id, h => by
    simp only [findTask, List.find?] at h
    cases heq : (t.id == id) with
    | true => simp [heq] at h
    | false =>
      simp only [heq] at h
      have hne : t.id ≠ id := by
        intro hEq
        subst hEq
        simp at heq
      have hts := findTask_none_not_mem_id (tasks := ts) (id := id) h
      intro hm
      simp only [List.map_cons, List.mem_cons] at hm
      rcases hm with rfl | hIn
      · exact hne rfl
      · exact hts hIn

private theorem findTask_some_mem_and_id :
    ∀ {tasks : List Task} {id : String} {t : Task},
      findTask tasks id = some t → t ∈ tasks ∧ t.id = id
  | [], _, _, h => by simp [findTask, List.find?] at h
  | x :: xs, id, t, h => by
    simp only [findTask, List.find?] at h
    cases heq : (x.id == id) with
    | true =>
      simp [heq] at h
      subst h
      exact ⟨List.mem_cons_self, beq_iff_eq.mp heq⟩
    | false =>
      simp [heq] at h
      have ⟨hmem, hid⟩ := findTask_some_mem_and_id h
      exact ⟨List.mem_cons_of_mem x hmem, hid⟩

private theorem eq_of_mem_of_nodup_id :
    ∀ {tasks : List Task},
      (tasks.map (·.id)).Nodup →
      ∀ {t1 t2 : Task}, t1 ∈ tasks → t2 ∈ tasks → t1.id = t2.id → t1 = t2
  | [], _, _, _, h1, _, _ => by cases h1
  | x :: xs, hNodup, t1, t2, h1, h2, hid => by
    rw [List.map_cons, List.nodup_cons] at hNodup
    rcases List.mem_cons.mp h1 with rfl | h1'
    · rcases List.mem_cons.mp h2 with rfl | h2'
      · rfl
      · exfalso
        exact hNodup.1 (List.mem_map.mpr ⟨t2, h2', hid.symm⟩)
    · rcases List.mem_cons.mp h2 with rfl | h2'
      · exfalso
        exact hNodup.1 (List.mem_map.mpr ⟨t1, h1', hid⟩)
      · exact eq_of_mem_of_nodup_id hNodup.2 h1' h2' hid

private theorem replaceTask_map_id (f : Task → Task) (taskId : String) :
    ∀ {tasks : List Task},
      (∀ t ∈ tasks, t.id = taskId → (f t).id = t.id) →
      (replaceTask tasks taskId f).map (·.id) = tasks.map (·.id)
  | [], _ => rfl
  | t :: ts, hf => by
    simp only [replaceTask, List.map_cons]
    have hHead : (if t.id == taskId then f t else t).id = t.id := by
      by_cases h : t.id == taskId
      · simp [h, hf t List.mem_cons_self (beq_iff_eq.mp h)]
      · simp [h]
    have hTail := replaceTask_map_id f taskId (tasks := ts)
      (fun x hx hEq => hf x (List.mem_cons_of_mem t hx) hEq)
    simp only [replaceTask] at hTail
    rw [hHead, hTail]

private theorem activeCount_append (xs ys : List Task) :
    activeCount (xs ++ ys) = activeCount xs + activeCount ys := by
  induction xs with
  | nil => simp [activeCount]
  | cons x xs ih =>
    simp [activeCount, ih, Nat.add_assoc]

private theorem activeCount_replaceTask_le (f : Task → Task) (taskId : String) :
    ∀ {tasks : List Task},
      (∀ t ∈ tasks, t.id = taskId → (f t).status.isActive = true → t.status.isActive = true) →
      activeCount (replaceTask tasks taskId f) ≤ activeCount tasks
  | [], _ => Nat.le_refl 0
  | t :: ts, hf => by
    simp only [replaceTask, List.map_cons, activeCount]
    have hTail := activeCount_replaceTask_le f taskId (tasks := ts)
      (fun x hx hEq => hf x (List.mem_cons_of_mem t hx) hEq)
    have hHead :
        (if (if t.id == taskId then f t else t).status.isActive then 1 else 0) ≤
        (if t.status.isActive then 1 else 0) := by
      by_cases h : t.id == taskId
      · simp only [h, ↓reduceIte]
        cases hfa : (f t).status.isActive with
        | false => simp
        | true =>
          have hta := hf t List.mem_cons_self (beq_iff_eq.mp h) hfa
          simp [hta]
      · simp [h]
    exact Nat.add_le_add hHead (by simpa [replaceTask] using hTail)

private theorem replaceTask_no_match (f : Task → Task) (taskId : String) :
    ∀ {tasks : List Task},
      taskId ∉ tasks.map (·.id) →
      replaceTask tasks taskId f = tasks
  | [], _ => rfl
  | t :: ts, hNotMem => by
    have hne : (t.id == taskId) = false := by
      apply beq_false_of_ne
      intro hEq
      exact hNotMem (List.mem_map.mpr ⟨t, List.mem_cons_self, hEq⟩)
    have hts : taskId ∉ ts.map (·.id) := by
      intro hm
      apply hNotMem
      rcases List.mem_map.mp hm with ⟨x, hx, hEq⟩
      exact List.mem_map.mpr ⟨x, List.mem_cons_of_mem t hx, hEq⟩
    have hRec := replaceTask_no_match f taskId hts
    simp only [replaceTask] at hRec
    simp only [replaceTask, List.map_cons, hne, Bool.false_eq_true, ↓reduceIte, hRec]

private theorem activeCount_replaceTask_inc (f : Task → Task) (taskId : String) :
    ∀ {tasks : List Task},
      (tasks.map (·.id)).Nodup →
      activeCount (replaceTask tasks taskId f) ≤ activeCount tasks + 1
  | [], _ => by simp [replaceTask, activeCount]
  | t :: ts, hNodup => by
    rw [List.map_cons, List.nodup_cons] at hNodup
    simp only [replaceTask, List.map_cons, activeCount]
    by_cases h : t.id == taskId
    · have hIdEq : t.id = taskId := beq_iff_eq.mp h
      have hNotInTs : taskId ∉ ts.map (·.id) := by
        simpa [hIdEq] using hNodup.1
      have hTailEq : replaceTask ts taskId f = ts := replaceTask_no_match f taskId hNotInTs
      simp only [h, ↓reduceIte]
      rw [show (ts.map (fun x => if x.id == taskId then f x else x)) = ts from hTailEq]
      cases (f t).status.isActive <;> cases t.status.isActive <;> simp <;> omega
    · simp only [h, Bool.false_eq_true, ↓reduceIte]
      have hTail := activeCount_replaceTask_inc f taskId hNodup.2
      simp only [replaceTask] at hTail
      omega

private theorem mem_replaceTask_of_mem {tasks : List Task} {taskId : String} {f : Task → Task}
    {x : Task} (hx : x ∈ tasks) :
    (if x.id == taskId then f x else x) ∈ replaceTask tasks taskId f := by
  exact List.mem_map.mpr ⟨x, hx, rfl⟩

private theorem depsReady_sound {tasks : List Task} {deps : List String}
    (h : depsReady tasks deps = true) :
    ∀ d ∈ deps, ∃ dep ∈ tasks, dep.id = d ∧ dep.status.isDone = true := by
  intro d hd
  simp only [depsReady, List.all_eq_true] at h
  have hAny := h d hd
  simp only [List.any_eq_true, Bool.and_eq_true, beq_iff_eq] at hAny
  rcases hAny with ⟨dep, hmem, hid, hdone⟩
  exact ⟨dep, hmem, hid, hdone⟩

private theorem replaceTask_preserves_wf
    {s : WorkflowState} (hWf : WellFormed s)
    {taskId : String} {oldT : Task} (hFind : findTask s.tasks taskId = some oldT)
    (f : Task → Task)
    (hId : (f oldT).id = oldT.id)
    (hDonePres : oldT.status.isDone = true → (f oldT).status.isDone = true)
    (hWip : activeCount (replaceTask s.tasks taskId f) ≤ s.wipLimit)
    (hNewTaskWf : TaskWellFormed (replaceTask s.tasks taskId f) (f oldT)) :
    WellFormed (updateTask s taskId f) := by
  rcases hWf with ⟨hNodup, _, hTasksWf⟩
  have ⟨hOldMem, hOldId⟩ := findTask_some_mem_and_id hFind
  have hUniq : ∀ t ∈ s.tasks, t.id = taskId → t = oldT := by
    intro t ht htid
    exact eq_of_mem_of_nodup_id hNodup ht hOldMem (htid.trans hOldId.symm)
  refine ⟨?_, hWip, ?_⟩
  · rw [updateTask, replaceTask_map_id f taskId (fun t ht hEq => by rw [hUniq t ht hEq]; exact hId)]
    exact hNodup
  · intro t' ht'
    simp only [updateTask, replaceTask, List.mem_map] at ht'
    rcases ht' with ⟨t, htMem, rfl⟩
    by_cases hEq : t.id == taskId
    · simp only [hEq, ↓reduceIte]
      rw [hUniq t htMem (beq_iff_eq.mp hEq)]
      exact hNewTaskWf
    · simp only [hEq, Bool.false_eq_true, ↓reduceIte]
      have hOldWf := hTasksWf t htMem
      rcases hOldWf with ⟨hAuth, hAct, hDone, hRev⟩
      refine ⟨hAuth, hAct, ?_, hRev⟩
      intro htDone
      rcases hDone htDone with ⟨hTh, hRh, hRne, hAuth2, hDeps⟩
      refine ⟨hTh, hRh, hRne, hAuth2, ?_⟩
      intro d hd
      rcases hDeps d hd with ⟨dep, hDepMem, hDepId, hDepDone⟩
      refine ⟨if dep.id == taskId then f dep else dep, mem_replaceTask_of_mem hDepMem, ?_, ?_⟩
      · by_cases hDepEq : dep.id == taskId
        · have hDepEqOld := hUniq dep hDepMem (beq_iff_eq.mp hDepEq)
          simp only [hDepEq, ↓reduceIte]
          rw [hDepEqOld, hId, ← hDepEqOld]
          exact hDepId
        · simp only [hDepEq, Bool.false_eq_true, ↓reduceIte]
          exact hDepId
      · by_cases hDepEq : dep.id == taskId
        · have hDepEqOld := hUniq dep hDepMem (beq_iff_eq.mp hDepEq)
          simp only [hDepEq, ↓reduceIte]
          rw [hDepEqOld]
          exact hDonePres (by rw [← hDepEqOld]; exact hDepDone)
        · simp only [hDepEq, Bool.false_eq_true, ↓reduceIte]
          exact hDepDone

/-! ### Headline Governance Theorems -/

/-- An empty task table with any WIP limit is well-formed. -/
theorem init_wf (limit : Nat) : WellFormed { wipLimit := limit, tasks := [] } := by
  refine ⟨by simp, by simp [activeCount], ?_⟩
  intro t ht
  cases ht

/-- Every successful `step` preserves `WellFormed`. -/
theorem step_preserves_wf {s s' : WorkflowState} {a : Action}
    (hWf : WellFormed s) (hStep : step s a = .ok s') : WellFormed s' := by
  have hWfCopy := hWf
  rcases hWfCopy with ⟨hNodup, hWip, hTasksWf⟩
  cases a with
  | create id author artifactHash deps =>
    simp only [step] at hStep
    cases hFind : findTask s.tasks id with
    | some _ => simp [hFind] at hStep
    | none =>
      simp only [hFind, Except.ok.injEq] at hStep
      subst hStep
      have hNotMem := findTask_none_not_mem_id hFind
      refine ⟨?_, ?_, ?_⟩
      · simp only [List.map_append, List.map_cons, List.map_nil]
        exact List.nodup_append.mpr ⟨hNodup, by simp, by
          intro x hx y hy
          simp only [List.mem_singleton] at hy
          subst hy
          intro hEq
          subst hEq
          exact hNotMem hx⟩
      · rw [activeCount_append]
        simpa [activeCount, TaskStatus.isActive] using hWip
      · intro t ht
        rcases List.mem_append.mp ht with hOld | hNew
        · have ⟨h1, h2, h3, h4⟩ := hTasksWf t hOld
          refine ⟨h1, h2, ?_, h4⟩
          intro hDone
          rcases h3 hDone with ⟨a1, a2, a3, a4, hDeps⟩
          refine ⟨a1, a2, a3, a4, fun d hd => ?_⟩
          rcases hDeps d hd with ⟨dep, hDepMem, hDepId, hDepDone⟩
          exact ⟨dep, List.mem_append_left _ hDepMem, hDepId, hDepDone⟩
        · simp only [List.mem_singleton] at hNew
          subst hNew
          simp [TaskWellFormed, TaskStatus.isActive, TaskStatus.isDone]

  | specify taskId =>
    simp only [step] at hStep
    cases hFind : findTask s.tasks taskId with
    | none => simp [hFind] at hStep
    | some t =>
      simp only [hFind] at hStep
      split at hStep
      · next hSt =>
        simp only [Except.ok.injEq] at hStep
        subst hStep
        have ⟨hMem, hId⟩ := findTask_some_mem_and_id hFind
        have hOldWf := hTasksWf t hMem
        apply replaceTask_preserves_wf hWf hFind _ rfl (fun hd => by simp [hSt] at hd)
        · exact Nat.le_trans (activeCount_replaceTask_le _ taskId (fun x hx hEq hAct => by
            have hxEq := eq_of_mem_of_nodup_id hNodup hx hMem (hEq.trans hId.symm)
            subst hxEq
            simp [TaskStatus.isActive] at hAct)) hWip
        · rcases hOldWf with ⟨h1, _, _, h4⟩
          refine ⟨h1, fun hAct => by simp [TaskStatus.isActive] at hAct,
            fun hDone => by simp [TaskStatus.isDone] at hDone, h4⟩
      · simp at hStep

  | approve_spec taskId approver =>
    simp only [step] at hStep
    cases hFind : findTask s.tasks taskId with
    | none => simp [hFind] at hStep
    | some t =>
      simp only [hFind] at hStep
      split at hStep
      · next hSt =>
        split at hStep
        · simp at hStep
        · simp only [Except.ok.injEq] at hStep
          subst hStep
          have ⟨hMem, hId⟩ := findTask_some_mem_and_id hFind
          have hOldWf := hTasksWf t hMem
          apply replaceTask_preserves_wf hWf hFind _ rfl (fun hd => by simp [hSt] at hd)
          · exact Nat.le_trans (activeCount_replaceTask_le _ taskId (fun x hx hEq hAct => by
              have hxEq := eq_of_mem_of_nodup_id hNodup hx hMem (hEq.trans hId.symm)
              subst hxEq
              simp [TaskStatus.isActive] at hAct)) hWip
          · rcases hOldWf with ⟨h1, _, _, h4⟩
            refine ⟨h1, fun hAct => by simp [TaskStatus.isActive] at hAct,
              fun hDone => by simp [TaskStatus.isDone] at hDone, h4⟩
      · simp at hStep

  | claim taskId actor =>
    simp only [step] at hStep
    cases hFind : findTask s.tasks taskId with
    | none => simp [hFind] at hStep
    | some t =>
      simp only [hFind] at hStep
      split at hStep
      · next hSt =>
        split at hStep
        · simp at hStep
        · split at hStep
          · next hWipLt =>
            simp only [Except.ok.injEq] at hStep
            subst hStep
            have ⟨hMem, _⟩ := findTask_some_mem_and_id hFind
            have hOldWf := hTasksWf t hMem
            apply replaceTask_preserves_wf hWf hFind _ rfl (fun hd => by simp [hSt] at hd)
            · have hInc := activeCount_replaceTask_inc
                (fun x => { x with owner := some actor, status := .claimed }) taskId hNodup
              omega
            · rcases hOldWf with ⟨h1, _, _, h4⟩
              refine ⟨h1, fun _ => rfl, fun hDone => by simp [TaskStatus.isDone] at hDone, h4⟩
          · simp at hStep
      · simp at hStep

  | implement taskId actor artifactHash =>
    simp only [step] at hStep
    cases hFind : findTask s.tasks taskId with
    | none => simp [hFind] at hStep
    | some t =>
      simp only [hFind] at hStep
      split at hStep
      · next hSt =>
        split at hStep
        · next hOwn =>
          simp only [Except.ok.injEq] at hStep
          subst hStep
          have ⟨hMem, hId⟩ := findTask_some_mem_and_id hFind
          apply replaceTask_preserves_wf hWf hFind _ rfl (fun hd => by simp [hSt] at hd)
          · exact Nat.le_trans (activeCount_replaceTask_le _ taskId (fun x hx hEq _ => by
              have hxEq := eq_of_mem_of_nodup_id hNodup hx hMem (hEq.trans hId.symm)
              subst hxEq
              simp [hSt, TaskStatus.isActive])) hWip
          · refine ⟨by simp, fun _ => by simp [hOwn],
              fun hDone => by simp [TaskStatus.isDone] at hDone,
              fun hRev => by simp at hRev⟩
        · simp at hStep
      · simp at hStep

  | record_test taskId testHash passed =>
    simp only [step] at hStep
    cases hFind : findTask s.tasks taskId with
    | none => simp [hFind] at hStep
    | some t =>
      simp only [hFind] at hStep
      split at hStep
      · next hSt =>
        split at hStep
        · split at hStep
          · simp only [Except.ok.injEq] at hStep
            subst hStep
            have ⟨hMem, hId⟩ := findTask_some_mem_and_id hFind
            have hOldWf := hTasksWf t hMem
            apply replaceTask_preserves_wf hWf hFind _ rfl (fun hd => by simp [hSt] at hd)
            · exact Nat.le_trans (activeCount_replaceTask_le _ taskId (fun x hx hEq _ => by
                have hxEq := eq_of_mem_of_nodup_id hNodup hx hMem (hEq.trans hId.symm)
                subst hxEq
                simp [hSt, TaskStatus.isActive])) hWip
            · rcases hOldWf with ⟨h1, h2, _, h4⟩
              refine ⟨h1, fun _ => h2 (by simp [hSt, TaskStatus.isActive]),
                fun hDone => by simp [TaskStatus.isDone] at hDone, h4⟩
          · simp at hStep
        · simp at hStep
      · simp at hStep

  | approve_review taskId reviewer reviewHash =>
    simp only [step] at hStep
    cases hFind : findTask s.tasks taskId with
    | none => simp [hFind] at hStep
    | some t =>
      simp only [hFind] at hStep
      split at hStep
      · next hSt =>
        split at hStep
        · simp at hStep
        · next hRevNe =>
          split at hStep
          · split at hStep
            · simp only [Except.ok.injEq] at hStep
              subst hStep
              have hActive : t.status.isActive = true := by
                rcases hSt with h | h <;> simp [h, TaskStatus.isActive]
              have ⟨hMem, hId⟩ := findTask_some_mem_and_id hFind
              have hOldWf := hTasksWf t hMem
              apply replaceTask_preserves_wf hWf hFind _ rfl (fun hd => by
                rcases hSt with h | h <;> simp [h, TaskStatus.isDone] at hd)
              · exact Nat.le_trans (activeCount_replaceTask_le _ taskId (fun x hx hEq _ => by
                  have hxEq := eq_of_mem_of_nodup_id hNodup hx hMem (hEq.trans hId.symm)
                  subst hxEq
                  exact hActive)) hWip
              · rcases hOldWf with ⟨h1, h2, _, _⟩
                have hNotAuth : t.author ∉ (if reviewer ∈ t.reviewers then t.reviewers else reviewer :: t.reviewers) := by
                  split
                  · exact h1
                  · intro hIn
                    rcases List.mem_cons.mp hIn with hEq | hInOld
                    · exact hRevNe hEq.symm
                    · exact h1 hInOld
                have hNonEmpty : (if reviewer ∈ t.reviewers then t.reviewers else reviewer :: t.reviewers) ≠ [] := by
                  split
                  · rename_i hIn
                    intro hNil
                    rw [hNil] at hIn
                    cases hIn
                  · simp
                refine ⟨hNotAuth, fun _ => h2 hActive,
                  fun hDone => by simp [TaskStatus.isDone] at hDone,
                  fun _ => ⟨hNonEmpty, hNotAuth⟩⟩
            · simp at hStep
          · simp at hStep
      · simp at hStep

  | merge taskId =>
    simp only [step] at hStep
    cases hFind : findTask s.tasks taskId with
    | none => simp [hFind] at hStep
    | some t =>
      simp only [hFind] at hStep
      split at hStep
      · next hSt =>
        split at hStep
        · next hTh =>
          split at hStep
          · next hRh =>
            split at hStep
            · next hEmpty =>
              split at hStep
              · simp at hStep
              · next hSelf =>
                split at hStep
                · next hDeps =>
                  simp only [Except.ok.injEq] at hStep
                  subst hStep
                  have hRne : t.reviewers ≠ [] := by
                    intro hNil
                    rw [hNil] at hEmpty
                    simp at hEmpty
                  have hDepsSound := depsReady_sound hDeps
                  have ⟨hMem, hId⟩ := findTask_some_mem_and_id hFind
                  apply replaceTask_preserves_wf hWf hFind _ rfl (fun _ => rfl)
                  · exact Nat.le_trans (activeCount_replaceTask_le _ taskId (fun x hx hEq hAct => by
                      simp [TaskStatus.isActive] at hAct)) hWip
                  · refine ⟨hSelf, fun hAct => by simp [TaskStatus.isActive] at hAct, ?_,
                      fun _ => ⟨hRne, hSelf⟩⟩
                    intro _
                    refine ⟨hTh, hRh, hRne, hSelf, ?_⟩
                    intro d hd
                    rcases hDepsSound d hd with ⟨dep, hDepMem, hDepId, hDepDone⟩
                    have hDepNeTaskId : dep.id ≠ taskId := by
                      intro hEq
                      have hDepEq := eq_of_mem_of_nodup_id hNodup hDepMem hMem (hEq.trans hId.symm)
                      rw [hDepEq, hSt] at hDepDone
                      simp [TaskStatus.isDone] at hDepDone
                    have hDepNeB : (dep.id == taskId) = false := beq_false_of_ne hDepNeTaskId
                    have hIn := mem_replaceTask_of_mem (taskId := taskId) (f := fun x => { x with status := .merged }) hDepMem
                    simp only [hDepNeB, Bool.false_eq_true, ↓reduceIte] at hIn
                    exact ⟨dep, hIn, hDepId, hDepDone⟩
                · simp at hStep
            · simp at hStep
          · simp at hStep
        · simp at hStep
      · simp at hStep

  | release taskId =>
    simp only [step] at hStep
    cases hFind : findTask s.tasks taskId with
    | none => simp [hFind] at hStep
    | some t =>
      simp only [hFind] at hStep
      split at hStep
      · next hSt =>
        simp only [Except.ok.injEq] at hStep
        subst hStep
        have ⟨hMem, _⟩ := findTask_some_mem_and_id hFind
        have hOldWf := hTasksWf t hMem
        apply replaceTask_preserves_wf hWf hFind _ rfl (fun _ => rfl)
        · exact Nat.le_trans (activeCount_replaceTask_le _ taskId (fun x hx hEq hAct => by
            simp [TaskStatus.isActive] at hAct)) hWip
        · rcases hOldWf with ⟨h1, _, h3, h4⟩
          rcases h3 (by simp [hSt, TaskStatus.isDone]) with ⟨hTh, hRh, hRne, hAuth, hDeps⟩
          refine ⟨h1, fun hAct => by simp [TaskStatus.isActive] at hAct, ?_, h4⟩
          intro _
          refine ⟨hTh, hRh, hRne, hAuth, ?_⟩
          intro d hd
          rcases hDeps d hd with ⟨dep, hDepMem, hDepId, hDepDone⟩
          let f : Task → Task := fun x => { x with status := .released }
          refine ⟨if dep.id == taskId then f dep else dep, mem_replaceTask_of_mem hDepMem, ?_, ?_⟩
          · split <;> simp [f, hDepId]
          · split
            · simp [f, TaskStatus.isDone]
            · exact hDepDone
      · simp at hStep

  | reclaim taskId =>
    simp only [step] at hStep
    cases hFind : findTask s.tasks taskId with
    | none => simp [hFind] at hStep
    | some t =>
      simp only [hFind] at hStep
      split at hStep
      · next hAct =>
        simp only [Except.ok.injEq] at hStep
        subst hStep
        have hNotDone : t.status.isDone = false := by
          rcases TaskStatus.isActive_iff t.status |>.mp hAct with h | h | h | h <;>
            simp [h, TaskStatus.isDone]
        apply replaceTask_preserves_wf hWf hFind _ rfl (fun hd => by simp [hNotDone] at hd)
        · exact Nat.le_trans (activeCount_replaceTask_le _ taskId (fun x hx hEq hA => by
            simp [TaskStatus.isActive] at hA)) hWip
        · refine ⟨by simp, fun hA => by simp [TaskStatus.isActive] at hA,
            fun hd => by simp [TaskStatus.isDone] at hd, fun hr => by simp at hr⟩
      · simp at hStep

  | revise taskId newHash =>
    simp only [step] at hStep
    cases hFind : findTask s.tasks taskId with
    | none => simp [hFind] at hStep
    | some t =>
      simp only [hFind] at hStep
      have ⟨hMem, hId⟩ := findTask_some_mem_and_id hFind
      have hOldWf := hTasksWf t hMem
      cases hSt : t.status <;> simp only [hSt] at hStep
      · simp only [Except.ok.injEq] at hStep; subst hStep
        apply replaceTask_preserves_wf hWf hFind _ rfl (fun hd => by simp [hSt, TaskStatus.isDone] at hd)
        · exact Nat.le_trans (activeCount_replaceTask_le _ taskId (fun x hx hEq hAct => by
            have hxEq := eq_of_mem_of_nodup_id hNodup hx hMem (hEq.trans hId.symm)
            subst hxEq; simp [hSt, TaskStatus.isActive] at hAct)) hWip
        · refine ⟨by simp, fun hAct => by simp [hSt, TaskStatus.isActive] at hAct,
            fun hd => by simp [hSt, TaskStatus.isDone] at hd, fun hr => by simp at hr⟩
      · simp only [Except.ok.injEq] at hStep; subst hStep
        apply replaceTask_preserves_wf hWf hFind _ rfl (fun hd => by simp [hSt, TaskStatus.isDone] at hd)
        · exact Nat.le_trans (activeCount_replaceTask_le _ taskId (fun x hx hEq hAct => by
            have hxEq := eq_of_mem_of_nodup_id hNodup hx hMem (hEq.trans hId.symm)
            subst hxEq; simp [hSt, TaskStatus.isActive] at hAct)) hWip
        · refine ⟨by simp, fun hAct => by simp [hSt, TaskStatus.isActive] at hAct,
            fun hd => by simp [hSt, TaskStatus.isDone] at hd, fun hr => by simp at hr⟩
      · simp only [Except.ok.injEq] at hStep; subst hStep
        apply replaceTask_preserves_wf hWf hFind _ rfl (fun hd => by simp [hSt, TaskStatus.isDone] at hd)
        · exact Nat.le_trans (activeCount_replaceTask_le _ taskId (fun x hx hEq hAct => by
            have hxEq := eq_of_mem_of_nodup_id hNodup hx hMem (hEq.trans hId.symm)
            subst hxEq; simp [hSt, TaskStatus.isActive] at hAct)) hWip
        · refine ⟨by simp, fun hAct => by simp [hSt, TaskStatus.isActive] at hAct,
            fun hd => by simp [hSt, TaskStatus.isDone] at hd, fun hr => by simp at hr⟩
      · simp only [Except.ok.injEq] at hStep; subst hStep
        apply replaceTask_preserves_wf hWf hFind _ rfl (fun hd => by simp [hSt, TaskStatus.isDone] at hd)
        · exact Nat.le_trans (activeCount_replaceTask_le _ taskId (fun x hx hEq _ => by
            have hxEq := eq_of_mem_of_nodup_id hNodup hx hMem (hEq.trans hId.symm)
            subst hxEq; simp [hSt, TaskStatus.isActive])) hWip
        · refine ⟨by simp, fun _ => hOldWf.2.1 (by simp [hSt, TaskStatus.isActive]),
            fun hd => by simp [TaskStatus.isDone] at hd, fun hr => by simp at hr⟩
      · simp only [Except.ok.injEq] at hStep; subst hStep
        apply replaceTask_preserves_wf hWf hFind _ rfl (fun hd => by simp [hSt, TaskStatus.isDone] at hd)
        · exact Nat.le_trans (activeCount_replaceTask_le _ taskId (fun x hx hEq _ => by
            have hxEq := eq_of_mem_of_nodup_id hNodup hx hMem (hEq.trans hId.symm)
            subst hxEq; simp [hSt, TaskStatus.isActive])) hWip
        · refine ⟨by simp, fun _ => hOldWf.2.1 (by simp [hSt, TaskStatus.isActive]),
            fun hd => by simp [TaskStatus.isDone] at hd, fun hr => by simp at hr⟩
      · simp only [Except.ok.injEq] at hStep; subst hStep
        apply replaceTask_preserves_wf hWf hFind _ rfl (fun hd => by simp [hSt, TaskStatus.isDone] at hd)
        · exact Nat.le_trans (activeCount_replaceTask_le _ taskId (fun x hx hEq _ => by
            have hxEq := eq_of_mem_of_nodup_id hNodup hx hMem (hEq.trans hId.symm)
            subst hxEq; simp [hSt, TaskStatus.isActive])) hWip
        · refine ⟨by simp, fun _ => hOldWf.2.1 (by simp [hSt, TaskStatus.isActive]),
            fun hd => by simp [TaskStatus.isDone] at hd, fun hr => by simp at hr⟩
      · simp only [Except.ok.injEq] at hStep; subst hStep
        apply replaceTask_preserves_wf hWf hFind _ rfl (fun hd => by simp [hSt, TaskStatus.isDone] at hd)
        · exact Nat.le_trans (activeCount_replaceTask_le _ taskId (fun x hx hEq _ => by
            have hxEq := eq_of_mem_of_nodup_id hNodup hx hMem (hEq.trans hId.symm)
            subst hxEq; simp [hSt, TaskStatus.isActive])) hWip
        · refine ⟨by simp, fun _ => hOldWf.2.1 (by simp [hSt, TaskStatus.isActive]),
            fun hd => by simp [TaskStatus.isDone] at hd, fun hr => by simp at hr⟩
      · simp at hStep
      · simp at hStep
      · simp at hStep
      · simp at hStep

  | cancel taskId =>
    simp only [step] at hStep
    cases hFind : findTask s.tasks taskId with
    | none => simp [hFind] at hStep
    | some t =>
      simp only [hFind] at hStep
      split at hStep
      · simp at hStep
      · next hNotTerm =>
        simp only [Except.ok.injEq] at hStep
        subst hStep
        have hNotDone : t.status.isDone = false := by
          cases hSt : t.status
          · simp [TaskStatus.isDone]
          · simp [TaskStatus.isDone]
          · simp [TaskStatus.isDone]
          · simp [TaskStatus.isDone]
          · simp [TaskStatus.isDone]
          · simp [TaskStatus.isDone]
          · simp [TaskStatus.isDone]
          · exact absurd (Or.inl hSt) hNotTerm
          · exact absurd (Or.inr (Or.inl hSt)) hNotTerm
          · simp [TaskStatus.isDone]
          · simp [TaskStatus.isDone]
        apply replaceTask_preserves_wf hWf hFind _ rfl (fun hd => by simp [hNotDone] at hd)
        · exact Nat.le_trans (activeCount_replaceTask_le _ taskId (fun x hx hEq hAct => by
            simp [TaskStatus.isActive] at hAct)) hWip
        · refine ⟨by simp, fun hAct => by simp [TaskStatus.isActive] at hAct,
            fun hd => by simp [TaskStatus.isDone] at hd, fun hr => by simp at hr⟩

/-- Every valid trace of actions starting from a well-formed state preserves `WellFormed`. -/
theorem trace_preserves_wf {s s' : WorkflowState} {actions : List Action}
    (hWf : WellFormed s) (hTrace : runTrace s actions = .ok s') : WellFormed s' := by
  induction actions generalizing s with
  | nil =>
    simp only [runTrace, Except.ok.injEq] at hTrace
    subst hTrace
    exact hWf
  | cons a rest ih =>
    simp only [runTrace, bind, Except.bind] at hTrace
    cases hStep : step s a with
    | error e => simp [hStep] at hTrace
    | ok sMid =>
      simp only [hStep] at hTrace
      exact ih (step_preserves_wf hWf hStep) hTrace

/-- No reachable state ever admits a task whose author is in its reviewers list. -/
theorem no_self_approval_reachable {s s' : WorkflowState} {actions : List Action}
    (hWf : WellFormed s) (hTrace : runTrace s actions = .ok s') :
    ∀ t ∈ s'.tasks, t.author ∉ t.reviewers := by
  have hWf' := trace_preserves_wf hWf hTrace
  intro t ht
  exact (hWf'.2.2 t ht).1

/-- No reachable state ever exceeds its configured WIP limit. -/
theorem wip_never_exceeded {s s' : WorkflowState} {actions : List Action}
    (hWf : WellFormed s) (hTrace : runTrace s actions = .ok s') :
    activeCount s'.tasks ≤ s'.wipLimit :=
  (trace_preserves_wf hWf hTrace).2.1

/-- Merged or released tasks always carry exact matching test/review hashes and non-empty reviewers. -/
theorem merge_requires_exact_hash_evidence {s s' : WorkflowState} {actions : List Action}
    (hWf : WellFormed s) (hTrace : runTrace s actions = .ok s') :
    ∀ t ∈ s'.tasks, (t.status = .merged ∨ t.status = .released) →
      t.testHash = some t.artifactHash ∧
      t.reviewHash = some t.artifactHash ∧
      t.reviewers ≠ [] := by
  have hWf' := trace_preserves_wf hWf hTrace
  intro t ht hSt
  have hDone : t.status.isDone = true := TaskStatus.isDone_iff t.status |>.mpr hSt
  have ⟨hTh, hRh, hRne, _⟩ := (hWf'.2.2 t ht).2.2.1 hDone
  exact ⟨hTh, hRh, hRne⟩

end LeanCore.Workflow
