--------------------------- MODULE TaskLeaseFixed ---------------------------
\* Fixed task-lease protocol with monotonic fencing tokens, atomic CAS checks
\* at merge time, bounded crash/recovery, and weak fairness for liveness.
\* Scope: Models lease/version fencing (F7) ONLY; does NOT model idempotency
\* keys or transactional outbox delivery (F8).

EXTENDS Naturals, Sequences

CONSTANTS Workers, MaxToken, MaxCrashes

ASSUME MaxToken \in Nat /\ MaxToken >= 2 /\ MaxCrashes \in Nat

VARIABLES owner, fenceToken, leaseActive, status, workerCached, crashed, crashCount, commitLog

vars == <<owner, fenceToken, leaseActive, status, workerCached, crashed, crashCount, commitLog>>

TypeOK ==
    /\ owner \in Workers \cup {"NONE"}
    /\ fenceToken \in 0..MaxToken
    /\ leaseActive \in BOOLEAN
    /\ status \in {"open", "merged"}
    /\ workerCached \in [Workers -> [canMerge: BOOLEAN, heldToken: 0..MaxToken]]
    /\ crashed \in [Workers -> BOOLEAN]
    /\ crashCount \in 0..MaxCrashes
    /\ commitLog \in Seq([worker: Workers, token: 1..MaxToken])

Init ==
    /\ owner = "NONE"
    /\ fenceToken = 0
    /\ leaseActive = FALSE
    /\ status = "open"
    /\ workerCached = [w \in Workers |-> [canMerge |-> FALSE, heldToken |-> 0]]
    /\ crashed = [w \in Workers |-> FALSE]
    /\ crashCount = 0
    /\ commitLog = <<>>

Claim(w) ==
    /\ status = "open"
    /\ ~crashed[w]
    /\ ~leaseActive
    /\ fenceToken < MaxToken
    /\ owner' = w
    /\ fenceToken' = fenceToken + 1
    /\ leaseActive' = TRUE
    /\ workerCached' = [workerCached EXCEPT ![w] = [canMerge |-> TRUE, heldToken |-> fenceToken + 1]]
    /\ UNCHANGED <<status, crashed, crashCount, commitLog>>

\* Bounded lease expiry preserves budget for at least one final non-expiring claim.
ExpireLease ==
    /\ status = "open"
    /\ leaseActive
    /\ fenceToken < MaxToken
    /\ leaseActive' = FALSE
    /\ UNCHANGED <<owner, fenceToken, status, workerCached, crashed, crashCount, commitLog>>

\* Crash wipes volatile worker state; bounded within MaxToken so an active lease
\* held by a crashed worker can still expire and be reclaimed.
Crash(w) ==
    /\ status = "open"
    /\ ~crashed[w]
    /\ crashCount < MaxCrashes
    /\ fenceToken < MaxToken
    /\ crashed' = [crashed EXCEPT ![w] = TRUE]
    /\ crashCount' = crashCount + 1
    /\ workerCached' = [workerCached EXCEPT ![w] = [canMerge |-> FALSE, heldToken |-> 0]]
    /\ UNCHANGED <<owner, fenceToken, leaseActive, status, commitLog>>

Recover(w) ==
    /\ crashed[w]
    /\ crashed' = [crashed EXCEPT ![w] = FALSE]
    /\ UNCHANGED <<owner, fenceToken, leaseActive, status, workerCached, crashCount, commitLog>>

\* Atomic CAS guard: worker must present the current monotonic fencing token.
Merge(w) ==
    /\ status = "open"
    /\ ~crashed[w]
    /\ workerCached[w].canMerge
    /\ workerCached[w].heldToken = fenceToken
    /\ fenceToken > 0
    /\ status' = "merged"
    /\ workerCached' = [workerCached EXCEPT ![w].canMerge = FALSE]
    /\ commitLog' = Append(commitLog, [worker |-> w, token |-> fenceToken])
    /\ UNCHANGED <<owner, fenceToken, leaseActive, crashed, crashCount>>

\* Stale zombie worker fails CAS validation and drops its obsolete cache entry.
RejectStaleMerge(w) ==
    /\ workerCached[w].canMerge
    /\ ~crashed[w]
    /\ (workerCached[w].heldToken # fenceToken \/ status # "open")
    /\ workerCached' = [workerCached EXCEPT ![w] = [canMerge |-> FALSE, heldToken |-> 0]]
    /\ UNCHANGED <<owner, fenceToken, leaseActive, status, crashed, crashCount, commitLog>>

\* Terminal stuttering step keeps deadlock checking satisfied after merge.
Done ==
    /\ status = "merged"
    /\ UNCHANGED vars

Next ==
    \/ \E w \in Workers : Claim(w) \/ Crash(w) \/ Recover(w) \/ Merge(w) \/ RejectStaleMerge(w)
    \/ ExpireLease
    \/ Done

Fairness == WF_vars(Next)

Spec == Init /\ [][Next]_vars /\ Fairness

AtMostOneCommit == Len(commitLog) <= 1

MergeMatchesCurrentOwner ==
    \A i \in 1..Len(commitLog) :
        commitLog[i].worker = owner /\ commitLog[i].token = fenceToken

SafetyInvariant ==
    /\ TypeOK
    /\ AtMostOneCommit
    /\ MergeMatchesCurrentOwner

EventuallyDone == <>(status = "merged")

=============================================================================
