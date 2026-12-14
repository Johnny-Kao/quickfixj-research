"""T3 audit of the exact public staging checkout on research runners."""
import argparse
import json
from itertools import product
from pathlib import Path
import ci
from ci_hybrid_capacity_audit import read_lane
from ci_binary_policy_audit import coverage_lines
from ci_r4_serial_audit import get_jobs,dt,OS,JDK,lanes

STAGE="0bb1ca836b8c3c0d5ae95d8b6c0538296f42aa78"


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--inputs",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--prior",type=Path,required=True)
    p.add_argument("--repo",required=True)
    p.add_argument("--run",required=True)
    p.add_argument("--attempt",type=int,required=True)
    a=p.parse_args()
    errors,comparisons=[],[]
    coverage={}
    for os_name,jdk in product(OS,JDK):
        try:
            original,old_seconds=read_lane(a.inputs/f"NNN-tests-{os_name}-{jdk}-full","full")
            current=None
            seconds=0
            for lane in lanes("SNN",os_name):
                rows,t=read_lane(a.inputs/f"SNN-tests-{os_name}-{jdk}-{lane}",lane)
                current=rows if current is None else current+rows
                seconds+=t
            assert original==current, dict(missing=list((original-current).items()),extra=list((current-original).items()))
            prior=None
            for lane in lanes("SNN",os_name):
                rows,_=read_lane(a.prior/f"SNN-tests-{os_name}-{jdk}-{lane}",lane)
                prior=rows if prior is None else prior+rows
            assert prior==current, "Prior staging test multiset differs"
            comparisons.append(dict(os=os_name,jdk=jdk,tests=sum(original.values()),match=True,
                                    prior_staging_match=True,original_seconds=old_seconds,snn_seconds=seconds))
        except Exception as exc:
            errors.append(dict(os=os_name,jdk=jdk,error=repr(exc)))
    try:
        identities=[json.loads((a.inputs/f"{policy}-coverage-input-{lane}/identity.json").read_text())
                    for policy in ("NNN","SNN") for lane in lanes(policy,"ubuntu-latest")]
        assert all(x==identities[0] for x in identities)
        assert identities[0]["source"]==STAGE and identities[0]["classes"]
        prior_identity=json.loads((a.prior/"SNN-coverage-input-standard/identity.json").read_text())
        assert prior_identity["source"]=="2b59262a0f9e9c6df39d5881fac6821d53b0a6de"
        assert prior_identity["classes"]==identities[0]["classes"], "Prior staging Core bytecode differs"
        old,new=(coverage_lines(a.inputs/f"{p}-coverage-reports") for p in ("NNN","SNN"))
        assert old.keys()==new.keys()
        diffs=[]
        for module in old:
            assert old[module].keys()==new[module].keys()
            for key,v in old[module].items():
                if v!=new[module][key]:
                    diffs.append(dict(report=module,package=key[0],source=key[1],line=key[2],NNN=v,SNN=new[module][key]))
        coverage=dict(bytecode_identity=True,prior_staging_bytecode_identity=True,source_lines=sum(map(len,old.values())),
                      counter_differences=diffs,gate="EXACT_MATCH" if not diffs else "REVIEW_REQUIRED")
    except Exception as exc:
        errors.append(dict(coverage=repr(exc)))
    timing={}
    try:
        assert a.attempt==1, "Clean benchmark requires first attempt"
        jobs=get_jobs(a.repo,a.run)
        boundary=dt(jobs["Benchmark ready"]["completed_at"])
        for policy,count in (("NNN",12),("SNN",15)):
            selected=[j for name,j in jobs.items() if name.startswith(policy+" / ")]
            expected={f"{policy} / {name}" for name in ("CI infrastructure tests","Coverage","CI result")}
            expected.update(f"{policy} / Java {jdk} / {os_name} / {lane} / Maven" for os_name,jdk in product(OS,JDK) for lane in lanes(policy,os_name))
            assert {j["name"] for j in selected}==expected and len(selected)==count and all(j["conclusion"]=="success" for j in selected)
            end=max(dt(j["completed_at"]) for j in selected)
            timing[policy]=dict(wall_seconds=(end-boundary).total_seconds(),
                                runner_minutes=round(sum((dt(j["completed_at"])-dt(j["started_at"])).total_seconds()
                                                         for j in selected)/60,2),jobs=count)
            boundary=end
    except Exception as exc:
        errors.append(dict(timing=repr(exc)))
    if len(timing)==2:
        timing["comparison"]=dict(wall_reduction_pct=round(100*(1-timing["SNN"]["wall_seconds"]/timing["NNN"]["wall_seconds"]),2),runner_change_pct=round(100*(timing["SNN"]["runner_minutes"]/timing["NNN"]["runner_minutes"]-1),2))
    report=dict(stage=STAGE,run=a.run,attempt=a.attempt,comparisons=comparisons,coverage=coverage,
                timing=timing,errors=errors,positive_evidence="PASS" if not errors and len(comparisons)==9 else "FAIL",
                note="Controlled comparison on the same final candidate and diagnostic adapter: native Maven reactor at original Unix4/Windows3 versus SNN Unix12/Windows3. Does not execute the literal historical workflow or Codecov upload. Single first-attempt sample. Actual matrix names, prior SNN test multiset and Core bytecode, and current source/JDK/bytecode identities are checked. Coverage differences are retained, not waived. No promotion.")
    ci.write_json(a.output,report)
    print(json.dumps(report,indent=2))
    return int(bool(errors) or len(comparisons)!=9)


if __name__=="__main__":
    raise SystemExit(main())
