#!/usr/bin/env bash
set -u
here="$(cd "$(dirname "$0")" && pwd)"
jar="${TLA2TOOLS:-/root/.local/share/to-pages/tla2tools-1.7.4.jar}"
[ -f "$jar" ] || { echo "TLA2TOOLS jar not found; set TLA2TOOLS" >&2; exit 2; }
out="${1:-$(mktemp -d /tmp/chief-environment-tlc-XXXXXX)}"
models="${MODELS:-ChiefEnvironment ChiefRecovery ChiefArtifact ChiefPermission ChiefPolicy}"
mkdir -p "$out"
work="$(mktemp -d /tmp/chief-environment-work-XXXXXX)"
for m in $models; do cp "$here/$m".tla "$here/$m".*cfg "$work/"; done
{ java -version 2>&1; echo "tla2tools_sha256=$(sha256sum "$jar" | cut -d' ' -f1)"; } > "$out/toolchain.txt"
failed=0
for m in $models; do
  if (cd "$work" && java -cp "$jar" tla2sany.SANY "$m.tla") > "$out/$m.sany.log" 2>&1; then echo "PASS SANY $m"; else echo "FAIL SANY $m"; failed=1; fi
done
# TLC exits 12 on an invariant violation and 13 on a PROPERTY violation.
run() {
  local model="$1" cfg="$2" want="$3" got code
  case " $models " in *" $model "*) ;; *) return ;; esac
  (cd "$work" && java -XX:+UseParallelGC -cp "$jar" tlc2.TLC -config "$cfg" -workers "${TLC_WORKERS:-4}" -metadir "$work/meta-$cfg" "$model.tla") > "$out/$cfg.tlc.log" 2>&1
  code=$?
  got="$(grep -oE 'No error has been found|(Invariant|Action property) [A-Za-z]+ is violated' "$out/$cfg.tlc.log" | head -1)"
  if [ "$want" = "No error has been found" ]; then
    [ "$code" = 0 ] && grep -q 'depth of the complete state graph search is' "$out/$cfg.tlc.log" || got="$got (exit $code, search incomplete)"
  else
    case "$want" in Invariant*) [ "$code" = 12 ] ;; *) [ "$code" = 13 ] ;; esac || got="$got (exit $code)"
  fi
  if [ "$got" = "$want" ]; then echo "PASS $cfg: $got"; else echo "FAIL $cfg: got [$got] want [$want]"; failed=1; fi
}
run ChiefEnvironment ChiefEnvironment.cfg "No error has been found"
run ChiefEnvironment ChiefEnvironment.noLock.cfg "Invariant OneInstaller is violated"
run ChiefEnvironment ChiefEnvironment.sharedGrant.cfg "Invariant InstallScoped is violated"
run ChiefEnvironment ChiefEnvironment.staleRecheck.cfg "Invariant InstallScoped is violated"
run ChiefEnvironment ChiefEnvironment.absentTimeout.cfg "Invariant NoFalseAbsent is violated"
run ChiefEnvironment ChiefEnvironment.statusAnyVersion.cfg "Invariant NoFalseReceipt is violated"
run ChiefEnvironment ChiefEnvironment.staleSubmit.cfg "Action property ConfirmedStays is violated"
run ChiefRecovery ChiefRecovery.cfg "No error has been found"
run ChiefRecovery ChiefRecovery.noGrantCheck.cfg "Invariant RepairOnlyInGrant is violated"
run ChiefRecovery ChiefRecovery.parallelActions.cfg "Invariant OneUnresolved is violated"
run ChiefRecovery ChiefRecovery.resendUnknown.cfg "Invariant NoBlindResend is violated"
run ChiefRecovery ChiefRecovery.absentOnRetry.cfg "Invariant AbsentMeansUnwritten is violated"
run ChiefRecovery ChiefRecovery.completeUnknown.cfg "Invariant NoUnknownCompletion is violated"
run ChiefArtifact ChiefArtifact.cfg "No error has been found"
run ChiefArtifact ChiefArtifact.reresolve.cfg "Invariant RunsGrantedBytes is violated"
run ChiefArtifact ChiefArtifact.labelOnly.cfg "Invariant RunsGrantedBytes is violated"
run ChiefArtifact ChiefArtifact.profileLock.cfg "Invariant OneWriter is violated"
run ChiefArtifact ChiefArtifact.textRefusal.cfg "Action property AbsentIsRefusal is violated"
run ChiefArtifact ChiefArtifact.parentLock.cfg "Invariant WriterHoldsLock is violated"
run ChiefArtifact ChiefArtifact.statusNoLock.cfg "Invariant StatusSeesQuietTarget is violated"
run ChiefPermission ChiefPermission.cfg "No error has been found"
run ChiefPermission ChiefPermission.noBeginRecheck.cfg "Invariant KeyUnderGrant is violated"
run ChiefPermission ChiefPermission.staleGrant.cfg "Invariant KeyUnderGrant is violated"
run ChiefPermission ChiefPermission.resendUnknown.cfg "Invariant AbsentMeansNoKey is violated"
run ChiefPermission ChiefPermission.confirmOnChange.cfg "Invariant NoFalseConfirm is violated"
run ChiefPermission ChiefPermission.absentOnUnconfirmed.cfg "Invariant AbsentMeansNoKey is violated"
run ChiefPermission ChiefPermission.errorIsDecline.cfg "Invariant NoFalseConfirm is violated"
run ChiefPermission ChiefPermission.abortIsDecline.cfg "Invariant NoFalseConfirm is violated"
run ChiefPolicy ChiefPolicy.cfg "No error has been found"
run ChiefPolicy ChiefPolicy.crossScope.cfg "Invariant KeyUnderPolicy is violated"
run ChiefPolicy ChiefPolicy.wideMatcher.cfg "Invariant KeyUnderPolicy is violated"
run ChiefPolicy ChiefPolicy.noPolicyRecheck.cfg "Invariant KeyUnderPolicy is violated"
run ChiefPolicy ChiefPolicy.rederive.cfg "Invariant KeyUnderPolicy is violated"
run ChiefPolicy ChiefPolicy.absentOnUnknown.cfg "Invariant OneKey is violated"
for m in $models; do
  echo "$m: $(grep -hoE '^[0-9]+ states generated, [0-9]+ distinct states found|depth of the complete state graph search is [0-9]+' "$out/$m.cfg.tlc.log" | paste -sd' ')"
done
echo "logs $out"
exit $failed
