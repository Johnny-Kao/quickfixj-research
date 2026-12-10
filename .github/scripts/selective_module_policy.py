#!/usr/bin/env python3
"""Deterministic advisory module/stage planner; never skips actual CI."""
import argparse
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import xml.etree.ElementTree as ET

BASELINE = "fdc949549b8f08483a3eb3b83155fab99f76dd57"
NS = {"m": "http://maven.apache.org/POM/4.0.0"}
MATRIX = [{"os": os, "java": jdk}
          for os in ("ubuntu-latest", "macOS-15", "windows-latest")
          for jdk in (8, 11, 21)]
ROOT = Path(__file__).resolve().parents[2]


def value(element, tag, default=""):
    return element.findtext("m:" + tag, default=default, namespaces=NS).strip()


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])


def read_inventory(root):
    modules, pending = {}, [Path(".")]
    while pending:
        rel = pending.pop(0)
        model = ET.parse(root / rel / "pom.xml").getroot()
        name = value(model, "artifactId")
        parent = model.find("m:parent", NS)
        parent_id = value(parent, "artifactId") if parent is not None else ""
        group = value(model, "groupId") or (value(parent, "groupId") if parent is not None else "")
        if not name or name in modules or not group or "$" in group + name:
            raise ValueError("invalid reactor identity")
        if model.findall("m:profiles/m:profile/m:modules/m:module", NS):
            raise ValueError("profile-dependent reactor inventory")
        modules[name] = dict(path=rel.as_posix(), group=group,
                             packaging=value(model, "packaging", "jar"),
                             parent=parent_id, model=model)
        for entry in model.findall("m:modules/m:module", NS):
            child = PurePosixPath(entry.text or "")
            if child.is_absolute() or ".." in child.parts or not child.parts or "$" in str(child):
                raise ValueError("invalid reactor module path")
            pending.append(rel / str(child))
    groups = {(m["group"], name): name for name, m in modules.items()}
    paths = {m["path"]: name for name, m in modules.items()}

    def owner(path):
        matches = [p for p in paths if p != "." and path.startswith(p + "/")]
        return paths[max(matches, key=len)] if matches else None

    def lineage(name):
        seen = set()
        while name in modules:
            if name in seen:
                raise ValueError("cyclic parent")
            seen.add(name)
            yield modules[name]
            name = modules[name]["parent"]

    test_sharing, unresolved, inputs = [], [], []
    dependencies = {}
    for name, m in modules.items():
        required = set()
        for ancestor in lineage(name):
            model = ancestor["model"]
            # Include all declared profile dependencies conservatively.
            for section in [model] + model.findall("m:profiles/m:profile", NS):
                direct = section.findall("m:dependencies/m:dependency", NS)
                plugins = section.findall("m:build/m:plugins/m:plugin", NS)
                extensions = section.findall("m:build/m:extensions/m:extension", NS)
                for plugin in plugins:
                    direct += plugin.findall("m:dependencies/m:dependency", NS)
                for dep in direct + plugins + extensions:
                    group, artifact = value(dep, "groupId"), value(dep, "artifactId")
                    if group in ("$"+"{project.groupId}", "$"+"{pom.groupId}"):
                        group = m["group"]
                    if artifact in ("$"+"{project.artifactId}", "$"+"{pom.artifactId}"):
                        artifact = name
                    if "$" in group or "$" in artifact:
                        unresolved.append([name, group, artifact])
                    target = groups.get((group, artifact))
                    if target and target != name:
                        required.add(target)
                    if target and (value(dep, "type") == "test-jar" or
                                   value(dep, "classifier") == "tests"):
                        test_sharing.append([name, target, "test-artifact"])
            if any((e.text or "").strip() == "test-jar" for e in model.iter()):
                test_sharing.append([name, "test-jar-goal"])
        dependencies[name] = sorted(required)
        # Non-Maven paths are inventoried, not treated as ordinary graph edges.
        # Keeping the complete build preserves their generation/package checks.
        for e in m["model"].iter():
            raw = (e.text or "").strip()
            if ("../" in raw or "project.parent.basedir" in raw or
                    "maven.multiModuleProjectDirectory" in raw):
                inputs.append([name, e.tag.rsplit("}", 1)[-1], raw])
                if "/src/test/" in raw or "/target/test-classes" in raw:
                    test_sharing.append([name, raw, "cross-module-test-input"])

    tracked = git(root, "ls-files", "-z").decode("utf-8").split("\0")
    inventory = {}
    for name, m in modules.items():
        p = m["path"]
        prefix = "" if p == "." else p + "/"
        tests = sorted(f for f in tracked if f.startswith(prefix + "src/test/java/")
                       and f.endswith(".java"))
        inventory[name] = {k: m[k] for k in ("path", "group", "packaging", "parent")}
        inventory[name]["dependencies"] = dependencies[name]
        inventory[name]["test_java_sources"] = tests
    return dict(modules=inventory, cross_build_inputs=sorted(inputs),
                unresolved_coordinates=sorted(set(map(tuple, unresolved))),
                test_sharing=sorted(test_sharing)), owner


