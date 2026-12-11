#!/usr/bin/env python3
"""Lint step of the writing-for-agents skill.

Checks the mechanical rules of an agent-facing skill so the model only spends
judgement on what code cannot decide. Errors block; warnings are advice.
Standard library only.

Checks:
  frontmatter   name matches the folder, description present and <= 1024 chars
  invocation    model-invoked descriptions stay short; user-invoked ones are one
                line with no trigger list
  links         every relative markdown link resolves (ERROR)
  orphans       a file no document points at is unreachable
  sprawl        a document over the line budget
  negation      prohibitions to rephrase positively (outside code fences)
  duplication   a sentence repeated across the skill's files
  stale paths   backticked repo paths that no longer exist
  context load  estimated tokens of the always-loaded description

Usage:
    python3 lint_skill.py SKILL_DIR [--json]
    python3 lint_skill.py --all SKILLS_ROOT [--json]    # adds a context-load total

Exit code: 0 no errors, 1 errors, 2 unreadable path.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

MAX_DESCRIPTION = 1024
MAX_MODEL_DESCRIPTION = 400
MAX_LINES = 200
MIN_DUP_WORDS = 8

FENCE = re.compile(r"^\s*```")
LINK = re.compile(r"\[[^\]]*\]\(([^)#\s]+)(?:#[^)]*)?\)")
NEGATION = re.compile(r"\b(don't|do not|never|must not|should not|shouldn't|avoid|cannot|can't)\b", re.IGNORECASE)
BACKTICK = re.compile(r"`([^`\s]+)`")
PATHLIKE = re.compile(r"^[\w.-]+(?:/[\w.-]+)+/?$")
NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def tokens(text: str) -> int:
    """Rough token estimate (4 chars per token)."""
    return (len(text) + 3) // 4


def parse_frontmatter(text: str) -> tuple[dict[str, str], int] | None:
    """Return ({key: value}, body start line index) or None without frontmatter."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    meta: dict[str, str] = {}
    for i, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            return meta, i + 1
        m = re.match(r"^([\w-]+):\s*(.*)$", line)
        if m:
            meta[m.group(1)] = m.group(2).strip().strip("\"'")
    return None


def prose_lines(text: str) -> list[tuple[int, str]]:
    """(1-based line number, line) for lines outside code fences."""
    out, in_fence = [], False
    for n, line in enumerate(text.splitlines(), start=1):
        if FENCE.match(line):
            in_fence = not in_fence
        elif not in_fence:
            out.append((n, line))
    return out


def sentences(text: str) -> list[str]:
    flat = " ".join(line for _, line in prose_lines(text))
    parts = re.split(r"(?<=[.!?:])\s+", flat)
    return [p.strip() for p in parts if len(p.split()) >= MIN_DUP_WORDS]


