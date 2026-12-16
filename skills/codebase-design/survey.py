#!/usr/bin/env python3
"""Survey step of the codebase-design skill: find shallow-module candidates.

Read-only and static, Python sources only. For each module it measures the
interface (public functions and methods, and their parameters), the
implementation behind it (statements inside function bodies), the pass-through
functions that only forward their arguments to one call, who imports it
(fan-in), and the I/O it touches (the dependency category of DEEPENING.md).
SHALLOW (little behaviour per interface), WIDE (very large surface) and CLI
(argparse/typer entry points, never SHALLOW) are flagged; shallow modules that import
each other are reported as clusters, and public names defined in several modules as
overlap. Hot spots (most-changed modules in recent history) show where deepening pays off. The ratio is a triage lens that orders candidates for
the deletion test; it does not define depth. Standard library only.

Usage:
    python3 survey.py [--root PATH] [--top N] [--min-surface N] [--commits N] [--json]
"""

from __future__ import annotations

import argparse
import ast
import json
import subprocess
import sys
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", "target", ".tox", "site-packages", "tests", "test", "docs", ".agents", "migrations"}
IO_MODULES = {
    "network": {"requests", "httpx", "aiohttp", "urllib", "urllib3", "socket", "grpc", "boto3", "botocore", "confluent_kafka", "kafka", "pika", "redis", "smtplib"},
    "database": {"sqlalchemy", "psycopg", "psycopg2", "asyncpg", "sqlite3", "pymongo", "duckdb", "mysql"},
    "process-or-fs": {"subprocess", "shutil", "tempfile", "glob"},
}
CLOCK_RANDOM = {"time", "datetime", "random", "uuid", "secrets"}
CLI_LIBS = {"typer", "click", "argparse", "fire"}
COMMON_NAMES = {"main", "run", "cli", "app", "setup", "teardown", "parse_args", "get", "set", "load", "save", "read", "write", "show", "list", "version"}
WIDE_MODULE = 40  # surface (callables + parameters) beyond which a module is reported as WIDE
WIDE_FUNCTION = 8  # parameters beyond which a function is reported as wide


def project_files(root: Path) -> list[Path]:
    out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "*.py"], cwd=root, capture_output=True, text=True)
    paths = [root / f for f in out.stdout.splitlines()] if out.returncode == 0 else list(root.rglob("*.py"))
    keep = []
    for p in paths:
        parts = p.relative_to(root).parts
        if p.is_file() and not SKIP_DIRS & set(parts[:-1]) and not p.name.startswith("test_") and not p.name.endswith("_test.py") and p.name != "conftest.py":
            keep.append(p)
    return sorted(keep)


def module_name(root: Path, p: Path) -> str:
    parts = list(p.relative_to(root).with_suffix("").parts)
    if parts and parts[0] in {"src", "lib"}:
        parts = parts[1:]
    return ".".join(parts[:-1] if parts and parts[-1] == "__init__" else parts)


