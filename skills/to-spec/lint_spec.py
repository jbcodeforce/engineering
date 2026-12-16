#!/usr/bin/env python3
"""Lint step of the to-spec skill.

Checks a spec file against the template before it is published: required
sections in order, user story format and count, no file paths or code in the
decisions, an Assumptions subsection, and open questions. Errors block
publishing; warnings are advice. Standard library only.

Usage:
    python3 lint_spec.py SPEC.md [--json]

Exit code: 0 no errors, 1 errors, 2 unreadable file.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SECTIONS = [
    "Problem Statement",
    "Solution",
    "User Stories",
    "Implementation Decisions",
    "Testing Decisions",
    "Out of Scope",
    "Further Notes",
]
MAX_STORIES = 25
MIN_STORIES = 3
AGENTS_DIR = ".agents"  # single source of truth: where the repo's agent config and docs live

H2 = re.compile(r"^##\s+(.+?)\s*$")
HEADING = re.compile(r"^#{3,}\s+(.+?)\s*$")
FENCE = re.compile(r"^\s*```")
NUMBERED = re.compile(r"^\d+\.\s")
STORY = re.compile(r"^\d+\.\s+As (?:an?|the)\s+.+?,\s+I want\s+.+?,\s+so that\s+.+", re.IGNORECASE)
FILE_NAME = re.compile(r"\b[\w./-]+\.(?:py|tsx?|jsx?|json|toml|ya?ml|sh|md|txt|cfg)\b")
DIR_PATH = re.compile(rf"(?<![\w/])\.?(?:src|docs|tests?|scripts|{re.escape(AGENTS_DIR)}|\.scratch)/[\w./-]*")
CAPS_DOC = re.compile(r"^[A-Z][A-Z0-9_-]*\.md$")
NONE_ANSWER = re.compile(r"^(none|n/?a|no)\b", re.IGNORECASE)


def split_sections(text: str) -> tuple[dict[str, list[str]], list[str]]:
    """Split the spec into {section title: body lines} and the ordered titles.

    Only `## ` headings outside code fences start a section.
    """
    sections: dict[str, list[str]] = {}
    order: list[str] = []
    current: str | None = None
    in_fence = False
    for line in text.splitlines():
        if FENCE.match(line):
            in_fence = not in_fence
        m = None if in_fence else H2.match(line)
        if m:
            current = m.group(1)
            order.append(current)
            sections[current] = []
        elif current is not None:
            sections[current].append(line)
    return sections, order


def strip_fences(lines: list[str]) -> list[str]:
    """Drop fenced code blocks (fences included) from a list of lines."""
    out, in_fence = [], False
    for line in lines:
        if FENCE.match(line):
            in_fence = not in_fence
        elif not in_fence:
            out.append(line)
    return out


def subsection(lines: list[str], title: str) -> list[str] | None:
    """Body lines of the `###` (or deeper) heading called `title`, or None if absent."""
    body: list[str] | None = None
    for line in lines:
        m = HEADING.match(line)
        if m:
            if body is not None:
                break
            if m.group(1).lower() == title.lower():
                body = []
        elif body is not None:
            body.append(line)
    return body


def paths_in(lines: list[str]) -> list[str]:
    """File names and repo paths mentioned outside code fences.

    Well-known root documents (AGENTS.md, GLOSSARY.md, ...) are exempt: they
    are concepts of the repo, not paths that go stale.
    """
    found: list[str] = []
    for line in strip_fences(lines):
        line = line.replace("`", "")
        for m in FILE_NAME.findall(line) + DIR_PATH.findall(line):
            m = m.rstrip(".,;:")
            if not CAPS_DOC.match(m) and m not in found:
                found.append(m)
    return found


def lint(text: str) -> dict:
    """Check a spec and return {errors, warnings, stories, open_questions}."""
    errors: list[str] = []
    warnings: list[str] = []
    sections, order = split_sections(text)

    for name in SECTIONS:
        if name not in sections:
            errors.append(f"missing section: ## {name}")
        elif not "".join(sections[name]).strip():
            errors.append(f"empty section: ## {name}")
    present = [s for s in order if s in SECTIONS]
    if present != [s for s in SECTIONS if s in present]:
        errors.append("sections out of order; expected: " + " > ".join(SECTIONS))

    stories = 0
    for line in sections.get("User Stories", []):
        if NUMBERED.match(line):
            if STORY.match(line):
                stories += 1
            else:
                errors.append(f"story not in 'As a X, I want Y, so that Z' form: {line.strip()[:70]}")
    if "User Stories" in sections:
        if stories < MIN_STORIES:
            errors.append(f"only {stories} user stories; need at least {MIN_STORIES}")
        elif stories > MAX_STORIES:
            warnings.append(f"{stories} user stories; over {MAX_STORIES}. Merge near-duplicates or group by theme")

    decisions = sections.get("Implementation Decisions", [])
    if decisions:
        if subsection(decisions, "Assumptions") is None:
            warnings.append("no '### Assumptions' under Implementation Decisions; list what you filled in that the user did not decide")
        if any(FENCE.match(line) for line in decisions) and "prototype" not in "\n".join(decisions).lower():
            warnings.append("code block in Implementation Decisions without a prototype to justify it")
        for p in paths_in(decisions):
            warnings.append(f"file path in Implementation Decisions (goes stale): {p}")

    open_q = False
    body = subsection(sections.get("Further Notes", []), "Open Questions")
    if body is not None:
        content = "\n".join(body).strip()
        open_q = bool(content) and not NONE_ANSWER.match(content.lstrip("-* "))

    return {"errors": errors, "warnings": warnings, "stories": stories, "open_questions": open_q}


def main() -> int:
    """CLI entry point: lint the file, print the report, set the exit code."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", type=Path)
    ap.add_argument("--json", action="store_true", help="emit JSON instead of text")
    args = ap.parse_args()
    try:
        text = args.spec.read_text()
    except OSError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    result = lint(text)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        for e in result["errors"]:
            print(f"ERROR: {e}")
        for w in result["warnings"]:
            print(f"WARN:  {w}")
        print(f"{result['stories']} user stories; open questions: {'yes' if result['open_questions'] else 'no'}; "
              f"{len(result['errors'])} errors, {len(result['warnings'])} warnings")
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