def closure(origins, graph):
    affected = set(origins)
    while True:
        more = {name for name, module in graph.items()
                if affected.intersection(module["dependencies"])}
        if more <= affected:
            return affected
        affected |= more


def docs(path):
    return path in {"README.md", "CONTRIBUTING.md"} or (
        path.startswith("docs/") and path.endswith(".md"))


def classify(paths, inventory, owner, *, trusted=True):
    graph = inventory["modules"]
    test_modules = {m for m, info in graph.items() if info["test_java_sources"]}
    all_modules = sorted(graph)
    paths = sorted(set(paths))
    result = dict(policy_version=4, shadow=True, actual_execution="unchanged",
                  baseline=BASELINE, changed_files=paths, mode="full",
                  reason_codes=[], changed_modules=[], impacted_modules=all_modules,
                  build_modules=all_modules, standard_test_modules=sorted(test_modules),
                  acceptance_required=True, matrix=MATRIX)
    if not trusted or not paths:
        result["reason_codes"] = ["UNTRUSTED_OR_EMPTY_DIFF"]
        return result
    if all(docs(p) for p in paths):
        result.update(mode="docs-candidate", reason_codes=["DOCUMENTATION_ONLY"],
                      changed_modules=[], impacted_modules=[], build_modules=[],
                      standard_test_modules=[], acceptance_required=False, matrix=[])
        return result
    if inventory["unresolved_coordinates"]:
        result["reason_codes"] = ["UNRESOLVED_DEPENDENCY_COORDINATES"]
        return result
    main, test = set(), set()
    for path in paths:
        if docs(path):
            continue
        name = owner(path)
        rel = path[len(graph[name]["path"])+1:] if name else path
        if name and rel.startswith("src/main/java/") and rel.endswith(".java"):
            main.add(name)
        elif name and rel.startswith("src/test/java/") and rel.endswith(".java"):
            test.add(name)
        else:
            result["reason_codes"] = ["BUILD_GENERATION_RESOURCE_OR_UNKNOWN"]
            return result
    origins = main | test
    if not origins:
        result["reason_codes"] = ["NO_REACTOR_ORIGIN"]
        return result
    result["changed_modules"] = sorted(origins)
    affected = closure(main, graph)
    affected |= closure(test, graph) if inventory["test_sharing"] else test
    result["impacted_modules"] = sorted(affected)
    selected = affected & test_modules
    if not selected or selected == test_modules:
        result["reason_codes"] = ["NO_PROVEN_TEST_REDUCTION"]
        return result
    result.update(mode="module-stage-candidate",
                  reason_codes=["REACTOR_DEPENDENCY_CLOSURE", "KEEP_FULL_BUILD"],
                  standard_test_modules=sorted(selected),
                  acceptance_required="quickfixj-core" in affected)
    return result


def verify_refs(root, base, head):
    for ref in (base, head):
        if not re.fullmatch(r"[0-9a-f]{40}", ref):
            raise ValueError("full commit SHA required")
        git(root, "merge-base", "--is-ancestor", BASELINE, ref)
        if git(root, "diff", "--name-only", "-z", "--no-renames", BASELINE,
               ref, "--", "pom.xml", ":(glob)**/pom.xml"):
            raise ValueError("reactor model differs from audited baseline")
    if git(root, "rev-parse", "HEAD").decode().strip() != head:
        raise ValueError("checkout/head mismatch")
    return [p for p in git(root, "diff", "--name-only", "-z", "--no-renames",
                           base, head, "--").decode("utf-8").split("\0") if p]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default=BASELINE)
    parser.add_argument("--head", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        inventory, owner = read_inventory(ROOT)
        paths = verify_refs(ROOT, args.base, args.head)
        plan = classify(paths, inventory, owner)
    except (ValueError, OSError, ET.ParseError, subprocess.CalledProcessError,
            UnicodeError) as exc:
        plan = dict(policy_version=4, shadow=True, actual_execution="unchanged",
                    baseline=BASELINE, mode="full", reason_codes=["GRAPH_OR_DIFF_UNAVAILABLE"],
                    diagnostic=str(exc), matrix=MATRIX, acceptance_required=True)
    args.output.write_text(json.dumps(plan, indent=2, sort_keys=True)+"\n", encoding="utf-8")
    print(json.dumps(plan, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
