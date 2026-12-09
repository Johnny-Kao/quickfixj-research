"""Policy contract tests for the first conservative shadow-mode resolver."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import subprocess

spec = importlib.util.spec_from_file_location("selective_ci", Path(__file__).with_name("selective_ci.py"))
planner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(planner)


class SelectionPolicy(unittest.TestCase):
    def test_docs_only_allowlist(self):
        plan = planner.resolve(["README.md", "docs/ci/design.md"])
        self.assertEqual(plan["mode"], "docs-only")
        self.assertFalse(plan["execute_full_ci"])

    def test_base_test_only_is_targeted(self):
        plan = planner.resolve(["quickfixj-base/src/test/java/quickfix/DictionaryTest.java"])
        self.assertEqual(plan["mode"], "base-tests")
        self.assertFalse(plan["execute_full_ci"])

    def test_base_tests_mixed_with_production_are_full(self):
        plan = planner.resolve(["quickfixj-base/src/test/java/quickfix/DictionaryTest.java",
                                "quickfixj-base/src/main/java/quickfix/Field.java"])
        self.assertEqual(plan["mode"], "full")

    def test_java_impact_selects_isolated_module(self):
        graph = ({"quickfixj-dictgenerator": "quickfixj-dictgenerator",
                  "quickfixj-core": "quickfixj-core",
                  "quickfixj-distribution": "quickfixj-distribution"},
                 {"quickfixj-dictgenerator": set(),
                  "quickfixj-core": set(),
                  "quickfixj-distribution": {"quickfixj-dictgenerator"}})
        with patch.object(planner, "dependency_graph", return_value=graph):
            result = planner.resolve(["quickfixj-dictgenerator/src/main/java/org/quickfixj/Generator.java"])
        self.assertEqual(result["mode"], "module")
        self.assertEqual(result["selected_module"], "quickfixj-dictgenerator")
        self.assertEqual(result["impacted_modules"],
                         ["quickfixj-dictgenerator", "quickfixj-distribution"])

    def test_java_impact_shared_core_returns_full(self):
        graph = ({"quickfixj-core": "quickfixj-core",
                  "quickfixj-examples": "quickfixj-examples"},
                 {"quickfixj-core": set(),
                  "quickfixj-examples": {"quickfixj-core"}})
        with patch.object(planner, "dependency_graph", return_value=graph):
            result = planner.resolve(["quickfixj-core/src/main/java/quickfix/Session.java"])
        self.assertEqual(result["mode"], "full")
        self.assertIn("quickfixj-examples", result["impacted_modules"])

    def test_graph_unavailable_fails_closed(self):
        with patch.object(planner, "dependency_graph", side_effect=ValueError):
            result = planner.resolve(["quickfixj-dictgenerator/src/main/java/Example.java"])
        self.assertEqual(result["mode"], "full")

    def test_classification_tree_table(self):
        cases = [
            ("documentation", ["README.md", "docs/ci/guide.md"], "docs-only"),
            ("base-tests", ["quickfixj-base/src/test/java/quickfix/DictionaryTest.java"], "base-tests"),
            ("shared-session", ["quickfixj-core/src/main/java/quickfix/Session.java"], "full"),
            ("shared-network", ["quickfixj-core/src/main/java/quickfix/mina/ProtocolFactory.java"], "full"),
            ("shared-ssl", ["quickfixj-core/src/main/java/quickfix/mina/ssl/SSLSupport.java"], "full"),
            ("message-generation", ["quickfixj-messages/pom.xml"], "full"),
            ("root-build", ["pom.xml"], "full"),
            ("github-actions", [".github/workflows/maven.yml"], "full"),
            ("unknown-json", ["docs/ci/settings.json"], "full"),
            ("mixed-doc-code", ["README.md", "quickfixj-core/src/main/java/quickfix/Session.java"], "full"),
        ]
        for name, paths, expected in cases:
            with self.subTest(case=name):
                self.assertEqual(planner.resolve(paths)["mode"], expected)

    def test_reviewed_core_source_selects_nonempty_tests(self):
        paths = {"quickfixj-core": "quickfixj-core",
                 "quickfixj-examples": "quickfixj-examples"}
        deps = {"quickfixj-core": set(),
                "quickfixj-examples": {"quickfixj-core"}}
        with patch.object(planner, "dependency_graph", return_value=(paths, deps)):
            result = planner.resolve(["quickfixj-core/src/main/java/quickfix/ListenerSupport.java"])
        self.assertEqual(result["mode"], "core-tests")
        self.assertEqual(result["category"], "core-event-listeners")
        self.assertEqual(result["selected_tests"],
                         ["ListenerSupportTest","SessionDisconnectConcurrentlyTest","SessionResetTest","SessionStateTest","SessionTest","SocketInitiatorTest"])
        self.assertIn("quickfixj-examples", result["impacted_modules"])

    def test_reviewed_listener_mapping_includes_direct_test_consumers(self):
        import json
        root = Path(".")
        policy = json.loads((root / planner.POLICY_PATH).read_text(encoding="utf-8"))
        mapped = set(policy["core_test_mapping"][
            "quickfixj-core/src/main/java/quickfix/ListenerSupport.java"]["tests"])
        tests = root / "quickfixj-core/src/test/java/quickfix"
        direct = set()
        for file in tests.rglob("*Test.java"):
            content = file.read_text(encoding="utf-8")
            if "ListenerSupport" in content or "addStateListener(" in content:
                direct.add(file.stem)
        self.assertTrue(direct, "No listener consumers found")
        self.assertFalse(direct - mapped, f"Listener test consumers omitted: {sorted(direct - mapped)}")

    def test_logon_pair_regression_inherited_and_session_change_fails_closed(self):
        # A mutation or fix in Session.java must never take a partial lane.
        tests = Path("quickfixj-core/src/test/java/quickfix/SessionLogonDuplexConcurrencyTest.java")
        self.assertTrue(tests.is_file(), "Optimized Full Logon Pair Test not inherited")
        self.assertIn("logonResponseRacesOutgoingSendCompletion",
                      tests.read_text(encoding="utf-8"))
        self.assertIn("failedOutgoingLogonMustNotPublishSentState",
                      tests.read_text(encoding="utf-8"))
        plan = planner.resolve(["quickfixj-core/src/main/java/quickfix/Session.java"])
        self.assertEqual("full", plan["mode"])
        self.assertTrue(plan["execute_full_ci"])
        self.assertFalse(plan["selected_tests"])

    def test_multiple_core_production_sources_are_full(self):
        paths = {"quickfixj-core": "quickfixj-core"}
        deps = {"quickfixj-core": set()}
        with patch.object(planner, "dependency_graph", return_value=(paths, deps)):
            result = planner.resolve([
                "quickfixj-core/src/main/java/quickfix/ListenerSupport.java",
                "quickfixj-core/src/main/java/quickfix/Session.java"])
        self.assertEqual(result["mode"], "full")

    def test_invalid_core_mapping_falls_back_full(self):
        with patch.object(planner, "dependency_graph", return_value=(
                {"quickfixj-core": "quickfixj-core"}, {"quickfixj-core": set()})):
            with patch.object(planner, "mapped_core_tests", side_effect=ValueError):
                result = planner.resolve(
                    ["quickfixj-core/src/main/java/quickfix/ListenerSupport.java"])
        self.assertEqual(result["mode"], "full")
        self.assertEqual(result["reason_codes"], ["DEPENDENCY_GRAPH_UNAVAILABLE"])

    def test_code_change_is_full(self):
        for path in ["quickfixj-core/src/main/java/quickfix/Session.java",
                     "pom.xml", ".github/workflows/maven.yml", "docs/ci/settings.json",
                     "quickfixj-messages-all/pom.xml", "unknown.txt"]:
            with self.subTest(path=path):
                self.assertEqual(planner.resolve([path])["mode"], "full")

    def test_mixed_paths_are_full(self):
        self.assertEqual(planner.resolve(["README.md", "pom.xml"])["mode"], "full")

    def test_missing_or_empty_diff_is_full(self):
        self.assertEqual(planner.resolve([], diff_ok=False)["mode"], "full")
        self.assertEqual(planner.resolve([])["mode"], "full")

    def test_deterministic(self):
        self.assertEqual(planner.resolve(["docs/a.md", "README.md", "docs/a.md"]),
                         planner.resolve(["README.md", "docs/a.md"]))

    def test_missing_base_is_rejected(self):
        with self.assertRaises(ValueError):
            planner.changed_files("0" * 40, "HEAD")

    def test_git_diff_parses_paths(self):
        with patch.object(planner.subprocess, "run") as run:
            run.return_value.stdout = b"README.md\0docs/a.md\0"
            self.assertEqual(planner.changed_files("a", "b"), ["README.md", "docs/a.md"])
            self.assertIn("-z", run.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
