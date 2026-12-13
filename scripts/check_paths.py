"""Check the complete change from the PR merge base, including deleted and renamed paths."""

import argparse
import os
import subprocess
from pathlib import PurePosixPath


def changed_paths(base: str, head: str) -> set[str]:
    refs = [
        subprocess.check_output(
            ["git", "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}"],
            text=True,
        ).strip()
        for ref in (base, head)
    ]
    fields = (
        subprocess.check_output(
            [
                "git",
                "diff",
                "--name-status",
                "-z",
                "--find-renames",
                f"{refs[0]}...{refs[1]}",
                "--",
            ],
        )
        .rstrip(b"\0")
        .split(b"\0")
    )
    paths = set()
    index = 0
    while index < len(fields) and fields[index]:
        count = 2 if fields[index][:1] in {b"R", b"C"} else 1
        paths.update(os.fsdecode(item) for item in fields[index + 1 : index + count + 1])
        index += count + 1
    return paths


def allowed(role: str, path: str) -> bool:
    if role == "lead":
        return True
    parts = PurePosixPath(path).parts
    protected = parts[-1] in {
        "AGENTS.md",
        "requirements.txt",
        "index.js",
        "catalog.py",
        "worker.py",
        "basic.py",
        "__init__.py",
    }
    if role == "frontend":
        roots, suite = (("desktop",),), "test_frontend"
    else:
        roots, suite = (("bridge", "actions"), ("companion", "skills")), "test_integration"
    in_module = any(parts[: len(root)] == root for root in roots)
    in_test = (
        len(parts) == 2
        and parts[0] == "tests"
        and (
            parts[1] == suite + ".py"
            or parts[1].startswith(suite + "_")
            and parts[1].endswith(".py")
        )
    )
    in_node_test = (
        role == "integration"
        and len(parts) == 3
        and parts[:2] == ("tests", "node")
        and parts[2].startswith("integration_")
        and parts[2].endswith(".test.cjs")
    )
    return not protected and (in_module or in_test or in_node_test)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=["frontend", "integration", "lead"])
    parser.add_argument("--base", default="develop")
    parser.add_argument("--head", default="HEAD")
    args = parser.parse_args()
    violations = sorted(
        path for path in changed_paths(args.base, args.head) if not allowed(args.role, path)
    )
    for path in violations:
        print(f"需负责人审查：{path}")
    return int(bool(violations))


if __name__ == "__main__":
    raise SystemExit(main())
