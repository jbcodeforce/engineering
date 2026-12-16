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
LEGACY_NAME = re.compile(r"\b(?:CONTEXT(?:-MAP)?|GLOSSARY-MAP)\.md\b")
MAP_LINK = re.compile(r"\]\((?P<target>[^)\s]+GLOSSARY\.md)\)|`(?P<code>[^`\s]*GLOSSARY\.md)`")

LEGACY_RENAMES = {"CONTEXT.md": "GLOSSARY.md", "CONTEXT-MAP.md": "DOMAIN_MAP.md", "GLOSSARY-MAP.md": "DOMAIN_MAP.md"}
AGENTS_DIR = ".agents"  # single source of truth: where the repo's agent config and docs live
ADR_DIR = "adr"
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".scratch", ".agents"}


def run_git(root: Path, *args: str) -> str | None:
    """Run a git command in `root` and return its stdout.

    Returns None instead of raising when git is missing, times out or exits
    non-zero (e.g. not a repo), so callers can fall back to other sources.
    """
    try:
        out = subprocess.run(
            ["git", *args], cwd=root, capture_output=True, text=True, timeout=10, check=True
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout


def classify_host(host: str) -> str:
    """Map a remote host name to the issue tracker it implies: github, gitlab or other.

    Substring match, so self-hosted instances (e.g. github.example.com) count too.
    """
    h = host.lower()
    if "github" in h:
        return "github"
    if "gitlab" in h:
        return "gitlab"
    return "other"


def parse_remote(name: str, url: str) -> dict:
    """Normalise a git remote into {name, url, host, path, kind}.

    Handles https, ssh:// and scp-style (git@host:owner/repo) URLs. The `kind`
    drives the issue-tracker recommendation; an unparsable URL yields empty
    host/path and kind "other".
    """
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
    """List the repo's git remotes, de-duplicated by (name, url).

    Prefers `git remote -v`; falls back to reading .git/config directly when git
    is unavailable or reports nothing, so exploration still works read-only.
    """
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
    """Return directories under `root` matching a glob, as sorted relative paths.

    Anything inside SKIP_DIRS (.git, node_modules, .venv, ...) is ignored so
    vendored or generated trees are not mistaken for repo content.
    """
    return sorted(
        str(p.relative_to(root))
        for p in root.glob(pattern)
        if p.is_dir() and not (set(p.relative_to(root).parts) & SKIP_DIRS)
    )


def find_files(root: Path, name: str) -> list[str]:
    """Return files named `name` anywhere under `root`, as sorted relative paths.

    Same SKIP_DIRS filtering as `find_dirs`.
    """
    return sorted(
        str(p.relative_to(root))
        for p in root.rglob(name)
        if p.is_file() and not (set(p.relative_to(root).parts) & SKIP_DIRS)
    )


def find_adr_dirs(root: Path) -> list[str]:
    """Directories holding ADRs, as sorted relative paths: every context-level
    `<dir>/.agents/adr` plus the legacy `src/*/docs/adr` layout.

    SKIP_DIRS is checked on the parent directories only, so the target suffix
    itself never cancels the search.
    """
    found: set[str] = set()
    for pattern in (f"**/{AGENTS_DIR}/{ADR_DIR}", "src/*/docs/adr"):
        for p in root.glob(pattern):
            if not p.is_dir():
                continue
            rel = p.relative_to(root)
            if not set(rel.parts[:-2]) & SKIP_DIRS:
                found.add(str(rel))
    return sorted(found)


def triage_installed(root: Path, skill_dir: Path) -> dict:
    """Detect whether the `triage` skill is installed (informational: the labels are written either way).

    Checks sibling skills, the repo's .agents/.claude/.bob skill folders, then the
    same folders in the home directory.
    Returns {"installed": bool, "location": str | None}.
    """
    candidates = [
        skill_dir.parent / "triage",
        root / AGENTS_DIR / "skills" / "triage",
        root / ".claude" / "skills" / "triage",
        root / ".bob" / "skills" / "triage",
        Path.home() / AGENTS_DIR / "skills" / "triage",
        Path.home() / ".claude" / "skills" / "triage",
        Path.home() / ".bob" / "skills" / "triage",
    ]
    for c in candidates:
        if (c / "SKILL.md").is_file():
            return {"installed": True, "location": str(c)}
    return {"installed": False, "location": None}


def bounded_contexts(root: Path, glossary_map_present: bool) -> list[str]:
    """Guess the repo's bounded contexts (DDD sense) from on-disk conventions.

    Signals: GLOSSARY.md/CONTEXT.md files below the root, ADR directories
    (`<dir>/.agents/adr`, and the legacy `src/*/docs/adr`), and links in
    DOMAIN_MAP.md and its legacy names. Returns sorted relative directories; more
    than one means the multi-context layout is worth offering. A heuristic only:
    the setup skill tells the user to verify it.
    """
    contexts: set[str] = set()
    for name in ("GLOSSARY.md", "CONTEXT.md"):
        for f in find_files(root, name):
            parent = str(Path(f).parent)
            if parent != ".":
                contexts.add(parent)
    for d in find_adr_dirs(root):
        parent = str(Path(d).parent.parent)
        if parent != ".":
            contexts.add(parent)
    if glossary_map_present:
        for fname in ("DOMAIN_MAP.md", "GLOSSARY-MAP.md", "CONTEXT-MAP.md"):
            f = root / fname
            if f.is_file():
                for m in MAP_LINK.finditer(f.read_text(errors="replace")):
                    target = m["target"] or m["code"]
                    parent = str(Path(target.lstrip("./")).parent)
                    if parent != ".":
                        contexts.add(parent)
    return sorted(contexts)


def explore(root: Path, skill_dir: Path) -> dict:
    """Inspect the repo (read-only) and gather everything step 2 of setup needs.

    Collects remotes, AGENTS.md/CLAUDE.md state, domain files (including legacy
    CONTEXT*.md names to rename), ADR dirs, prior .agents output, the
    .scratch/ marker, triage-skill availability and bounded contexts, then adds
    a recommended answer per section via `recommend`. Returns a JSON-serialisable dict.
    """
    remotes = git_remotes(root)

    agent_files = {}
    for name in ("AGENTS.md", "CLAUDE.md"):
        f = root / name
        agent_files[name] = {
            "exists": f.is_file(),
            "references_agents_md": bool(
                name == "CLAUDE.md" and f.is_file() and "AGENTS.md" in f.read_text(errors="replace")
            ),
            "has_agent_skills_section": bool(
                f.is_file() and AGENT_SKILLS_HEADING.search(f.read_text(errors="replace"))
            ),
        }

    domain_files = {n: (root / n).is_file() for n in ("GLOSSARY.md", "DOMAIN_MAP.md", *LEGACY_RENAMES)}
    legacy = [
        {"from": old, "to": new, "git_mv": f"git mv {old} {new}"}
        for old, new in LEGACY_RENAMES.items()
        if domain_files[old] and not domain_files[new]
    ]
    domain_doc = root / AGENTS_DIR / "domain.md"
    legacy_refs_in_domain_doc = (
        sorted({m.group(0) for m in LEGACY_NAME.finditer(domain_doc.read_text(errors="replace"))})
        if domain_doc.is_file()
        else []
    )

    agents_dir = root / AGENTS_DIR
    prior_output = sorted(p.name for p in agents_dir.glob("*.md")) if agents_dir.is_dir() else []

    adr_dirs = find_adr_dirs(root)
    scratch = (root / ".scratch").is_dir()
    triage = triage_installed(root, skill_dir)
    contexts = bounded_contexts(root, any(domain_files[n] for n in ("DOMAIN_MAP.md", "GLOSSARY-MAP.md", "CONTEXT-MAP.md")))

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
        "recommendations": recommend(remotes, scratch, contexts, agent_files),
    }