def params(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    a = fn.args
    names = [x.arg for x in [*a.posonlyargs, *a.args, *a.kwonlyargs]]
    names += [x.arg for x in (a.vararg, a.kwarg) if x]
    return [n for n in names if n not in {"self", "cls"}]


def is_passthrough(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Body is one call that forwards at least one of the function's own parameters."""
    body = [s for s in fn.body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
    if len(body) != 1:
        return False
    stmt = body[0]
    call = stmt.value if isinstance(stmt, (ast.Return, ast.Expr)) else None
    if isinstance(call, ast.Await):
        call = call.value
    if not isinstance(call, ast.Call):
        return False
    used = {n.id for a in [*call.args, *[k.value for k in call.keywords]] for n in ast.walk(a) if isinstance(n, ast.Name)}
    return bool(used & set(params(fn)))


def analyse(root: Path, p: Path) -> dict | None:
    try:
        tree = ast.parse(p.read_text(encoding="utf-8"))
    except (SyntaxError, OSError, UnicodeDecodeError):
        return None
    callables: list[ast.FunctionDef | ast.AsyncFunctionDef] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
            callables.append(node)
        elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            callables += [m for m in node.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and (not m.name.startswith("_") or m.name == "__init__")]
    funcs = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    stmts = sum(1 for f in funcs for s in ast.walk(f) if isinstance(s, ast.stmt) and s is not f)
    imports: set[str] = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            imports |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            base = ("." * n.level) + (n.module or "")
            imports.add(base)
            imports |= {f"{base}.{a.name}".lstrip(".") if n.level == 0 else f"{base}.{a.name}" for a in n.names}
    tops = {i.lstrip(".").split(".")[0] for i in imports}
    io = sorted(cat for cat, mods in IO_MODULES.items() if tops & mods)
    if tops & CLOCK_RANDOM:
        io.append("clock-or-random")
    src = ast.dump(tree)
    if "id='open'" in src and "open" not in io:
        io.append("file")
    if "environ" in src or "getenv" in src:
        io.append("environment")
    surface = len(callables) + sum(len(params(c)) for c in callables)
    return {
        "module": module_name(root, p),
        "file": str(p.relative_to(root)),
        "public_callables": len(callables),
        "surface": surface,
        "statements": stmts,
        "passthrough": [c.name for c in callables if is_passthrough(c)],
        "io": sorted(set(io)),
        "entrypoint": bool(tops & CLI_LIBS),
        "public_names": sorted({c.name for c in callables if not c.name.startswith("_")} - COMMON_NAMES),
        "wide_functions": [f"{c.name}({len(params(c))})" for c in callables if len(params(c)) >= WIDE_FUNCTION],
        "_imports": imports,
        "_pkg": module_name(root, p).rsplit(".", 1)[0] if "." in module_name(root, p) else "",
    }


def resolve(imp: str, owner: dict, names: set[str]) -> str | None:
    """The scanned module an import statement refers to, if any."""
    if imp.startswith("."):
        level = len(imp) - len(imp.lstrip("."))
        pkg = owner["_pkg"].split(".") if owner["_pkg"] else []
        base = pkg[: len(pkg) - (level - 1)] if level > 1 else pkg
        imp = ".".join([*base, imp.lstrip(".")]).strip(".")
    return imp if imp in names else None


def churn_counts(root: Path, commits: int) -> dict[str, int]:
    """Commits touching each file among the last `commits`: where the code keeps changing."""
    out = subprocess.run(["git", "log", f"-n{commits}", "--name-only", "--pretty=format:"], cwd=root, capture_output=True, text=True)
    counts: dict[str, int] = {}
    for line in out.stdout.splitlines():
        if line.strip():
            counts[line.strip()] = counts.get(line.strip(), 0) + 1
    return counts


def survey(root: Path, min_surface: int, commits: int = 200) -> dict:
    mods = [m for p in project_files(root) if (m := analyse(root, p))]
    churn = churn_counts(root, commits)
    for m in mods:
        m["churn"] = churn.get(m["file"], 0)
    names = {m["module"] for m in mods}
    fan_in: dict[str, set[str]] = {n: set() for n in names}
    local: dict[str, set[str]] = {}
    for m in mods:
        targets = {t for i in m["_imports"] if (t := resolve(i, m, names)) and t != m["module"]}
        local[m["module"]] = targets
        for t in targets:
            fan_in[t].add(m["module"])
    for m in mods:
        m["fan_in"] = len(fan_in[m["module"]])
        m["imports_local"] = sorted(local[m["module"]])
        share = len(m["passthrough"]) / m["public_callables"] if m["public_callables"] else 0
        ratio = m["statements"] / m["surface"] if m["surface"] else None
        m["ratio"] = round(ratio, 1) if ratio is not None else None
        m["shallow"] = not m["entrypoint"] and m["surface"] >= min_surface and ((ratio is not None and ratio < 2) or (share >= 0.5 and len(m["passthrough"]) >= 2))
        m["wide"] = not m["entrypoint"] and m["surface"] >= WIDE_MODULE
    shallow = {m["module"] for m in mods if m["shallow"]}
    clusters = sorted({tuple(sorted({a, *[b for b in local[a] if b in shallow]})) for a in shallow if any(b in shallow for b in local[a])})
    ranked = sorted(mods, key=lambda m: (not (m["shallow"] or m["wide"]), not m["shallow"], m["ratio"] if m["ratio"] is not None else 99, -len(m["passthrough"])))
    owners: dict[str, list[str]] = {}
    for m in mods:
        for n in m["public_names"]:
            owners.setdefault(n, []).append(m["module"])
    duplicates = {n: sorted(ms) for n, ms in sorted(owners.items()) if len(ms) > 1}
    for m in mods:
        del m["_imports"], m["_pkg"], m["public_names"]
    return {"root": str(root), "modules": len(mods), "ranked": ranked, "clusters": [list(c) for c in clusters if len(c) > 1], "duplicates": duplicates,
            "hot_spots": [{"module": m["module"], "commits": m["churn"]} for m in sorted(mods, key=lambda m: -m["churn"])[:10] if m["churn"]]}


def render(info: dict, top: int) -> str:
    lines = [f"# Survey of {info['root']}: {info['modules']} modules", "", "module | surface (callables/params) | statements | stmts per surface | pass-through | fan-in | io", "--- | --- | --- | --- | --- | --- | ---"]
    for m in info["ranked"][:top]:
        flag = "".join([f"{t} " for t, on in (("SHALLOW", m["shallow"]), ("WIDE", m["wide"]), ("CLI", m["entrypoint"])) if on])
        lines.append(f"{flag}{m['module']} | {m['surface']} ({m['public_callables']}/{m['surface'] - m['public_callables']}) | {m['statements']} | {m['ratio']} | {','.join(m['passthrough']) or '-'} | {m['fan_in']} | {','.join(m['io']) or '-'}" + (f" | wide functions: {', '.join(m['wide_functions'])}" if m["wide_functions"] else ""))
    lines += ["", "## Clusters of shallow modules that import each other"] + ([", ".join(c) for c in info["clusters"]] or ["none"])
    lines += ["", f"## Hot spots (commits touching the module, last {info.get('commits', 200)} commits)"] + ([f"{h['module']}: {h['commits']}" for h in info["hot_spots"]] or ["none (no git history)"])
    lines += ["", "## Public function names defined in several modules (overlap to check)"] + ([f"{n}: {', '.join(ms)}" for n, ms in info["duplicates"].items()][:20] or ["none"])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=None, help="project to survey (default: git root of the current directory)")
    parser.add_argument("--top", type=int, default=25)
    parser.add_argument("--min-surface", type=int, default=4, help="smallest interface surface that can count as shallow")
    parser.add_argument("--commits", type=int, default=200, help="history window for the hot spots (default 200 commits)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    start = (args.root or Path.cwd()).resolve()
    if not start.is_dir():
        print(f"--root {args.root} is not a directory", file=sys.stderr)
        return 2
    info = survey(start, args.min_surface, args.commits)
    info["commits"] = args.commits
    print(json.dumps(info, indent=2) if args.json else render(info, args.top))
    return 0


if __name__ == "__main__":
    sys.exit(main())
