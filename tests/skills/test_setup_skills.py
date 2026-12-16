"""setup-skills: explore.py findings and apply.py writes."""

from __future__ import annotations

import json

from conftest import git, run

import pytest


@pytest.fixture(autouse=True)
def offline_gh(fake_gh):
    """No test talks to GitHub: `gh` is a stub that fails every call unless a test installs its own responses."""
    fake_gh({})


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
        assert (repo / ".agents" / name).is_file(), name
    agents = (repo / "AGENTS.md").read_text()
    assert "## Agent skills" in agents and ".agents/triage-labels.md" in agents


def test_apply_is_idempotent_and_replaces_only_its_block(make_repo):
    repo = github_repo(make_repo, {"AGENTS.md": "# Agents\n\nKeep me.\n\n## Other\n\nStay.\n"})
    run("setup-skills", "apply.py", cwd=repo)
    run("setup-skills", "apply.py", "--force", cwd=repo)
    text = (repo / "AGENTS.md").read_text()
    assert text.count("## Agent skills") == 1 and "Keep me." in text and "## Other\n\nStay." in text


def test_dry_run_writes_nothing(make_repo):
    repo = github_repo(make_repo)
    r = run("setup-skills", "apply.py", "--dry-run", cwd=repo)
    assert r.rc == 0 and "DRY RUN" in r.out and not (repo / ".agents").exists()


def test_existing_docs_are_skipped_without_force(make_repo):
    repo = github_repo(make_repo, {".agents/issue-tracker.md": "mine\n"})
    run("setup-skills", "apply.py", cwd=repo)
    assert (repo / ".agents/issue-tracker.md").read_text() == "mine\n"


def test_multi_context_layout_when_several_glossaries_exist(make_repo):
    repo = github_repo(make_repo, {"DOMAIN_MAP.md": "- [A](./a/GLOSSARY.md): a\n- [B](./b/GLOSSARY.md): b\n", "a/GLOSSARY.md": GLOSS, "b/GLOSSARY.md": GLOSS})
    run("setup-skills", "apply.py", cwd=repo)
    assert "Multi-context: see `DOMAIN_MAP.md` and `.agents/domain.md`." in (repo / "AGENTS.md").read_text()


def test_no_agent_file_asks_the_user(make_repo):
    repo = make_repo({"a.txt": "x"})
    git(repo, "remote", "add", "origin", "https://github.com/o/r.git")
    r = run("setup-skills", "apply.py", cwd=repo)
    assert r.rc == 2 and "--agent-file" in r.err


def test_legacy_map_names_are_offered_for_rename_to_domain_map(make_repo):
    repo = github_repo(make_repo, {"CONTEXT-MAP.md": "x\n", "GLOSSARY-MAP.md": "y\n"})
    legacy = json.loads(run("setup-skills", "explore.py", "--json", "--root", str(repo)).out)["legacy_domain_files"]
    assert {i["to"] for i in legacy} == {"DOMAIN_MAP.md"}


def test_explore_finds_adr_dirs_in_every_context(make_repo):
    """ADR dirs are detected wherever they live — the root, each context's
    `.agents/adr`, the legacy `src/*/docs/adr` — but never inside SKIP_DIRS noise."""
    repo = github_repo(
        make_repo,
        {
            ".agents/adr/0000-root.md": "# Root\n",
            "tools/flink/.agents/adr/0001-generate-sql.md": "# Generate SQL\n",
            "src/legacy/docs/adr/0002-raw-rows.md": "# Raw rows\n",
            ".scratch/x/.agents/adr/0003-hidden.md": "# Hidden\n",
        },
    )
    info = json.loads(run("setup-skills", "explore.py", "--json", "--root", str(repo)).out)
    assert info["adr_dirs"] == [".agents/adr", "src/legacy/docs/adr", "tools/flink/.agents/adr"]
    assert info["bounded_contexts"] == ["src/legacy", "tools/flink"]


