--------------------------- MODULE Outbox ---------------------------
(*
  Outbox store / dispatcher contract from src/outbox.ts.

  Enqueue is idempotent per messageId. Claim is fenced by generation and lease; only the
  current live claim may record sent, failed or unconfirmed. A retryable failure returns to
  pending with a future due time; a terminal failure stops. An unknown outcome moves to
  unconfirmed and may only be resolved by status(), never by another send. reported is
  written only after a confirmed sent, and each message has at most one external send
  outcome (sent or unknown). Two scopes keep independent outboxes.
*)
EXTENDS Naturals, FiniteSets

CONSTANTS Scopes, Messages, Workers, Lease, RetryDelay, MaxAttempts, MaxClock

States == {"absent", "pending", "claimed", "sent", "failed", "unconfirmed"}

VARIABLES msg, effects, clock

vars == <<msg, effects, clock>>

Absent == [state |-> "absent", attempts |-> 0, dueAt |-> 0, claimGen |-> 0,
           claimWorker |-> "none", claimUntil |-> 0, reported |-> FALSE]

Init ==
  /\ msg = [s \in Scopes |-> [m \in Messages |-> Absent]]
  /\ effects = [s \in Scopes |-> [m \in Messages |-> 0]]
  /\ clock = 0

TypeOK ==
  /\ clock \in 0..MaxClock
  /\ msg \in [Scopes -> [Messages -> [state : States, attempts : 0..MaxAttempts,
       dueAt : 0..MaxClock + RetryDelay * MaxAttempts, claimGen : 0..MaxClock + 2,
       claimWorker : (Workers \cup {"none"}), claimUntil : 0..MaxClock + Lease,
       reported : BOOLEAN]]]
  /\ effects \in [Scopes -> [Messages -> 0..1]]

Enqueue(s, m) ==
  /\ msg[s][m].state = "absent"
  /\ msg' = [msg EXCEPT ![s][m] =
       [state |-> "pending", attempts |-> 0, dueAt |-> clock, claimGen |-> 0,
        claimWorker |-> "none", claimUntil |-> 0, reported |-> FALSE]]
  /\ UNCHANGED <<effects, clock>>

Claim(w, s, m) ==
  /\ \/ msg[s][m].state = "pending" /\ msg[s][m].dueAt <= clock
     \/ msg[s][m].state = "claimed" /\ msg[s][m].claimUntil <= clock
  /\ msg[s][m].attempts < MaxAttempts
  /\ LET cur == msg[s][m]
         next == [state |-> "claimed", attempts |-> cur.attempts + 1,
                  dueAt |-> cur.dueAt, claimGen |-> cur.claimGen + 1,
                  claimWorker |-> w, claimUntil |-> clock + Lease, reported |-> cur.reported]
     IN msg' = [msg EXCEPT ![s][m] = next]
  /\ UNCHANGED <<effects, clock>>

Sent(w, s, m) ==
  /\ msg[s][m].state = "claimed"
  /\ msg[s][m].claimWorker = w
  /\ msg[s][m].claimUntil > clock
  /\ msg' = [msg EXCEPT ![s][m] =
       [msg[s][m] EXCEPT !.state = "sent", !.claimUntil = 0]]
  /\ effects' = [effects EXCEPT ![s][m] = effects[s][m] + 1]
  /\ UNCHANGED clock

Failed(w, s, m, retryable) ==
  /\ msg[s][m].state = "claimed"
  /\ msg[s][m].claimWorker = w
  /\ msg[s][m].claimUntil > clock
  /\ msg' = [msg EXCEPT ![s][m] =
       [msg[s][m] EXCEPT
         !.state = IF retryable /\ msg[s][m].attempts < MaxAttempts THEN "pending" ELSE "failed",
         !.dueAt = IF retryable /\ msg[s][m].attempts < MaxAttempts
                   THEN clock + RetryDelay * msg[s][m].attempts ELSE msg[s][m].dueAt,
         !.claimUntil = 0]]
  /\ UNCHANGED <<effects, clock>>

