import Lean.Data.Json
import LeanCore.Workflow
import LeanCore.DagPolicy
import LeanCore.Triz

/-
  Line-delimited JSON-RPC IPC daemon exposing the formally verified
  transition, DAG invalidation, policy evaluation, and TRIZ modules.
-/

open Lean (Json ToJson FromJson toJson fromJson?)
open LeanCore.Workflow
open LeanCore.DagPolicy
open LeanCore.Triz

namespace LeanCore.IPC

private def okJson (fields : List (String × Json)) : Json :=
  Json.mkObj (("ok", Json.bool true) :: fields)

private def errJson (msg : String) : Json :=
  Json.mkObj [("ok", Json.bool false), ("error", Json.str msg)]

private def getFieldAlt [FromJson α] (j : Json) (k1 k2 : String) : Except String α :=
  match j.getObjVal? k1 with
  | .ok v => fromJson? v
  | .error _ =>
    match j.getObjVal? k2 with
    | .ok v => fromJson? v
    | .error _ => .error s!"missing required field '{k1}'"

private def getOptFieldAlt [FromJson α] (j : Json) (k1 k2 : String) (default : α) : Except String α :=
  match j.getObjVal? k1 with
  | .ok Json.null => .ok default
  | .ok v => fromJson? v
  | .error _ =>
    match j.getObjVal? k2 with
    | .ok Json.null => .ok default
    | .ok v => fromJson? v
    | .error _ => .ok default

private def getOptStrAlt (j : Json) (k1 k2 : String) : Except String (Option String) :=
  match j.getObjVal? k1 with
  | .ok Json.null => .ok none
  | .ok v => some <$> fromJson? v
  | .error _ =>
    match j.getObjVal? k2 with
    | .ok Json.null => .ok none
    | .ok v => some <$> fromJson? v
    | .error _ => .ok none

/-! ### Workflow JSON codecs -/

private def taskStatusToStr : TaskStatus → String
  | .created => "created"
  | .specified => "specified"
  | .spec_approved => "spec_approved"
  | .claimed => "claimed"
  | .implemented => "implemented"
  | .tested => "tested"
  | .reviewed => "reviewed"
  | .merged => "merged"
  | .released => "released"
  | .blocked => "blocked"
  | .cancelled => "cancelled"

private def taskStatusFromStr : String → Except String TaskStatus
  | "created" => .ok .created
  | "specified" => .ok .specified
  | "spec_approved" => .ok .spec_approved
  | "claimed" => .ok .claimed
  | "implemented" => .ok .implemented
  | "tested" => .ok .tested
  | "reviewed" => .ok .reviewed
  | "merged" => .ok .merged
  | "released" => .ok .released
  | "blocked" => .ok .blocked
  | "cancelled" => .ok .cancelled
  | s => .error s!"unknown task status: {s}"

instance : ToJson TaskStatus where
  toJson st := Json.str (taskStatusToStr st)

instance : FromJson TaskStatus where
  fromJson? j := do
    let s ← j.getStr?
    taskStatusFromStr s

instance : ToJson Task where
  toJson t := Json.mkObj [
    ("id", toJson t.id),
    ("author", toJson t.author),
    ("owner", toJson t.owner),
    ("status", toJson t.status),
    ("artifactHash", toJson t.artifactHash),
    ("testHash", toJson t.testHash),
    ("reviewHash", toJson t.reviewHash),
    ("reviewers", toJson t.reviewers),
    ("deps", toJson t.deps)
  ]

instance : FromJson Task where
  fromJson? j := do
    let id ← j.getObjValAs? String "id"
    let author ← j.getObjValAs? String "author"
    let owner ← getOptStrAlt j "owner" "owner"
    let status ← getOptFieldAlt j "status" "status" TaskStatus.created
    let artifactHash ← getFieldAlt (α := String) j "artifactHash" "artifact_hash"
    let testHash ← getOptStrAlt j "testHash" "test_hash"
    let reviewHash ← getOptStrAlt j "reviewHash" "review_hash"
    let reviewers ← getOptFieldAlt j "reviewers" "reviewers" ([] : List String)
    let deps ← getOptFieldAlt j "deps" "deps" ([] : List String)
    .ok {
      id := id
      author := author
      owner := owner
      status := status
      artifactHash := artifactHash
      testHash := testHash
      reviewHash := reviewHash
      reviewers := reviewers
      deps := deps
    }

