#!/usr/bin/env python3
"""Write step of the setup-skills skill.

Applies the setup to a repo: .agents/*.md from the seed templates, the
`## Agent skills` block in CLAUDE.md / AGENTS.md, optional legacy renames and
tracker labels. Every answer defaults to what explore.py recommends, so a bare
run applies the recommended setup. Standard library only.

Usage:
    python3 apply.py --dry-run              # preview what would be written
    python3 apply.py                        # apply recommended setup
    python3 apply.py --tracker local --label needs-triage=bug:triage
    python3 apply.py --tracker other --tracker-description "We use Jira project ABC ..."
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from explore import explore, run_git

SKILL_DIR = Path(__file__).resolve().parent
AGENTS_DIR = ".agents"  # single source of truth: where the repo's agent config and docs live
TRACKER_DOC = "issue-tracker.md"
LABELS_DOC = "triage-labels.md"
DOMAIN_DOC = "domain.md"
ROLES = ["needs-triage", "needs-info", "ready-for-agent", "ready-for-human", "wontfix"]
TRACKERS = {
    "github": ("GitHub", "issue-tracker-github.md"),
    "local": ("Local markdown", "issue-tracker-local.md"),
    "gitlab": ("GitLab", None),
    "other": ("Other", None),
}
TRACKER_SUMMARY = {
    "github": "Issues live in GitHub Issues (`gh` CLI).",
    "local": "Issues live as markdown files under `.scratch/<feature>/`.",
    "gitlab": "Issues live in GitLab Issues (`glab` CLI). Write merge request (MR) descriptions with the `pr` skill.",
    "other": "Issues are tracked outside the repo.",
}
BLOCK_HEADING = re.compile(r"^##\s+Agent skills\s*$", re.MULTILINE)
NEXT_H2 = re.compile(r"^##\s+", re.MULTILINE)


def existing_labels(root: Path, tracker: str) -> set[str] | None:
    """Lowercased label names on the tracker, or None when they cannot be listed."""
    cmd = (["gh", "label", "list", "--limit", "500", "--json", "name"] if tracker == "github"
           else ["glab", "api", "projects/:id/labels?per_page=100"])
    try:
        out = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=30)
        if out.returncode != 0:
            return None
        return {item["name"].lower() for item in json.loads(out.stdout)}
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return None


def tracker_key(answer: str) -> str:
    """Map an explore.py recommendation string to a TRACKERS key."""
    a = answer.lower()
    for key in ("github", "gitlab", "local"):
        if key in a:
            return key
    return "other"


def triage_doc(overrides: dict[str, str]) -> str:
    """Seed triage-labels.md with the 'Label in our tracker' column overridden."""
    text = (SKILL_DIR / "triage-labels.md").read_text()
    for role, label in overrides.items():
        text = re.sub(
            rf"^(\| `{re.escape(role)}`\s*\| )`[^`]*`(\s*\|)",
            lambda m: f"{m[1]}`{label}`{m[2]}",
            text,
            flags=re.MULTILINE,
        )
    return text


def agent_block(tracker: str, labels: dict[str, str] | None, layout: str) -> str:
    """Build the `## Agent skills` block; labels=None omits the triage sub-block."""
    parts = [
        "## Agent skills",
        "",
        "### Issue tracker",
        "",
        f"{TRACKER_SUMMARY[tracker]} See `{AGENTS_DIR}/{TRACKER_DOC}`.",
        "",
    ]
    if labels is not None:
        custom = {r: v for r, v in labels.items() if r != v}
        summary = (
            "Custom label vocabulary: " + ", ".join(f"`{r}` -> `{v}`" for r, v in custom.items()) + "."
            if custom
            else "Default five-role vocabulary (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`)."
        )
        parts += ["### Triage labels", "", f"{summary} See `{AGENTS_DIR}/{LABELS_DOC}`.", ""]
    domain_line = f"Multi-context: see `DOMAIN_MAP.md` and `{AGENTS_DIR}/{DOMAIN_DOC}`." if layout == "multi-context" else f"Single-context. See `{AGENTS_DIR}/{DOMAIN_DOC}`."
    parts += ["### Domain docs", "", domain_line, ""]
    return "\n".join(parts)


def splice_block(text: str, block: str) -> str:
    """Replace an existing `## Agent skills` section in place, else append it."""
    m = BLOCK_HEADING.search(text)
    if not m:
        return text.rstrip("\n") + "\n\n" + block if text.strip() else block
    nxt = NEXT_H2.search(text, m.end())
    end = nxt.start() if nxt else len(text)
    tail = text[end:]
    return text[: m.start()] + block + ("\n" + tail if tail else "")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, help="repo root (default: git toplevel of cwd, else cwd)")
    ap.add_argument("--tracker", choices=sorted(TRACKERS), help="default: explore.py recommendation")
    ap.add_argument("--tracker-description", help="freeform workflow text; required for gitlab/other")
    ap.add_argument("--label", action="append", default=[], metavar="ROLE=LABEL",
                    help="override a triage label (repeatable)")
    ap.add_argument("--layout", choices=["single", "multi"], help="default: explore.py recommendation")
    ap.add_argument("--agent-file", choices=["CLAUDE.md", "AGENTS.md"],
                    help="required only when neither exists")
    ap.add_argument("--rename-legacy", action="store_true", help="git mv CONTEXT*.md -> GLOSSARY*.md")
    ap.add_argument("--create-labels", action="store_true", help="create missing labels via gh/glab")
    ap.add_argument("--force", action="store_true", help=f"overwrite existing {AGENTS_DIR}/*.md")
    ap.add_argument("--dry-run", action="store_true", help="print the plan and drafts, write nothing")
    args = ap.parse_args()

    root = args.root
    if root is None:
        top = run_git(Path.cwd(), "rev-parse", "--show-toplevel")
        root = Path(top.strip()) if top else Path.cwd()
    root = root.resolve()

    f = explore(root, SKILL_DIR)
    rec = f["recommendations"]
    tracker = args.tracker or tracker_key(rec["A_issue_tracker"]["answer"])
    triage_on = not rec["B_triage_labels"]["skip"]
    layout = args.layout or ("multi" if "multi" in rec["C_domain_docs"]["answer"] else "single")
    agent_file = args.agent_file or (rec["agent_skills_block"]["file"] if not rec["agent_skills_block"]["file"].startswith("ask") else None)

    if agent_file is None:
        print("error: neither CLAUDE.md nor AGENTS.md exists; re-run with --agent-file", file=sys.stderr)
        return 2
    if TRACKERS[tracker][1] is None and not args.tracker_description:
        print(f"error: --tracker {tracker} has no template; pass --tracker-description", file=sys.stderr)
        return 2
    try:
        overrides = dict(kv.split("=", 1) for kv in args.label)
    except ValueError:
        print("error: --label expects ROLE=LABEL", file=sys.stderr)
        return 2
    bad = set(overrides) - set(ROLES)
    if bad:
        print(f"error: unknown role(s) {sorted(bad)}; valid: {ROLES}", file=sys.stderr)
        return 2
    labels = {r: overrides.get(r, r) for r in ROLES} if triage_on else None

    # Draft every file first so dry-run and real run share one code path.
    template = TRACKERS[tracker][1]
    issue_doc = (
        (SKILL_DIR / template).read_text()
        if template
        else f"# Issue tracker: {TRACKERS[tracker][0]}\n\n{args.tracker_description}\n"
    )
    docs = {"issue-tracker.md": issue_doc, "domain.md": (SKILL_DIR / "domain.md").read_text()}
    if triage_on:
        docs["triage-labels.md"] = triage_doc(overrides)
    layout_text = "multi-context" if layout == "multi" else "single-context"
    block = agent_block(tracker, labels, layout_text)

    log: list[str] = []
    if args.rename_legacy:
        for item in f["legacy_domain_files"]:
            log.append(item["git_mv"])
            if not args.dry_run:
                if subprocess.run(["git", "mv", item["from"], item["to"]], cwd=root, capture_output=True).returncode:
                    (root / item["from"]).rename(root / item["to"])  # untracked file

    out_dir = root / AGENTS_DIR
    for name, text in docs.items():
        path = out_dir / name
        if path.exists() and not args.force:
            log.append(f"skip {AGENTS_DIR}/{name} (exists; --force to overwrite)")
            continue
        log.append(f"write {AGENTS_DIR}/{name}")
        if not args.dry_run:
            out_dir.mkdir(parents=True, exist_ok=True)
            path.write_text(text)

    target = root / agent_file
    existing = target.read_text() if target.is_file() else ""
    verb = "update" if BLOCK_HEADING.search(existing) else "add"
    log.append(f"{verb} `## Agent skills` block in {agent_file}")
    if not args.dry_run:
        target.write_text(splice_block(existing, block))

    if labels and tracker in ("github", "gitlab"):
        cli = "gh" if tracker == "github" else "glab"
        wanted = list(dict.fromkeys(labels.values()))
        existing = existing_labels(root, tracker)
        if existing is None:
            missing = wanted
            log.append(f"labels: could not list them with {cli} (not installed, not authenticated or no remote); cannot tell which exist")
        else:
            missing = [label for label in wanted if label.lower() not in existing]
            log.append(f"labels: {len(wanted) - len(missing)} of {len(wanted)} already exist on the tracker" + (f"; missing: {', '.join(missing)}" if missing else ""))
        if args.create_labels:
            for label in missing:
                log.append(f"{cli} label create {label}")
                if not args.dry_run:
                    subprocess.run([cli, "label", "create", label], cwd=root, capture_output=True)
            if not missing:
                log.append("labels: nothing to create")
        elif missing and existing is not None:
            log.append("labels: re-run with --create-labels to create the missing ones")

    warning = rec["agent_skills_block"].get("warning")
    if warning and not args.agent_file:
        log.append(f"WARNING: {warning}")
    print(("DRY RUN: " if args.dry_run else "") + f"tracker={tracker} labels={'on' if triage_on else 'off'} layout={layout}")
    if layout == "multi":
        print(f"contexts: {', '.join(f['bounded_contexts']) or 'none detected'}")
    af = f["agent_files"]
    claude = "absent" if not af["CLAUDE.md"]["exists"] else ("references AGENTS.md" if af["CLAUDE.md"]["references_agents_md"] else "does not reference AGENTS.md")
    print(f"agent file: {agent_file}; CLAUDE.md: {claude}")
    print("\n".join(f"- {line}" for line in log))
    if args.dry_run:
        print(f"\n--- {agent_file} block ---\n{block}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