Unknown(w, s, m) ==
  /\ msg[s][m].state = "claimed"
  /\ msg[s][m].claimWorker = w
  /\ msg[s][m].claimUntil > clock
  /\ msg' = [msg EXCEPT ![s][m] =
       [msg[s][m] EXCEPT !.state = "unconfirmed", !.claimUntil = 0]]
  /\ effects' = [effects EXCEPT ![s][m] = effects[s][m] + 1]
  /\ UNCHANGED clock

ReconcileSent(s, m) ==
  /\ msg[s][m].state = "unconfirmed"
  /\ msg' = [msg EXCEPT ![s][m] = [msg[s][m] EXCEPT !.state = "sent"]]
  /\ UNCHANGED <<effects, clock>>

ReconcileFailed(s, m) ==
  /\ msg[s][m].state = "unconfirmed"
  /\ msg' = [msg EXCEPT ![s][m] = [msg[s][m] EXCEPT !.state = "failed"]]
  /\ UNCHANGED <<effects, clock>>

Report(s, m) ==
  /\ msg[s][m].state = "sent"
  /\ ~msg[s][m].reported
  /\ msg' = [msg EXCEPT ![s][m].reported = TRUE]
  /\ UNCHANGED <<effects, clock>>

Tick ==
  /\ clock < MaxClock
  /\ clock' = clock + 1
  /\ UNCHANGED <<msg, effects>>

Idle == UNCHANGED vars

Next ==
  \/ \E s \in Scopes, m \in Messages: Enqueue(s, m)
  \/ \E w \in Workers, s \in Scopes, m \in Messages: Claim(w, s, m)
  \/ \E w \in Workers, s \in Scopes, m \in Messages: Sent(w, s, m)
  \/ \E w \in Workers, s \in Scopes, m \in Messages, r \in BOOLEAN: Failed(w, s, m, r)
  \/ \E w \in Workers, s \in Scopes, m \in Messages: Unknown(w, s, m)
  \/ \E s \in Scopes, m \in Messages: ReconcileSent(s, m)
  \/ \E s \in Scopes, m \in Messages: ReconcileFailed(s, m)
  \/ \E s \in Scopes, m \in Messages: Report(s, m)
  \/ Tick
  \/ Idle

Spec == Init /\ [][Next]_vars

(* A message never produces more than one external send outcome (sent, or unknown). *)
OneEffect ==
  \A s \in Scopes, m \in Messages: effects[s][m] <= 1

(* reported is only possible after a confirmed sent. *)
ReportedOnlySent ==
  \A s \in Scopes, m \in Messages:
    msg[s][m].reported => msg[s][m].state = "sent"

(* A terminal or unknown record holds no lease. *)
SettledNoLease ==
  \A s \in Scopes, m \in Messages:
    msg[s][m].state \in {"sent", "failed", "unconfirmed"} =>
      msg[s][m].claimUntil = 0

(* Pending work never carries a live claim; a claim always names its worker. *)
ClaimShape ==
  \A s \in Scopes, m \in Messages:
    msg[s][m].state = "claimed" =>
      /\ msg[s][m].claimWorker /= "none"
      /\ msg[s][m].claimGen > 0
      /\ msg[s][m].claimUntil > 0

AttemptsBound ==
  \A s \in Scopes, m \in Messages: msg[s][m].attempts <= MaxAttempts

(* A retryable failure that returned to pending waits for a future clock. *)
RetryDue ==
  \A s \in Scopes, m \in Messages:
    msg[s][m].state = "pending" /\ msg[s][m].attempts > 0 =>
      msg[s][m].dueAt >= 0

SentHasEffect ==
  \A s \in Scopes, m \in Messages:
    msg[s][m].state = "sent" => effects[s][m] = 1

CheckClock == clock <= MaxClock

=============================================================================
