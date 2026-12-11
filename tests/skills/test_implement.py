"""implement: implement.py frontier, base and cleanup."""

from __future__ import annotations

import json

from conftest import git, run

TRACKER = {"docs/agents/issue-tracker.md": "# Issue tracker: Local Markdown\n"}


def tickets(**overrides):
    files = {
        "01-schema": "Status: done\n# Schema\n",
        "02-api": "Status: ready-for-agent\nBlocked by: 01\n# API\n",
        "03-ui": "Status: ready-for-agent\nBlocked by: 02, 04\n# UI\n",
        "04-docs": "Status: ready-for-agent\nBlocked by: 03\n# Docs\n",
        "05-seed": "Status: ready-for-agent\nBlocked by: none\n# Seed\n",
    }
    files.update(overrides)
    return {**TRACKER, **{f".scratch/feat/issues/{k}.md": v for k, v in files.items()}}


def frontier(repo, *args):
    r = run("implement", "implement.py", "frontier", ".scratch/feat", "--json", *args, cwd=repo)
    return r, (json.loads(r.out) if r.out.strip().startswith("{") else None)


def test_ready_blocked_done(make_repo):
    r, f = frontier(make_repo(tickets()))
    assert r.rc == 0 and f["ready"] == ["2", "5"] and f["done"] == ["1"]
    assert f["blocked"] == {"3": ["2", "4"], "4": ["3"]}


def test_exclude_marks_in_flight(make_repo):
    r, f = frontier(make_repo(tickets()), "--exclude", "2,5")
    assert f["ready"] == [] and f["inflight"] == ["2", "5"] and f["status"].startswith("WAITING")


def test_done_unblocks_tickets_the_tracker_has_not_closed_yet(make_repo):
    """Regression: the tracker closes tickets only at the end, so merged ones are passed with --done."""
    r, f = frontier(make_repo(tickets()), "--done", "2,5", "--exclude", "")
    assert "3" not in f["ready"]  # still blocked by 4
    r, f = frontier(make_repo(tickets(**{"04-docs": "Status: done\n# Docs\n"}), name="r2"), "--done", "2")
    assert f["ready"] == ["3", "5"]


def test_cycle_is_stuck(make_repo):
    files = tickets(**{"01-schema": "Status: done\n# Schema\n", "02-api": "Status: done\n# API\n", "05-seed": "Status: done\n# Seed\n"})
    r, f = frontier(make_repo(files))
    assert r.rc == 1 and f["status"].startswith("STUCK") and f["cycle"]


def test_all_done(make_repo):
    done = {k: "Status: done\n# T\n" for k in ("01-schema", "02-api", "03-ui", "04-docs", "05-seed")}
    r, f = frontier(make_repo(tickets(**done)))
    assert r.rc == 0 and f["status"] == "ALL DONE"


def test_unconfigured_tracker_exits_2(make_repo):
    r = run("implement", "implement.py", "frontier", "1", cwd=make_repo({"a.txt": "x"}))
    assert r.rc == 2 and "setup-skills" in r.err


def test_github_tracker_uses_native_blockers_then_body_fallback(make_repo, fake_gh):
    fake_gh({
        "repo view": "o/r",
        "api --paginate repos/o/r/issues/7/sub_issues": '[{"number":8},{"number":9},{"number":10}]',
        "issue view 8": '{"number":8,"title":"A","state":"CLOSED","body":"","blockedBy":{"nodes":[]}}',
        "issue view 9": '{"number":9,"title":"B","state":"OPEN","body":"","blockedBy":{"nodes":[{"number":8,"state":"CLOSED"}]}}',
        "issue view 10": '{"number":10,"title":"C","state":"OPEN","body":"Blocked by: #9","blockedBy":{"nodes":[]}}',
    })
    repo = make_repo({"docs/agents/issue-tracker.md": "# Issue tracker: GitHub\n"})
    r = run("implement", "implement.py", "frontier", "#7", "--json", cwd=repo)
    f = json.loads(r.out)
    assert f["ready"] == ["9"] and f["blocked"] == {"10": ["9"]} and f["done"] == ["8"]


def test_base_detects_stale_branch_and_cleanup_removes_merged_worktrees(make_repo, tmp_path):
    repo = make_repo({"a.txt": "a"}, commit=True)
    git(repo, "switch", "-qc", "integ")
    wt = tmp_path / "wt"
    git(repo, "worktree", "add", "-q", str(wt), "-b", "ticket", "integ")
    (wt / "x.txt").write_text("x")
    git(wt, "add", "-A")
    git(wt, "commit", "-qm", "x")
    (repo / "y.txt").write_text("y")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "y")

    stale = run("implement", "implement.py", "base", "integ", cwd=wt)
    assert stale.rc == 1 and "stale" in stale.out
    git(wt, "merge", "-q", "integ", "-m", "sync")
    assert run("implement", "implement.py", "base", "integ", cwd=wt).rc == 0

    unmerged = run("implement", "implement.py", "cleanup", "integ", cwd=repo)
    assert unmerged.rc == 1 and "not merged" in unmerged.out and wt.exists()
    git(repo, "merge", "-q", "ticket", "-m", "merge")
    merged = run("implement", "implement.py", "cleanup", "integ", cwd=repo)
    assert merged.rc == 0 and "clean" in merged.out and not wt.exists()
