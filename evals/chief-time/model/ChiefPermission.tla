-------------------------- MODULE ChiefPermission --------------------------
EXTENDS Naturals, FiniteSets
CONSTANT Bug
ASSUME Bug \in {"none","noBeginRecheck","staleGrant","resendUnknown","confirmOnChange","absentOnUnconfirmed"}
Todos == {"a","b"}
Execs == {"a1","a2","b1"}
T(e) == IF e="b1" THEN "b" ELSE "a"
Reqs == {"r1","r2"}
Id(n) == IF n=1 THEN "r1" ELSE "r2"
VARIABLES req, used, decided, grant, revoked, row, pc, seen, claim, inflight, keys, okBegin
vars == <<req,used,decided,grant,revoked,row,pc,seen,claim,inflight,keys,okBegin>>
exec == <<pc,seen,inflight,okBegin>>

Init ==
  /\ req=[t \in Todos |-> "none"] /\ used=[t \in Todos |-> 0]
  /\ decided=[t \in Todos |-> [r \in Reqs |-> "none"]]
  /\ grant=[t \in Todos |-> "none"] /\ revoked=[t \in Todos |-> FALSE]
  /\ row=[t \in Todos |-> "none"] /\ pc=[e \in Execs |-> "idle"] /\ seen=[e \in Execs |-> "none"]
  /\ claim=[t \in Todos |-> [r \in Reqs |-> FALSE]] /\ inflight=[e \in Execs |-> FALSE]
  /\ keys=[t \in Todos |-> 0] /\ okBegin=[e \in Execs |-> FALSE]

NewRequest(t) == req[t]="none" /\ used[t]<2 /\ req'=[req EXCEPT ![t]=Id(used[t]+1)] /\ used'=[used EXCEPT ![t]=@+1]
                 /\ UNCHANGED <<decided,grant,revoked,row,claim,keys>> /\ UNCHANGED exec
Replace(t) == req[t]#"none" /\ used[t]<2 /\ req'=[req EXCEPT ![t]=Id(used[t]+1)] /\ used'=[used EXCEPT ![t]=@+1]
              /\ UNCHANGED <<decided,grant,revoked,row,claim,keys>> /\ UNCHANGED exec
PersonDecides(t) == req[t]#"none" /\ \E d \in {"allow","deny"}: decided'=[decided EXCEPT ![t][req[t]]=d]
                    /\ req'=[req EXCEPT ![t]="none"] /\ UNCHANGED <<used,grant,revoked,row,claim,keys>> /\ UNCHANGED exec
Grant(t) == req[t]#"none" /\ grant[t]="none" /\ grant'=[grant EXCEPT ![t]=req[t]]
            /\ UNCHANGED <<req,used,decided,revoked,row,claim,keys>> /\ UNCHANGED exec
Revoke(t) == grant[t]#"none" /\ ~revoked[t] /\ revoked'=[revoked EXCEPT ![t]=TRUE]
             /\ UNCHANGED <<req,used,decided,grant,row,claim,keys>> /\ UNCHANGED exec

Active(t) == grant[t]#"none" /\ ~revoked[t]
Matches(t,r) == Bug="staleGrant" \/ r=grant[t]

Check(e) ==
  /\ pc[e]="idle" /\ Active(T(e)) /\ req[T(e)]#"none" /\ Matches(T(e),req[T(e)])
  /\ pc'=[pc EXCEPT ![e]="checked"] /\ seen'=[seen EXCEPT ![e]=req[T(e)]]
  /\ UNCHANGED <<req,used,decided,grant,revoked,row,claim,inflight,keys,okBegin>>
Begin(e) ==
  LET t==T(e) IN
  /\ pc[e]="checked"
  /\ IF (row[t]="none" \/ (Bug="resendUnknown" /\ row[t]="unknown"))
        /\ (Bug="noBeginRecheck" \/ (Active(t) /\ Matches(t,seen[e])))
     THEN /\ row'=[row EXCEPT ![t]="unknown"] /\ pc'=[pc EXCEPT ![e]="begun"]
          /\ okBegin'=[okBegin EXCEPT ![e]=Active(t) /\ seen[e]=grant[t]]
     ELSE /\ pc'=[pc EXCEPT ![e]="idle"] /\ UNCHANGED <<row,okBegin>>
  /\ UNCHANGED <<req,used,decided,grant,revoked,seen,claim,inflight,keys>>
