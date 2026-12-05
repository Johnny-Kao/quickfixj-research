"""Unit tests for Batch 8 inventory and coverage equivalence helpers."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

script = Path(__file__).with_name("ci_integration.py")
spec = importlib.util.spec_from_file_location("ci_integration", script)
integration = importlib.util.module_from_spec(spec)
spec.loader.exec_module(integration)


class Evidence(unittest.TestCase):
    def test_lane_runtime_error_is_preserved_as_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            root.mkdir()
            output = Path(tmp) / "output"
            with patch.object(integration.ci, "run_lane",
                              side_effect=RuntimeError("stdout stream failure")):
                result = integration.execute_lane(root, "full", output)
            self.assertEqual(result["status"], "EVIDENCE_FAILED")
            self.assertIn("stdout stream failure", result["error"])
            self.assertTrue((output / "result.json").is_file())

    def test_acceptance_uses_an_independent_worktree(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "candidate"
            root.mkdir()
            subprocess.run(["git", "init", str(root)], check=True,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            subprocess.run(["git", "config", "user.name", "CI Test"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.email", "ci@example.invalid"], cwd=root, check=True)
            (root / "tracked.txt").write_text("committed", encoding="utf-8")
            subprocess.run(["git", "add", "tracked.txt"], cwd=root, check=True)
            subprocess.run(["git", "commit", "-m", "fixture"], cwd=root, check=True,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

            checkout = integration.add_acceptance_worktree(root, Path(tmp) / "acceptance")
            self.assertEqual((checkout / "tracked.txt").read_text(encoding="utf-8"), "committed")
            (root / "tracked.txt").write_text("changed in standard", encoding="utf-8")
            self.assertEqual((checkout / "tracked.txt").read_text(encoding="utf-8"), "committed")
            subprocess.run(["git", "worktree", "remove", "--force", str(checkout)],
                           cwd=root, check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def test_manifest_preserves_module_identity_and_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report = root / "quickfixj-core/target/surefire-reports/TEST-example.xml"
            report.parent.mkdir(parents=True)
            report.write_text(
                '<testsuite tests="3">'
                '<testcase classname="Example" name="passed"/>'
                '<testcase classname="Example" name="skipped"><skipped/></testcase>'
                '<testcase classname="Example" name="failed"><failure message="x"/></testcase>'
                '</testsuite>',
                encoding="utf-8",
            )
            manifest = integration.manifest_from_reports(root)
            self.assertEqual(manifest[("quickfixj-core", "Example", "passed", "passed")], 1)
            self.assertEqual(manifest[("quickfixj-core", "Example", "skipped", "skipped")], 1)
            self.assertEqual(manifest[("quickfixj-core", "Example", "failed", "failure")], 1)

    def test_manifest_rejects_incomplete_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report = root / "module/target/surefire-reports/TEST-example.xml"
            report.parent.mkdir(parents=True)
            report.write_text('<testsuite tests="2"><testcase name="only-one"/></testsuite>',
                              encoding="utf-8")
            with self.assertRaises(ValueError):
                integration.manifest_from_reports(root)

    def test_coverage_signature_includes_class_and_root_counters(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report = root / "quickfixj-core/target/site/jacoco/jacoco.xml"
            report.parent.mkdir(parents=True)
            report.write_text(
                '<report name="sample">'
                '<package name="quickfix"><class name="quickfix/Session">'
                '<counter type="LINE" missed="1" covered="9"/>'
                '</class></package>'
                '<counter type="LINE" missed="1" covered="9"/>'
                '</report>',
                encoding="utf-8",
            )
            signature = integration.coverage_signature(root)
            self.assertEqual(len(signature), 2)
            self.assertEqual(signature[("quickfixj-core/target/site/jacoco/jacoco.xml",
                                       "quickfix/Session", "LINE")], (1, 9))


class CoverageComparison(unittest.TestCase):
    def test_identical_coverage_counters_pass(self):
        signature = {
            ("core/jacoco.xml", "#TOTAL", "LINE"): (2, 18),
            ("core/jacoco.xml", "quickfix/Session", "BRANCH"): (1, 9),
        }
        result = integration.compare_coverage_signatures(signature, dict(signature))
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["differing_counters"], 0)

    def test_counter_value_variance_is_reported_without_failing_inventory(self):
        full = {
            ("core/jacoco.xml", "#TOTAL", "BRANCH"): (1, 9),
            ("core/jacoco.xml", "quickfix/Session", "INSTRUCTION"): (3, 27),
        }
        split = {
            ("core/jacoco.xml", "#TOTAL", "BRANCH"): (0, 10),
            ("core/jacoco.xml", "quickfix/Session", "INSTRUCTION"): (4, 26),
        }
        result = integration.compare_coverage_signatures(full, split)
        self.assertEqual(result["status"], "PASS_WITH_VARIANCE")
        self.assertEqual(result["differing_counters"], 2)
        self.assertEqual(result["differences"][0]["missed_delta"], -1)
        self.assertEqual(result["differences"][0]["covered_delta"], 1)

    def test_coverage_counter_inventory_mismatch_fails(self):
        full = {("core/jacoco.xml", "quickfix/Session", "BRANCH"): (1, 9)}
        split = {("core/jacoco.xml", "quickfix/Other", "BRANCH"): (1, 9)}
        result = integration.compare_coverage_signatures(full, split)
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(len(result["missing_from_split"]), 1)
        self.assertEqual(len(result["extra_in_split"]), 1)


if __name__ == "__main__":
    unittest.main()
