from ralph_helpers import commit_plan, plan_text, save_file

from ralph_loop_agno import run_loop


def test_skills_in_the_skills_folder_are_offered_to_the_model(repo, env, llm, tmp_path):
    skill = tmp_path / "skills" / "greeter"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: greeter\ndescription: Greets people.\n---\nSay hello.\n")
    commit_plan(repo, plan_text("Add greeting"))

    run_loop(env=env, mode="building", branch="b", max_iterations=1, skills_dir=tmp_path / "skills")

    request = llm.requests[0]
    tool_names = [t["function"]["name"] for t in request["tools"]]
    assert "get_skill_instructions" in tool_names
    assert "greeter" in str(request["messages"])


def test_file_tools_cannot_write_outside_the_worktree(repo, env, llm, tmp_path):
    commit_plan(repo, plan_text("Add greeting"))
    llm.script(save_file("../../escaped.txt", "x\n"))

    run_loop(env=env, mode="building", branch="b", max_iterations=1)

    assert not (tmp_path / "escaped.txt").exists()
    assert not (tmp_path / "target.ralph" / "escaped.txt").exists()


def shell(command: str) -> tuple[str, dict]:
    return "run_shell_command", {"command": command}


def test_shell_commands_run_inside_the_worktree(repo, env, llm):
    commit_plan(repo, plan_text("Add greeting"))
    llm.script(shell("echo hi > made.txt"))

    report = run_loop(env=env, mode="building", branch="b", max_iterations=1)

    assert (report.worktree / "made.txt").read_text() == "hi\n"


def test_shell_commands_cannot_reach_outside_the_worktree(repo, env, llm, tmp_path):
    outside = tmp_path / "escaped"
    commit_plan(repo, plan_text("Add greeting"))
    llm.script(
        shell(f"touch {outside}-absolute"),
        shell("touch ../../escaped-relative"),
        shell("cd .. && touch escaped-cd"),
        shell("touch ~/escaped-home"),
    )

    run_loop(env=env, mode="building", branch="b", max_iterations=1)

    assert not list(tmp_path.glob("escaped*"))
    assert not list((tmp_path / "target.ralph").glob("escaped*"))
    refusals = [m for r in llm.requests for m in r["messages"] if m["role"] == "tool"]
    assert len(refusals) >= 4 and all("refused" in str(m["content"]) for m in refusals[:4])