instance : ToJson WorkflowState where
  toJson s := Json.mkObj [
    ("wipLimit", toJson s.wipLimit),
    ("tasks", toJson s.tasks)
  ]

instance : FromJson WorkflowState where
  fromJson? j := do
    let wipLimit ← getFieldAlt (α := Nat) j "wipLimit" "wip_limit"
    let tasks ← getOptFieldAlt j "tasks" "tasks" ([] : List Task)
    .ok { wipLimit := wipLimit, tasks := tasks }

instance : FromJson Action where
  fromJson? j := do
    let kind ← getFieldAlt (α := String) j "type" "op"
    match kind with
    | "create" => do
      let id ← j.getObjValAs? String "id"
      let author ← j.getObjValAs? String "author"
      let artifactHash ← getFieldAlt (α := String) j "artifactHash" "artifact_hash"
      let deps ← getOptFieldAlt j "deps" "deps" ([] : List String)
      .ok (.create id author artifactHash deps)
    | "specify" => do
      let taskId ← getFieldAlt (α := String) j "taskId" "task_id"
      .ok (.specify taskId)
    | "approve_spec" => do
      let taskId ← getFieldAlt (α := String) j "taskId" "task_id"
      let approver ← getFieldAlt (α := String) j "approver" "actor"
      .ok (.approve_spec taskId approver)
    | "claim" => do
      let taskId ← getFieldAlt (α := String) j "taskId" "task_id"
      let actor ← j.getObjValAs? String "actor"
      .ok (.claim taskId actor)
    | "implement" => do
      let taskId ← getFieldAlt (α := String) j "taskId" "task_id"
      let actor ← j.getObjValAs? String "actor"
      let artifactHash ← getFieldAlt (α := String) j "artifactHash" "artifact_hash"
      .ok (.implement taskId actor artifactHash)
    | "record_test" => do
      let taskId ← getFieldAlt (α := String) j "taskId" "task_id"
      let testHash ← getFieldAlt (α := String) j "testHash" "test_hash"
      let passed ← j.getObjValAs? Bool "passed"
      .ok (.record_test taskId testHash passed)
    | "approve_review" => do
      let taskId ← getFieldAlt (α := String) j "taskId" "task_id"
      let reviewer ← getFieldAlt (α := String) j "reviewer" "actor"
      let reviewHash ← getFieldAlt (α := String) j "reviewHash" "review_hash"
      .ok (.approve_review taskId reviewer reviewHash)
    | "merge" => do
      let taskId ← getFieldAlt (α := String) j "taskId" "task_id"
      .ok (.merge taskId)
    | "release" => do
      let taskId ← getFieldAlt (α := String) j "taskId" "task_id"
      .ok (.release taskId)
    | "reclaim" => do
      let taskId ← getFieldAlt (α := String) j "taskId" "task_id"
      .ok (.reclaim taskId)
    | "revise" => do
      let taskId ← getFieldAlt (α := String) j "taskId" "task_id"
      let artifactHash ← getFieldAlt (α := String) j "artifactHash" "artifact_hash"
      .ok (.revise taskId artifactHash)
    | "cancel" => do
      let taskId ← getFieldAlt (α := String) j "taskId" "task_id"
      .ok (.cancel taskId)
    | other => .error s!"unknown workflow action: {other}"

/-! ### DAG & Policy JSON codecs -/

private def parseEdge : Json → Except String (String × String)
  | .arr #[a, b] => do
    let u ← a.getStr?
    let v ← b.getStr?
    .ok (u, v)
  | j => do
    let u ← getFieldAlt (α := String) j "from" "src"
    let v ← getFieldAlt (α := String) j "to" "dst"
    .ok (u, v)

private def parseEdges (j : Json) : Except String Edges := do
  let arr ← j.getArr?
  arr.toList.mapM parseEdge

instance : FromJson Effect where
  fromJson? j := do
    let s ← j.getStr?
    match s with
    | "permit" => .ok .permit
    | "forbid" => .ok .forbid
    | _ => .error s!"unknown policy effect: {s}"

