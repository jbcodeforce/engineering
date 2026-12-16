#!/usr/bin/env python3
"""Preflight step of the to-spec skill.

Read-only. Gathers what the skill needs before writing a spec: the issue
tracker and triage label mapping (from .agents/), the glossary terms, the
ADRs, and open issues that look like duplicates of the spec's subject.
Standard library only.

Usage:
    python3 preflight.py [--root PATH] [--title WORDS] [--json]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

AGENTS_DIR = ".agents"  # single source of truth: where the repo's agent config and docs live
TRACKER_DOC = "issue-tracker.md"
LABELS_DOC = "triage-labels.md"
ADR_DIR = "adr"
ROLES = ["needs-triage", "needs-info", "ready-for-agent", "ready-for-human", "wontfix"]
LABEL_ROW = re.compile(r"^\|\s*`([^`]+)`\s*\|\s*`([^`]+)`\s*\|")
TRACKER_HEADING = re.compile(r"^#\s+Issue tracker:\s*(.+?)\s*$", re.MULTILINE)
GLOSSARY_TERM = re.compile(r"^\*\*([^*]+)\*\*", re.MULTILINE)
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".scratch", ".agents"}


def run(cmd: list[str], cwd: Path) -> str | None:
    """Run a command and return stdout, or None if it is missing, fails or times out."""
    try:
        out = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=20, check=True)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout


def repo_root(start: Path) -> Path:
    """Git toplevel of `start`, else `start` itself."""
    top = run(["git", "rev-parse", "--show-toplevel"], start)
    return Path(top.strip()) if top else start


def tracker_kind(root: Path) -> str | None:
    """Tracker named in .agents/issue-tracker.md: github, gitlab, local, other.

    Returns None when the file is missing or has no `# Issue tracker: ...`
    heading, which means /setup-skills has not been run.
    """
    f = root / AGENTS_DIR / TRACKER_DOC
    if not f.is_file():
        return None
    m = TRACKER_HEADING.search(f.read_text(errors="replace"))
    if not m:
        return None
    name = m.group(1).lower()
    for key in ("github", "gitlab", "local"):
        if key in name:
            return key
    return "other"


def label_map(root: Path) -> dict[str, str]:
    """Map each canonical triage role to this repo's label string.

    Reads the table in .agents/triage-labels.md. Roles missing from the
    file map to themselves, so a repo that never customised labels still works.
    """
    mapping = {r: r for r in ROLES}
    f = root / AGENTS_DIR / LABELS_DOC
    if f.is_file():
        for line in f.read_text(errors="replace").splitlines():
            m = LABEL_ROW.match(line.strip())
            if m and m.group(1) in mapping:
                mapping[m.group(1)] = m.group(2)
    return mapping


MAP_LINK = re.compile(r"\[[^\]]+\]\(([^)]+GLOSSARY\.md)\)")


def context_dirs(root: Path) -> list[Path]:
    """Directories of the contexts: the root, src/*, and every glossary DOMAIN_MAP.md links to."""
    dirs = [root, *sorted(p for p in root.glob("src/*") if p.is_dir())]
    domain_map = root / "DOMAIN_MAP.md"
    if domain_map.is_file():
        for link in MAP_LINK.findall(domain_map.read_text(errors="replace")):
            dirs.append((root / link).resolve().parent)
    seen: list[Path] = []
    for d in dirs:
        d = d.resolve()
        if d not in seen and d.is_dir():
            seen.append(d)
    return seen


def glossary(root: Path) -> dict:
    """Locate glossary files (root, src/*, and the contexts in DOMAIN_MAP.md) and list their terms (bold lines)."""
    files = [d / "GLOSSARY.md" for d in context_dirs(root) if (d / "GLOSSARY.md").is_file()]
    terms: list[str] = []
    for p in files:
        terms += GLOSSARY_TERM.findall(p.read_text(errors="replace"))
    return {
        "files": [str(p.relative_to(root.resolve())) for p in files],
        "map": (root / "DOMAIN_MAP.md").is_file(),
        "terms": terms,
    }


def adrs(root: Path) -> list[str]:
    """Relative paths of ADR files under .agents/adr of the root and of every context."""
    found = {p for d in context_dirs(root) for p in d.glob(f"{AGENTS_DIR}/{ADR_DIR}/*.md")}
    return sorted(str(p.relative_to(root.resolve())) for p in found)


def similar_issues(root: Path, kind: str | None, title: str) -> list[str]:
    """Open issues or local specs whose title shares a word (>3 chars) with `title`.

    A duplicate check, not a search engine: the agent decides what counts.
    """
    words = {w for w in re.findall(r"[a-z0-9]+", title.lower()) if len(w) > 3}
    if not words:
        return []
    candidates: list[str] = []
    if kind == "github":
        out = run(["gh", "issue", "list", "--state", "open", "--limit", "200", "--json", "number,title"], root)
        if out:
            candidates = [f"#{i['number']} {i['title']}" for i in json.loads(out)]
    elif kind == "local":
        candidates = sorted(str(p.parent.relative_to(root)) for p in (root / ".scratch").glob("*/spec.md"))
    return [c for c in candidates if words & set(re.findall(r"[a-z0-9]+", c.lower()))]


def preflight(root: Path, title: str) -> dict:
    """Collect everything the to-spec skill needs before it writes."""
    kind = tracker_kind(root)
    labels = label_map(root)
    return {
        "root": str(root),
        "tracker": kind,
        "setup_needed": kind is None,
        "labels": labels,
        "glossary": glossary(root),
        "adrs": adrs(root),
        "similar_open_issues": similar_issues(root, kind, title),
    }


def render(f: dict) -> str:
    """Render the findings as a short markdown report."""
    L = [f"# Preflight for {f['root']}", ""]
    if f["setup_needed"]:
        L.append("- **Tracker**: not configured. Tell the user to run `/setup-skills`, then stop.")
    else:
        L.append(f"- **Tracker**: {f['tracker']}")
    L.append(f"- **ready-for-agent label**: `{f['labels']['ready-for-agent']}`; "
             f"**needs-info label**: `{f['labels']['needs-info']}`")
    g = f["glossary"]
    L.append(f"- **Glossary**: {g['files'] or 'none'}; terms: {g['terms'] or 'none'}")
    L.append(f"- **ADRs**: {f['adrs'] or 'none'}")
    sim = f["similar_open_issues"]
    L.append("- **Possible duplicates**: " + ("; ".join(sim) if sim else "none"))
    return "\n".join(L)


def main() -> int:
    """CLI entry point: print markdown, or JSON with --json. Exit 2 on a bad root."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, help="repo root (default: git toplevel of cwd)")
    ap.add_argument("--title", default="", help="words describing the spec, for the duplicate check")
    ap.add_argument("--json", action="store_true", help="emit JSON instead of markdown")
    args = ap.parse_args()

    root = (args.root or repo_root(Path.cwd())).resolve()
    if not root.is_dir():
        print(f"error: not a directory: {root}", file=sys.stderr)
        return 2
    findings = preflight(root, args.title)
    print(json.dumps(findings, indent=2) if args.json else render(findings))
    return 0


if __name__ == "__main__":
    sys.exit(main())
