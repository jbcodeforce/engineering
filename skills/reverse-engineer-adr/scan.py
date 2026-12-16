#!/usr/bin/env python3
"""Scan step of the reverse-engineer-adr skill.

Read-only and static: nothing is executed. Gathers the evidence of
architectural decisions in a code folder so the model spends judgement on the
ADR bar, not on finding files: layout and workspace markers, dependencies
grouped by lock-in category, infrastructure files, architecture-shaped
directories, comments that carry a rationale, and the ADRs that already exist.
Standard library only, Python 3.9 or later.

Usage:
    python3 scan.py [--root PATH] [--json] [--max-comments N]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

try:  # Python 3.11+; older interpreters use the line-based fallback below
    import tomllib
except ImportError:
    tomllib = None

SKIP_DIRS = {".bob", ".claude", ".agents", ".scratch", "plans", "fixtures", "testdata", "__snapshots__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", "target", "vendor", ".scratch", "site-packages"}
MAX_FILE_BYTES = 300_000
TEXT_SUFFIXES = {".py", ".md", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".json", ".toml", ".yaml", ".yml", ".sh", ".sql", ".java", ".go", ".rs", ".kt", ".tf", ".rb", ".cs", ".scala", ".gradle"}
LOCKFILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "uv.lock", "poetry.lock", "Cargo.lock", "go.sum"}
AGENTS_DIR = ".agents"  # single source of truth: where the repo's agent config and docs live
ADR_DIR = "adr"

# Dependency keyword -> lock-in category. Substring match on the lowercased name.
CATEGORIES: dict[str, tuple[str, ...]] = {
    "database": ("psycopg", "asyncpg", "postgres", "mysql", "sqlite", "mongo", "cassandra", "dynamodb", "clickhouse", "duckdb", "snowflake", "cockroach", "neo4j", "elasticsearch", "opensearch", "jdbc", "pgx", "sqlx"),
    "orm": ("sqlalchemy", "prisma", "typeorm", "sequelize", "hibernate", "spring-data", "gorm", "diesel", "drizzle", "peewee", "mybatis", "jooq", "knex", "django"),
    "messaging": ("kafka", "pika", "amqp", "rabbitmq", "nats", "pulsar", "sqs", "sns", "celery", "bullmq", "zeromq", "kinesis", "eventbridge", "redpanda"),
    "auth": ("passport", "auth0", "okta", "keycloak", "jwt", "oauth", "authlib", "spring-security", "clerk", "cognito", "next-auth", "casbin"),
    "cache": ("redis", "memcached", "caffeine"),
    "api": ("fastapi", "flask", "express", "nestjs", "spring-boot", "gin-gonic", "fiber", "grpc", "graphql", "trpc", "protobuf", "openapi", "axum", "actix"),
    "workflow-data": ("temporal", "airflow", "prefect", "dagster", "flink", "spark", "dbt", "beam", "luigi"),
    "cloud": ("boto3", "aws-sdk", "@aws", "google-cloud", "azure", "firebase", "pulumi", "cdk"),
}
WORKSPACE_FILES = ("pnpm-workspace.yaml", "lerna.json", "nx.json", "turbo.json", "go.work", "rush.json")
INFRA_PATTERNS = {
    "container": ("Dockerfile*", "docker-compose*.y*ml", "compose*.y*ml"),
    "iac": ("*.tf", "cdk.json", "Pulumi.yaml", "serverless.y*ml", "template.y*ml", "Chart.yaml", "kustomization.y*ml"),
    "ci": (".github/workflows/*.y*ml", ".gitlab-ci.yml", "Jenkinsfile", ".circleci/config.yml", "azure-pipelines.yml", "bitbucket-pipelines.yml"),
    "env": (".env.example", ".env.sample", ".env.template"),
}
ARCH_DIRS = {"aggregates", "projections", "commands", "queries", "events", "event_handlers", "handlers", "consumers", "producers", "adapters", "ports", "usecases", "use_cases", "domain", "migrations", "saga", "sagas", "outbox"}
RATIONALE = re.compile(
    r"\b(instead of|rather than|deliberately|on purpose|intentionally|we (?:chose|decided|opted|picked|avoid)|workaround|trade-?offs?|"
    r"(?:do not|don't|never) (?:use|replace|change|remove)|for compliance|because of|legacy reasons?|by design)\b",
    re.IGNORECASE,
)
COMMENTISH = re.compile(r"^\s*(#|//|/\*|\*|--|<!--|\"\"\"|'''|>|-\s|\*\s)")


def run(cmd: list[str], cwd: Path) -> str | None:
    try:
        return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=30, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return None


def repo_root(start: Path) -> Path:
    top = run(["git", "rev-parse", "--show-toplevel"], start)
    return Path(top.strip()) if top else start


def list_files(root: Path) -> list[Path]:
    """Tracked and untracked-but-not-ignored files, else a filtered walk."""
    out = run(["git", "ls-files", "-co", "--exclude-standard"], root)
    if out is not None:
        paths = [root / f for f in out.splitlines()]
    else:
        paths = [p for p in root.rglob("*") if p.is_file()]
    return sorted(p for p in paths if p.is_file() and not SKIP_DIRS & set(p.relative_to(root).parts))


def rel(root: Path, p: Path) -> str:
    return str(p.relative_to(root))


def _dep_name(spec: str) -> str:
    return re.split(r"[<>=!~\[; ]", spec.strip(), maxsplit=1)[0]


def toml_deps_fallback(text: str, kind: str) -> list[str]:
    """Dependency names from pyproject.toml or Cargo.toml text, without tomllib.

    Reads the dependency arrays and tables by section header: enough for the
    standard layouts, not a full TOML parser.
    """
    sections = re.split(r"^\[([^\]]+)\]\s*$", text, flags=re.MULTILINE)  # [pre, name, body, name, body, ...]
    deps: list[str] = []
    project_name = ""
    for name, body in zip(sections[1::2], sections[2::2]):
        if name == "project":
            if m := re.search(r'^name\s*=\s*"([^"]+)"', body, re.MULTILINE):
                project_name = m.group(1)
            for arr in re.findall(r"^dependencies\s*=\s*\[(.*?)\]", body, re.MULTILINE | re.DOTALL):
                deps += [_dep_name(x) for x in re.findall(r'"([^"]+)"', arr)]
        elif name in ("project.optional-dependencies", "dependency-groups"):
            for arr in re.findall(r"^[\w.-]+\s*=\s*\[(.*?)\]", body, re.MULTILINE | re.DOTALL):
                deps += [_dep_name(x) for x in re.findall(r'"([^"]+)"', arr)]
        elif name in ("tool.poetry.dependencies", "dependencies", "dev-dependencies") or name.endswith(".dependencies"):
            deps += re.findall(r"^([A-Za-z0-9_.-]+)\s*=", body, re.MULTILINE)
    return [d for d in deps if d and d != "python" and not (project_name and d == project_name)]


def dep_names(path: Path) -> list[str]:
    """Dependency names declared in one manifest; [] for an unreadable or unknown one."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
        name = path.name
        if name == "package.json":
            data = json.loads(text)
            return [*data.get("dependencies", {}), *data.get("devDependencies", {})]
        if name in ("pyproject.toml", "Cargo.toml") and tomllib is None:
            return toml_deps_fallback(text, name)
        if name == "pyproject.toml":
            data = tomllib.loads(text)
            deps = [re.split(r"[<>=!~\[; ]", d, maxsplit=1)[0] for d in data.get("project", {}).get("dependencies", [])]
            deps += list(data.get("tool", {}).get("poetry", {}).get("dependencies", {}))
            extras = [*data.get("project", {}).get("optional-dependencies", {}).values(), *data.get("dependency-groups", {}).values()]
            deps += [re.split(r"[<>=!~\[; ]", d, maxsplit=1)[0] for group in extras for d in group if isinstance(d, str)]
            return [d for d in deps if d and not d.startswith(data.get("project", {}).get("name", "\0"))]
        if name == "Cargo.toml":
            data = tomllib.loads(text)
            return [*data.get("dependencies", {}), *data.get("dev-dependencies", {})]
        if name.startswith("requirements") and name.endswith(".txt"):
            return [re.split(r"[<>=!~\[; ]", ln.strip(), maxsplit=1)[0] for ln in text.splitlines() if ln.strip() and not ln.startswith(("#", "-"))]
        if name == "go.mod":
            return re.findall(r"^\s*(?:require\s+)?([\w.\-]+\.[\w.\-/]+)\s+v[\d.]+", text, re.MULTILINE)
        if name == "pom.xml":
            return re.findall(r"<artifactId>([^<]+)</artifactId>", text)
        if name in ("build.gradle", "build.gradle.kts"):
            return re.findall(r"[\"']([\w.\-]+:[\w.\-]+)(?::[\w.\-]+)?[\"']", text)
    except (OSError, ValueError):  # tomllib.TOMLDecodeError is a ValueError
        pass
    return []


