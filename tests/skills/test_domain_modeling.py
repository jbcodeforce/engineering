"""domain-modeling: domain.py contexts, lint, usage, show and adr new."""

from __future__ import annotations

import json

import pytest

from conftest import load_module, run

GLOSSARY = """# Ordering

How orders are taken.

## Language

**Order**:
A customer's request to buy. It holds **Line items**.
_Avoid_: Purchase

**Line item**:
One product and a quantity within an **Order**.
"""


def test_single_context(make_repo):
    repo = make_repo({"GLOSSARY.md": GLOSSARY})
    r = run("domain-modeling", "domain.py", "contexts", cwd=repo)
    assert r.rc == 0
    assert "mode: single" in r.out and "GLOSSARY.md" in r.out


def test_multi_context_from_domain_map(make_repo):
    """DOMAIN_MAP.md is the one map name (F: map renamed everywhere)."""
    repo = make_repo({"DOMAIN_MAP.md": "# Domain Map\n\n## Contexts\n\n- [Ordering](./svc/GLOSSARY.md): orders\n", "svc/GLOSSARY.md": GLOSSARY})
    r = run("domain-modeling", "domain.py", "contexts", cwd=repo)
    assert r.rc == 0
    assert "mode: multi" in r.out and "Ordering" in r.out


def test_broken_map_link_is_an_error(make_repo):
    repo = make_repo({"DOMAIN_MAP.md": "- [Ghost](./nope/GLOSSARY.md): x\n"})
    r = run("domain-modeling", "domain.py", "contexts", cwd=repo)
    assert r.rc == 1 and "missing" in r.out


def test_root_option_inspects_another_project(make_repo, tmp_path):
    repo = make_repo({"GLOSSARY.md": GLOSSARY})
    r = run("domain-modeling", "domain.py", "--root", str(repo), "contexts", cwd=tmp_path)
    assert r.rc == 0 and "mode: single" in r.out


def test_root_must_be_a_directory(tmp_path):
    r = run("domain-modeling", "domain.py", "--root", str(tmp_path / "nope"), "contexts")
    assert r.rc == 2


def test_lint_clean_glossary(make_repo):
    repo = make_repo({"GLOSSARY.md": GLOSSARY})
    r = run("domain-modeling", "domain.py", "lint", cwd=repo)
    assert r.rc == 0 and "ERROR" not in r.out


def test_lint_missing_language_section_is_error(make_repo):
    repo = make_repo({"GLOSSARY.md": "# Ordering\n\nText.\n"})
    r = run("domain-modeling", "domain.py", "lint", cwd=repo)
    assert r.rc == 1 and "Language" in r.out


def test_lint_accepts_plural_reference_to_a_defined_term(make_repo):
    """Regression F7: `**Line items**` refers to `Line item`; it must not warn."""
    repo = make_repo({"GLOSSARY.md": GLOSSARY})
    assert "not a defined term" not in run("domain-modeling", "domain.py", "lint", cwd=repo).out


def test_lint_still_warns_on_unknown_bold_reference(make_repo):
    repo = make_repo({"GLOSSARY.md": GLOSSARY.replace("**Line items**", "**Parcels**")})
    assert "'Parcels', which is not a defined term" in run("domain-modeling", "domain.py", "lint", cwd=repo).out


def test_lint_flags_term_defined_and_avoided(make_repo):
    repo = make_repo({"GLOSSARY.md": GLOSSARY + "\n**Purchase**:\nA buy.\n"})
    r = run("domain-modeling", "domain.py", "lint", cwd=repo)
    assert r.rc == 1 and "also listed under _Avoid_" in r.out


@pytest.mark.parametrize(("text", "hits"), [("Each purchase is stored.", 1), ("Purchases are stored.", 1), ("Nothing here.", 0)])
def test_usage_finds_avoid_synonyms_including_plurals(make_repo, text, hits):
    repo = make_repo({"GLOSSARY.md": GLOSSARY, "notes.md": text + "\n"})
    r = run("domain-modeling", "domain.py", "usage", "Order", "--json", cwd=repo)
    assert len(json.loads(r.out)["terms"][0]["avoid_hits"]) == hits


def test_usage_counts_plural_canonical_term(make_repo):
    repo = make_repo({"GLOSSARY.md": GLOSSARY, "notes.md": "Only orders here.\n"})
    r = run("domain-modeling", "domain.py", "usage", "Order", "--json", cwd=repo)
    assert json.loads(r.out)["terms"][0]["canonical_files"] == 1


def test_show_lists_terms(make_repo):
    repo = make_repo({"GLOSSARY.md": GLOSSARY})
    r = run("domain-modeling", "domain.py", "show", "Order", cwd=repo)
    assert "Order" in r.out and "avoid: Purchase" in r.out


