from ralph_helpers import git, save_file

from ralph_loop_agno import run_loop

PLAN = """# Implementation plan

- [ ] T1: Add greeting (failures: 0)
- [ ] T2: Add farewell (failures: 0)
"""


def test_planning_mode_writes_the_plan_and_changes_no_other_file(repo, env, llm):
    llm.script(save_file("IMPLEMENTATION_PLAN.md", PLAN))

    report = run_loop(env=env, mode="planning", branch="plan")

    assert (report.worktree / "IMPLEMENTATION_PLAN.md").read_text() == PLAN
    changed = git(report.worktree, "diff", "--name-only", "main", "HEAD").splitlines()
    assert changed == ["IMPLEMENTATION_PLAN.md"]
    assert report.stop_reason == "planned"


def test_planning_mode_discards_source_changes_made_by_the_model(repo, env, llm):
    llm.script(save_file("IMPLEMENTATION_PLAN.md", PLAN), save_file("app.txt", "hacked\n"))

    report = run_loop(env=env, mode="planning", branch="plan")

    assert report.stop_reason == "planning_changed_code"
    assert (report.worktree / "app.txt").read_text() == "v0\n"
    assert git(report.worktree, "status", "--porcelain") == ""
    assert git(report.worktree, "rev-parse", "HEAD") == git(repo, "rev-parse", "main")


def test_planning_mode_without_a_plan_stops_and_commits_nothing(repo, env, llm):
    report = run_loop(env=env, mode="planning", branch="plan")

    assert report.stop_reason == "no_plan"
    assert git(report.worktree, "rev-parse", "HEAD") == git(repo, "rev-parse", "main")


def test_interrupting_planning_leaves_a_clean_worktree_and_reports_it(repo, env, llm, monkeypatch):
    llm.script(save_file("IMPLEMENTATION_PLAN.md", PLAN))

    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr("ralph_loop_agno.loop.gitops.changed_paths", interrupted)
    report = run_loop(env=env, mode="planning", branch="plan")

    assert report.stop_reason == "interrupted"
    assert git(report.worktree, "status", "--porcelain") == ""
    assert git(report.worktree, "rev-parse", "HEAD") == git(repo, "rev-parse", "main")