MANIFESTS = {"package.json", "pyproject.toml", "Cargo.toml", "go.mod", "pom.xml", "build.gradle", "build.gradle.kts"}


def is_manifest(p: Path) -> bool:
    return p.name in MANIFESTS or (p.name.startswith("requirements") and p.suffix == ".txt")


def layout(root: Path, files: list[Path]) -> dict:
    manifests = [p for p in files if is_manifest(p)]
    nested = [rel(root, p) for p in manifests if len(p.relative_to(root).parts) > 1]
    markers = [n for n in WORKSPACE_FILES if (root / n).is_file()]
    for p in manifests:
        if p.parent == root and p.name == "package.json" and '"workspaces"' in p.read_text(errors="replace"):
            markers.append("package.json workspaces")
        if p.parent == root and p.name == "Cargo.toml" and "[workspace]" in p.read_text(errors="replace"):
            markers.append("Cargo [workspace]")
    return {
        "top_level": sorted(p.name + ("/" if p.is_dir() else "") for p in root.iterdir() if p.name not in SKIP_DIRS and not p.name.startswith(".git")),
        "workspace_markers": markers,
        "manifest_count": len(manifests),
        "nested_manifests": nested[:15],
    }


def dependencies(root: Path, files: list[Path]) -> dict:
    found: dict[str, dict[str, list[str]]] = {}
    other: set[str] = set()
    for p in files:
        if not is_manifest(p) or p.name in LOCKFILES:
            continue
        for dep in dep_names(p):
            low = dep.lower()
            cats = [c for c, keys in CATEGORIES.items() if any(k in low for k in keys)]
            for cat in cats:
                found.setdefault(cat, {}).setdefault(dep, []).append(rel(root, p))
            if not cats:
                other.add(dep)
    result = {cat: {d: sorted(set(ps)) for d, ps in sorted(deps.items())} for cat, deps in sorted(found.items())}
    if other:
        result["other (uncategorised)"] = {d: [] for d in sorted(other)[:40]}
    return result


