"""Research-only controlled Session timer test and exact branch coverage audit."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import xml.etree.ElementTree as ET

import ci

ROOT = ci.ROOT
TEST = ROOT / "quickfixj-core/src/test/java/quickfix/SessionTest.java"
TARGET = ROOT / "quickfixj-core/target"
ANCHOR = "    @Test\n    // QFJ-457\n    public void testAcceptorRejectsLogonWhenLogoutInitiatedLocally() throws Exception {"
PROBE = """    @Test
    public void testResearchLogoutTimerObservation() throws Exception {
        final UnitTestApplication application = new UnitTestApplication();
        final MockSystemTimeSource clock = new MockSystemTimeSource(System.currentTimeMillis());
        SystemTime.setTimeSource(clock);
        try (Session session = setUpSession(application, false, new UnitTestResponder())) {
            logonTo(session);
            assertTrue(session.isEnabled());
            assertTrue(session.isLoggedOn());
            assertFalse(session.isLogoutSent());
            final int before = application.toAdminMessages.size();

            session.logout();
            session.next();
            assertFalse(session.isEnabled());
            assertTrue(session.isLoggedOn());
            assertTrue(session.isLogoutSent());
            assertEquals(before + 1, application.toAdminMessages.size());
            assertEquals(Logout.MSGTYPE, application.lastToAdminMessage().getHeader().getString(MsgType.FIELD));

            if (Boolean.getBoolean("ci.research.secondLogoutTick")) {
                session.next();
                assertFalse(session.isEnabled());
                assertTrue(session.isLoggedOn());
                assertTrue(session.isLogoutSent());
                assertEquals("No duplicate Logout on next timer tick",
                        before + 1, application.toAdminMessages.size());
            }
        } finally {
            SystemTime.setTimeSource(null);
        }
    }

"""


def run(args, path):
    command = ci.maven_command(args)
    print(command, flush=True)
    with path.open("w", encoding="utf-8") as log:
        proc = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        for line in proc.stdout:
            log.write(line)
            print(line, end="", flush=True)
        if proc.wait():
            raise RuntimeError("Maven failed: " + path.name)


def counter():
    root = ET.parse(TARGET/"site/jacoco/jacoco.xml").getroot()
    line = root.find("./package[@name='quickfix']/sourcefile[@name='Session.java']/line[@nr='1965']")
    if line is None:
        raise ValueError("No Session.java:1965 coverage")
    return [int(line.attrib[k]) for k in ("mi","ci","mb","cb")]


def run_case(out, name, method, second):
    (TARGET/"jacoco.exec").unlink(missing_ok=True)
    shutil.rmtree(TARGET/"site/jacoco", ignore_errors=True)
    shutil.rmtree(TARGET/"surefire-reports", ignore_errors=True)
    run(["-pl","quickfixj-core",f"-Dtest=SessionTest#{method}",
         f"-Dci.research.secondLogoutTick={str(second).lower()}",
         "jacoco:prepare-agent","surefire:test","jacoco:report"],out/f"{name}.log")
    root = ET.parse(TARGET/"surefire-reports/TEST-quickfix.SessionTest.xml").getroot()
    cases = root.findall("testcase")
    assert len(cases)==1 and cases[0].attrib["name"]==method
    assert all(cases[0].find(k) is None for k in ("failure","error","skipped"))
    value = counter()
    shutil.copy2(TARGET/"site/jacoco/jacoco.xml",out/f"{name}-jacoco.xml")
    shutil.copy2(TARGET/"surefire-reports/TEST-quickfix.SessionTest.xml",out/f"{name}-surefire.xml")
    return dict(name=name,method=method,second_tick=second,counter=value)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    out=a.output.resolve()
    out.mkdir(parents=True,exist_ok=True)
    original=TEST.read_bytes()
    content=original.decode("utf-8")
    assert content.count(ANCHOR)==1
    results=[]
    try:
        TEST.write_bytes(content.replace(ANCHOR,PROBE+ANCHOR).encode("utf-8"))
        run(["install","-DskipTests","-DskipAT=true"],out/"build.log")
        for name,method,second,expected in [
            ("existing-test","testAcceptorRejectsLogonWhenLogoutInitiatedLocally",False,[0,4,1,1]),
            ("one-tick","testResearchLogoutTimerObservation",False,[0,4,1,1]),
            ("two-ticks","testResearchLogoutTimerObservation",True,[0,4,0,2])
        ]:
            row=run_case(out,name,method,second)
            row["expected_counter"]=expected
            row["match"]=row["counter"]==expected
            results.append(row)
            ci.write_json(out/"review.json",dict(results=results))
    finally:
        TEST.write_bytes(original)
    report=dict(results=results,passed=len(results)==3 and all(r["match"] for r in results),
                note="Controlled test proves branch variation from a second timer invocation, not the specific scheduling history of R5. Research-only probe; original test source restored. No change to production code or existing test assertions.")
    ci.write_json(out/"review.json",report)
    print(json.dumps(report,indent=2))
    return int(not report["passed"])


if __name__=="__main__":
    raise SystemExit(main())
