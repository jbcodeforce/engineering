#!/usr/bin/env python3
"""Deterministic half of the tdd skill: classify a test run, lint test smells.

`run` executes the project's tests (pytest, Maven or Gradle) and reports one
state: red (tests fail on an assertion), green, broken (an import, name,
compile or setup error: the test never reached its assertion) or none (no
tests ran). `--expect` turns the state into the exit code, so "red before green"
is checkable. `lint` flags test smells code can decide: asserting on mock call
counts, patching your own modules, reaching into private members, and expected
values recomputed from the inputs. Standard library only.

Usage:
    python3 tdd.py run [TARGET ...] [--root PATH] [--expect red|green]
    python3 tdd.py lint [PATH ...] [--root PATH]

TARGET is a pytest node id or path, or a Java test class (Maven -Dtest / Gradle --tests).
Exit code: 0 ok, 1 expectation not met, 2 bad invocation or runner missing.
"""

from __future__ import annotations

import argparse
import ast
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "target", "build", "dist", ".tox", ".agents"}
ASSERTION_MESSAGE = re.compile(r"^(assert\b|AssertionError|Failed: DID NOT RAISE|.*AssertionFailedError|.*ComparisonFailure)")
MOCK_CALL_CHECKS = {"assert_called", "assert_called_once", "assert_called_with", "assert_called_once_with", "assert_has_calls", "assert_any_call", "call_count", "call_args", "call_args_list", "mock_calls"}
PATCH_NAMES = {"patch", "setattr"}
JAVA_SMELLS = [
    (re.compile(r"\bverify\s*\(|\binOrder\s*\(|\btimes\s*\(\d"), "mock-call-assertion", "asserting on mock calls couples the test to the implementation"),
    (re.compile(r"\bsetAccessible\s*\(|\bReflectionTestUtils\b|\bgetDeclaredField\b|\bWhiteBox\b"), "private-access", "reaches into private members; test through the public interface"),
]


# ---------------------------------------------------------------- run


def find_root(start: Path) -> Path:
    try:
        out = subprocess.run(["git", "-C", str(start), "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True)
        return Path(out.stdout.strip())
    except (OSError, subprocess.CalledProcessError):
        return start


def runner(root: Path, targets: list[str], xml_dir: Path) -> tuple[list[str], list[Path]]:
    """The test command, and the places its JUnit XML will land."""
    if (root / "pom.xml").is_file():
        cmd = ["mvn", "-q", "-B", "test"] + ([f"-Dtest={','.join(targets)}", "-DfailIfNoTests=false"] if targets else [])
        return cmd, [root / "target" / "surefire-reports"]
    if (root / "build.gradle").is_file() or (root / "build.gradle.kts").is_file():
        gradle = str(root / "gradlew") if (root / "gradlew").is_file() else "gradle"
        cmd = [gradle, "test", "--rerun-tasks", "-q"] + [a for t in targets for a in ("--tests", t)]
        return cmd, [root / "build" / "test-results" / "test"]
    launcher = ["uv", "run", "pytest"] if (root / "uv.lock").is_file() and shutil.which("uv") else [sys.executable, "-m", "pytest"]
    return launcher + ["-q", "-p", "no:cacheprovider", f"--junitxml={xml_dir / 'report.xml'}", *targets], [xml_dir]


def classify(xml_files: list[Path]) -> dict:
    """{state, total, failures: [{test, kind, message}]} from JUnit XML reports."""
    total, failures = 0, []
    for f in xml_files:
        try:
            tree = ET.parse(f)
        except (ET.ParseError, OSError):
            continue
        for case in tree.iter("testcase"):
            total += 1
            bad = next((c for c in case if c.tag in ("failure", "error")), None)
            if bad is None:
                continue
            message = ((bad.get("message") or bad.get("type") or bad.text or "").strip().splitlines() or [""])[0]
            is_assertion = bad.tag == "failure" and bool(ASSERTION_MESSAGE.match(message) or ASSERTION_MESSAGE.match(bad.get("type") or ""))
            failures.append({"test": f"{case.get('classname', '')}::{case.get('name', '')}", "kind": "assertion" if is_assertion else "broken", "message": message[:140]})
    if total == 0 and not failures:
        state = "none"
    elif any(x["kind"] == "broken" for x in failures):
        state = "broken"
    elif failures:
        state = "red"
    else:
        state = "green"
    return {"state": state, "total": total, "failures": failures}


def cmd_run(args: argparse.Namespace) -> int:
    root = find_root(args.root.resolve())
    with tempfile.TemporaryDirectory() as tmp:
        cmd, report_dirs = runner(root, args.targets, Path(tmp))
        try:
            proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=900)
        except (OSError, subprocess.TimeoutExpired) as e:
            print(f"cannot run {' '.join(cmd)}: {e}", file=sys.stderr)
            return 2
        xml_files = [x for d in report_dirs for x in sorted(d.glob("*.xml"))]
        result = classify(xml_files)
    if result["state"] == "none" and proc.returncode != 0:
        result["state"] = "broken"  # the run died before any test did: compile, collection or config error
        result["failures"].append({"test": "(run)", "kind": "broken", "message": (proc.stdout + proc.stderr).strip().splitlines()[-1][:140] if (proc.stdout + proc.stderr).strip() else f"exit {proc.returncode}"})
    print(f"STATE: {result['state']}  ({result['total']} tests, {len(result['failures'])} failing)")
    for x in result["failures"][:10]:
        print(f"  {x['kind']:9} {x['test']}: {x['message']}")
    if result["state"] == "broken":
        print("broken: the test never reached its assertion. Fix imports, names or signatures (a stub is enough) until it fails on the assertion.")
    if args.expect and result["state"] != args.expect:
        print(f"expected {args.expect}, got {result['state']}", file=sys.stderr)
        return 1
    return 0


# ---------------------------------------------------------------- lint


def local_modules(root: Path) -> set[str]:
    names: set[str] = set()
    for base in (root, root / "src"):
        if base.is_dir():
            names |= {p.stem for p in base.glob("*.py")} | {p.name for p in base.iterdir() if p.is_dir() and (p / "__init__.py").is_file()}
    return names - {"conftest", "setup"}


def names_in(node: ast.AST) -> set[str]:
    """Variable names in an expression, leaving out the names of called functions."""
    callees = {id(n.func) for n in ast.walk(node) if isinstance(n, ast.Call)}
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and id(n) not in callees}


