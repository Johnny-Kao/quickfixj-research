#!/usr/bin/env python3
"""Small native Maven adapter. Policy and matrix live in maven.yml; tests live in Maven."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
CORE = Path("quickfixj-core")
LANES = {
    "full": [("reactor", ["install"])],
    "standard": [("reactor", ["install", "-DskipAT=true"])],
    "acceptance": [
        # Standard has already installed the complete candidate reactor. Recompile
        # only Core tests here; rebuilding quickfixj-messages-all in a partial
        # reactor breaks its generated FIXT 1.1 source dependency.
        ("build", ["-pl", "quickfixj-core", "test-compile", "-DskipTests"]),
        ("acceptance", ["-pl", "quickfixj-core", "-Dtest=AcceptanceTestSuite",
                        "jacoco:prepare-agent", "surefire:test", "jacoco:report"]),
    ],
}
COMMON = [
    "-B", "-V", "-Dmaven.javadoc.skip=true", "-PskipBundlePlugin,minimal-fix-latest",
    "-Djava.util.logging.config.file=" + (ROOT / CORE / "src/test/resources/logging.properties").as_posix(),
    "-Dhttp.keepAlive=false", "-Dmaven.wagon.http.pool=false",
    "-Dmaven.wagon.httpconnectionManager.ttlSeconds=120",
]


def wrapper():
    return ["cmd.exe", "/d", "/c", "mvnw.cmd"] if os.name == "nt" else ["./mvnw"]


def maven_command(args):
    return wrapper() + COMMON + args


def configure_stdout(stream=None):
    stream = sys.stdout if stream is None else stream
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")


def reports(root, exclude=None):
    # Snapshot original reports only; never include the report output directory.
    return sorted(p for p in root.glob("**/target/surefire-reports/TEST-*.xml")
                  if exclude is None or not p.is_relative_to(exclude))


def report_results(root, exclude=None):
    totals = Counter(tests=0, passed=0, failed=0, errors=0, skipped=0)
    failures = []
    for path in reports(root, exclude):
        suite = ET.parse(path).getroot()
        entries = suite.findall("testcase")
        if len(entries) != int(suite.attrib["tests"]):
            raise ValueError(f"Incomplete test report: {path}")
        totals["tests"] += len(entries)
        for case in entries:
            state = next((k for k in ("failure", "error", "skipped")
                          if case.find(k) is not None), None)
            totals[{"failure": "failed", "error": "errors", "skipped": "skipped",
                    None: "passed"}[state]] += 1
            if state in ("failure", "error"):
                message = case.find(state).get("message", "")
                failures.append((case.get("classname", suite.get("name", "")),
                                 case.attrib["name"], message[:400]))
    return dict(totals), failures


def classify(outcome, stages, totals):
    if outcome in ("cancelled", "skipped"):
        return outcome.upper()
    if outcome == "success":
        return "PASS" if (stages and all(s["exit"] == 0 for s in stages)
                          and totals["tests"] > totals.get("skipped", 0)
                          and not (totals["failed"] or totals["errors"])) else "EVIDENCE_FAILED"
    if not stages:
        return "SETUP_OR_START_FAILED"
    if stages[-1]["exit"] != 0:
        if totals["failed"] or totals["errors"]:
            return "TEST_FAILED"
        if stages[-1]["stage"] == "build":
            return "BUILD_FAILED"
        return "MAVEN_FAILED"
    return "EVIDENCE_FAILED"


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def run_lane(lane, output):
    configure_stdout()
    output.mkdir(parents=True, exist_ok=True)
    stages = []
    for stage, args in LANES[lane]:
        command = maven_command(args)
        start = time.monotonic()
        print(f"::group::{stage}: {lane}", flush=True)
        display = subprocess.list2cmdline(command) if os.name == "nt" else shlex.join(command)
        print(display, flush=True)
        with (output / f"{stage}.log").open("w", encoding="utf-8") as log:
            proc = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True,
                                    encoding="utf-8", errors="replace")
            try:
                for line in proc.stdout:
                    log.write(line)
                    print(line, end="", flush=True)
                code = proc.wait()
            except BaseException:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
                raise
        stages.append({"stage": stage, "exit": code,
                       "seconds": round(time.monotonic() - start, 2),
                       "arguments": args, "command": display})
        write_json(output / "stages.json", stages)
        print("::endgroup::", flush=True)
        if code:
            return code
    return 0


def summarize(lane, output, outcome):
    totals, failures = report_results(ROOT, output)
    path = output / "stages.json"
    stages = json.loads(path.read_text()) if path.exists() else []
    status = classify(outcome, stages, totals)
    result = {"lane": lane, "status": status, "counts": totals, "stages": stages,
              "failed_tests": failures}
    write_json(output / "result.json", result)
    lines = [f"## {lane}: {status}",
             f"Tests: {totals['tests']} | Passed: {totals['passed']} | "
             f"Failures: {totals['failed']} | Errors: {totals['errors']} | "
             f"Skipped: {totals['skipped']}", "",
             "| Maven stage | Exit | Seconds |", "| --- | ---: | ---: |"]
    lines.extend(f"| {s['stage']} | {s['exit']} | {s['seconds']} |" for s in stages)
    if failures:
        lines += ["", "Failed tests (details in the uploaded Surefire reports):"]
        lines += [f"- `{name}.{test}`" for name, test, _ in failures[:20]]
    if status != "PASS":
        lines += ["", "Check the failed workflow step and the attached Maven log. "
                  "A missing report is not a passing test."]
    text = "\n".join(lines) + "\n"
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text)
    return 0 if status == "PASS" else 1


def class_manifest(directory):
    manifest = {p.relative_to(directory).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(directory.rglob("*.class"))}
    if not manifest:
        raise ValueError("Missing compiled Core classes")
    return manifest


def provenance(classes):
    return {
        "source": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "java": subprocess.check_output(["java", "-version"], stderr=subprocess.STDOUT, text=True),
        "classes": class_manifest(classes),
    }


def pack_coverage(lane, output):
    target = ROOT / CORE / "target"
    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "identity.json", provenance(target / "classes"))
    shutil.copy2(target / "jacoco.exec", output / "jacoco.exec")
    if lane != "acceptance":
        for path in sorted(ROOT.glob("**/target/site/jacoco/jacoco.xml")):
            if output in path.parents:
                continue
            dest = output / "reports" / path.relative_to(ROOT)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dest)
        if lane == "standard":
            shutil.copytree(target / "classes", output / "classes")
    if not (output / "jacoco.exec").stat().st_size:
        raise ValueError("Empty coverage execution data")


def coverage_report(mode, inputs, output):
    # Keep non-Core reports from the native reactor. Merge only matching Core bytecode.
    main = inputs / ("coverage-input-full" if mode == "full" else "coverage-input-standard")
    shutil.copytree(main / "reports", output)
    core_xml = output / CORE / "target/site/jacoco/jacoco.xml"
    if not core_xml.is_file():
        raise ValueError("Missing Core coverage XML")
    a = json.loads((main / "identity.json").read_text())
    current = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if current != a["source"]:
        raise ValueError("Coverage artifacts are not from this checkout")
    if mode == "full":
        return
    acceptance = inputs / "coverage-input-acceptance"
    b = json.loads((acceptance / "identity.json").read_text())
    if a != b or class_manifest(main / "classes") != a["classes"]:
        raise ValueError("Source, JDK or Core class identity mismatch; coverage cannot be merged")
    ns = {"m": "http://maven.apache.org/POM/4.0.0"}
    version = ET.parse(ROOT / "pom.xml").findtext("m:properties/m:jacoco-maven-plugin-version", namespaces=ns)
    if not version:
        raise ValueError("Cannot resolve the project's JaCoCo version")
    tool_dir = inputs / "jacoco-cli"
    subprocess.run(maven_command(["-N", "dependency:copy",
                   f"-Dartifact=org.jacoco:org.jacoco.cli:{version}:jar:nodeps",
                   f"-DoutputDirectory={tool_dir.resolve()}"]), cwd=ROOT, check=True)
    jars = list(tool_dir.glob("*nodeps.jar"))
    if len(jars) != 1:
        raise ValueError("Expected one JaCoCo CLI")
    cli = ["java", "-jar", str(jars[0].resolve())]
    merged = tool_dir / "merged.exec"
    subprocess.run(cli + ["merge", str(main / "jacoco.exec"), str(acceptance / "jacoco.exec"),
                          "--destfile", str(merged)], check=True)
    subprocess.run(cli + ["report", str(merged), "--classfiles", str(main / "classes"),
                          "--sourcefiles", str(ROOT / CORE / "src/main/java"),
                          "--xml", str(core_xml)], check=True)


def main():
    configure_stdout()
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("run", "summary", "pack-coverage"):
        p = sub.add_parser(name)
        p.add_argument("lane", choices=LANES)
        p.add_argument("output", type=Path)
        if name == "summary":
            p.add_argument("outcome", choices=["success", "failure", "skipped", "cancelled"])
    p = sub.add_parser("coverage")
    p.add_argument("mode", choices=["split", "full"])
    p.add_argument("inputs", type=Path)
    p.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "run":
        return run_lane(args.lane, args.output.resolve())
    if args.command == "summary":
        return summarize(args.lane, args.output.resolve(), args.outcome)
    if args.command == "pack-coverage":
        pack_coverage(args.lane, args.output.resolve())
    else:
        coverage_report(args.mode, args.inputs.resolve(), args.output.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