Claim(e) ==
  LET t==T(e) r==seen[e] IN
  /\ pc[e]="begun"
  /\ IF req[t]#r THEN row'=[row EXCEPT ![t]="absent"] /\ pc'=[pc EXCEPT ![e]="done"] /\ UNCHANGED claim
     ELSE IF claim[t][r] THEN pc'=[pc EXCEPT ![e]="done"] /\ UNCHANGED <<row,claim>>
     ELSE claim'=[claim EXCEPT ![t][r]=TRUE] /\ pc'=[pc EXCEPT ![e]="claimed"] /\ UNCHANGED row
  /\ UNCHANGED <<req,used,decided,grant,revoked,seen,inflight,keys,okBegin>>
Key(e) ==
  LET t==T(e) r==seen[e] IN
  /\ pc[e]="claimed"
  /\ IF req[t]#r
     THEN /\ claim'=[claim EXCEPT ![t][r]=FALSE] /\ row'=[row EXCEPT ![t]="absent"]
          /\ pc'=[pc EXCEPT ![e]="done"] /\ UNCHANGED <<inflight,keys>>
     ELSE /\ inflight'=[inflight EXCEPT ![e]=TRUE] /\ keys'=[keys EXCEPT ![t]=@+1]
          /\ pc'=[pc EXCEPT ![e]="keyed"] /\ UNCHANGED <<claim,row>>
  /\ UNCHANGED <<req,used,decided,grant,revoked,seen,okBegin>>
Deliver(e) ==
  LET t==T(e) IN
  /\ inflight[e] /\ inflight'=[inflight EXCEPT ![e]=FALSE]
  /\ \/ /\ req[t]#"none" /\ decided'=[decided EXCEPT ![t][req[t]]="allow"] /\ req'=[req EXCEPT ![t]="none"]
     \/ UNCHANGED <<req,decided>>
  /\ UNCHANGED <<used,grant,revoked,row,pc,seen,claim,keys,okBegin>>
Finish(e) ==
  LET t==T(e) IN
  /\ pc[e]="keyed" /\ ~inflight[e] /\ row[t]="unknown"
  /\ row'=[row EXCEPT ![t]=IF decided[t][seen[e]]="allow" THEN "confirmed"
                           ELSE IF Bug="absentOnUnconfirmed" THEN "absent" ELSE "unknown"]
  /\ pc'=[pc EXCEPT ![e]="done"]
  /\ UNCHANGED <<req,used,decided,grant,revoked,seen,claim,inflight,keys,okBegin>>
Crash(e) == pc[e] \in {"checked","begun","claimed","keyed"} /\ pc'=[pc EXCEPT ![e]="idle"]
            /\ UNCHANGED <<req,used,decided,grant,revoked,row,seen,claim,inflight,keys,okBegin>>
Status(t) ==
  /\ row[t]="unknown"
  /\ IF Bug="confirmOnChange" THEN req[t]#grant[t] ELSE decided[t][grant[t]]="allow"
  /\ row'=[row EXCEPT ![t]="confirmed"]
  /\ UNCHANGED <<req,used,decided,grant,revoked,claim,keys>> /\ UNCHANGED exec

Next == \/ \E t \in Todos: NewRequest(t) \/ Replace(t) \/ PersonDecides(t) \/ Grant(t) \/ Revoke(t) \/ Status(t)
        \/ \E e \in Execs: Check(e) \/ Begin(e) \/ Claim(e) \/ Key(e) \/ Deliver(e) \/ Finish(e) \/ Crash(e)
Spec == Init /\ [][Next]_vars

TypeOK == /\ req \in [Todos -> Reqs \cup {"none"}] /\ grant \in [Todos -> Reqs \cup {"none"}]
          /\ row \in [Todos -> {"none","unknown","confirmed","absent"}]
          /\ pc \in [Execs -> {"idle","checked","begun","claimed","keyed","done"}]
KeyUnderGrant == \A e \in Execs: pc[e]="keyed" => okBegin[e]
OneKey == \A t \in Todos: keys[t] <= 1
NoFalseConfirm == \A t \in Todos: row[t]="confirmed" => grant[t]#"none" /\ decided[t][grant[t]]="allow"
AbsentMeansNoKey == \A t \in Todos: row[t]="absent" => keys[t]=0
=============================================================================
