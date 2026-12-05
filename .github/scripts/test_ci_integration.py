"""Unit tests for Batch 8 inventory and coverage equivalence helpers."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

script = Path(__file__).with_name("ci_integration.py")
spec = importlib.util.spec_from_file_location("ci_integration", script)
integration = importlib.util.module_from_spec(spec)
spec.loader.exec_module(integration)


class Evidence(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