def infrastructure(root: Path, files: list[Path]) -> dict:
    rels = {p: rel(root, p) for p in files}
    out: dict = {}
    for kind, patterns in INFRA_PATTERNS.items():
        hits = [r for p, r in rels.items() if any(Path(r).match(pat) or p.match(pat) for pat in patterns)]
        if hits:
            out[kind] = hits[:15]
    images = sorted({m for r in out.get("container", []) if "compose" in r for m in re.findall(r"^\s*image:\s*(\S+)", (root / r).read_text(errors="replace"), re.MULTILINE)})
    if images:
        out["compose_images"] = images
    providers = sorted({m for r in out.get("iac", []) if r.endswith(".tf") for m in re.findall(r'^\s*provider\s+"([^"]+)"', (root / r).read_text(errors="replace"), re.MULTILINE)})
    if providers:
        out["terraform_providers"] = providers
    envs = sorted({m for r in out.get("env", []) for m in re.findall(r"^([A-Z][A-Z0-9_]+)=", (root / r).read_text(errors="replace"), re.MULTILINE)})
    if envs:
        out["env_keys"] = envs[:40]
    return out


def architecture_dirs(root: Path, files: list[Path]) -> list[str]:
    dirs = {Path(rel(root, p)).parent for p in files}
    parents = {parent for d in dirs for parent in [d, *d.parents] if str(parent) != "."}
    return sorted(str(d) for d in parents if d.name.lower() in ARCH_DIRS)[:30]


