#!/usr/bin/env python3
"""Explore step of the setup-skills skill.

Inspects a repo (read-only) and prints the findings plus the recommended
answer for each section of step 2 (A: issue tracker, B: triage labels,
C: domain docs). Standard library only.

Usage:
    python3 explore.py [--root PATH] [--json]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

REMOTE_LINE = re.compile(r"^(?P<name>\S+)\s+(?P<url>\S+)\s+\((?P<kind>fetch|push)\)$")
CONFIG_REMOTE = re.compile(r'^\s*\[remote\s+"(?P<name>[^"]+)"\]\s*$')
CONFIG_URL = re.compile(r"^\s*url\s*=\s*(?P<url>\S+)\s*$")
CONFIG_SECTION = re.compile(r"^\s*\[")
REMOTE_URL = re.compile(
    r"^(?:(?:https?|ssh|git)://)?(?:[^@/\s]+@)?(?P<host>[^/:\s]+)(?::\d+)?[/:](?P<path>.+?)(?:\.git)?/?$"
)
AGENT_SKILLS_HEADING = re.compile(r"^##\s+Agent skills\s*$", re.MULTILINE)
LEGACY_NAME = re.compile(r"\bCONTEXT(-MAP)?\.md\b")
MAP_LINK = re.compile(r"\]\((?P<target>[^)\s]+GLOSSARY\.md)\)|`(?P<code>[^`\s]*GLOSSARY\.md)`")

LEGACY_RENAMES = {"CONTEXT.md": "GLOSSARY.md", "CONTEXT-MAP.md": "GLOSSARY-MAP.md"}
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".scratch"}


def run_git(root: Path, *args: str) -> str | None:
    try:
        out = subprocess.run(
            ["git", *args], cwd=root, capture_output=True, text=True, timeout=10, check=True
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout


def classify_host(host: str) -> str:
    h = host.lower()
    if "github" in h:
        return "github"
    if "gitlab" in h:
        return "gitlab"
    return "other"


def parse_remote(name: str, url: str) -> dict:
    m = REMOTE_URL.match(url)
    host = m.group("host") if m else ""
    return {
        "name": name,
        "url": url,
        "host": host,
        "path": m.group("path") if m else "",
        "kind": classify_host(host),
    }


def git_remotes(root: Path) -> list[dict]:
    """Remotes from `git remote -v`, falling back to parsing .git/config."""
    remotes: dict[tuple[str, str], dict] = {}
    out = run_git(root, "remote", "-v")
    if out:
        for line in out.splitlines():
            m = REMOTE_LINE.match(line.strip())
            if m:
                remotes[(m["name"], m["url"])] = parse_remote(m["name"], m["url"])
    if not remotes:
        cfg = root / ".git" / "config"
        if cfg.is_file():
            current = None
            for line in cfg.read_text(errors="replace").splitlines():
                if (m := CONFIG_REMOTE.match(line)):
                    current = m["name"]
                elif CONFIG_SECTION.match(line):
                    current = None
                elif current and (m := CONFIG_URL.match(line)):
                    remotes[(current, m["url"])] = parse_remote(current, m["url"])
    return list(remotes.values())


def find_dirs(root: Path, pattern: str) -> list[str]:
    return sorted(
        str(p.relative_to(root))
        for p in root.glob(pattern)
        if p.is_dir() and not (set(p.relative_to(root).parts) & SKIP_DIRS)
    )


def find_files(root: Path, name: str) -> list[str]:
    return sorted(
        str(p.relative_to(root))
        for p in root.rglob(name)
        if p.is_file() and not (set(p.relative_to(root).parts) & SKIP_DIRS)
    )


def triage_installed(root: Path, skill_dir: Path) -> dict:
    candidates = [
        skill_dir.parent / "triage",
        root / ".agents" / "skills" / "triage",
        root / ".claude" / "skills" / "triage",
        root / ".bob" / "skills" / "triage",
        Path.home() / ".agents" / "skills" / "triage",
        Path.home() / ".claude" / "skills" / "triage",
        Path.home() / ".bob" / "skills" / "triage",
    ]
    for c in candidates:
        if (c / "SKILL.md").is_file():
            return {"installed": True, "location": str(c)}
    return {"installed": False, "location": None}


def bounded_contexts(root: Path, glossary_map_present: bool) -> list[str]:
    """Heuristic: per-context glossaries (non-root), map entries, src/*/docs/adr."""
    contexts: set[str] = set()
    for name in ("GLOSSARY.md", "CONTEXT.md"):
        for f in find_files(root, name):
            parent = str(Path(f).parent)
            if parent != ".":
                contexts.add(parent)
    contexts.update(str(Path(d).parent.parent) for d in find_dirs(root, "src/*/docs/adr"))
    if glossary_map_present:
        for fname in ("GLOSSARY-MAP.md", "CONTEXT-MAP.md"):
            f = root / fname
            if f.is_file():
                for m in MAP_LINK.finditer(f.read_text(errors="replace")):
                    target = m["target"] or m["code"]
                    parent = str(Path(target.lstrip("./")).parent)
                    if parent != ".":
                        contexts.add(parent)
    return sorted(contexts)


