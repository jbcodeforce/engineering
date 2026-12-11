"""setup-skills: explore.py findings and apply.py writes."""

from __future__ import annotations

import json

from conftest import git, run

GLOSS = "# C\n\nD.\n\n## Language\n\n**T**:\nA term.\n"


def github_repo(make_repo, files=None):
    repo = make_repo({"AGENTS.md": "# Agents\n", **(files or {})})
    git(repo, "remote", "add", "origin", "https://github.com/o/r.git")
    return repo


def test_explore_recommends_github_from_the_remote(make_repo):
    r = run("setup-skills", "explore.py", "--json", "--root", str(github_repo(make_repo)))
    rec = json.loads(r.out)["recommendations"]
    assert rec["A_issue_tracker"]["answer"] == "GitHub"
    assert not rec["B_triage_labels"]["skip"], "labels are always on: to-spec, to-tickets and code-review read them"


def test_apply_writes_tracker_labels_domain_docs_and_the_block(make_repo):
    repo = github_repo(make_repo)
    r = run("setup-skills", "apply.py", cwd=repo)
    assert r.rc == 0
    for name in ("issue-tracker.md", "triage-labels.md", "domain.md"):
        assert (repo / "docs/agents" / name).is_file(), name
    agents = (repo / "AGENTS.md").read_text()
    assert "## Agent skills" in agents and "docs/agents/triage-labels.md" in agents


def test_apply_is_idempotent_and_replaces_only_its_block(make_repo):
    repo = github_repo(make_repo, {"AGENTS.md": "# Agents\n\nKeep me.\n\n## Other\n\nStay.\n"})
    run("setup-skills", "apply.py", cwd=repo)
    run("setup-skills", "apply.py", "--force", cwd=repo)
    text = (repo / "AGENTS.md").read_text()
    assert text.count("## Agent skills") == 1 and "Keep me." in text and "## Other\n\nStay." in text


def test_dry_run_writes_nothing(make_repo):
    repo = github_repo(make_repo)
    r = run("setup-skills", "apply.py", "--dry-run", cwd=repo)
    assert r.rc == 0 and "DRY RUN" in r.out and not (repo / "docs/agents").exists()


def test_existing_docs_are_skipped_without_force(make_repo):
    repo = github_repo(make_repo, {"docs/agents/issue-tracker.md": "mine\n"})
    run("setup-skills", "apply.py", cwd=repo)
    assert (repo / "docs/agents/issue-tracker.md").read_text() == "mine\n"


def test_multi_context_layout_when_several_glossaries_exist(make_repo):
    repo = github_repo(make_repo, {"DOMAIN_MAP.md": "- [A](./a/GLOSSARY.md): a\n- [B](./b/GLOSSARY.md): b\n", "a/GLOSSARY.md": GLOSS, "b/GLOSSARY.md": GLOSS})
    run("setup-skills", "apply.py", cwd=repo)
    assert "multi-context" in (repo / "AGENTS.md").read_text()


def test_no_agent_file_asks_the_user(make_repo):
    repo = make_repo({"a.txt": "x"})
    git(repo, "remote", "add", "origin", "https://github.com/o/r.git")
    r = run("setup-skills", "apply.py", cwd=repo)
    assert r.rc == 2 and "--agent-file" in r.err


def test_legacy_map_names_are_offered_for_rename_to_domain_map(make_repo):
    repo = github_repo(make_repo, {"CONTEXT-MAP.md": "x\n", "GLOSSARY-MAP.md": "y\n"})
    legacy = json.loads(run("setup-skills", "explore.py", "--json", "--root", str(repo)).out)["legacy_domain_files"]
    assert {i["to"] for i in legacy} == {"DOMAIN_MAP.md"}


def test_triage_labels_override(make_repo):
    repo = github_repo(make_repo)
    run("setup-skills", "apply.py", "--label", "needs-triage=bug:triage", cwd=repo)
    assert "`bug:triage`" in (repo / "docs/agents/triage-labels.md").read_text()


def test_explore_sees_the_triage_skill_installed(make_repo):
    """The repo ships a `triage` skill next to setup-skills, so explore reports it installed."""
    repo = github_repo(make_repo)
    info = json.loads(run("setup-skills", "explore.py", "--json", "--root", str(repo)).out)
    assert info["triage_skill"]["installed"] is True
    assert info["triage_skill"]["location"].endswith("skills/triage")
    assert "`triage` skill installed: yes" in run("setup-skills", "explore.py", "--root", str(repo)).out
