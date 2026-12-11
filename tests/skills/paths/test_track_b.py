"""Track B (develop new code), scripted end to end.

Chains the deterministic parts of: to-spec -> to-tickets -> implement -> tdd.
The agent's writing (the spec text, the ticket slices, the code) is played by
the test; what is checked is that each step's output is accepted by the next.
"""

from __future__ import annotations

import json

import pytest

from conftest import git, run

pytestmark = pytest.mark.paths

LOCAL = {"docs/agents/issue-tracker.md": "# Issue tracker: Local Markdown\n", "docs/agents/triage-labels.md": "| Label in skills | Label in our tracker | M |\n|--|--|--|\n| `ready-for-agent` | `ready-for-agent` | x |\n"}


def test_track_b_local_tracker(make_repo, tmp_path, valid_spec):
    repo = make_repo({**LOCAL, "GLOSSARY.md": "# C\n\nD.\n\n## Language\n\n**Export**:\nA CSV download.\n"}, commit=True)

    # to-spec: preflight sees the tracker and glossary, publish files the spec
    pre = json.loads(run("to-spec", "preflight.py", "--json", "--title", "CSV export", cwd=repo).out)
    assert pre["tracker"] == "local" and "Export" in pre["glossary"]["terms"]
    spec = tmp_path / "spec.md"
    spec.write_text(valid_spec)
    published = run("to-spec", "publish.py", str(spec), "--title", "CSV export", cwd=repo)
    assert published.rc == 0 and published.out.strip() == ".scratch/csv-export/spec.md"

    # to-tickets: the draft is validated, then published where implement looks
    draft = tmp_path / "draft.json"
    draft.write_text(json.dumps({"feature": "csv-export", "tickets": [
        {"id": "row", "title": "Export one row end to end", "build": "A one-row CSV downloads.", "blocked_by": [], "criteria": ["file downloads"]},
        {"id": "many", "title": "Export many rows", "build": "All rows export in order.", "blocked_by": ["row"], "criteria": ["order kept"]},
        {"id": "esc", "title": "Escape commas and quotes", "build": "Awkward fields round-trip.", "blocked_by": ["many"], "criteria": ["round trip"]},
        {"id": "hdr", "title": "Include a header row", "build": "Columns are labelled.", "blocked_by": ["row"], "criteria": ["header present"]},
    ]}))
    assert run("to-tickets", "tickets.py", "check", draft).rc == 0
    assert run("to-tickets", "tickets.py", "publish", draft, cwd=repo).rc == 0

    # implement: walk the frontier the way the orchestrator does
    def front(*args):
        return json.loads(run("implement", "implement.py", "frontier", ".scratch/csv-export", "--json", *args, cwd=repo).out)

    f = front()
    assert f["ready"] == ["1"]
    f = front("--done", "1")
    assert f["ready"] == ["2", "3"], "tickets are numbered in dependency order, so the two slices after #1 are #2 and #3"
    f = front("--done", "1", "--exclude", "2,3")
    assert f["inflight"] == ["2", "3"] and f["ready"] == []
    f = front("--done", "1,2,3")
    assert f["ready"] == ["4"]
    assert front("--done", "1,2,3,4")["status"] == "ALL DONE"


def test_track_b_implementer_loop_with_tdd_and_worktrees(make_repo, tmp_path):
    """One implementer's life: own worktree, red, green, sync with the integration branch, cleanup."""
    repo = make_repo({"shop/__init__.py": "", "shop/cart.py": "def total(items):\n    return 0\n"}, commit=True)
    git(repo, "switch", "-qc", "integration")
    wt = tmp_path / "ticket-1"
    git(repo, "worktree", "add", "-q", str(wt), "-b", "ticket-1", "integration")
    assert run("implement", "implement.py", "base", "integration", cwd=wt).rc == 0

    # tdd: red on an assertion, then green
    (wt / "tests").mkdir()
    (wt / "tests/test_cart.py").write_text("from shop.cart import total\n\ndef test_total_sums_prices():\n    assert total([{'price': 10}, {'price': 5}]) == 15\n")
    assert run("tdd", "tdd.py", "--root", str(wt), "run", "tests/test_cart.py", "--expect", "red").rc == 0
    (wt / "shop/cart.py").write_text("def total(items):\n    return sum(i['price'] for i in items)\n")
    assert run("tdd", "tdd.py", "--root", str(wt), "run", "--expect", "green").rc == 0
    assert "no smells" in run("tdd", "tdd.py", "--root", str(wt), "lint").out

    # commit, merge into the integration branch, clean up
    git(wt, "add", "-A")
    git(wt, "commit", "-qm", "feat: total")
    assert run("implement", "implement.py", "base", "integration", cwd=wt).rc == 0
    git(repo, "merge", "-q", "ticket-1", "-m", "merge ticket 1")
    cleaned = run("implement", "implement.py", "cleanup", "integration", cwd=repo)
    assert cleaned.rc == 0 and "clean" in cleaned.out and not wt.exists()


def test_track_b_github_tracker_round_trip(make_repo, tmp_path, fake_gh):
    """to-tickets publishes to GitHub; implement reads the same tickets back."""
    fake_gh({
        "repo view": "o/r",
        "api --paginate repos/o/r/issues/7/sub_issues": '[{"number":101},{"number":102}]',
        "issue view 101": '{"number":101,"title":"One","state":"OPEN","body":"","blockedBy":{"nodes":[]}}',
        "issue view 102": '{"number":102,"title":"Two","state":"OPEN","body":"Blocked by: #101","blockedBy":{"nodes":[]}}',
    })
    repo = make_repo({"docs/agents/issue-tracker.md": "# Issue tracker: GitHub\n"})
    draft = tmp_path / "d.json"
    draft.write_text(json.dumps({"parent": 7, "tickets": [
        {"id": "a", "title": "One", "build": "x", "blocked_by": [], "criteria": ["c"]},
        {"id": "b", "title": "Two", "build": "y", "blocked_by": ["a"], "criteria": ["c"]}]}))
    assert run("to-tickets", "tickets.py", "publish", draft, cwd=repo).rc == 0
    f = json.loads(run("implement", "implement.py", "frontier", "7", "--json", cwd=repo).out)
    assert f["ready"] == ["101"] and f["blocked"] == {"102": ["101"]}
