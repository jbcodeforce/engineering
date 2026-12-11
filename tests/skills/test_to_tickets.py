"""to-tickets: tickets.py check and publish, in the shape implement reads."""

from __future__ import annotations

import json

import pytest

from conftest import run

TRACKER_LOCAL = {"docs/agents/issue-tracker.md": "# Issue tracker: Local Markdown\n"}
TRACKER_GH = {"docs/agents/issue-tracker.md": "# Issue tracker: GitHub\n"}


def ticket(id, title, blocked_by=(), build="Behaviour a user can verify.", criteria=("It works",)):
    return {"id": id, "title": title, "build": build, "blocked_by": list(blocked_by), "criteria": list(criteria)}


def draft(tmp_path, tickets, **extra):
    p = tmp_path / "draft.json"
    p.write_text(json.dumps({"feature": "csv-export", "tickets": tickets, **extra}))
    return p


GOOD = [ticket("a", "Export one row end to end"), ticket("c", "Escape commas", ["b"]), ticket("b", "Export many rows", ["a"])]


def test_check_orders_by_dependency(tmp_path):
    r = run("to-tickets", "tickets.py", "check", draft(tmp_path, GOOD))
    assert r.rc == 0
    assert r.out.index("Export one row") < r.out.index("Export many rows") < r.out.index("Escape commas")
    assert "can start immediately: 01" in r.out


@pytest.mark.parametrize(
    ("tickets", "message"),
    [
        ([ticket("a", "A", ["b"]), ticket("b", "B", ["a"])], "dependency cycle"),
        ([ticket("a", "A", ["ghost"])], "unknown ticket"),
        ([ticket("a", "A", ["a"])], "blocks itself"),
        ([ticket("a", "A"), ticket("a", "B")], "duplicate id"),
        ([{"id": "a", "title": "A", "build": "x", "criteria": []}], "missing criteria"),
    ],
)
def test_check_errors(tmp_path, tickets, message):
    r = run("to-tickets", "tickets.py", "check", draft(tmp_path, tickets))
    assert r.rc == 1 and message in r.out


def test_check_warns_on_horizontal_slices_and_paths(tmp_path):
    r = run("to-tickets", "tickets.py", "check", draft(tmp_path, [ticket("a", "Add the database schema", build="Edit src/db/schema.py")]))
    assert r.rc == 0 and "horizontal slice" in r.out and "file path" in r.out


def test_publish_local_writes_the_format_frontier_reads(make_repo, tmp_path):
    repo = make_repo(TRACKER_LOCAL)
    r = run("to-tickets", "tickets.py", "publish", draft(tmp_path, GOOD), cwd=repo)
    assert r.rc == 0
    files = sorted((repo / ".scratch/csv-export/issues").glob("*.md"))
    assert [f.name[:2] for f in files] == ["01", "02", "03"]
    second = files[1].read_text()
    assert second.startswith("Status: ready-for-agent\nBlocked by: 01\n\n# Export many rows")
    assert "## Acceptance criteria\n\n- [ ] It works" in second
    f = run("implement", "implement.py", "frontier", ".scratch/csv-export", "--json", cwd=repo)
    assert json.loads(f.out)["ready"] == ["1"], "the tickets published here are what frontier reads"


def test_publish_local_refuses_to_overwrite(make_repo, tmp_path):
    repo = make_repo(TRACKER_LOCAL)
    d = draft(tmp_path, GOOD)
    assert run("to-tickets", "tickets.py", "publish", d, cwd=repo).rc == 0
    assert run("to-tickets", "tickets.py", "publish", d, cwd=repo).rc == 1


def test_publish_rejects_a_bad_draft(make_repo, tmp_path):
    r = run("to-tickets", "tickets.py", "publish", draft(tmp_path, [ticket("a", "A", ["a"])]), cwd=make_repo(TRACKER_LOCAL))
    assert r.rc == 1 and "refusing to publish" in r.err


def test_publish_uses_the_repo_label_for_ready_for_agent(make_repo, tmp_path):
    labels = "| Label in skills | Label in our tracker | Meaning |\n|---|---|---|\n| `ready-for-agent` | `afk` | x |\n"
    repo = make_repo({**TRACKER_LOCAL, "docs/agents/triage-labels.md": labels})
    run("to-tickets", "tickets.py", "publish", draft(tmp_path, GOOD[:1]), cwd=repo)
    assert (next((repo / ".scratch/csv-export/issues").glob("01-*.md"))).read_text().startswith("Status: afk\n")


@pytest.mark.parametrize("native", [True, False], ids=["native-edges", "text-fallback"])
def test_publish_github_creates_blockers_first(make_repo, tmp_path, fake_gh, native):
    log = fake_gh({}, native_edges=native)
    repo = make_repo(TRACKER_GH)
    r = run("to-tickets", "tickets.py", "publish", draft(tmp_path, GOOD, parent=42), cwd=repo)
    assert r.rc == 0
    lines = log.read_text().splitlines()
    creates = [ln for ln in lines if ln.startswith("issue create")]
    assert [t.split("--title ")[1].split(" --label")[0] for t in creates] == ["Export one row end to end", "Export many rows", "Escape commas"]
    if native:
        assert "--parent 42" in creates[1] and "--blocked-by 101" in creates[1] and "--blocked-by 102" in creates[2]
    else:
        assert "Part of #42" in lines and "Blocked by: #101" in lines and "Blocked by: #102" in lines


def test_other_trackers_exit_2(make_repo, tmp_path):
    repo = make_repo({"docs/agents/issue-tracker.md": "# Issue tracker: Jira\n"})
    assert run("to-tickets", "tickets.py", "publish", draft(tmp_path, GOOD), cwd=repo).rc == 2
