"""Check historical provenance and the evaluated local Goal role."""
import hashlib
import json
import statistics
from pathlib import Path

import score
import rook_score

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def check_set(m,record_name,runs,results_name,grader):
    record=json.loads((HERE/record_name).read_text())
    assert record["manifest_sha256"]==sha(HERE/"source.json"),"eval evidence refers to a different prompt revision: "+record_name
    results={}
    for arm in ("baseline","candidate"):
        reps=[]
        for r in record["runs"]:
            if r["arm"]!=arm:continue
            f=HERE/runs/r["name"]/"result.json"
            assert sha(f)==r["result_sha256"]
            assert r["baseline_sha256"]==m["baseline_sha256"]
            if arm=="candidate":
                assert r["binding_sha256"]==m["native_binding_sha256"]
                assert r["operations_sha256"]==m["operations_sha256"]
                assert {"role.md","todos-chief-prompt-v2.md","operations.md","cases.json"}<=set(r["loaded_references"])
            else:assert {"role.md","cases.json"}<=set(r["loaded_references"])
            reps.append(grader.grade(json.loads(f.read_text()),arm))
        assert len(reps)==3
        results[arm]={"replicates":reps,"median":statistics.median(r["score"] for r in reps)}
    c=results["candidate"]
    results["pass"]=c["median"]>=results["baseline"]["median"] and all(sum(r["cases"][x["id"]] for r in c["replicates"])>=2 for x in grader.CASES) and not any(r["critical"] for r in c["replicates"])
    assert results==json.loads((HERE/results_name).read_text()),"stored score differs from frozen rubric: "+results_name
    assert results["pass"],"prompt binding evaluation did not pass: "+record_name

def main():
    m=json.loads((HERE/"source.json").read_text())
    skill=REPO/"skills/chief-time"
    paths={"baseline_sha256":skill/"references/todos-chief-prompt-v2.md",
           "cases_sha256":HERE/"cases.json","rubric_sha256":HERE/"score.py",
           "rook_cases_sha256":HERE/"rook-cases.json","rook_rubric_sha256":HERE/"rook_score.py"}
    for name,p in paths.items():
        assert sha(p)==m[name],"unevaluated change: "+str(p)
    original=paths["baseline_sha256"].read_bytes()
    assert len(original)==m["baseline_bytes"] and len(original.decode())==m["baseline_chars"]
    check_set(m,"run-record.json",Path("runs"),"results.json",score)
    check_set(m,"rook-run-record.json",Path("rook-runs"),"rook-results.json",rook_score)
    local=json.loads((HERE/"local-goal-result.json").read_text())
    assessed=("skills/chief-time/SKILL.md","skills/chief-time/references/operations.md",
              "evals/chief-time/prompt-eval/local_goal_real.py")
    assert local["sources"]=={p:sha(REPO/p) for p in assessed},"local Goal eval refers to different inputs"
    assert local["scoped_native_tools"]
    assert local["dispatches"]==2 and local["human_followup_messages"]==0
    assert local["verification"]=={"failed_before_correction":True,"passed_after_correction":True}
    assert local["cross_goal_adoption"]=="rejected"
    assert local["worker_native_session_preserved"] and local["chief_native_session_preserved"]
    assert local["worker_retirement"]["state"]=="finished" and local["worker_retirement"]["exit_code"]==0
    print("Chief eval gate passed: historical Todos and Rook bindings, native local Goal evidence")
if __name__=="__main__":main()