instance : FromJson Rule where
  fromJson? j := do
    let effect ← j.getObjValAs? Effect "effect"
    let principal ← getOptStrAlt j "principal" "principal"
    let action ← getOptStrAlt j "action" "action"
    .ok { effect := effect, principal := principal, action := action }

instance : FromJson PolicyRequest where
  fromJson? j := do
    let principal ← j.getObjValAs? String "principal"
    let action ← j.getObjValAs? String "action"
    let author ← j.getObjValAs? String "author"
    let coauthors ← getOptFieldAlt j "coauthors" "coauthors" ([] : List String)
    .ok { principal := principal, action := action, author := author, coauthors := coauthors }

private def decisionToStr : Decision → String
  | .allow => "allow"
  | .deny => "deny"

/-! ### TRIZ JSON codecs -/

private def trizStageToStr : TrizStage → String
  | .intake => "intake"
  | .functional => "functional"
  | .root_cause => "root_cause"
  | .contradiction => "contradiction"
  | .matrix => "matrix"
  | .solutions => "solutions"
  | .validation => "validation"

private def trizStageFromStr : String → Except String TrizStage
  | "intake" => .ok .intake
  | "functional" => .ok .functional
  | "root_cause" => .ok .root_cause
  | "contradiction" => .ok .contradiction
  | "matrix" => .ok .matrix
  | "solutions" => .ok .solutions
  | "validation" => .ok .validation
  | s => .error s!"unknown TRIZ stage: {s}"

instance : ToJson TrizStage where
  toJson st := Json.str (trizStageToStr st)

instance : FromJson TrizStage where
  fromJson? j := do
    let s ← j.getStr?
    trizStageFromStr s

