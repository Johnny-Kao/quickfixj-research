#!/usr/bin/env python3
"""Research-only shadow planner. Never changes required CI check outcomes."""
import argparse
import json
from pathlib import PurePosixPath

DOCS = {"README.md", "LICENSE", "NOTICE"}
SETTINGS = {
    "quickfixj-core/src/main/java/quickfix/SessionSettings.java",
    "quickfixj-core/src/test/java/quickfix/SessionSettingsTest.java",
}


def plan(paths):
    paths = sorted(set(paths))
    # Classification is intentionally conservative. A change's size is not a risk measure.
    if not paths or any(not p or p.startswith("/") or ".." in PurePosixPath(p).parts
                        for p in paths):
        return {"risk": "unknown", "tier1": "full-reactor", "tier2": "immediate-full-matrix"}
    if all(p in DOCS or p.startswith("docs/") and p.endswith((".md", ".rst")) for p in paths):
        return {"risk": "documentation", "tier1": "documentation-check", "tier2": "review-scope"}
    if all(p in SETTINGS for p in paths):
        return {"risk": "configuration", "tier1": "core:SessionSettingsTest",
                "tier2": "full-matrix-before-merge"}
    if all(p.startswith("quickfixj-examples/") and "/src/" in p for p in paths):
        return {"risk": "examples", "tier1": "examples-and-dependencies",
                "tier2": "full-matrix-before-merge"}
    if any(p.startswith("quickfixj-base/") for p in paths):
        return {"risk": "shared-base", "tier1": "base-and-core",
                "tier2": "immediate-full-matrix"}
    if any(p.startswith("quickfixj-core/") for p in paths):
        return {"risk": "core-or-unknown", "tier1": "core-and-dependencies",
                "tier2": "immediate-full-matrix"}
    return {"risk": "unknown-or-build", "tier1": "full-reactor", "tier2": "immediate-full-matrix"}


def self_test():
    cases = [
        (["README.md"], "documentation"),
        (["README.md", "pom.xml"], "unknown-or-build"),
        (list(SETTINGS), "configuration"),
        (list(SETTINGS) + ["pom.xml"], "core-or-unknown"),
        (["quickfixj-base/src/main/java/quickfix/FieldMap.java"], "shared-base"),
        (["quickfixj-core/src/main/java/quickfix/mina/SingleThreadedEventHandlingStrategy.java"],
         "core-or-unknown"),
        (["quickfixj-examples/banzai/src/main/java/Example.java"], "examples"),
        ([".github/workflows/maven.yml"], "unknown-or-build"),
        ([], "unknown"),
        (["../outside"], "unknown"),
    ]
    for paths, expected in cases:
        actual = plan(paths)
        assert actual["risk"] == expected, (paths, actual)
    print(f"{len(cases)} shadow-planner cases passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("paths", nargs="*")
    args = parser.parse_args()
    if args.self_test:
        self_test()
    else:
        print(json.dumps({"shadow_only": True, "paths": args.paths, **plan(args.paths)}, indent=2))