def explore(root: Path, skill_dir: Path) -> dict:
    remotes = git_remotes(root)

    agent_files = {}
    for name in ("AGENTS.md", "CLAUDE.md"):
        f = root / name
        agent_files[name] = {
            "exists": f.is_file(),
            "has_agent_skills_section": bool(
                f.is_file() and AGENT_SKILLS_HEADING.search(f.read_text(errors="replace"))
            ),
        }

    domain_files = {n: (root / n).is_file() for n in ("GLOSSARY.md", "GLOSSARY-MAP.md", *LEGACY_RENAMES)}
    legacy = [
        {"from": old, "to": new, "git_mv": f"git mv {old} {new}"}
        for old, new in LEGACY_RENAMES.items()
        if domain_files[old] and not domain_files[new]
    ]
    domain_doc = root / "docs" / "agents" / "domain.md"
    legacy_refs_in_domain_doc = (
        sorted({m.group(0) for m in LEGACY_NAME.finditer(domain_doc.read_text(errors="replace"))})
        if domain_doc.is_file()
        else []
    )

    agents_dir = root / "docs" / "agents"
    prior_output = sorted(p.name for p in agents_dir.glob("*.md")) if agents_dir.is_dir() else []

    adr_dirs = find_dirs(root, "docs/adr") + find_dirs(root, "src/*/docs/adr")
    scratch = (root / ".scratch").is_dir()
    triage = triage_installed(root, skill_dir)
    contexts = bounded_contexts(root, domain_files["GLOSSARY-MAP.md"] or domain_files["CONTEXT-MAP.md"])

    return {
        "root": str(root),
        "remotes": remotes,
        "agent_files": agent_files,
        "domain_files": domain_files,
        "legacy_domain_files": legacy,
        "legacy_refs_in_docs_agents_domain": legacy_refs_in_domain_doc,
        "adr_dirs": adr_dirs,
        "docs_agents_existing": prior_output,
        "scratch_dir": scratch,
        "triage_skill": triage,
        "bounded_contexts": contexts,
        "recommendations": recommend(remotes, scratch, triage, contexts, agent_files),
    }


def recommend(remotes, scratch, triage, contexts, agent_files) -> dict:
    # Section A
    kinds = [r["kind"] for r in remotes]
    if "github" in kinds:
        r = next(r for r in remotes if r["kind"] == "github")
        a = {"answer": "GitHub", "reason": f"remote '{r['name']}' -> {r['host']}/{r['path']}; uses `gh`",
             "needs_remote_setup": False}
    elif "gitlab" in kinds:
        r = next(r for r in remotes if r["kind"] == "gitlab")
        a = {"answer": "GitLab", "reason": f"remote '{r['name']}' -> {r['host']}/{r['path']}; uses `glab`",
             "needs_remote_setup": False}
    elif scratch:
        a = {"answer": "Local markdown", "reason": "no GitHub/GitLab remote and `.scratch/` already exists",
             "needs_remote_setup": False}
    else:
        a = {"answer": "Local markdown (or ask: GitHub / GitLab / Other)",
             "reason": "no GitHub/GitLab remote found" + (f"; other remotes: {[r['url'] for r in remotes]}" if remotes else "; no remotes at all"),
             "needs_remote_setup": False}
    a["skip"] = False

    # Section B
    b = (
        {"skip": False, "answer": "yes (keep default labels)",
         "labels": ["needs-triage", "needs-info", "ready-for-agent", "ready-for-human", "wontfix"]}
        if triage["installed"]
        else {"skip": True, "reason": "`triage` skill not installed; omit Triage labels block and docs/agents/triage-labels.md"}
    )

    # Section C
    if len(contexts) > 1:
        c = {"skip": False, "answer": "multi-context (confirm with user)", "contexts": contexts}
    else:
        c = {"skip": True, "answer": "single-context", "reason": "one bounded context; write without asking"}

    # File to edit (step 4)
    if agent_files["CLAUDE.md"]["exists"]:
        target = "CLAUDE.md"
    elif agent_files["AGENTS.md"]["exists"]:
        target = "AGENTS.md"
    else:
        target = None
    edit = {
        "file": target or "ask the user: create CLAUDE.md or AGENTS.md",
        "update_in_place": bool(target and agent_files[target]["has_agent_skills_section"]),
    }
    return {"A_issue_tracker": a, "B_triage_labels": b, "C_domain_docs": c, "agent_skills_block": edit}