private def parseContradictionOpt (j : Json) (k1 k2 : String) : Except String (Option (Nat × Nat)) :=
  let raw? :=
    match j.getObjVal? k1 with
    | .ok v => some v
    | .error _ =>
      match j.getObjVal? k2 with
      | .ok v => some v
      | .error _ => none
  match raw? with
  | none => .ok none
  | some Json.null => .ok none
  | some (.arr #[a, b]) => do
    let i ← fromJson? a
    let w ← fromJson? b
    .ok (some (i, w))
  | some obj => do
    let i ← obj.getObjValAs? Nat "improving"
    let w ← obj.getObjValAs? Nat "worsening"
    .ok (some (i, w))

instance : ToJson TrizState where
  toJson s :=
    let conJson :=
      match s.contradiction with
      | none => Json.null
      | some (i, w) => Json.arr #[toJson i, toJson w]
    Json.mkObj [
      ("stage", toJson s.stage),
      ("approvedStages", toJson s.approvedStages),
      ("rootCause", toJson s.rootCause),
      ("contradiction", conJson),
      ("matrixVersion", toJson s.matrixVersion),
      ("selectedPrinciples", toJson s.selectedPrinciples),
      ("solutions", toJson s.solutions),
      ("checkedConstraints", toJson s.checkedConstraints),
      ("openConstraints", toJson s.openConstraints)
    ]

instance : FromJson TrizState where
  fromJson? j := do
    let stage ← getOptFieldAlt j "stage" "stage" TrizStage.intake
    let approvedStages ← getOptFieldAlt j "approvedStages" "approved_stages" ([] : List TrizStage)
    let rootCause ← getOptStrAlt j "rootCause" "root_cause"
    let contradiction ← parseContradictionOpt j "contradiction" "contradiction"
    let matrixVersion ← getOptFieldAlt j "matrixVersion" "matrix_version" currentMatrixVersion
    let selectedPrinciples ← getOptFieldAlt j "selectedPrinciples" "selected_principles" ([] : List Nat)
    let solutions ← getOptFieldAlt j "solutions" "solutions" ([] : List String)
    let checkedConstraints ← getOptFieldAlt j "checkedConstraints" "checked_constraints" ([] : List String)
    let openConstraints ← getOptFieldAlt j "openConstraints" "open_constraints" ([] : List String)
    .ok {
      stage := stage
      approvedStages := approvedStages
      rootCause := rootCause
      contradiction := contradiction
      matrixVersion := matrixVersion
      selectedPrinciples := selectedPrinciples
      solutions := solutions
      checkedConstraints := checkedConstraints
      openConstraints := openConstraints
    }

instance : FromJson TrizAction where
  fromJson? j := do
    let kind ← getFieldAlt (α := String) j "type" "op"
    match kind with
    | "advance" => .ok .advance
    | "approve_stage" => do
      let stage ← j.getObjValAs? TrizStage "stage"
      .ok (.approve_stage stage)
    | "revise_root_cause" => do
      let newCause ←
        match j.getObjValAs? String "newCause" with
        | .ok c => .ok c
        | .error _ =>
          match j.getObjValAs? String "rootCause" with
          | .ok c => .ok c
          | .error _ => getFieldAlt (α := String) j "root_cause" "cause"
      .ok (.revise_root_cause newCause)
    | "revise_contradiction" => do
      let improving ← j.getObjValAs? Nat "improving"
      let worsening ← j.getObjValAs? Nat "worsening"
      .ok (.revise_contradiction improving worsening)
    | "lookup_matrix" => do
      let version ← getOptFieldAlt j "version" "matrixVersion" currentMatrixVersion
      let improving ← j.getObjValAs? Nat "improving"
      let worsening ← j.getObjValAs? Nat "worsening"
      .ok (.lookup_matrix version improving worsening)
    | "propose_solution" => do
      let solution ← j.getObjValAs? String "solution"
      .ok (.propose_solution solution)
    | other => .error s!"unknown TRIZ action: {other}"

/-! ### Command dispatch -/

/-- Dispatch a parsed JSON request object to one of the 6 verified commands. -/
def handleRequest (j : Json) : Json :=
  let cmd? : Except String String :=
    match j.getObjValAs? String "cmd" with
    | .ok c => .ok c
    | .error _ => j.getObjValAs? String "method"
  match cmd? with
  | .error e => errJson s!"missing command: {e}"
  | .ok "ping" =>
    okJson [("version", Json.str "lean-4.36.0")]
  | .ok "workflow_step" =>
    match (do
      let st ← j.getObjValAs? WorkflowState "state"
      let act ← j.getObjValAs? Action "action"
      step st act) with
    | .ok st' => okJson [("state", toJson st')]
    | .error e => errJson e
  | .ok "dag_invalidate" =>
    match (do
      let edgesJson ← j.getObjVal? "edges"
      let edges ← parseEdges edgesJson
      let changed ← j.getObjValAs? String "changed"
      Except.ok (invalidateFrom edges changed)) with
    | .ok inv => okJson [("invalidated", toJson inv)]
    | .error e => errJson e
  | .ok "policy_eval" =>
    match (do
      let rules ← j.getObjValAs? (List Rule) "rules"
      let req ← j.getObjValAs? PolicyRequest "request"
      Except.ok (evalPolicyWithReason rules req)) with
    | .ok (dec, reason) =>
      okJson [("decision", Json.str (decisionToStr dec)), ("reason", Json.str reason)]
    | .error e => errJson e
  | .ok "triz_step" =>
    match (do
      let st ← j.getObjValAs? TrizState "state"
      let act ← j.getObjValAs? TrizAction "action"
      trizStep st act) with
    | .ok st' => okJson [("state", toJson st')]
    | .error e => errJson e
  | .ok "triz_lookup" =>
    match (do
      let version ← j.getObjValAs? String "version"
      let improving ← j.getObjValAs? Nat "improving"
      let worsening ← j.getObjValAs? Nat "worsening"
      lookupMatrix version improving worsening) with
    | .ok principles => okJson [("principles", toJson principles)]
    | .error e => errJson e
  | .ok unknown =>
    errJson s!"unknown command: {unknown}"

partial def loop (stdin : IO.FS.Stream) (stdout : IO.FS.Stream) : IO Unit := do
  let line ← stdin.getLine
  if line.isEmpty then
    return ()
  let trimmed := line.trimAscii.copy
  if !trimmed.isEmpty then
    let response :=
      match Json.parse trimmed with
      | .error err => errJson s!"invalid JSON: {err}"
      | .ok req => handleRequest req
    stdout.putStrLn response.compress
    stdout.flush
  loop stdin stdout

end LeanCore.IPC

def main : IO Unit := do
  let stdin ← IO.getStdin
  let stdout ← IO.getStdout
  LeanCore.IPC.loop stdin stdout