def recommend(remotes, scratch, contexts, agent_files) -> dict:
    """Turn the findings into a default answer for each question the setup asks.

    A: issue tracker (GitHub, then GitLab remote, then local markdown if
       .scratch/ exists, else ask).
    B: triage labels (always on: to-spec, to-tickets and code-review read the mapping).
    C: domain docs layout (single-context unless several contexts were found).
    Also picks the file for the `## Agent skills` block: AGENTS.md, then
    CLAUDE.md, else ask the user. Never creates one when the other exists.
    When both exist, CLAUDE.md is expected to reference AGENTS.md; a warning
    is added when it does not.
    """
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
    b = {"skip": False, "answer": "yes (keep default labels)",
         "labels": ["needs-triage", "needs-info", "ready-for-agent", "ready-for-human", "wontfix"]}

    # Section C
    if len(contexts) > 1:
        c = {"skip": False, "answer": "multi-context (confirm with user)", "contexts": contexts}
    else:
        c = {"skip": True, "answer": "single-context", "reason": "one bounded context; write without asking"}

    # File to edit (step 4)
    if agent_files["AGENTS.md"]["exists"]:
        target = "AGENTS.md"
    elif agent_files["CLAUDE.md"]["exists"]:
        target = "CLAUDE.md"
    else:
        target = None
    edit = {
        "file": target or "ask the user: create CLAUDE.md or AGENTS.md",
        "update_in_place": bool(target and agent_files[target]["has_agent_skills_section"]),
    }
    if agent_files["AGENTS.md"]["exists"] and agent_files["CLAUDE.md"]["exists"] and not agent_files["CLAUDE.md"]["references_agents_md"]:
        edit["warning"] = "CLAUDE.md does not reference AGENTS.md; it should (e.g. a line `@AGENTS.md`) so Claude Code loads the Agent skills block"
    return {"A_issue_tracker": a, "B_triage_labels": b, "C_domain_docs": c, "agent_skills_block": edit}


def yn(v: bool) -> str:
    """Format a boolean as "yes"/"no" for the markdown report."""
    return "yes" if v else "no"


def render(f: dict) -> str:
    """Render the findings from `explore` as a markdown report.

    Two parts: what is present or missing in the repo, then the recommendations
    for each setup section, phrased so the agent can present them to the user.
    """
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
        L.append(f"  - rewrite {f['legacy_refs_in_docs_agents_domain']} in `{AGENTS_DIR}/domain.md`")
    L.append(f"- ADR dirs: {f['adr_dirs'] or 'none'}")
    L.append(f"- `{AGENTS_DIR}/` existing output: {f['docs_agents_existing'] or 'none'}")
    L.append(f"- `.scratch/`: {yn(f['scratch_dir'])}")
    t = f["triage_skill"]
    L.append(f"- `triage` skill installed: {yn(t['installed'])}" + (f" ({t['location']})" if t["location"] else " (labels are written anyway; `/triage` is unavailable)"))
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
    if e.get("warning"):
        L.append(f"- **WARNING**: {e['warning']}")
    return "\n".join(L)


def main() -> int:
    """CLI entry point: resolve the repo root, explore it and print the result.

    Root is --root, else the git toplevel of the current directory, else the
    current directory. Prints markdown, or JSON with --json. Returns exit code
    2 if the root is not a directory, 0 otherwise.
    """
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