def yn(v: bool) -> str:
    return "yes" if v else "no"


def render(f: dict) -> str:
    L: list[str] = [f"# Explore findings for {f['root']}", "", "## Present / missing"]
    if f["remotes"]:
        for r in f["remotes"]:
            L.append(f"- remote `{r['name']}`: {r['url']} ({r['kind']})")
    else:
        L.append("- git remotes: none")
    for n, v in f["agent_files"].items():
        L.append(f"- `{n}`: {yn(v['exists'])}; `## Agent skills` section: {yn(v['has_agent_skills_section'])}")
    for n, v in f["domain_files"].items():
        L.append(f"- `{n}`: {yn(v)}")
    for item in f["legacy_domain_files"]:
        L.append(f"  - legacy file: offer `{item['git_mv']}`")
    if f["legacy_refs_in_docs_agents_domain"]:
        L.append(f"  - rewrite {f['legacy_refs_in_docs_agents_domain']} in `docs/agents/domain.md`")
    L.append(f"- ADR dirs: {f['adr_dirs'] or 'none'}")
    L.append(f"- `docs/agents/` existing output: {f['docs_agents_existing'] or 'none'}")
    L.append(f"- `.scratch/`: {yn(f['scratch_dir'])}")
    t = f["triage_skill"]
    L.append(f"- `triage` skill installed: {yn(t['installed'])}" + (f" ({t['location']})" if t["location"] else ""))
    L.append(f"- bounded contexts: {f['bounded_contexts'] or '1 (single, repo root)'}")

    rec = f["recommendations"]
    L += ["", "## Recommendations for step 2"]
    a = rec["A_issue_tracker"]
    L.append(f"- **Section A: Issue tracker** -> {a['answer']} ({a['reason']})")
    b = rec["B_triage_labels"]
    L.append(
        "- **Section B: Triage labels** -> SKIP (" + b["reason"] + ")"
        if b["skip"]
        else f"- **Section B: Triage labels** -> {b['answer']}: {', '.join(b['labels'])}"
    )
    c = rec["C_domain_docs"]
    L.append(
        f"- **Section C: Domain docs** -> {c['answer']}"
        + (f" ({c['reason']})" if c["skip"] else f": {', '.join(c['contexts'])}")
    )
    e = rec["agent_skills_block"]
    if e["file"].startswith("ask"):
        L.append(f"- **`## Agent skills` block** -> {e['file']}")
    else:
        verb = "update in place in" if e["update_in_place"] else "add to"
        L.append(f"- **`## Agent skills` block** -> {verb} {e['file']}")
    return "\n".join(L)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, help="repo root (default: git toplevel of cwd, else cwd)")
    ap.add_argument("--json", action="store_true", help="emit JSON instead of markdown")
    args = ap.parse_args()

    root = args.root
    if root is None:
        top = run_git(Path.cwd(), "rev-parse", "--show-toplevel")
        root = Path(top.strip()) if top else Path.cwd()
    root = root.resolve()
    if not root.is_dir():
        print(f"error: not a directory: {root}", file=sys.stderr)
        return 2

    findings = explore(root, Path(__file__).resolve().parent)
    print(json.dumps(findings, indent=2) if args.json else render(findings))
    return 0


if __name__ == "__main__":
    sys.exit(main())
