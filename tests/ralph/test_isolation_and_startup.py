import pytest
from ralph_helpers import commit_plan, git, plan_text, save_file

from ralph_loop_agno import RalphError, run_loop


def test_work_lands_on_a_ralph_branch_in_a_separate_worktree_and_leaves_the_owner_untouched(repo, env, llm):
    commit_plan(repo, plan_text("Add greeting"))
    (repo / "wip.txt").write_text("my uncommitted work\n")
    main_before = git(repo, "rev-parse", "main")
    llm.script(save_file("app.txt", "v1\n"))

    report = run_loop(env=env, mode="building", branch="feature")

    assert report.branch == "ralph/feature"
    assert git(report.worktree, "branch", "--show-current") == "ralph/feature"
    assert report.worktree != repo
    assert git(repo, "rev-parse", "main") == main_before
    assert git(repo, "branch", "--show-current") == "main"
    assert (repo / "wip.txt").read_text() == "my uncommitted work\n"
    assert (repo / "app.txt").read_text() == "v0\n"
    assert git(repo, "status", "--porcelain") == "?? wip.txt"


def test_a_generated_branch_name_starts_with_ralph(repo, env, llm):
    llm.script(save_file("IMPLEMENTATION_PLAN.md", plan_text("Add greeting")))

    report = run_loop(env=env, mode="planning")

    assert report.branch.startswith("ralph/")
    assert len(report.branch) > len("ralph/")


def test_rerunning_on_an_existing_branch_resumes_from_the_plan(repo, env, llm):
    commit_plan(repo, plan_text("First thing", "Second thing"))
    llm.script(save_file("app.txt", "1\n"))
    first = run_loop(env=env, mode="building", branch="resume", max_iterations=1)
    assert first.remaining == ["T2: Second thing"]
    llm.requests.clear()
    llm.script(save_file("app.txt", "2\n"))

    second = run_loop(env=env, mode="building", branch="resume")

    assert second.stop_reason == "complete"
    assert second.done == ["T1: First thing", "T2: Second thing"]
    assert git(second.worktree, "log", "--format=%s", "main..HEAD").splitlines() == [
        "feat: Second thing (T2)",
        "feat: First thing (T1)",
    ]
    assert not any("First thing" in str(r["messages"]) for r in llm.requests)


def test_resuming_discards_work_left_half_done_by_an_interrupted_run(repo, env, llm):
    commit_plan(repo, plan_text("Add greeting"))
    first = run_loop(env=env, mode="building", branch="resume", max_iterations=0)
    (first.worktree / "app.txt").write_text("half done\n")
    llm.script(save_file("app.txt", "v1\n"))

    second = run_loop(env=env, mode="building", branch="resume")

    assert second.stop_reason == "complete"
    assert (second.worktree / "app.txt").read_text() == "v1\n"


@pytest.mark.parametrize("missing", ["LLM_BASE_URL", "LLM_MODEL", "WORKSPACE_DIR"])
def test_missing_required_variable_is_named_in_the_error(env, missing):
    del env[missing]

    with pytest.raises(RalphError, match=missing):
        run_loop(env=env, mode="building")


def test_unreachable_endpoint_fails_fast_with_a_clear_message(repo, env):
    env["LLM_BASE_URL"] = "http://127.0.0.1:1/v1"

    with pytest.raises(RalphError, match="unreachable"):
        run_loop(env=env, mode="planning", branch="x")


def test_target_that_is_not_a_git_repository_is_refused(tmp_path, env):
    plain = tmp_path / "plain"
    plain.mkdir()
    env["WORKSPACE_DIR"] = str(plain)

    with pytest.raises(RalphError, match="not a git repository"):
        run_loop(env=env, mode="planning", branch="x")


def test_building_mode_refuses_to_run_without_a_test_command(repo, env):
    (repo / "AGENTS.md").write_text("# Target\n")
    git(repo, "commit", "-am", "chore: drop test command")

    with pytest.raises(RalphError, match="test command"):
        run_loop(env=env, mode="building", branch="x")


def test_a_reused_worktree_path_on_another_branch_is_refused(repo, env, llm):
    stray = repo.parent / "target.ralph" / "b"
    git(repo, "worktree", "add", "-b", "other", str(stray), "main")

    with pytest.raises(RalphError, match="expected ralph/b"):
        run_loop(env=env, mode="planning", branch="b")
