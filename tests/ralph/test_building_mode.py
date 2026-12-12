import json

from ralph_helpers import commit_plan, git, plan_text, save_file

from ralph_loop_agno import run_loop


def commits_since_main(report) -> list[str]:
    return git(report.worktree, "log", "--format=%s", "main..HEAD").splitlines()


def test_each_passing_task_is_marked_done_and_committed_once(repo, env, llm):
    commit_plan(repo, plan_text("Add greeting", "Add farewell"))
    llm.script(save_file("app.txt", "v1\n"))
    llm.script(save_file("app.txt", "v2\n"))

    report = run_loop(env=env, mode="building", branch="b")

    assert report.stop_reason == "complete"
    assert report.done == ["T1: Add greeting", "T2: Add farewell"]
    log = commits_since_main(report)
    assert log == ["feat: Add farewell (T2)", "feat: Add greeting (T1)"]
    plan = (report.worktree / "IMPLEMENTATION_PLAN.md").read_text()
    assert "- [x] T1: Add greeting" in plan and "- [x] T2: Add farewell" in plan
    assert (report.worktree / "app.txt").read_text() == "v2\n"


def test_failing_task_stays_pending_with_no_commit_and_a_clean_worktree(repo, env, llm):
    commit_plan(repo, plan_text("Add greeting"))
    llm.script(save_file("app.txt", "v1\n"), save_file("BROKEN", "x\n"))

    report = run_loop(env=env, mode="building", branch="b", max_iterations=1)

    assert commits_since_main(report) == []
    assert git(report.worktree, "status", "--porcelain") == ""
    assert (report.worktree / "app.txt").read_text() == "v0\n"
    assert report.remaining == ["T1: Add greeting"]
    assert report.stop_reason == "iteration_cap"


def test_repeatedly_failing_task_becomes_blocked_and_the_loop_moves_on(repo, env, llm):
    commit_plan(repo, plan_text("Hard one", "Easy one"))
    llm.script(save_file("BROKEN", "x\n"))
    llm.script(save_file("BROKEN", "x\n"))
    llm.script(save_file("app.txt", "easy\n"))

    report = run_loop(env=env, mode="building", branch="b", max_failures=2)

    assert report.blocked == ["T1: Hard one"]
    assert report.done == ["T2: Easy one"]
    assert report.stop_reason == "complete"
    assert git(report.worktree, "status", "--porcelain") == ""
    plan = (report.worktree / "IMPLEMENTATION_PLAN.md").read_text()
    assert "- [!] T1: Hard one (failures: 2)" in plan


def test_a_task_already_satisfied_is_done_when_tests_pass_with_only_the_plan_committed(repo, env, llm):
    commit_plan(repo, plan_text("Add greeting"))
    # No scripted run: the stub answers "DONE" and changes no file, and the tests pass.

    report = run_loop(env=env, mode="building", branch="b")

    assert report.stop_reason == "complete"
    assert report.done == ["T1: Add greeting"]
    assert commits_since_main(report) == ["chore: Add greeting already satisfied (T1)"]
    assert git(report.worktree, "diff", "--name-only", "HEAD~1", "HEAD") == "IMPLEMENTATION_PLAN.md"


def test_the_model_saying_done_does_not_end_the_loop_while_tests_fail(repo, env, llm):
    commit_plan(repo, plan_text("Add greeting"), extra={"BROKEN": "x\n"})

    report = run_loop(env=env, mode="building", branch="b", max_iterations=1)

    assert report.stop_reason == "iteration_cap"
    assert report.done == []
    assert commits_since_main(report) == []


def test_failure_counts_survive_a_rerun_without_dirtying_the_worktree(repo, env, llm):
    commit_plan(repo, plan_text("Hard one"))
    llm.script(save_file("BROKEN", "x\n"))
    first = run_loop(env=env, mode="building", branch="b", max_iterations=1, max_failures=2)
    assert first.blocked == []
    assert git(first.worktree, "status", "--porcelain") == ""
    assert commits_since_main(first) == []
    llm.script(save_file("BROKEN", "x\n"))

    second = run_loop(env=env, mode="building", branch="b", max_failures=2)

    assert second.blocked == ["T1: Hard one"]
    assert "(failures: 2)" in (second.worktree / "IMPLEMENTATION_PLAN.md").read_text()


def test_a_failed_task_leaves_no_stray_file_even_an_ignored_one(repo, env, llm):
    commit_plan(repo, plan_text("Add greeting"), extra={".gitignore": "*.log\n"})
    llm.script(save_file("debug.log", "x\n"), save_file("BROKEN", "x\n"))

    report = run_loop(env=env, mode="building", branch="b", max_iterations=1)

    assert not (report.worktree / "debug.log").exists()


def test_interrupting_a_build_leaves_a_clean_worktree_and_reports_it(repo, env, llm, monkeypatch):
    commit_plan(repo, plan_text("Add greeting"))

    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr("ralph_loop_agno.loop.run_tests", interrupted)
    report = run_loop(env=env, mode="building", branch="b")

    assert report.stop_reason == "interrupted"
    assert git(report.worktree, "status", "--porcelain") == ""


def test_loop_ends_with_failing_tests_when_no_task_is_pending(repo, env, llm):
    commit_plan(repo, plan_text("Add greeting", done=["T1"]), extra={"BROKEN": "x\n"})

    report = run_loop(env=env, mode="building", branch="b")

    assert report.stop_reason == "tests_failing"


def test_iteration_cap_stops_the_loop(repo, env, llm):
    commit_plan(repo, plan_text("One", "Two", "Three"))
    llm.script(save_file("app.txt", "1\n"))
    llm.script(save_file("app.txt", "2\n"))

    report = run_loop(env=env, mode="building", branch="b", max_iterations=2)

    assert report.stop_reason == "iteration_cap"
    assert report.iterations == 2
    assert report.remaining == ["T3: Three"]


def test_each_iteration_starts_without_history_from_earlier_ones(repo, env, llm):
    commit_plan(repo, plan_text("First thing", "Second thing"))
    llm.script(save_file("app.txt", "1\n"))
    llm.script(save_file("app.txt", "2\n"))

    run_loop(env=env, mode="building", branch="b")

    second_run = [r for r in llm.requests if "Second thing" in json.dumps(r["messages"])]
    assert second_run
    assert all("First thing" not in json.dumps(r["messages"]) for r in second_run)
