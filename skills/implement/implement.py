#!/usr/bin/env python3
"""Deterministic half of the implement skill: the ticket frontier and git hygiene.

`frontier` reads a spec's tickets from the issue tracker and sorts them into
READY (open, every blocker closed), BLOCKED and DONE, flagging dependency
cycles. `base` checks that the current branch contains the integration branch
tip. `cleanup` removes the worktrees and branches already merged into the
integration branch. Standard library only.

Tracker (from ./agents/issue-tracker.md): GitHub through `gh`, or local
markdown under `.scratch/<feature>/issues/NN-slug.md`, where `Status: done`
(or closed, resolved, complete, wontfix) closes a ticket and a
`Blocked by: 01, 02` line lists its blockers.

Usage:
    python3 implement.py frontier SPEC [--exclude N,N] [--done N,N] [--root PATH] [--json]
    python3 implement.py base INTEGRATION_BRANCH
    python3 implement.py cleanup INTEGRATION_BRANCH

SPEC is a GitHub issue number (`42` or `#42`) or a local feature directory or spec.md.
--exclude lists tickets in flight, so they are not offered again. --done lists tickets
merged into the integration branch: the tracker closes them only at the end, so the
frontier counts them as closed.
Exit code: 0 ok, 1 not ok (stuck frontier, stale base, worktrees left), 2 bad invocation.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

CLOSED_STATUS = {"done", "closed", "resolved", "complete", "completed", "wontfix"}
AGENTS_DIR = ".agents"  # single source of truth: where the repo's agent config and docs live
TRACKER_DOC = "issue-tracker.md"
TRACKER_HEADING = re.compile(r"^#\s+Issue tracker:\s*(.+?)\s*$", re.MULTILINE)
BLOCKED_LINE = re.compile(r"^\s*Blocked by:\s*(.+)$", re.IGNORECASE | re.MULTILINE)


def run(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=120)


def git_root(start: Path) -> Path:
    out = run(["git", "-C", str(start), "rev-parse", "--show-toplevel"])
    return Path(out.stdout.strip()) if out.returncode == 0 else start


def tracker_kind(root: Path) -> str:
    doc = root / AGENTS_DIR / TRACKER_DOC
    m = TRACKER_HEADING.search(doc.read_text(errors="replace")) if doc.is_file() else None
    kind = (m.group(1).lower() if m else "")
    return "github" if "github" in kind else "local" if "local" in kind else "unknown"


# ------------------------------------------------------------ tickets
# A ticket is {"id": str, "title": str, "closed": bool, "blockers": [id, ...]}.


def github_tickets(root: Path, spec: str) -> list[dict]:
    num = spec.lstrip("#")
    repo = run(["gh", "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"], root)
    if repo.returncode != 0:
        raise SystemExit(f"gh failed: {repo.stderr.strip()}")
    subs = run(["gh", "api", "--paginate", f"repos/{repo.stdout.strip()}/issues/{num}/sub_issues"], root)
    try:
        numbers = [str(i["number"]) for i in json.loads(subs.stdout)] if subs.returncode == 0 and subs.stdout.strip() else []
    except (ValueError, KeyError):
        numbers = []
    if not numbers:  # no sub-issues API: tickets say "Part of #N" in their body
        found = run(["gh", "issue", "list", "--state", "all", "--search", f"\"Part of #{num}\" in:body", "--json", "number", "--limit", "200"], root)
        numbers = [str(i["number"]) for i in json.loads(found.stdout or "[]")]
    tickets = []
    for n in numbers:
        view = run(["gh", "issue", "view", n, "--json", "number,title,state,body,blockedBy"], root)
        if view.returncode != 0:
            raise SystemExit(f"gh issue view {n} failed: {view.stderr.strip()}")
        data = json.loads(view.stdout)
        nodes = (data.get("blockedBy") or {}).get("nodes") or []
        blockers = [str(b["number"]) for b in nodes if str(b.get("state", "")).upper() == "OPEN"]
        if not nodes:  # fallback convention: a `Blocked by: #a, #b` line at the top of the body
            line = BLOCKED_LINE.search(data.get("body") or "")
            blockers = re.findall(r"#(\d+)", line.group(1)) if line else []
        tickets.append({"id": n, "title": data["title"], "closed": data["state"].upper() == "CLOSED", "blockers": blockers})
    return tickets


def local_tickets(root: Path, spec: str) -> list[dict]:
    path = Path(spec) if Path(spec).is_absolute() else root / spec
    feature = path.parent if path.is_file() else path
    files = sorted((feature / "issues").glob("*.md"))
    if not files:
        raise SystemExit(f"no tickets under {feature / 'issues'}")
    tickets = []
    for f in files:
        text = f.read_text(errors="replace")
        status = re.search(r"^Status:\s*(\S+)", text, re.MULTILINE | re.IGNORECASE)
        title = next((ln[2:].strip() for ln in text.splitlines() if ln.startswith("# ")), f.stem)
        line = BLOCKED_LINE.search(text)
        tickets.append({
            "id": str(int(re.match(r"\d+", f.name).group())) if re.match(r"\d+", f.name) else f.stem,
            "title": title,
            "closed": bool(status and status.group(1).lower() in CLOSED_STATUS),
            "blockers": [str(int(n)) for n in re.findall(r"\d+", line.group(1))] if line else [],
        })
    return tickets


def find_cycle(open_ids: set[str], deps: dict[str, list[str]]) -> list[str]:
    """One dependency cycle among open tickets, or []."""
    state: dict[str, int] = {}
    stack: list[str] = []

    def visit(n: str) -> list[str]:
        state[n] = 1
        stack.append(n)
        for d in deps.get(n, []):
            if d not in open_ids:
                continue
            if state.get(d) == 1:
                return stack[stack.index(d):] + [d]
            if d not in state and (cycle := visit(d)):
                return cycle
        stack.pop()
        state[n] = 2
        return []

    for n in sorted(open_ids):
        if n not in state and (cycle := visit(n)):
            return cycle
    return []


def frontier(tickets: list[dict], exclude: set[str], done: set[str]) -> dict:
    tickets = [{**t, "closed": t["closed"] or t["id"] in done} for t in tickets]
    by_id = {t["id"]: t for t in tickets}
    open_ids = {t["id"] for t in tickets if not t["closed"]}
    deps = {t["id"]: [b for b in t["blockers"] if b in open_ids or b not in by_id] for t in tickets if not t["closed"]}
    ready = [t["id"] for t in tickets if t["id"] in open_ids and not deps[t["id"]] and t["id"] not in exclude]
    inflight = [i for i in sorted(exclude) if i in open_ids]
    blocked = {i: d for i, d in deps.items() if d and i not in exclude}
    cycle = find_cycle(open_ids, deps)
    external = sorted({d for ds in deps.values() for d in ds if d not in by_id})
    if not open_ids:
        status = "ALL DONE"
    elif ready:
        status = f"READY: {len(ready)} ticket(s) can start"
    elif inflight:
        status = f"WAITING: nothing new is ready, {len(inflight)} in flight"
    else:
        status = "STUCK: nothing is ready or in flight" + (f"; cycle {' -> '.join('#' + c for c in cycle)}" if cycle else "; check for blockers outside the spec")
    return {"status": status, "ready": ready, "inflight": inflight, "blocked": blocked, "done": [t["id"] for t in tickets if t["closed"]], "cycle": cycle, "external_blockers": external,
            "titles": {t["id"]: t["title"] for t in tickets}}


def cmd_frontier(args: argparse.Namespace) -> int:
    root = git_root(args.root.resolve())
    kind = tracker_kind(root)
    if kind == "unknown":
        print("issue tracker not configured (./agents/issue-tracker.md): run /setup-skills", file=sys.stderr)
        return 2
    tickets = github_tickets(root, args.spec) if kind == "github" else local_tickets(root, args.spec)
    exclude = {e.strip().lstrip("#") for e in args.exclude.split(",") if e.strip()}
    done = {d.strip().lstrip("#") for d in args.done.split(",") if d.strip()}
    result = frontier(tickets, exclude, done)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        t = result["titles"]
        print(f"{result['status']}  ({kind}: {len(tickets)} tickets, {len(result['done'])} done)")
        for i in result["ready"]:
            print(f"READY   #{i} {t[i]}")
        for i in result["inflight"]:
            print(f"FLIGHT  #{i} {t[i]}")
        for i, d in result["blocked"].items():
            print(f"BLOCKED #{i} {t[i]}  (waiting on {', '.join('#' + x for x in d)})")
        for i in result["done"]:
            print(f"DONE    #{i} {t[i]}")
        if result["external_blockers"]:
            print(f"note: blockers outside the spec: {', '.join('#' + x for x in result['external_blockers'])}")
    return 1 if result["status"].startswith("STUCK") else 0


# ------------------------------------------------------------ git


def cmd_base(args: argparse.Namespace) -> int:
    root = git_root(Path.cwd())
    if run(["git", "rev-parse", "--verify", "--quiet", args.branch], root).returncode != 0:
        print(f"no such branch: {args.branch}", file=sys.stderr)
        return 2
    behind = run(["git", "rev-list", "--count", f"HEAD..{args.branch}"], root).stdout.strip()
    if behind == "0":
        print(f"ok: HEAD contains {args.branch}")
        return 0
    print(f"stale: HEAD lacks {behind} commit(s) of {args.branch}")
    return 1


def worktrees(root: Path) -> list[dict]:
    out, entries, cur = run(["git", "worktree", "list", "--porcelain"], root).stdout, [], {}
    for line in out.splitlines() + [""]:
        if not line:
            if cur:
                entries.append(cur)
            cur = {}
        else:
            k, _, v = line.partition(" ")
            cur[k] = v
    return entries


def cmd_cleanup(args: argparse.Namespace) -> int:
    root = git_root(Path.cwd())
    if run(["git", "rev-parse", "--verify", "--quiet", args.branch], root).returncode != 0:
        print(f"no such branch: {args.branch}", file=sys.stderr)
        return 2
    left = 0
    for wt in worktrees(root)[1:]:  # the first entry is the main worktree
        branch = wt.get("branch", "").removeprefix("refs/heads/")
        path = wt["worktree"]
        if branch == args.branch or Path(path).resolve() == Path.cwd().resolve():
            continue
        merged = bool(branch) and run(["git", "merge-base", "--is-ancestor", branch, args.branch], root).returncode == 0
        dirty = bool(run(["git", "-C", path, "status", "--porcelain"]).stdout.strip())
        if merged and not dirty:
            run(["git", "worktree", "remove", path], root)
            run(["git", "branch", "-d", branch], root)
            print(f"removed {path} ({branch})")
        else:
            left += 1
            print(f"kept    {path} ({branch or 'detached'}): {'uncommitted changes' if dirty else 'not merged into ' + args.branch}")
    print("clean" if not left else f"{left} worktree(s) left")
    return 1 if left else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("frontier")
    f.add_argument("spec")
    f.add_argument("--exclude", default="", help="comma-separated tickets already in flight")
    f.add_argument("--done", default="", help="comma-separated tickets already merged into the integration branch")
    f.add_argument("--root", type=Path, default=Path.cwd())
    f.add_argument("--json", action="store_true")
    for name in ("base", "cleanup"):
        sub.add_parser(name).add_argument("branch")
    args = parser.parse_args()
    try:
        return {"frontier": cmd_frontier, "base": cmd_base, "cleanup": cmd_cleanup}[args.cmd](args)
    except (OSError, subprocess.SubprocessError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
