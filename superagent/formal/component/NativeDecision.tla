--------------------------- MODULE NativeDecision ---------------------------
(*
  Delivery of a person's answer to a native permission prompt: DeferredRequests.claimDecision,
  SuperAgent.answer with a delivery, EffectDispatcher's wait step and nativeDecisionExecutor.

  The answer and its delivery Effect commit together. The dispatcher claims the Effect, then
  spends the wait (an approval becomes consumed, a denial stays denied) immediately before the
  key; a revoked or changed wait settles the Effect denied. The native port either proves a
  refusal before any key or submits the key; the Effect confirms only when the runtime recorded
  the outcome the decision implies. A crash after the key, or any unproven outcome, leaves the
  Effect unknown; only a later recorded outcome settles it, and it is never sent again.
*)
EXTENDS Naturals

CONSTANTS Reqs, Bug
ASSUME Bug \in {"none", "noClaim", "resendUnknown", "confirmUnproven"}

VARIABLES wait, eff, dec, stage, keys, badKey, changed, recorded

vars == <<wait, eff, dec, stage, keys, badKey, changed, recorded>>

Init ==
  /\ wait = [r \in Reqs |-> "open"]
  /\ eff = [r \in Reqs |-> "none"]
  /\ dec = [r \in Reqs |-> "none"]
  /\ stage = [r \in Reqs |-> "idle"]
  /\ keys = [r \in Reqs |-> 0]
  /\ badKey = FALSE
  /\ changed = [r \in Reqs |-> FALSE]
  /\ recorded = [r \in Reqs |-> "none"]

TypeOK ==
  /\ wait \in [Reqs -> {"open", "approved", "denied", "consumed", "invalidated"}]
  /\ eff \in [Reqs -> {"none", "pending", "claimed", "confirmed", "failed", "denied", "unknown"}]
  /\ dec \in [Reqs -> {"none", "approve", "deny"}]
  /\ stage \in [Reqs -> {"idle", "permitted", "keyed"}]
  /\ keys \in [Reqs -> 0..3]
  /\ recorded \in [Reqs -> {"none", "matched", "other"}]

(* The person answers; the delivery Effect is recorded in the same transaction. *)
Answer(r, d) ==
  /\ wait[r] = "open"
  /\ wait' = [wait EXCEPT ![r] = IF d = "approve" THEN "approved" ELSE "denied"]
  /\ eff' = [eff EXCEPT ![r] = "pending"]
  /\ dec' = [dec EXCEPT ![r] = d]
  /\ UNCHANGED <<stage, keys, badKey, changed, recorded>>

Revoke(r) ==
  /\ wait[r] \in {"open", "approved"}
  /\ wait' = [wait EXCEPT ![r] = "invalidated"]
  /\ UNCHANGED <<eff, dec, stage, keys, badKey, changed, recorded>>

(* The native prompt is replaced; the port's request id no longer matches. *)
Change(r) ==
  /\ ~changed[r]
  /\ changed' = [changed EXCEPT ![r] = TRUE]
  /\ UNCHANGED <<wait, eff, dec, stage, keys, badKey, recorded>>

Claim(r) ==
  /\ eff[r] = "pending"
  /\ eff' = [eff EXCEPT ![r] = "claimed"]
  /\ stage' = [stage EXCEPT ![r] = "idle"]
  /\ UNCHANGED <<wait, dec, keys, badKey, changed, recorded>>

Permits(r) ==
  \/ dec[r] = "approve" /\ wait[r] \in {"approved", "consumed"}
  \/ dec[r] = "deny" /\ wait[r] = "denied"

ClaimDecision(r) ==
  /\ eff[r] = "claimed" /\ stage[r] = "idle"
  /\ IF Permits(r) \/ Bug = "noClaim"
     THEN /\ wait' = [wait EXCEPT ![r] = IF dec[r] = "approve" /\ wait[r] = "approved" THEN "consumed" ELSE @]
          /\ stage' = [stage EXCEPT ![r] = "permitted"]
          /\ UNCHANGED eff
     ELSE /\ eff' = [eff EXCEPT ![r] = "denied"]
          /\ UNCHANGED <<wait, stage>>
  /\ UNCHANGED <<dec, keys, badKey, changed, recorded>>

(* The port refuses before any key when the prompt changed; otherwise the key is submitted. *)
Key(r) ==
  /\ eff[r] = "claimed" /\ stage[r] = "permitted"
  /\ IF changed[r]
     THEN /\ eff' = [eff EXCEPT ![r] = "failed"]
          /\ UNCHANGED <<stage, keys, badKey, recorded>>
     ELSE /\ stage' = [stage EXCEPT ![r] = "keyed"]
          /\ keys' = [keys EXCEPT ![r] = @ + 1]
          /\ badKey' = (badKey \/ ~((dec[r] = "approve" /\ wait[r] = "consumed") \/ (dec[r] = "deny" /\ wait[r] = "denied")))
          /\ \E o \in {"matched", "other"}: recorded' = [recorded EXCEPT ![r] = o]
          /\ UNCHANGED eff
  /\ UNCHANGED <<wait, dec, changed>>

Receipt(r) ==
  /\ eff[r] = "claimed" /\ stage[r] = "keyed"
  /\ eff' = [eff EXCEPT ![r] = IF recorded[r] = "matched" \/ Bug = "confirmUnproven" THEN "confirmed" ELSE "unknown"]
  /\ UNCHANGED <<wait, dec, stage, keys, badKey, changed, recorded>>

(* The dispatcher crashed or its claim expired after the key: the Effect becomes unknown. *)
Crash(r) ==
  /\ eff[r] = "claimed" /\ stage[r] = "keyed"
  /\ eff' = [eff EXCEPT ![r] = "unknown"]
  /\ UNCHANGED <<wait, dec, stage, keys, badKey, changed, recorded>>

(* A later read of the runtime's recorded outcome; nothing is sent. *)
Settle(r) ==
  /\ eff[r] = "unknown"
  /\ IF Bug = "resendUnknown"
     THEN eff' = [eff EXCEPT ![r] = "pending"]
     ELSE /\ recorded[r] = "matched"
          /\ eff' = [eff EXCEPT ![r] = "confirmed"]
  /\ UNCHANGED <<wait, dec, stage, keys, badKey, changed, recorded>>

Next ==
  \E r \in Reqs:
    \/ \E d \in {"approve", "deny"}: Answer(r, d)
    \/ Revoke(r) \/ Change(r) \/ Claim(r) \/ ClaimDecision(r) \/ Key(r) \/ Receipt(r) \/ Crash(r) \/ Settle(r)

Spec == Init /\ [][Next]_vars

(* A key carries the person's live decision: an approval spent at the claim, or a standing denial. *)
KeyMatchesDecision == ~badKey

OneKey == \A r \in Reqs: keys[r] <= 1

NoFalseConfirm == \A r \in Reqs: eff[r] = "confirmed" => recorded[r] = "matched"

RefusedOrDeniedNoKey == \A r \in Reqs: eff[r] \in {"failed", "denied"} => keys[r] = 0

RevokedNoKey == \A r \in Reqs: wait[r] = "invalidated" => keys[r] = 0
=============================================================================