def test_triage_labels_override(make_repo):
    repo = github_repo(make_repo)
    run("setup-skills", "apply.py", "--label", "needs-triage=bug:triage", cwd=repo)
    assert "`bug:triage`" in (repo / ".agents/triage-labels.md").read_text()


def test_explore_sees_the_triage_skill_installed(make_repo):
    """The repo ships a `triage` skill next to setup-skills, so explore reports it installed."""
    repo = github_repo(make_repo)
    info = json.loads(run("setup-skills", "explore.py", "--json", "--root", str(repo)).out)
    assert info["triage_skill"]["installed"] is True
    assert info["triage_skill"]["location"].endswith("skills/triage")
    assert "`triage` skill installed: yes" in run("setup-skills", "explore.py", "--root", str(repo)).out


def test_single_context_block_is_a_sentence(make_repo):
    """F4: the block read "single-context. See ..." in lowercase."""
    repo = github_repo(make_repo)
    run("setup-skills", "apply.py", cwd=repo)
    assert "Single-context. See `.agents/domain.md`." in (repo / "AGENTS.md").read_text()


def test_dry_run_names_the_contexts_and_the_claude_md_status(make_repo):
    """F5: the dry run shows what it detected, so the layout can be verified without reading the repo."""
    repo = github_repo(make_repo, {"DOMAIN_MAP.md": "- [A](./a/GLOSSARY.md): a\n- [B](./b/GLOSSARY.md): b\n", "a/GLOSSARY.md": GLOSS, "b/GLOSSARY.md": GLOSS})
    out = run("setup-skills", "apply.py", "--dry-run", cwd=repo).out
    assert "contexts: a, b" in out and "CLAUDE.md: absent" in out
    (repo / "CLAUDE.md").write_text("# Claude\n")
    assert "CLAUDE.md: does not reference AGENTS.md" in run("setup-skills", "apply.py", "--dry-run", cwd=repo).out
    (repo / "CLAUDE.md").write_text("@AGENTS.md\n")
    assert "CLAUDE.md: references AGENTS.md" in run("setup-skills", "apply.py", "--dry-run", cwd=repo).out


def test_domain_template_does_not_assume_src_contexts(make_repo):
    """F3: contexts live wherever DOMAIN_MAP.md links them."""
    repo = github_repo(make_repo)
    run("setup-skills", "apply.py", cwd=repo)
    template = (repo / ".agents/domain.md").read_text()
    assert "src/<context>" not in template and "<context-dir>/" in template


ALL_LABELS = '[{"name":"needs-triage"},{"name":"needs-info"},{"name":"ready-for-agent"},{"name":"ready-for-human"},{"name":"wontfix"}]'


def test_existing_github_labels_are_not_proposed_for_creation(make_repo, fake_gh):
    fake_gh({"label list": ALL_LABELS})
    repo = github_repo(make_repo)
    out = run("setup-skills", "apply.py", "--dry-run", "--create-labels", cwd=repo).out
    assert "labels: 5 of 5 already exist" in out and "labels: nothing to create" in out
    assert "label create" not in out


def test_only_missing_labels_are_created(make_repo, fake_gh):
    log = fake_gh({"label list": '[{"name":"Needs-Triage"},{"name":"wontfix"}]'})
    repo = github_repo(make_repo)
    dry = run("setup-skills", "apply.py", "--dry-run", cwd=repo).out
    assert "2 of 5 already exist" in dry and "missing: needs-info, ready-for-agent, ready-for-human" in dry and "re-run with --create-labels" in dry
    run("setup-skills", "apply.py", "--create-labels", cwd=repo)
    created = [ln for ln in log.read_text().splitlines() if ln.startswith("label create")]
    assert created == ["label create needs-info", "label create ready-for-agent", "label create ready-for-human"]


def test_unlistable_labels_are_reported_not_assumed(make_repo, fake_gh):
    fake_gh({})  # the stub fails every unexpected call, like an unauthenticated gh
    out = run("setup-skills", "apply.py", "--dry-run", cwd=github_repo(make_repo)).out
    assert "could not list them with gh" in out
