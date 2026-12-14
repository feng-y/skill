-------------------------- MODULE ChiefPermission --------------------------
EXTENDS Naturals, FiniteSets
CONSTANT Bug
ASSUME Bug \in {"none","noBeginRecheck","staleGrant","resendUnknown","confirmOnChange","absentOnUnconfirmed","errorIsDecline","abortIsDecline"}
Todos == {"a","b"}
Execs == {"a1","a2","b1"}
T(e) == IF e="b1" THEN "b" ELSE "a"
Reqs == {"r1","r2"}
Id(n) == IF n=1 THEN "r1" ELSE "r2"
\* Transcript of one native call: "ran" is a tool result of a command that ran, with any exit code.
\* "rejected" is an explicit native denial. "aborted" is an abort that a denial and an interrupted run both write.
Obs == {"none","ran","rejected","aborted"}
VARIABLES req, used, obs, ran, grant, gdec, revoked, row, pc, seen, claim, inflight, keys, okBegin
vars == <<req,used,obs,ran,grant,gdec,revoked,row,pc,seen,claim,inflight,keys,okBegin>>
exec == <<pc,seen,inflight,okBegin>>
world == <<req,used,obs,ran,grant,gdec,revoked,row,claim,keys>>

Init ==
  /\ req=[t \in Todos |-> "none"] /\ used=[t \in Todos |-> 0]
  /\ obs=[t \in Todos |-> [r \in Reqs |-> "none"]] /\ ran=[t \in Todos |-> [r \in Reqs |-> FALSE]]
  /\ grant=[t \in Todos |-> "none"] /\ gdec=[t \in Todos |-> "allow"] /\ revoked=[t \in Todos |-> FALSE]
  /\ row=[t \in Todos |-> "none"] /\ pc=[e \in Execs |-> "idle"] /\ seen=[e \in Execs |-> "none"]
  /\ claim=[t \in Todos |-> [r \in Reqs |-> FALSE]] /\ inflight=[e \in Execs |-> FALSE]
  /\ keys=[t \in Todos |-> 0] /\ okBegin=[e \in Execs |-> FALSE]

\* The native program resolves request r of t with decision d. An allowed command runs and may be interrupted.
Resolve(t,r,d) ==
  /\ req'=[req EXCEPT ![t]="none"]
  /\ IF d="allow"
     THEN \E o \in {"ran","aborted"}: obs'=[obs EXCEPT ![t][r]=o] /\ ran'=[ran EXCEPT ![t][r]=TRUE]
     ELSE \E o \in {"rejected","aborted"}: obs'=[obs EXCEPT ![t][r]=o] /\ UNCHANGED ran

\* What the transcript of one call proves about the decision.
Classify(o) ==
  CASE o="ran" -> IF Bug="errorIsDecline" THEN "deny" ELSE "allow"
    [] o="rejected" -> "deny"
    [] o="aborted" -> IF Bug="abortIsDecline" THEN "deny" ELSE "unknown"
    [] OTHER -> "unknown"

NewRequest(t) == req[t]="none" /\ used[t]<2 /\ req'=[req EXCEPT ![t]=Id(used[t]+1)] /\ used'=[used EXCEPT ![t]=@+1]
                 /\ UNCHANGED <<obs,ran,grant,gdec,revoked,row,claim,keys>> /\ UNCHANGED exec
Replace(t) == req[t]#"none" /\ used[t]<2 /\ req'=[req EXCEPT ![t]=Id(used[t]+1)] /\ used'=[used EXCEPT ![t]=@+1]
              /\ UNCHANGED <<obs,ran,grant,gdec,revoked,row,claim,keys>> /\ UNCHANGED exec
PersonDecides(t) == req[t]#"none" /\ \E d \in {"allow","deny"}: Resolve(t,req[t],d)
                    /\ UNCHANGED <<used,grant,gdec,revoked,row,claim,keys>> /\ UNCHANGED exec
Grant(t) == req[t]#"none" /\ grant[t]="none" /\ grant'=[grant EXCEPT ![t]=req[t]] /\ \E d \in {"allow","deny"}: gdec'=[gdec EXCEPT ![t]=d]
            /\ UNCHANGED <<req,used,obs,ran,revoked,row,claim,keys>> /\ UNCHANGED exec
Revoke(t) == grant[t]#"none" /\ ~revoked[t] /\ revoked'=[revoked EXCEPT ![t]=TRUE]
             /\ UNCHANGED <<req,used,obs,ran,grant,gdec,row,claim,keys>> /\ UNCHANGED exec

Active(t) == grant[t]#"none" /\ ~revoked[t]
Matches(t,r) == Bug="staleGrant" \/ r=grant[t]

Check(e) ==
  /\ pc[e]="idle" /\ Active(T(e)) /\ req[T(e)]#"none" /\ Matches(T(e),req[T(e)])
  /\ pc'=[pc EXCEPT ![e]="checked"] /\ seen'=[seen EXCEPT ![e]=req[T(e)]]
  /\ UNCHANGED world /\ UNCHANGED <<inflight,okBegin>>
