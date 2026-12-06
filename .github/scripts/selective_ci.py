#!/usr/bin/env python3
"""Deterministic impact-based CI planner; unknown impact falls back to full."""
import argparse
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

POLICY_VERSION = 2
NS = {"m": "http://maven.apache.org/POM/4.0.0"}
# Conservative V1: these modules are outside the core/message runtime.
ISOLATED_MODULES = {"quickfixj-dictgenerator", "quickfixj-perf-test",
                    "quickfixj-stress-test"}


def is_docs_only(path):
    return path in {"README.md", "CONTRIBUTING.md", "LICENSE", "NOTICE"} or (
        path.startswith("docs/") and path.endswith(".md"))


def dependency_graph(root):
    """Read real reactor POMs, including nested modules, without guessing paths."""
    found = {}
    pending = [Path(".")]
    while pending:
        rel = pending.pop()
        pom = root / rel / "pom.xml"
        model = ET.parse(pom).getroot()
        artifact = model.findtext("m:artifactId", namespaces=NS)
        if not artifact or artifact in found:
            raise ValueError("Invalid or duplicate Maven reactor module")
        found[artifact] = (rel, model)
        for module in model.findall("m:modules/m:module", NS):
            child = (rel / module.text).as_posix()
            if not module.text or ".." in Path(module.text).parts:
                raise ValueError("Invalid reactor module path")
            pending.append(Path(child))
    ids = set(found)
    deps = {}
    paths = {}
    for artifact, (rel, model) in found.items():
        paths[rel.as_posix()] = artifact
        deps[artifact] = {
            dep.findtext("m:artifactId", namespaces=NS)
            for dep in model.findall("m:dependencies/m:dependency", NS)
            if dep.findtext("m:artifactId", namespaces=NS) in ids
        }
    return paths, deps


def impacted_modules(changed, paths, deps):
    origins = set()
    for path in changed:
        # Detect exact module path; nested reactor modules take precedence.
        matching = [p for p in paths if p != "." and path.startswith(p + "/")]
        if not matching:
            return None
        origins.add(paths[max(matching, key=len)])
    impacted = set(origins)
    while True:
        expanded = impacted | {name for name, required in deps.items()
                               if required & impacted}
        if expanded == impacted:
            return origins, impacted
        impacted = expanded


def resolve(paths, root=Path("."), *, diff_ok=True):
    paths = sorted(set(paths))
    mode = "full"
    reasons = ["NON_ISOLATED_OR_UNKNOWN_CHANGE"]
    origins, affected = set(), set()
    if not diff_ok:
        reasons = ["DIFF_UNAVAILABLE"]
    elif not paths:
        reasons = ["EMPTY_DIFF"]
    elif all(is_docs_only(p) for p in paths):
        mode, reasons = "docs-only", ["DOCS_ALLOWLIST_ONLY"]
    elif all(p.startswith("quickfixj-base/src/test/") for p in paths):
        mode, reasons = "base-tests", ["BASE_TEST_ONLY"]
    elif all(p.endswith(".java") and "/src/main/java/" in p for p in paths):
        try:
            module_paths, deps = dependency_graph(root)
            impact = impacted_modules(paths, module_paths, deps)
            if impact:
                origins, affected = impact
                # Do not run a partial suite when an affected module has runtime
                # tests or when the changed module is a shared/runtime module.
                runtime_tests = {"quickfixj-core", "quickfixj-base"}
                if (len(origins) == 1 and origins <= ISOLATED_MODULES
                        and not (affected & runtime_tests)):
                    mode = "module"
                    reasons = ["ISOLATED_MODULE_IMPACT"]
        except (OSError, ET.ParseError, ValueError):
            reasons = ["DEPENDENCY_GRAPH_UNAVAILABLE"]
    return {"policy_version": POLICY_VERSION, "mode": mode,
            "reason_codes": reasons, "changed_files": paths,
            "changed_modules": sorted(origins),
            "impacted_modules": sorted(affected),
            "selected_module": next(iter(origins)) if mode == "module" else None,
            "execute_full_ci": mode == "full"}


def changed_files(base, head):
    if not base or not head or base == "0" * 40:
        raise ValueError("Missing valid base/head ref")
    proc = subprocess.run(
        ["git", "diff", "--name-only", "-z", "--no-ext-diff", base, head, "--"],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return [p.decode("utf-8") for p in proc.stdout.split(b"\0") if p]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--output", type=Path, default=Path("selective-ci-plan.json"))
    args = parser.parse_args()
    try:
        plan = resolve(changed_files(args.base, args.head))
    except (ValueError, OSError, subprocess.CalledProcessError, UnicodeError):
        plan = resolve([], diff_ok=False)
    plan.update(base=args.base, head=args.head)
    args.output.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(plan, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
