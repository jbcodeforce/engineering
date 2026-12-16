#!/usr/bin/env python3
"""Publish step of the to-spec skill.

Lints the spec, then files it in the repo's issue tracker (from
.agents/issue-tracker.md) with the mapped triage label: `ready-for-agent`,
or `needs-info` when the spec has open questions. Never commits or pushes.
Standard library only.

Usage:
    python3 publish.py SPEC.md --title "Short title" [--issue N] [--dry-run] [--role ROLE]
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

from lint_spec import lint
from preflight import AGENTS_DIR, ROLES, TRACKER_DOC, label_map, repo_root, tracker_kind


def slugify(title: str) -> str:
    """Lowercase, dash-separated slug for the local tracker's directory name."""
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "spec"


def publish_cli(cmd: list[str], root: Path) -> int:
    """Run a tracker CLI that prints the new issue URL; pass its output through."""
    try:
        out = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    sys.stdout.write(out.stdout)
    sys.stderr.write(out.stderr)
    return out.returncode


def publish_local(root: Path, spec: Path, title: str, label: str) -> int:
    """Write the spec to .scratch/<slug>/spec.md with a Status line, per the local tracker convention."""
    dest = root / ".scratch" / slugify(title) / "spec.md"
    if dest.exists():
        print(f"error: {dest} already exists; pick another title", file=sys.stderr)
        return 1
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(f"Status: {label}\n\n# {title}\n\n{spec.read_text()}")
    print(dest.relative_to(root))
    return 0


def main() -> int:
    """CLI entry point. Exit 1 on lint errors or tracker failure, 2 on bad input."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", type=Path)
    ap.add_argument("--title", required=True)
    ap.add_argument("--root", type=Path, help="repo root (default: git toplevel of cwd)")
    ap.add_argument("--role", choices=ROLES, help="force a triage role instead of the automatic choice")
    ap.add_argument("--issue", type=int, help="update this existing issue (GitHub only) instead of creating one")
    ap.add_argument("--dry-run", action="store_true", help="print what would happen, publish nothing")
    args = ap.parse_args()

    if not args.spec.is_file():
        print(f"error: not a file: {args.spec}", file=sys.stderr)
        return 2
    root = (args.root or repo_root(Path.cwd())).resolve()

    kind = tracker_kind(root)
    if kind is None:
        print("error: no issue tracker configured; run /setup-skills first", file=sys.stderr)
        return 2

    result = lint(args.spec.read_text())
    for w in result["warnings"]:
        print(f"WARN: {w}", file=sys.stderr)
    if result["errors"]:
        for e in result["errors"]:
            print(f"ERROR: {e}", file=sys.stderr)
        print("refusing to publish: fix the errors above", file=sys.stderr)
        return 1

    role = args.role or ("needs-info" if result["open_questions"] else "ready-for-agent")
    label = label_map(root)[role]
    print(f"tracker={kind} role={role} label={label} stories={result['stories']}", file=sys.stderr)
    if args.dry_run:
        return 0

    spec = args.spec.resolve()
    if args.issue is not None:
        if kind != "github":
            print("error: --issue is only supported for the GitHub tracker", file=sys.stderr)
            return 2
        return publish_cli(["gh", "issue", "edit", str(args.issue), "--title", args.title,
                            "--add-label", label, "--body-file", str(spec)], root)
    if kind == "github":
        return publish_cli(["gh", "issue", "create", "--title", args.title, "--label", label,
                            "--body-file", str(spec)], root)
    if kind == "gitlab":
        return publish_cli(["glab", "issue", "create", "--title", args.title, "--label", label,
                            "--description", spec.read_text(), "--yes"], root)
    if kind == "local":
        return publish_local(root, spec, args.title, label)
    print(f"error: tracker is 'other'; file the spec by hand as described in {AGENTS_DIR}/{TRACKER_DOC}",
          file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