def lint_skill(skill_dir: Path, repo_root: Path) -> tuple[list[dict], dict]:
    findings: list[dict] = []

    def add(level: str, file: str, line: int, check: str, msg: str) -> None:
        findings.append({"level": level, "file": file, "line": line, "check": check, "message": msg})

    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        add("ERROR", "SKILL.md", 0, "frontmatter", "SKILL.md is missing")
        return findings, {"description_tokens": 0}

    docs = {p: p.read_text(encoding="utf-8") for p in sorted(skill_dir.rglob("*.md"))}
    text = docs[skill_md]
    stats = {"description_tokens": 0}

    fm = parse_frontmatter(text)
    if fm is None:
        add("ERROR", "SKILL.md", 1, "frontmatter", "missing or unterminated frontmatter")
    else:
        meta, _ = fm
        name, desc = meta.get("name", ""), meta.get("description", "")
        if name != skill_dir.name:
            add("ERROR", "SKILL.md", 2, "frontmatter", f"name '{name}' must equal folder '{skill_dir.name}'")
        elif not NAME.match(name):
            add("ERROR", "SKILL.md", 2, "frontmatter", f"name '{name}' must be lowercase letters, digits, hyphens")
        if not desc:
            add("ERROR", "SKILL.md", 3, "frontmatter", "description is missing")
        elif len(desc) > MAX_DESCRIPTION:
            add("ERROR", "SKILL.md", 3, "frontmatter", f"description is {len(desc)} chars (max {MAX_DESCRIPTION})")
        user_invoked = meta.get("disable-model-invocation", "").lower() == "true"
        if user_invoked:
            if re.search(r"\buse when\b", desc, re.IGNORECASE):
                add("WARN", "SKILL.md", 3, "invocation", "user-invoked description should be a one-line summary, not a trigger list")
        else:
            stats["description_tokens"] = tokens(desc)
            if len(desc) > MAX_MODEL_DESCRIPTION:
                add("WARN", "SKILL.md", 3, "invocation", f"always-loaded description is {len(desc)} chars (budget {MAX_MODEL_DESCRIPTION}); collapse synonym triggers")

    linked: set[Path] = set()
    mentioned = " ".join(
        p.read_text(encoding="utf-8", errors="ignore") for p in skill_dir.rglob("*") if p.is_file() and p.suffix in {".md", ".py", ".sh", ".json"}
    )
    for path, body in docs.items():
        rel = str(path.relative_to(skill_dir))
        lines = body.splitlines()
        if len(lines) > MAX_LINES:
            add("WARN", rel, len(lines), "sprawl", f"{len(lines)} lines (budget {MAX_LINES}); disclose reference behind a pointer or split by branch")
        for n, line in prose_lines(body):
            for target in LINK.findall(line):
                if re.match(r"^[a-z]+:", target):
                    continue
                resolved = (path.parent / target).resolve()
                linked.add(resolved)
                if not resolved.exists():
                    add("ERROR", rel, n, "links", f"broken link: {target}")
            if NEGATION.search(line):
                add("WARN", rel, n, "negation", f"'{NEGATION.search(line).group(1)}': state the target behaviour instead, or keep only as a hard guardrail paired with it")
            for token in BACKTICK.findall(line):
                if PATHLIKE.match(token) and not token.startswith(("http", "~", "/")):
                    candidates = [path.parent / token, skill_dir / token, repo_root / token]
                    if not any(c.exists() for c in candidates):
                        add("WARN", rel, n, "stale paths", f"`{token}` not found")

    for path in docs:
        if path != skill_md and path.resolve() not in linked and path.name not in mentioned:
            add("WARN", str(path.relative_to(skill_dir)), 0, "orphans", "no document points at this file")
    for path in sorted(skill_dir.iterdir()):
        if path.is_file() and path.suffix != ".md" and path.name not in mentioned:
            add("WARN", path.name, 0, "orphans", "no document points at this file")

    seen: dict[str, str] = {}
    for path, body in docs.items():
        rel = str(path.relative_to(skill_dir))
        for sent in sentences(body):
            key = re.sub(r"\W+", " ", sent.lower()).strip()
            if key in seen:
                add("WARN", rel, 0, "duplication", f"repeats a sentence from {seen[key]}: \"{sent[:60]}...\"")
            else:
                seen[key] = rel
    return findings, stats


def find_repo_root(start: Path) -> Path:
    for parent in [start, *start.parents]:
        if (parent / ".git").exists():
            return parent
    return start


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("path", help="skill folder, or skills root with --all")
    parser.add_argument("--all", action="store_true", help="lint every skill under the root and total the context load")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"not a directory: {root}", file=sys.stderr)
        return 2
    repo = find_repo_root(root)
    dirs = sorted(d for d in root.iterdir() if (d / "SKILL.md").is_file()) if args.all else [root]

    results: dict[str, list[dict]] = defaultdict(list)
    load = 0
    for d in dirs:
        findings, stats = lint_skill(d, repo)
        results[d.name] = findings
        load += stats["description_tokens"]

    if args.json:
        print(json.dumps({"findings": results, "always_loaded_description_tokens": load}, indent=2))
    else:
        for name, findings in results.items():
            for f in findings:
                print(f"{f['level']:5} {name}/{f['file']}:{f['line']} [{f['check']}] {f['message']}")
        if args.all:
            print(f"context load: ~{load} tokens of always-loaded descriptions across {len(dirs)} skills")
    errors = sum(f["level"] == "ERROR" for fs in results.values() for f in fs)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
