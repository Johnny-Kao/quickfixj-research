"""Research-only verification of already recorded synthetic regression cases."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

import ci

MANIFEST_REF = "8ac36b3d4e17fe2e54cb6572d486db2aea260976"
TARGETS = {
    "onLogon": ("quickfixj-core", "ListenerSupportTest",
                {"testLogonNotificationIsDeliveredToRegisteredListeners"}),
    "decimal_format": ("quickfixj-base", "DecimalConverterTest",
                       {"testUnpaddedConversionPreservesFractionalScale"}),
    "queue_drain_count": ("quickfixj-core", "QueueTrackersTest",
                          {"testDefaultDrainReportsTransferredElements"}),
    "schedule_end_minute": ("quickfixj-core", "DefaultSessionScheduleTest",
                            {"isSessionTime_returns_false_for_time_outside_window"}),
    "encoder_string": ("quickfixj-core", "FIXMessageEncoderTest",
                       {"testEncodingStringEnglish", "testEncodingStringChinese"}),
}


def run(args, folder, name):
    start = time.monotonic()
    with (folder / (name + ".log")).open("w", encoding="utf-8") as out:
        code = subprocess.run(ci.wrapper() + ci.COMMON + args, cwd=ci.ROOT,
                              stdout=out, stderr=subprocess.STDOUT).returncode
    print(name, code, round(time.monotonic() - start, 2), flush=True)
    return code


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("case", choices=TARGETS)
    parser.add_argument("mode", choices=["focused", "native"])
    parser.add_argument("output", type=Path)
    a = parser.parse_args()
    out = a.output.resolve()
    out.mkdir(parents=True)
    manifest = json.loads(subprocess.check_output(
        ["git", "show", MANIFEST_REF + ":docs/ci/full-ci-comparison-cases.json"],
        cwd=ci.ROOT, text=True))
    case = next(row for row in manifest if row["id"] == a.case)
    path = ci.ROOT / case["path"]
    original = path.read_bytes()
    raw = original.decode("utf-8")
    if raw.count(case["before"]) != 1:
        raise RuntimeError("Recorded regression case no longer matches source")
    module, cls, methods = TARGETS[a.case]
    status = "INCONCLUSIVE"
    failure_rows = []
    try:
        path.write_bytes(raw.replace(case["before"], case["after"], 1).encode("utf-8"))
        if a.mode == "focused":
            if run(["clean", "install", "-DskipTests", "-DskipAT=true"], out, "build"):
                raise RuntimeError("Build failed before regression tests")
            code = run(["-pl", module, "-Dtest=" + cls,
                        "-Dsurefire.failIfNoSpecifiedTests=true",
                        "jacoco:prepare-agent", "surefire:test"], out, "test")
        else:
            code = run(["clean", "install", "-DskipAT=true"], out, "native")
        totals, failure_rows = ci.report_results(ci.ROOT)
        matched = [f for f in failure_rows if f[0].rsplit(".", 1)[-1] == cls
                   and f[1].split("[", 1)[0] in methods]
        if code and matched:
            status = "EXPECTED_ASSERTION"
        elif code and a.mode == "native":
            # Full execution may detect an earlier integration failure. The
            # focused job independently proves the specific behavior.
            log = (out / "native.log").read_text(encoding="utf-8", errors="replace")
            if failure_rows:
                status = "NATIVE_TEST_FAILURE"
            elif ("There was a timeout in the fork" in log or
                  "forked process timed out" in log.lower()):
                status = "BOUNDED_FORK_TIMEOUT"
        print(a.case, a.mode, status, totals, matched, flush=True)
    finally:
        path.write_bytes(original)
        ci.write_json(out / "result.json", {"case": a.case, "mode": a.mode,
                                           "status": status, "failures": failure_rows})
    return 0 if status in ("EXPECTED_ASSERTION", "NATIVE_TEST_FAILURE",
                          "BOUNDED_FORK_TIMEOUT") else 1


if __name__ == "__main__":
    sys.exit(main())
