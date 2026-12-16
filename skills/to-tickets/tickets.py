#!/usr/bin/env python3
"""Deterministic half of the to-tickets skill: validate a ticket breakdown, publish it.

The model drafts the slices as JSON; this script does what code can decide.
`check` validates the graph (unknown or self blockers, cycles, missing fields,
horizontal-slice titles, stale paths) and prints the breakdown in dependency
order for the user's review. `publish` writes it to the issue tracker in the
exact shape `implement.py frontier` reads: local files
`.scratch/<feature>/issues/NN-slug.md` with `Status:` and `Blocked by:` lines,
or GitHub issues (native sub-issue and blocked-by links, else `Part of` and
`Blocked by:` lines in the body). Standard library only.

Draft format:
    {"feature": "csv-export",          # local feature directory (default: from --feature)
     "parent": 42,                      # optional: GitHub issue the tickets belong to
     "tickets": [{"id": "schema", "title": "...", "build": "...",
                  "blocked_by": [], "criteria": ["..."]}]}

Usage:
    python3 tickets.py check DRAFT.json
    python3 tickets.py publish DRAFT.json [--feature SLUG] [--dry-run] [--root PATH]

Exit code: 0 ok, 1 draft errors or publish failure, 2 bad invocation.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

AGENTS_DIR = ".agents"  # single source of truth: where the repo's agent config and docs live
TRACKER_DOC = "issue-tracker.md"
LABELS_DOC = "triage-labels.md"
REQUIRED = ("id", "title", "build", "criteria")
LAYER_TITLE = re.compile(r"^(add|create|build|implement|write|set up)\s+(the\s+|a\s+)?(db|database|schema|data model|model|api|endpoint|ui|frontend|front-end|backend|back-end|migration|tests?)\b", re.IGNORECASE)
PATH_LIKE = re.compile(r"(?<![\w/])(?:[\w.-]+/)+[\w.-]+\.\w{1,5}\b|\b\w+\.(?:py|tsx?|jsx?|java|go|rs|sql|ya?ml)\b")
TRACKER_HEADING = re.compile(r"^#\s+Issue tracker:\s*(.+?)\s*$", re.MULTILINE)
LABEL_ROW = re.compile(r"^\|\s*`([^`]+)`\s*\|\s*`([^`]+)`\s*\|", re.MULTILINE)


# ---------------------------------------------------------------- validate


def validate(draft: dict) -> tuple[list[str], list[str], list[dict]]:
    """(errors, warnings, tickets in dependency order)."""
    errors: list[str] = []
    warnings: list[str] = []
    tickets = draft.get("tickets")
    if not isinstance(tickets, list) or not tickets:
        return ["draft has no tickets"], [], []
    ids: set[str] = set()
    for i, t in enumerate(tickets, 1):
        where = f"ticket {i} ({t.get('id', '?')})"
        for field in REQUIRED:
            if not t.get(field):
                errors.append(f"{where}: missing {field}")
        if t.get("id") in ids:
            errors.append(f"{where}: duplicate id")
        ids.add(t.get("id"))
        if not isinstance(t.get("criteria", []), list):
            errors.append(f"{where}: criteria must be a list")
        if LAYER_TITLE.match(t.get("title", "")):
            warnings.append(f"{where}: title reads like a horizontal slice of one layer; a slice cuts through every layer")
        if PATH_LIKE.search(" ".join([t.get("build", ""), *map(str, t.get("criteria", []))])):
            warnings.append(f"{where}: names a file path, which goes stale; describe the behaviour instead")
    for t in tickets:
        for b in t.get("blocked_by", []):
            if b == t.get("id"):
                errors.append(f"{t['id']}: blocks itself")
            elif b not in ids:
                errors.append(f"{t['id']}: blocked by unknown ticket '{b}'")
    if errors:
        return errors, warnings, []
    order: list[dict] = []
    placed: set[str] = set()
    remaining = list(tickets)
    while remaining:
        ready = [t for t in remaining if all(b in placed for b in t.get("blocked_by", []))]
        if not ready:
            errors.append("dependency cycle among: " + ", ".join(t["id"] for t in remaining))
            return errors, warnings, []
        for t in ready:  # draft order within a wave keeps the numbering stable
            order.append(t)
            placed.add(t["id"])
            remaining.remove(t)
    return errors, warnings, order


def summary(order: list[dict]) -> str:
    num = {t["id"]: f"{i:02d}" for i, t in enumerate(order, 1)}
    lines = []
    for t in order:
        blockers = ", ".join(num[b] for b in t.get("blocked_by", [])) or "none (can start immediately)"
        lines.append(f"{num[t['id']]}. {t['title']}\n    blocked by: {blockers}\n    delivers: {t['build']}")
    roots = [num[t["id"]] for t in order if not t.get("blocked_by")]
    lines.append(f"\n{len(order)} tickets; can start immediately: {', '.join(roots)}")
    return "\n".join(lines)


def load(path: Path) -> dict:
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError) as e:
        raise SystemExit(f"cannot read draft {path}: {e}")
    if not isinstance(data, dict):
        raise SystemExit("draft must be a JSON object")
    return data


def cmd_check(args: argparse.Namespace) -> int:
    errors, warnings, order = validate(load(args.draft))
    for w in warnings:
        print(f"WARN  {w}")
    for e in errors:
        print(f"ERROR {e}")
    if not errors:
        print(summary(order))
    return 1 if errors else 0


# ---------------------------------------------------------------- publish


def slugify(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:50] or "ticket"


def git_root(start: Path) -> Path:
    out = subprocess.run(["git", "-C", str(start), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return Path(out.stdout.strip()) if out.returncode == 0 else start


def tracker_kind(root: Path) -> str:
    doc = root / AGENTS_DIR / TRACKER_DOC
    m = TRACKER_HEADING.search(doc.read_text(errors="replace")) if doc.is_file() else None
    name = m.group(1).lower() if m else ""
    return "github" if "github" in name else "local" if "local" in name else "gitlab" if "gitlab" in name else "unknown"


def ready_label(root: Path) -> str:
    doc = root / AGENTS_DIR / LABELS_DOC
    rows = dict(LABEL_ROW.findall(doc.read_text(errors="replace"))) if doc.is_file() else {}
    return rows.get("ready-for-agent", "ready-for-agent")


def criteria_md(t: dict) -> str:
    return "\n".join(f"- [ ] {c}" for c in t["criteria"])


def publish_local(root: Path, order: list[dict], feature: str, label: str, dry: bool) -> int:
    folder = root / ".scratch" / feature / "issues"
    num = {t["id"]: f"{i:02d}" for i, t in enumerate(order, 1)}
    if not dry and folder.exists() and any(folder.glob("*.md")):
        print(f"error: {folder} already has tickets; pick another feature or remove them", file=sys.stderr)
        return 1
    for t in order:
        blockers = ", ".join(num[b] for b in t.get("blocked_by", [])) or "none"
        body = f"Status: {label}\nBlocked by: {blockers}\n\n# {t['title']}\n\n## What to build\n\n{t['build']}\n\n## Acceptance criteria\n\n{criteria_md(t)}\n"
        path = folder / f"{num[t['id']]}-{slugify(t['title'])}.md"
        if dry:
            print(f"would write {path.relative_to(root)}")
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
        print(path.relative_to(root))
    return 0


def gh_supports_edges(root: Path) -> bool:
    help_text = subprocess.run(["gh", "issue", "create", "--help"], cwd=root, capture_output=True, text=True).stdout
    return "--blocked-by" in help_text and "--parent" in help_text


def publish_github(root: Path, order: list[dict], parent: int | None, label: str, dry: bool) -> int:
    native = gh_supports_edges(root)
    number: dict[str, str] = {}
    for t in order:
        blockers = [number[b] for b in t.get("blocked_by", [])]
        body = f"## What to build\n\n{t['build']}\n\n## Acceptance criteria\n\n{criteria_md(t)}\n"
        cmd = ["gh", "issue", "create", "--title", t["title"], "--label", label]
        header = []
        if parent:
            cmd += ["--parent", str(parent)] if native else []
            header += [] if native else [f"Part of #{parent}"]
        if blockers:
            cmd += ["--blocked-by", ",".join(blockers)] if native else []
            header += [] if native else [f"Blocked by: {', '.join('#' + b for b in blockers)}"]
        if dry:
            print(f"would create: {t['title']}  (blocked by {', '.join('#' + b for b in blockers) or 'none'}; {'native edges' if native else 'text edges'})")
            number[t["id"]] = f"<{t['id']}>"
            continue
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as f:
            f.write(("\n".join(header) + "\n\n" if header else "") + body)
        out = subprocess.run(cmd + ["--body-file", f.name], cwd=root, capture_output=True, text=True)
        Path(f.name).unlink(missing_ok=True)
        if out.returncode != 0:
            print(f"error creating '{t['title']}': {out.stderr.strip()}", file=sys.stderr)
            return 1
        url = out.stdout.strip().splitlines()[-1]
        number[t["id"]] = url.rsplit("/", 1)[-1]
        print(url)
    return 0


def cmd_publish(args: argparse.Namespace) -> int:
    draft = load(args.draft)
    errors, warnings, order = validate(draft)
    for w in warnings:
        print(f"WARN  {w}", file=sys.stderr)
    if errors:
        for e in errors:
            print(f"ERROR {e}", file=sys.stderr)
        print("refusing to publish: fix the errors above", file=sys.stderr)
        return 1
    root = (args.root or git_root(Path.cwd())).resolve()
    kind = tracker_kind(root)
    label = ready_label(root)
    if kind == "local":
        feature = args.feature or draft.get("feature")
        if not feature:
            print("error: local tracker needs a feature slug (draft 'feature' or --feature)", file=sys.stderr)
            return 2
        return publish_local(root, order, slugify(feature), label, args.dry_run)
    if kind == "github":
        parent = draft.get("parent")
        return publish_github(root, order, int(parent) if parent else None, label, args.dry_run)
    print(f"error: tracker is '{kind}'; file the tickets by hand from `check` output, in order, as {AGENTS_DIR}/{TRACKER_DOC} describes", file=sys.stderr)
    return 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check").add_argument("draft", type=Path)
    p = sub.add_parser("publish")
    p.add_argument("draft", type=Path)
    p.add_argument("--feature", help="local feature directory slug (default: draft 'feature')")
    p.add_argument("--root", type=Path)
    p.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    return cmd_check(args) if args.cmd == "check" else cmd_publish(args)


if __name__ == "__main__":
    sys.exit(main())