def test_adr_new_numbers_sequentially_and_lint_flags_placeholder(make_repo):
    repo = make_repo({"GLOSSARY.md": GLOSSARY})
    first = run("domain-modeling", "domain.py", "adr", "new", "Use events", cwd=repo).out.strip()
    second = run("domain-modeling", "domain.py", "adr", "new", "Use a queue", cwd=repo).out.strip()
    assert first == ".agents/adr/0001-use-events.md" and second == ".agents/adr/0002-use-a-queue.md"
    r = run("domain-modeling", "domain.py", "lint", cwd=repo)
    assert r.rc == 1 and "TODO" in r.out
    (repo / first).write_text("# Use events\n\nWe publish domain events because consumers vary.\n")
    (repo / second).write_text("# Use a queue\n\nA queue smooths load because traffic spikes.\n")
    assert run("domain-modeling", "domain.py", "lint", cwd=repo).rc == 0


def test_adr_new_context_is_relative_to_root(make_repo, tmp_path):
    repo = make_repo({"GLOSSARY.md": GLOSSARY})
    r = run("domain-modeling", "domain.py", "--root", str(repo), "adr", "new", "Local choice", "--context", "svc", cwd=tmp_path)
    assert r.out.strip() == "svc/.agents/adr/0001-local-choice.md"


def test_forms_regex_handles_plurals():
    domain = load_module("domain-modeling", "domain.py")
    assert domain.is_known("Line items", {"line item"})
    assert domain.is_known("Queries", {"query"})
    assert not domain.is_known("Parcels", {"line item"})


def test_lint_says_ok_when_clean_and_counts_findings_otherwise(make_repo):
    """F11: a clean run is distinguishable from a silent failure."""
    assert "ok: 1 glossary file(s)" in run("domain-modeling", "domain.py", "lint", cwd=make_repo({"GLOSSARY.md": GLOSSARY})).out
    bad = run("domain-modeling", "domain.py", "lint", cwd=make_repo({"GLOSSARY.md": "# Ordering\n\nText.\n"}, name="bad"))
    assert bad.rc == 1 and "1 error(s)" in bad.out


def test_contexts_prints_the_adr_context_value(make_repo):
    """F16: the value to pass to `adr new --context` is printed, so nobody guesses."""
    repo = make_repo({"DOMAIN_MAP.md": "- [Svc](./tools/svc/GLOSSARY.md): s\n", "tools/svc/GLOSSARY.md": GLOSSARY})
    out = run("domain-modeling", "domain.py", "contexts", cwd=repo).out
    assert "(adr new --context tools/svc)" in out and "(adr new, no --context)" in out
    made = run("domain-modeling", "domain.py", "adr", "new", "Owned here", "--context", "tools/svc", cwd=repo).out.strip()
    assert made == "tools/svc/.agents/adr/0001-owned-here.md"


def test_usage_ignores_generated_fixture_and_agent_note_files(make_repo):
    """F10: hits in fixtures, generated files and agent plan folders are noise."""
    repo = make_repo({"GLOSSARY.md": GLOSSARY, "src/real.md": "A purchase.\n", "tests/fixtures/x.md": "purchase\n", ".bob/plans/p.md": "purchase\n", "manifest.json": "purchase\n"})
    hits = json.loads(run("domain-modeling", "domain.py", "usage", "Order", "--json", cwd=repo).out)["terms"][0]["avoid_hits"]
    assert [h["where"] for h in hits] == ["src/real.md:1"]


def test_usage_caps_listed_hits_but_counts_all(make_repo):
    repo = make_repo({"GLOSSARY.md": GLOSSARY, "notes.md": "".join(f"purchase {i}\n" for i in range(30))})
    entry = json.loads(run("domain-modeling", "domain.py", "usage", "Order", "--json", "--max-hits", "5", cwd=repo).out)["terms"][0]
    assert len(entry["avoid_hits"]) == 5 and entry["avoid_hits_total"] == 30
    assert "25 more" in run("domain-modeling", "domain.py", "usage", "Order", "--max-hits", "5", cwd=repo).out


def test_usage_exclude_glob(make_repo):
    repo = make_repo({"GLOSSARY.md": GLOSSARY, "a/notes.md": "purchase\n", "b/notes.md": "purchase\n"})
    entry = json.loads(run("domain-modeling", "domain.py", "usage", "Order", "--json", "--exclude", "a/*", cwd=repo).out)["terms"][0]
    assert [h["where"] for h in entry["avoid_hits"]] == ["b/notes.md:1"]


def test_file_line_citations_do_not_count_as_sentences(make_repo):
    """F17: an ADR with `file:line` citations stays within the 1-3 sentence limit."""
    adr = "# Choice\n\nStatements are generated (`tools/flink/deploy.py:1-15`), so an ORM adds nothing. Raw SQL stays simple (`tools/flink/state.py:40`). Revisit if that changes.\n"
    repo = make_repo({"GLOSSARY.md": GLOSSARY, ".agents/adr/0001-choice.md": adr})
    assert "exceeds" not in run("domain-modeling", "domain.py", "lint", cwd=repo).out