def rationale_comments(root: Path, files: list[Path], limit: int) -> list[dict]:
    hits: list[dict] = []
    for p in files:
        r = rel(root, p)
        if p.suffix not in TEXT_SUFFIXES or p.name in LOCKFILES or r.startswith(f"{AGENTS_DIR}/{ADR_DIR}/"):
            continue
        try:
            if p.stat().st_size > MAX_FILE_BYTES:
                continue
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        prose = p.suffix == ".md"
        for n, line in enumerate(lines, 1):
            if RATIONALE.search(line) and (prose or COMMENTISH.match(line)):
                hits.append({"where": f"{r}:{n}", "text": line.strip()[:140]})
                if len(hits) >= limit:
                    return hits
    return hits


def existing_adrs(root: Path) -> list[dict]:
    out = []
    for d in sorted(root.glob(f"**/{AGENTS_DIR}/{ADR_DIR}")):
        if SKIP_DIRS & set(d.relative_to(root).parts[:-2]):  # the .agents/adr suffix itself is the target
            continue
        for p in sorted(d.glob("*.md")):
            first = next((ln for ln in p.read_text(errors="replace").splitlines() if ln.startswith("# ")), "")
            out.append({"file": rel(root, p), "title": first[2:].strip() or p.stem})
    return out


def scan(root: Path, max_comments: int) -> dict:
    files = list_files(root)
    return {
        "root": str(root),
        "file_count": len(files),
        "layout": layout(root, files),
        "dependencies": dependencies(root, files),
        "infrastructure": infrastructure(root, files),
        "architecture_dirs": architecture_dirs(root, files),
        "sql_files": sum(1 for p in files if p.suffix == ".sql"),
        "rationale_comments": rationale_comments(root, files, max_comments),
        "existing_adrs": existing_adrs(root),
    }


def render(info: dict) -> str:
    lines = [f"# Scan of {info['root']} ({info['file_count']} files)", ""]
    lay = info["layout"]
    lines += ["## Layout", f"top level: {', '.join(lay['top_level'])}", f"manifests: {lay['manifest_count']}"]
    if lay["workspace_markers"]:
        lines.append(f"workspace markers: {', '.join(lay['workspace_markers'])}")
    if lay["nested_manifests"]:
        lines.append(f"nested manifests: {', '.join(lay['nested_manifests'])}")
    lines += ["", "## Dependencies by lock-in category"]
    lines += [f"{cat}: " + ", ".join(f"{d} ({'; '.join(ps)})" if ps else d for d, ps in deps.items()) for cat, deps in info["dependencies"].items()] or ["none matched"]
    lines += ["", "## Infrastructure"]
    lines += [f"{k}: {', '.join(v)}" for k, v in info["infrastructure"].items()] or ["none found"]
    lines += ["", "## Architecture-shaped directories", ", ".join(info["architecture_dirs"]) or "none", f"sql files: {info['sql_files']}"]
    lines += ["", "## Comments carrying a rationale"]
    lines += [f"{c['where']}: {c['text']}" for c in info["rationale_comments"]] or ["none"]
    lines += ["", "## Existing ADRs"]
    lines += [f"{a['file']}: {a['title']}" for a in info["existing_adrs"]] or ["none"]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=None, help="folder to scan (default: git root of the current directory)")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--max-comments", type=int, default=60)
    args = parser.parse_args()
    start = (args.root or Path.cwd()).resolve()
    if not start.is_dir():
        print(f"--root {args.root} is not a directory", file=sys.stderr)
        return 2
    info = scan(start if args.root else repo_root(start), args.max_comments)
    print(json.dumps(info, indent=2) if args.json else render(info))
    return 0


if __name__ == "__main__":
    sys.exit(main())
