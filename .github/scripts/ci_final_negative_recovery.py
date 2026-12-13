"""Research-only negative controls: genuine Maven failures with precise XML evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

import ci
from ci_r4_serial_audit import get_jobs

MANIFEST_REF = "8ac36b3d4e17fe2e54cb6572d486db2aea260976"
TARGETS = {
    "decimal_format": ("DecimalConverterTest", "testUnpaddedConversionPreservesFractionalScale"),
    "onLogon": ("ListenerSupportTest", "testLogonNotificationIsDeliveredToRegisteredListeners"),
    "queue_drain_count": ("QueueTrackersTest", "testDefaultDrainReportsTransferredElements"),
    "acceptance_expectation": ("AcceptanceTestSuite", "1a_ValidLogonWithCorrectMsgSeqNum.def"),
}
CASES = tuple(TARGETS)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def mutation(case):
    if case == "acceptance_expectation":
        path = ci.ROOT/"quickfixj-core/src/test/resources/quickfix/test/acceptance/definitions/server/fix44/1a_ValidLogonWithCorrectMsgSeqNum.def"
        raw = path.read_bytes()
        expected = [line for line in raw.splitlines(keepends=True)
                    if line.startswith(b"E") and b"\x0135=A\x01" in line]
        assert len(expected) == 1 and expected[0].count(b"\x0135=A\x01") == 1
        before = expected[0]
        after = before.replace(b"\x0135=A\x01",b"\x0135=0\x01")
        return path, before, after
    manifest = json.loads(subprocess.check_output(
        ["git","show",MANIFEST_REF+":docs/ci/full-ci-comparison-cases.json"],cwd=ci.ROOT,text=True))
    row = next(r for r in manifest if r["id"]==case)
    return ci.ROOT/row["path"],row["before"].encode(),row["after"].encode()


def prepare(case, out):
    path,before,after = mutation(case)
    original=path.read_bytes()
    assert original.count(before)==1
    changed=original.replace(before,after,1)
    out.mkdir(parents=True,exist_ok=True)
    ci.write_json(out/"mutation.json",dict(case=case,path=path.relative_to(ci.ROOT).as_posix(),
                                         original_sha256=sha(original),mutated_sha256=sha(changed),
                                         source=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ci.ROOT,text=True).strip()))
    path.write_bytes(changed)


def verify(case,lane,out):
    result=json.loads((out/"result.json").read_text())
    m=json.loads((out/"mutation.json").read_text())
    path=ci.ROOT/m["path"]
    assert sha(path.read_bytes())==m["mutated_sha256"]
    cls,method=TARGETS[case]
    matches=[]
    for report in ci.reports(ci.ROOT,out):
        root=ET.parse(report).getroot()
        for row in root.findall("testcase"):
            name=row.attrib.get("name","")
            classname=row.attrib.get("classname",root.attrib.get("name",""))
            failure=row.find("failure")
            if failure is None or cls not in classname or method not in name:
                continue
            message=failure.attrib.get("message","")
            body=failure.text or ""
            if case=="acceptance_expectation" and not (
                    "wrong msg type" in message+" "+body and "fix44/" in name):
                continue
            matches.append(dict(classname=classname,name=name,message=message,report=str(report.relative_to(ci.ROOT))))
    assert result["lane"]==lane and result["status"]=="TEST_FAILED",result
    assert result["stages"][-1]["exit"]!=0
    if lane=="acceptance":
        assert result["stages"][0]["stage"]=="build" and result["stages"][0]["exit"]==0
        assert result["stages"][-1]["stage"]=="acceptance"
    assert matches, "No expected assertion failure: compilation errors/timeouts do not qualify"
    ci.write_json(out/"verified.json",dict(case=case,lane=lane,matched_assertions=matches,
                                           status="DETECTED",mutation=m,counts=result["counts"],
                                           stages=result["stages"]))
    print(json.dumps(matches,indent=2))


def restore(out):
    m=json.loads((out/"mutation.json").read_text())
    path=ci.ROOT/m["path"]
    subprocess.run(["git","restore","--",m["path"]],cwd=ci.ROOT,check=True)
    assert sha(path.read_bytes())==m["original_sha256"]


def audit(inputs, out, repo, run):
    jobs=get_jobs(repo,run)
    old_run="49113907735"
    old_jobs=get_jobs(repo,old_run)
    rows=[]
    errors=[]
    for case in CASES:
        try:
            verified=[]
            for policy,lane in (("NNN","full"),("SNN","acceptance" if case=="acceptance_expectation" else "standard")):
                name=f"{policy} / {case} / {lane}"
                job=(jobs if case=="acceptance_expectation" else old_jobs)[name]
                assert job["conclusion"]=="failure",f"{name}: not genuine red"
                steps={s["name"]:s["conclusion"] for s in job["steps"]}
                assert steps["Run actual Maven lane"]=="failure",steps
                assert steps["Verify expected assertion"]=="success",steps
                assert steps["Restore original source"]=="success",steps
                folder=inputs/("current" if case=="acceptance_expectation" else "historical")/f"negative-{policy}-{case}"
                candidates=list(folder.rglob("verified.json"))
                assert len(candidates)==1, (folder,candidates)
                v=json.loads(candidates[0].read_text())
                assert v["status"]=="DETECTED" and v["case"]==case and v["lane"]==lane
                verified.append(dict(policy=policy,job_id=job["id"],run_id=run if case=="acceptance_expectation" else old_run,**v))
            assert verified[0]["mutation"]==verified[1]["mutation"],"Different source or mutation"
            rows.append(dict(case=case,match=True,policies=verified))
        except Exception as e:
            errors.append(dict(case=case,error=repr(e)))
    report=dict(run=run,historical_run=old_run,detected_both=len(rows),expected=len(CASES),cases=rows,errors=errors,
                note="Three isolated synthetic production regressions plus one acceptance fixture mismatch. All negative Maven jobs must be genuinely red with expected JUnit assertions; overall workflow failure is intentional. Passing audit is the experiment success criterion. Linux JDK21 representative lanes only; not proof of detecting every possible defect or every OS/JDK fault.")
    ci.write_json(out,report)
    print(json.dumps(report,indent=2))
    return int(bool(errors) or len(rows)!=len(CASES))


def main():
    p=argparse.ArgumentParser()
    s=p.add_subparsers(dest="command",required=True)
    for cmd in ("prepare","verify"):
        q=s.add_parser(cmd)
        q.add_argument("case",choices=CASES)
        q.add_argument("lane",choices=ci.LANES)
        q.add_argument("output",type=Path)
    q=s.add_parser("restore")
    q.add_argument("output",type=Path)
    q=s.add_parser("audit")
    q.add_argument("--inputs",type=Path,required=True)
    q.add_argument("--output",type=Path,required=True)
    q.add_argument("--repo",required=True)
    q.add_argument("--run",required=True)
    a=p.parse_args()
    if a.command=="prepare":
        prepare(a.case,a.output.resolve())
    elif a.command=="verify":
        verify(a.case,a.lane,a.output.resolve())
    elif a.command=="restore":
        restore(a.output.resolve())
    else:
        return audit(a.inputs,a.output,a.repo,a.run)
    return 0


if __name__=="__main__":
    raise SystemExit(main())
