#!/usr/bin/env python3
"""Conservative, deterministic Selective CI planner with fail-closed fallback."""
import argparse
import json
from pathlib import Path
import subprocess

POLICY_VERSION = 1


def is_docs_only(path):
    """Small allowlist. Any unrecognized path means FULL."""
    path = path.replace("\\", "/")
    return path in {"README.md", "CONTRIBUTING.md", "LICENSE", "NOTICE"} or (
        path.startswith("docs/") and path.endswith(".md")
    )


def resolve(paths, *, diff_ok=True):
    paths = sorted(set(paths))
    reasons = []
    if not diff_ok:
        reasons.append("DIFF_UNAVAILABLE")
    elif not paths:
        reasons.append("EMPTY_DIFF")
    elif all(is_docs_only(p) for p in paths):
        return {"policy_version": POLICY_VERSION, "mode": "docs-only",
                "reason_codes": ["DOCS_ALLOWLIST_ONLY"], "changed_files": paths,
                "execute_full_ci": False}
    elif all(p.startswith("quickfixj-base/src/test/") for p in paths):
        return {"policy_version": POLICY_VERSION, "mode": "base-tests",
                "reason_codes": ["BASE_TEST_SOURCES_ONLY"], "changed_files": paths,
                "execute_full_ci": False}
    else:
        reasons.append("NON_DOCS_OR_UNKNOWN_CHANGE")
    return {"policy_version": POLICY_VERSION, "mode": "full",
            "reason_codes": reasons, "changed_files": paths,
            "execute_full_ci": True}


def changed_files(base, head):
    if not base or not head or base == "0" * 40:
        raise ValueError("Missing valid base/head ref")
    proc = subprocess.run(
        ["git", "diff", "--name-only", "-z", "--no-ext-diff", base, head, "--"],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    return [p.decode("utf-8") for p in proc.stdout.split(b"\0") if p]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--output", type=Path, default=Path("selective-ci-plan.json"))
    args = parser.parse_args()
    try:
        paths = changed_files(args.base, args.head)
        plan = resolve(paths)
    except (ValueError, OSError, subprocess.CalledProcessError, UnicodeError):
        plan = resolve([], diff_ok=False)
    plan["base"] = args.base
    plan["head"] = args.head
    args.output.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(plan, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
