"""Unit tests for CI infrastructure, with no Maven build or external services."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

spec = importlib.util.spec_from_file_location("ci", Path(__file__).with_name("ci.py"))
ci = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci)


class Diagnostics(unittest.TestCase):
    def test_configure_stdout_uses_utf8_with_replacement(self):
        class Stream:
            def __init__(self):
                self.options = None

            def reconfigure(self, **options):
                self.options = options

        stream = Stream()
        ci.configure_stdout(stream)
        self.assertEqual(stream.options, {"encoding": "utf-8", "errors": "replace"})

    def test_success_requires_evidence(self):
        stage = [{"stage": "reactor", "exit": 0}]
        self.assertEqual(ci.classify("success", stage, {"tests": 1, "failed": 0, "errors": 0}), "PASS")
        self.assertEqual(ci.classify("success", stage, {"tests": 0, "failed": 0, "errors": 0}), "EVIDENCE_FAILED")
        self.assertEqual(ci.classify("success", [], {"tests": 1, "failed": 0, "errors": 0}), "EVIDENCE_FAILED")
        self.assertEqual(ci.classify("success", stage, {"tests": 1, "failed": 0, "errors": 0, "skipped": 1}), "EVIDENCE_FAILED")
        self.assertEqual(ci.classify("success", [{"stage": "reactor", "exit": 1}], {"tests": 1, "failed": 0, "errors": 0}), "EVIDENCE_FAILED")

    def test_failure_classification(self):
        counts = {"tests": 1, "failed": 1, "errors": 0}
        self.assertEqual(ci.classify("failure", [{"stage": "reactor", "exit": 1}], counts), "TEST_FAILED")
        counts["failed"] = 0
        self.assertEqual(ci.classify("failure", [{"stage": "build", "exit": 1}], counts), "BUILD_FAILED")
        self.assertEqual(ci.classify("failure", [{"stage": "reactor", "exit": 1}], counts), "MAVEN_FAILED")
        self.assertEqual(ci.classify("failure", [], counts), "SETUP_OR_START_FAILED")
        self.assertEqual(ci.classify("cancelled", [], counts), "CANCELLED")
        self.assertEqual(ci.classify("skipped", [], counts), "SKIPPED")

    def test_reports(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            report = root / "module/target/surefire-reports/TEST-Example.xml"
            report.parent.mkdir(parents=True)
            report.write_text('<testsuite tests="4"><testcase classname="Example" name="ok"/>'
                              '<testcase classname="Example" name="fail"><failure message="wrong"/></testcase>'
                              '<testcase classname="Example" name="error"><error/></testcase>'
                              '<testcase classname="Example" name="skip"><skipped/></testcase></testsuite>')
            totals, failures = ci.report_results(root)
            self.assertEqual(totals, dict(tests=4, passed=1, failed=1, errors=1, skipped=1))
            self.assertEqual(len(failures), 2)
            report.write_text('<testsuite tests="2"><testcase name="one"/></testsuite>')
            with self.assertRaises(ValueError):
                ci.report_results(root)

    def test_report_artifact_is_not_counted_twice(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            report = root / "module/target/surefire-reports/TEST-Example.xml"
            report.parent.mkdir(parents=True)
            report.write_text('<testsuite tests="1"><testcase classname="Example" name="ok"/></testsuite>')
            output = root / "ci-results"
            copied = output / "reports" / report.relative_to(root)
            copied.parent.mkdir(parents=True)
            copied.write_bytes(report.read_bytes())
            totals, _ = ci.report_results(root, output)
            self.assertEqual(totals["tests"], 1)

    def test_class_identity(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            with self.assertRaises(ValueError):
                ci.class_manifest(root)
            f = root / "A.class"
            f.write_bytes(b"first")
            before = ci.class_manifest(root)
            f.write_bytes(b"second")
            self.assertNotEqual(before, ci.class_manifest(root))


class Policy(unittest.TestCase):
    def test_native_full_fallback(self):
        self.assertEqual(ci.LANES["full"], [("reactor", ["install"])])
        self.assertEqual(ci.LANES["standard"], [("reactor", ["install", "-DskipAT=true"])])

    def test_acceptance_reuses_single_build(self):
        stages = ci.LANES["acceptance"]
        self.assertEqual(len(stages), 2)
        self.assertEqual(stages[0], ("build", ["-pl", "quickfixj-core", "test-compile", "-DskipTests"]))
        self.assertIn("-Dtest=AcceptanceTestSuite", stages[1][1])
        self.assertIn("surefire:test", stages[1][1])
        self.assertNotIn("install", stages[1][1])


if __name__ == "__main__":
    unittest.main()
