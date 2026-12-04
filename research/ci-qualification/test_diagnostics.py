#!/usr/bin/env python3
"""Exercise the actual adapter CLI and summary using controlled Maven outcomes.

The fixture simulates Maven exit codes and Surefire XML. It does not claim
to reproduce a real QuickFIX/J assertion failure or hosted-runner cancellation.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ADAPTER = Path(__file__).resolve().parents[2] / ".github/scripts/ci.py"

FIXTURE = """#!/bin/sh
set -eu
case "$CI_FIXTURE" in
  build-failure) echo '[ERROR] simulated compilation failure'; exit 1 ;;
  missing) exit 0 ;;
esac
mkdir -p quickfixj-core/target/surefire-reports
if [ "$CI_FIXTURE" = test-failure ]; then
  printf '%s' '<testsuite tests="1"><testcase classname="Example" name="testFailure"><failure message="expected true"/></testcase></testsuite>' > quickfixj-core/target/surefire-reports/TEST-Example.xml
  echo '[ERROR] simulated assertion failure'
  exit 1
fi
printf '%s' '<testsuite tests="1"><testcase classname="Example" name="testPass"/></testsuite>' > quickfixj-core/target/surefire-reports/TEST-Example.xml
"""


@unittest.skipIf(os.name == "nt", "POSIX wrapper fixture; native Windows tested in the matrix")
class Diagnostics(unittest.TestCase):
    def exercise(self, fixture, lane, expected, run_exit, summary_exit, forced_outcome=None):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            script = root / ".github/scripts/ci.py"
            script.parent.mkdir(parents=True)
            shutil.copy2(ADAPTER, script)
            wrapper = root / "mvnw"
            wrapper.write_text(FIXTURE)
            wrapper.chmod(0o755)
            output = root / "ci-results"
            summary = root / "step-summary.md"
            env = dict(os.environ, CI_FIXTURE=fixture, GITHUB_STEP_SUMMARY=str(summary))
            cmd = [sys.executable, str(script)]
            run = subprocess.run(cmd + ["run", lane, str(output)], cwd=root, env=env,
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, run_exit, run.stdout + run.stderr)
            outcome = forced_outcome or ("success" if run.returncode == 0 else "failure")
            report = subprocess.run(cmd + ["summary", lane, str(output), outcome], cwd=root,
                                    env=env, capture_output=True, text=True)
            self.assertEqual(report.returncode, summary_exit, report.stdout + report.stderr)
            data = json.loads((output / "result.json").read_text())
            self.assertEqual(data["status"], expected)
            self.assertIn(f"{lane}: {expected}", summary.read_text())
            self.assertTrue(list(output.glob("*.log")))
            if expected == "TEST_FAILED":
                self.assertIn("Example.testFailure", summary.read_text())
                self.assertEqual(data["failed_tests"][0][2], "expected true")
            if expected == "PASS":
                self.assertEqual(data["counts"]["passed"], 1)
                self.assertFalse((output / "reports").exists())

    def test_success(self):
        self.exercise("success", "standard", "PASS", 0, 0)

    def test_assertion_failure(self):
        self.exercise("test-failure", "standard", "TEST_FAILED", 1, 1)

    def test_acceptance_build_failure(self):
        self.exercise("build-failure", "acceptance", "BUILD_FAILED", 1, 1)

    def test_reactor_failure(self):
        self.exercise("build-failure", "full", "MAVEN_FAILED", 1, 1)

    def test_missing_reports(self):
        self.exercise("missing", "standard", "EVIDENCE_FAILED", 0, 1)

    def test_cancelled_not_pass(self):
        self.exercise("success", "standard", "CANCELLED", 0, 1, "cancelled")


if __name__ == "__main__":
    unittest.main()
