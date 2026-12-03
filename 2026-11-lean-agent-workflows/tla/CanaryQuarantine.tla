------------------------- MODULE CanaryQuarantine -------------------------
\* Shift-boundary canary verification and retroactive suspect quarantine
\* modeling NASA-STD-8739.4A §12.3.5b and SR70-4053 §5.3.
\* Each batch executes PreCanary -> Producing -> PostCanary -> (next batch or Done).
\* Silent harness drift can trigger during Producing; PostCanary evaluates both
\* positive and negative calibrated fixtures. On pass, pending items promote to
\* cleared; on failure, EVERY pending item emitted since the last clean PreCanary
\* is retroactively marked suspect while previously cleared items are preserved.
\*
\* Scope & Assumption: This model assumes a deterministic, perfect canary/regression
\* detector (every injected harness drift is caught immediately at the next canary
\* check). It proves quarantine completeness and safety *conditional on* deterministic
\* fault detection rather than proving that imperfect statistical detectors never miss faults.

EXTENDS Naturals, Sequences

CONSTANTS MaxItems, MaxBatches

ASSUME MaxItems \in Nat /\ MaxItems >= 1 /\ MaxBatches \in Nat /\ MaxBatches >= 1

VARIABLES
    currentBatch,
    phase,
    driftInjected,
    batchItemCount,
    items,
    everCleared,
    batchPassed,
    canaryFailed,
    failedBatch

vars == <<
    currentBatch,
    phase,
    driftInjected,
    batchItemCount,
    items,
    everCleared,
    batchPassed,
    canaryFailed,
    failedBatch
>>

Phases == {"PreCanary", "Producing", "PostCanary", "Done"}
ItemStatuses == {"pending", "cleared", "suspect"}
ItemRecord == [batch: 1..MaxBatches, status: ItemStatuses, drifted: BOOLEAN]

\* Modeling assumption (perfect canary detector): any injected drift causes both
\* positive and negative canary fixtures to fail deterministically, triggering
\* immediate quarantine. Safety holds *under* deterministic fault detection;
\* this spec does not model false negatives in imperfect statistical detectors.
PositiveCanaryPasses == ~driftInjected
NegativeCanaryDetectsSeed == ~driftInjected
CanarySuitePasses == PositiveCanaryPasses /\ NegativeCanaryDetectsSeed

TypeOK ==
    /\ currentBatch \in 1..MaxBatches
    /\ phase \in Phases
    /\ driftInjected \in BOOLEAN
    /\ batchItemCount \in 0..MaxItems
    /\ items \in Seq(ItemRecord)
    /\ Len(items) <= MaxBatches * MaxItems
    /\ everCleared \subseteq 1..(MaxBatches * MaxItems)
    /\ batchPassed \in [1..MaxBatches -> BOOLEAN]
    /\ canaryFailed \in BOOLEAN
    /\ failedBatch \in 0..MaxBatches

Init ==
    /\ currentBatch = 1
    /\ phase = "PreCanary"
    /\ driftInjected = FALSE
    /\ batchItemCount = 0
    /\ items = <<>>
    /\ everCleared = {}
    /\ batchPassed = [b \in 1..MaxBatches |-> FALSE]
    /\ canaryFailed = FALSE
    /\ failedBatch = 0

\* Start-of-shift calibrated positive and negative canary verification.
PreCanaryCheck ==
    /\ phase = "PreCanary"
    /\ IF CanarySuitePasses THEN
           /\ phase' = "Producing"
           /\ batchItemCount' = 0
           /\ UNCHANGED <<currentBatch, driftInjected, items, everCleared, batchPassed, canaryFailed, failedBatch>>
       ELSE
           /\ canaryFailed' = TRUE
           /\ failedBatch' = currentBatch
           /\ phase' = "Done"
           /\ UNCHANGED <<currentBatch, driftInjected, batchItemCount, items, everCleared, batchPassed>>