def lint_python(path: Path, local: set[str]) -> list[tuple[int, str, str]]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, OSError, UnicodeDecodeError):
        return []
    out: list[tuple[int, str, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            if node.attr in MOCK_CALL_CHECKS:
                out.append((node.lineno, "mock-call-assertion", f"'{node.attr}' asserts on how the code works, not what it does"))
            elif node.attr.startswith("_") and not node.attr.startswith("__") and not (isinstance(node.value, ast.Name) and node.value.id in {"self", "cls"}):
                out.append((node.lineno, "private-access", f"'{node.attr}' is a private member; test through the public interface"))
        elif isinstance(node, ast.Call):
            fn = node.func
            name = fn.attr if isinstance(fn, ast.Attribute) else fn.id if isinstance(fn, ast.Name) else ""
            first = node.args[0] if node.args else None
            if name in PATCH_NAMES and isinstance(first, ast.Constant) and isinstance(first.value, str):
                top = first.value.split(".")[0]
                if top in local:
                    out.append((node.lineno, "internal-mock", f"patches '{first.value}', your own module; mock only at system boundaries"))
        elif isinstance(node, ast.Assert) and isinstance(node.test, ast.Compare) and len(node.test.ops) == 1 and isinstance(node.test.ops[0], ast.Eq):
            left, right = node.test.left, node.test.comparators[0]
            if ast.dump(left) == ast.dump(right):
                out.append((node.lineno, "tautology", "both sides of the assertion are identical"))
            elif isinstance(left, ast.Call) and (r := names_in(right)) and r <= names_in(left):
                out.append((node.lineno, "tautology", "expected value is recomputed from the call's own inputs; use a literal or an independent source"))
    return out


def lint_java(path: Path) -> list[tuple[int, str, str]]:
    out = []
    for n, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        for pattern, rule, msg in JAVA_SMELLS:
            if pattern.search(line):
                out.append((n, rule, msg))
    return out


def test_files(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for p in paths:
        found = [p] if p.is_file() else [f for f in p.rglob("*") if f.is_file() and not SKIP_DIRS & set(f.relative_to(p).parts)]
        for f in found:
            if (f.suffix == ".py" and (f.name.startswith("test_") or f.name.endswith("_test.py"))) or (f.suffix == ".java" and re.search(r"Tests?(IT)?\.java$|^Test\w+\.java$", f.name)):
                files.append(f)
    return sorted(files)


def cmd_lint(args: argparse.Namespace) -> int:
    root = find_root(args.root.resolve())
    paths = [p if p.is_absolute() else root / p for p in args.paths] or [root]
    local = local_modules(root)
    count = 0
    for f in test_files(paths):
        hits = lint_python(f, local) if f.suffix == ".py" else lint_java(f)
        for line, rule, msg in sorted(set(hits)):
            print(f"WARN  {f.relative_to(root)}:{line} [{rule}] {msg}")
            count += 1
    print(f"{count} smell(s)" if count else "no smells")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="project root (default: current directory's git root)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run")
    run.add_argument("targets", nargs="*")
    run.add_argument("--expect", choices=["red", "green"])
    lint = sub.add_parser("lint")
    lint.add_argument("paths", nargs="*", type=Path)
    args = parser.parse_args()
    if not args.root.is_dir():
        print(f"--root {args.root} is not a directory", file=sys.stderr)
        return 2
    return cmd_run(args) if args.cmd == "run" else cmd_lint(args)


if __name__ == "__main__":
    sys.exit(main())
