"""improve-codebase-architecture: report.py renders candidates; survey.py reports hot spots."""

from __future__ import annotations

import json

import pytest

from conftest import git, run


def candidate(**over):
    c = {"id": "intake", "title": "Collapse the Order intake pipeline", "strength": "Strong", "category": "in-process",
         "files": ["a.py", "b.py"], "problem": "Intake is shallow: five modules, one behaviour.", "solution": "One deep module behind one interface.",
         "wins": ["Tests hit one interface", "Delete 4 shallow wrappers"], "before": "<div>before</div>", "after": "<div>after</div>"}
    return {**c, **over}


def report(tmp_path, candidates, top=None, extra=()):
    f = tmp_path / "c.json"
    f.write_text(json.dumps({"repo": "demo", "candidates": candidates, "top": top or {"id": candidates[0]["id"], "why": "Highest leverage."}}))
    out = tmp_path / "report.html"
    return run("improve-codebase-architecture", "report.py", str(f), "--out", str(out), *extra), out


def test_report_is_written_and_self_contained(tmp_path):
    r, out = report(tmp_path, [candidate(), candidate(id="other", title="Merge helpers", strength="Speculative", category="mock", adr="Contradicts ADR-0007, but worth reopening.")])
    assert r.rc == 0 and r.out.strip() == str(out.resolve())
    page = out.read_text()
    assert "cdn.tailwindcss.com" in page and "mermaid" in page
    assert "Collapse the Order intake pipeline" in page and "bg-emerald-100" in page and "bg-slate-200" in page
    assert 'href="#intake"' in page and "Contradicts ADR-0007" in page


@pytest.mark.parametrize(
    ("over", "message"),
    [({"strength": "Great"}, "strength must be one of"), ({"category": "magic"}, "category must be one of"), ({"problem": ""}, "missing problem"),
     ({"before": "<script>alert(1)</script>"}, "must not contain scripts")],
)
def test_report_errors(tmp_path, over, message):
    r, out = report(tmp_path, [candidate(**over)])
    assert r.rc == 1 and message in r.out and not out.exists()


def test_top_must_name_a_candidate(tmp_path):
    r, _ = report(tmp_path, [candidate()], top={"id": "ghost", "why": "x"})
    assert r.rc == 1 and "top.id" in r.out


def test_vocabulary_and_long_wins_warn_without_blocking(tmp_path):
    r, out = report(tmp_path, [candidate(problem="The service boundary leaks.", wins=["Cleaner code overall for everyone involved here"])])
    assert r.rc == 0 and out.exists()
    assert "'service'" in r.out and "'boundary'" in r.out and "win over 6 words" in r.out and "'Cleaner'" in r.out


def test_report_html_escapes_text_fields(tmp_path):
    r, out = report(tmp_path, [candidate(title="A <b>bold</b> idea")])
    assert "A &lt;b&gt;bold&lt;/b&gt; idea" in out.read_text()


def test_unreadable_input_exits_2(tmp_path):
    assert run("improve-codebase-architecture", "report.py", str(tmp_path / "nope.json")).rc == 2


def test_survey_reports_hot_spots_from_history(make_repo):
    repo = make_repo({"app/__init__.py": "", "app/a.py": "def f(x):\n    return x\n", "app/b.py": "def g(x):\n    return x\n"}, commit=True)
    for i in range(3):
        (repo / "app/a.py").write_text(f"def f(x):\n    return x + {i}\n")
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", f"change {i}")
    info = json.loads(run("codebase-design", "survey.py", "--root", str(repo), "--json").out)
    assert info["hot_spots"][0] == {"module": "app.a", "commits": 4}
    text = run("codebase-design", "survey.py", "--root", str(repo)).out
    assert "## Hot spots" in text and "app.a: 4" in text
