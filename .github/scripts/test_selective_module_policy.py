"""Run deterministic policy cases on the real pinned QuickFIX/J reactor."""
import json
from pathlib import Path
import unittest

import selective_module_policy as v4
import selective_ci as v3

BASE = "quickfixj-base/src/main/java/quickfix/field/converter/DecimalConverter.java"
CORE = "quickfixj-core/src/main/java/quickfix/ListenerSupport.java"
BASE_TEST = "quickfixj-base/src/test/java/quickfix/field/converter/DecimalConverterTest.java"
CORE_TEST = "quickfixj-core/src/test/java/quickfix/ListenerSupportTest.java"
MSG_TEST = "quickfixj-messages/quickfixj-messages-all/src/test/java/quickfix/SerializationTest.java"
DICT = "quickfixj-dictgenerator/src/main/java/org/quickfixj/dictgenerator/Generator.java"
EXAMPLE = "quickfixj-examples/executor/src/main/java/quickfix/examples/executor/Executor.java"
XML = "quickfixj-messages/quickfixj-messages-fix44/src/main/resources/FIX44.xml"
CASES = {
    "docs": ["README.md"],
    "base source": [BASE],
    "core source": [CORE],
    "base test": [BASE_TEST],
    "core test": [CORE_TEST],
    "message test": [MSG_TEST],
    "dictgenerator": [DICT],
    "example": [EXAMPLE],
    "dictionary": [XML],
    "orchestration": ["quickfixj-orchestration/src/main/xsl/extractForQuickFIXJ.xsl"],
    "build": ["pom.xml"],
    "ci": [".github/workflows/maven.yml"],
    "unknown": ["new/config.bin"],
    "mixed source/test": [CORE, BASE_TEST],
    "mixed docs/test": ["README.md", CORE_TEST],
    "mixed config": [CORE_TEST, "pom.xml"],
    "rename source to unknown": [CORE, "unknown/ListenerSupport.java"],
    "empty": [],
}


class Contract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inventory, owner = v4.read_inventory(v4.ROOT)
        cls.owner = staticmethod(owner)
        cls.graph = cls.inventory["modules"]

    def plan(self, paths, **kwargs):
        return v4.classify(paths, self.inventory, self.owner, **kwargs)

    def test_real_reactor(self):
        self.assertEqual(len(self.graph), 25)
        self.assertEqual(self.owner(EXAMPLE), "quickfixj-examples-executor")
        self.assertIn("quickfixj-core", self.graph["quickfixj-examples-executor"]["dependencies"])
        self.assertIn("quickfixj-base", self.graph["quickfixj-core"]["dependencies"])
        self.assertIn("quickfixj-dictgenerator",
                      self.graph["quickfixj-distribution"]["dependencies"])
        self.assertTrue(self.inventory["cross_build_inputs"])

    def test_determinism_and_union(self):
        for paths in CASES.values():
            self.assertEqual(self.plan(paths), self.plan(list(reversed(paths)) + paths))
        a = self.plan([CORE, BASE_TEST])
        b = self.plan([CORE])
        c = self.plan([BASE_TEST])
        self.assertTrue(set(b["standard_test_modules"]) | set(c["standard_test_modules"])
                        <= set(a["standard_test_modules"]))

    def test_fallback(self):
        for case in ("dictionary", "orchestration", "build", "ci", "unknown",
                     "mixed config", "rename source to unknown", "empty"):
            self.assertEqual(self.plan(CASES[case])["mode"], "full", case)
        self.assertEqual(self.plan([BASE_TEST], trusted=False)["mode"], "full")

    def test_matrix_and_build(self):
        for name, paths in CASES.items():
            plan = self.plan(paths)
            self.assertTrue(plan["shadow"])
            self.assertEqual(plan["actual_execution"], "unchanged")
            if name != "docs":
                self.assertEqual(len(plan["matrix"]), 9)
                self.assertEqual(set(plan["build_modules"]), set(self.graph))
            if "quickfixj-core" in plan["impacted_modules"]:
                self.assertTrue(plan["acceptance_required"])

    def test_no_manual_test_map(self):
        # Conservative module selection or Full only; no individual test filter.
        p = self.plan([CORE])
        self.assertIn("quickfixj-core", p["standard_test_modules"])
        self.assertNotIn("selected_tests", p)
        self.assertEqual(self.plan(["README.md"])["mode"], "docs-candidate")

    def test_pinned_graph(self):
        head = v4.git(v4.ROOT, "rev-parse", "HEAD").decode().strip()
        v4.verify_refs(v4.ROOT, v4.BASELINE, head)
        with self.assertRaises(ValueError):
            v4.verify_refs(v4.ROOT, "not-a-sha", head)


def write_evidence():
    inventory, owner = v4.read_inventory(v4.ROOT)
    rows = []
    for name, paths in CASES.items():
        before = v3.resolve(paths, v4.ROOT)
        after = v4.classify(paths, inventory, owner)
        rows.append(dict(case=name, v3=before, v4=after))
        print(name, "V3:", before["mode"], "V4:", after["mode"],
              "tests:", ",".join(after["standard_test_modules"]),
              "acceptance:", after["acceptance_required"])
    data = dict(baseline=v4.BASELINE, inventory=inventory, comparisons=rows)
    Path("selective-v4-evidence.json").write_text(
        json.dumps(data, indent=2, sort_keys=True)+"\n", encoding="utf-8")


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Contract)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    write_evidence()
    raise SystemExit(not result.wasSuccessful())
