from ralph_helpers import commit_plan, plan_text, save_file

from ralph_loop_agno import run_loop


def test_skills_in_the_skills_folder_are_offered_to_the_model(repo, env, llm, tmp_path, monkeypatch):
    skill = tmp_path / "skills" / "greeter"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: greeter\ndescription: Greets people.\n---\nSay hello.\n")
    monkeypatch.setenv("RALPH_SKILLS_DIR", str(tmp_path / "skills"))
    commit_plan(repo, plan_text("Add greeting"))

    run_loop(env=env, mode="building", branch="b", max_iterations=1)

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