Begin(e) ==
  LET t==T(e) IN
  /\ pc[e]="checked"
  /\ IF (row[t]="none" \/ (Bug="resendUnknown" /\ row[t]="unknown"))
        /\ (Bug="noBeginRecheck" \/ (Active(t) /\ Matches(t,seen[e])))
     THEN /\ row'=[row EXCEPT ![t]="unknown"] /\ pc'=[pc EXCEPT ![e]="begun"]
          /\ okBegin'=[okBegin EXCEPT ![e]=Active(t) /\ seen[e]=grant[t]]
     ELSE /\ pc'=[pc EXCEPT ![e]="idle"] /\ UNCHANGED <<row,okBegin>>
  /\ UNCHANGED <<req,used,obs,ran,grant,gdec,revoked,seen,claim,inflight,keys>>
Claim(e) ==
  LET t==T(e) r==seen[e] IN
  /\ pc[e]="begun"
  /\ IF req[t]#r THEN row'=[row EXCEPT ![t]="absent"] /\ pc'=[pc EXCEPT ![e]="done"] /\ UNCHANGED claim
     ELSE IF claim[t][r] THEN pc'=[pc EXCEPT ![e]="done"] /\ UNCHANGED <<row,claim>>
     ELSE claim'=[claim EXCEPT ![t][r]=TRUE] /\ pc'=[pc EXCEPT ![e]="claimed"] /\ UNCHANGED row
  /\ UNCHANGED <<req,used,obs,ran,grant,gdec,revoked,seen,inflight,keys,okBegin>>
Key(e) ==
  LET t==T(e) r==seen[e] IN
  /\ pc[e]="claimed"
  /\ IF req[t]#r
     THEN /\ claim'=[claim EXCEPT ![t][r]=FALSE] /\ row'=[row EXCEPT ![t]="absent"]
          /\ pc'=[pc EXCEPT ![e]="done"] /\ UNCHANGED <<inflight,keys>>
     ELSE /\ inflight'=[inflight EXCEPT ![e]=TRUE] /\ keys'=[keys EXCEPT ![t]=@+1]
          /\ pc'=[pc EXCEPT ![e]="keyed"] /\ UNCHANGED <<claim,row>>
  /\ UNCHANGED <<req,used,obs,ran,grant,gdec,revoked,seen,okBegin>>
\* The card recheck and the keys are two hc calls, so the keys land on whatever request is pending, or nowhere.
Deliver(e) ==
  LET t==T(e) IN
  /\ inflight[e] /\ inflight'=[inflight EXCEPT ![e]=FALSE]
  /\ \/ req[t]#"none" /\ Resolve(t,req[t],gdec[t])
     \/ UNCHANGED <<req,obs,ran>>
  /\ UNCHANGED <<used,grant,gdec,revoked,row,pc,seen,claim,keys,okBegin>>
Finish(e) ==
  LET t==T(e) IN
  /\ pc[e]="keyed" /\ ~inflight[e] /\ row[t]="unknown"
  /\ row'=[row EXCEPT ![t]=IF Classify(obs[t][seen[e]])=gdec[t] THEN "confirmed"
                           ELSE IF Bug="absentOnUnconfirmed" THEN "absent" ELSE "unknown"]
  /\ pc'=[pc EXCEPT ![e]="done"]
  /\ UNCHANGED <<req,used,obs,ran,grant,gdec,revoked,seen,claim,inflight,keys,okBegin>>
Crash(e) == pc[e] \in {"checked","begun","claimed","keyed"} /\ pc'=[pc EXCEPT ![e]="idle"]
            /\ UNCHANGED world /\ UNCHANGED <<seen,inflight,okBegin>>
Status(t) ==
  /\ row[t]="unknown"
  /\ IF Bug="confirmOnChange" THEN req[t]#grant[t] ELSE Classify(obs[t][grant[t]])=gdec[t]
  /\ row'=[row EXCEPT ![t]="confirmed"]
  /\ UNCHANGED <<req,used,obs,ran,grant,gdec,revoked,claim,keys>> /\ UNCHANGED exec

Next == \/ \E t \in Todos: NewRequest(t) \/ Replace(t) \/ PersonDecides(t) \/ Grant(t) \/ Revoke(t) \/ Status(t)
        \/ \E e \in Execs: Check(e) \/ Begin(e) \/ Claim(e) \/ Key(e) \/ Deliver(e) \/ Finish(e) \/ Crash(e)
Spec == Init /\ [][Next]_vars

TypeOK == /\ req \in [Todos -> Reqs \cup {"none"}] /\ grant \in [Todos -> Reqs \cup {"none"}]
          /\ obs \in [Todos -> [Reqs -> Obs]] /\ gdec \in [Todos -> {"allow","deny"}]
          /\ row \in [Todos -> {"none","unknown","confirmed","absent"}]
          /\ pc \in [Execs -> {"idle","checked","begun","claimed","keyed","done"}]
KeyUnderGrant == \A e \in Execs: pc[e]="keyed" => okBegin[e]
OneKey == \A t \in Todos: keys[t] <= 1
\* Confirmed allow means the granted command ran. Confirmed deny means the request ended and the command never ran.
NoFalseConfirm == \A t \in Todos: row[t]="confirmed" =>
  /\ grant[t]#"none"
  /\ IF gdec[t]="allow" THEN ran[t][grant[t]] ELSE obs[t][grant[t]]#"none" /\ ~ran[t][grant[t]]
AbsentMeansNoKey == \A t \in Todos: row[t]="absent" => keys[t]=0
=============================================================================