\* Silent harness drift can occur at shift boundary or mid-batch during production.
InjectDrift ==
    /\ phase \in {"PreCanary", "Producing"}
    /\ ~driftInjected
    /\ driftInjected' = TRUE
    /\ UNCHANGED <<currentBatch, phase, batchItemCount, items, everCleared, batchPassed, canaryFailed, failedBatch>>

ProduceItem ==
    /\ phase = "Producing"
    /\ batchItemCount < MaxItems
    /\ items' = Append(items, [batch |-> currentBatch, status |-> "pending", drifted |-> driftInjected])
    /\ batchItemCount' = batchItemCount + 1
    /\ UNCHANGED <<currentBatch, phase, driftInjected, everCleared, batchPassed, canaryFailed, failedBatch>>

EnterPostCanary ==
    /\ phase = "Producing"
    /\ batchItemCount >= 1
    /\ phase' = "PostCanary"
    /\ UNCHANGED <<currentBatch, driftInjected, batchItemCount, items, everCleared, batchPassed, canaryFailed, failedBatch>>

\* End-of-shift calibrated positive and negative canary verification.
\* Pass promotes current pending batch items to cleared; failure retroactively
\* quarantines EVERY pending item since the last clean PreCanary as suspect.
PostCanaryCheck ==
    /\ phase = "PostCanary"
    /\ IF CanarySuitePasses THEN
           LET newCleared == { i \in 1..Len(items) : items[i].status = "pending" }
           IN
           /\ items' = [i \in 1..Len(items) |->
                  IF items[i].status = "pending"
                  THEN [items[i] EXCEPT !.status = "cleared"]
                  ELSE items[i]]
           /\ everCleared' = everCleared \cup newCleared
           /\ batchPassed' = [batchPassed EXCEPT ![currentBatch] = TRUE]
           /\ IF currentBatch < MaxBatches THEN
                  /\ currentBatch' = currentBatch + 1
                  /\ phase' = "PreCanary"
                  /\ batchItemCount' = 0
              ELSE
                  /\ phase' = "Done"
                  /\ UNCHANGED <<currentBatch, batchItemCount>>
           /\ UNCHANGED <<driftInjected, canaryFailed, failedBatch>>
       ELSE
           /\ items' = [i \in 1..Len(items) |->
                  IF items[i].status = "pending"
                  THEN [items[i] EXCEPT !.status = "suspect"]
                  ELSE items[i]]
           /\ canaryFailed' = TRUE
           /\ failedBatch' = currentBatch
           /\ phase' = "Done"
           /\ UNCHANGED <<currentBatch, driftInjected, batchItemCount, everCleared, batchPassed>>

Done ==
    /\ phase = "Done"
    /\ UNCHANGED vars

Next ==
    \/ PreCanaryCheck
    \/ InjectDrift
    \/ ProduceItem
    \/ EnterPostCanary
    \/ PostCanaryCheck
    \/ Done

Fairness == WF_vars(Next)

Spec == Init /\ [][Next]_vars /\ Fairness

NoDriftedItemCleared ==
    \A i \in 1..Len(items) : items[i].drifted => items[i].status # "cleared"

QuarantineCompleteOnFailure ==
    canaryFailed =>
        /\ \A i \in 1..Len(items) : items[i].status # "pending"
        /\ \A i \in 1..Len(items) : items[i].batch = failedBatch => items[i].status = "suspect"

PreCheckpointClearedPreserved ==
    /\ \A i \in everCleared : i \in 1..Len(items) /\ items[i].status = "cleared"
    /\ \A i \in 1..Len(items) : batchPassed[items[i].batch] => items[i].status = "cleared"

NoPendingWhenDone ==
    phase = "Done" => \A i \in 1..Len(items) : items[i].status # "pending"

SafetyInvariant ==
    /\ TypeOK
    /\ NoDriftedItemCleared
    /\ QuarantineCompleteOnFailure
    /\ PreCheckpointClearedPreserved
    /\ NoPendingWhenDone

EventuallyDone == <>(phase = "Done")

=============================================================================
