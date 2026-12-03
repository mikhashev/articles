--------------------------- MODULE TaskLeaseBuggy ---------------------------
\* Buggy task-lease protocol without monotonic fencing tokens at merge time.
\* Demonstrates how a stalled ("zombie") worker with a stale cached lease
\* check can violate SafetyInvariant after lease expiry and reclaim.

EXTENDS Naturals, Sequences

CONSTANTS Workers, MaxEpoch

ASSUME MaxEpoch \in Nat /\ MaxEpoch >= 2

VARIABLES owner, epoch, leaseActive, status, workerCached, commitLog

vars == <<owner, epoch, leaseActive, status, workerCached, commitLog>>

TypeOK ==
    /\ owner \in Workers \cup {"NONE"}
    /\ epoch \in 0..MaxEpoch
    /\ leaseActive \in BOOLEAN
    /\ status \in {"open", "merged"}
    /\ workerCached \in [Workers -> [canMerge: BOOLEAN, cachedEpoch: 0..MaxEpoch]]
    /\ commitLog \in Seq([worker: Workers, epoch: 1..MaxEpoch])

Init ==
    /\ owner = "NONE"
    /\ epoch = 0
    /\ leaseActive = FALSE
    /\ status = "open"
    /\ workerCached = [w \in Workers |-> [canMerge |-> FALSE, cachedEpoch |-> 0]]
    /\ commitLog = <<>>

Claim(w) ==
    /\ status = "open"
    /\ ~leaseActive
    /\ epoch < MaxEpoch
    /\ owner' = w
    /\ epoch' = epoch + 1
    /\ leaseActive' = TRUE
    /\ workerCached' = [workerCached EXCEPT ![w] = [canMerge |-> TRUE, cachedEpoch |-> epoch + 1]]
    /\ UNCHANGED <<status, commitLog>>

ExpireLease ==
    /\ status = "open"
    /\ leaseActive
    /\ leaseActive' = FALSE
    /\ UNCHANGED <<owner, epoch, status, workerCached, commitLog>>

\* Defect: relies on stale local pre-check without atomic CAS on current epoch/owner.
ZombieMerge(w) ==
    /\ workerCached[w].canMerge
    /\ status' = "merged"
    /\ workerCached' = [workerCached EXCEPT ![w].canMerge = FALSE]
    /\ commitLog' = Append(commitLog, [worker |-> w, epoch |-> workerCached[w].cachedEpoch])
    /\ UNCHANGED <<owner, epoch, leaseActive>>

Next ==
    \/ \E w \in Workers : Claim(w) \/ ZombieMerge(w)
    \/ ExpireLease

Spec == Init /\ [][Next]_vars

AtMostOneCommit == Len(commitLog) <= 1

MergeMatchesCurrentOwner ==
    \A i \in 1..Len(commitLog) :
        commitLog[i].worker = owner /\ commitLog[i].epoch = epoch

SafetyInvariant ==
    /\ TypeOK
    /\ AtMostOneCommit
    /\ MergeMatchesCurrentOwner

=============================================================================
