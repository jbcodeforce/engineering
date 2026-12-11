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
    assert first == "docs/adr/0001-use-events.md" and second == "docs/adr/0002-use-a-queue.md"
    r = run("domain-modeling", "domain.py", "lint", cwd=repo)
    assert r.rc == 1 and "TODO" in r.out
    (repo / first).write_text("# Use events\n\nWe publish domain events because consumers vary.\n")
    (repo / second).write_text("# Use a queue\n\nA queue smooths load because traffic spikes.\n")
    assert run("domain-modeling", "domain.py", "lint", cwd=repo).rc == 0


def test_adr_new_context_is_relative_to_root(make_repo, tmp_path):
    repo = make_repo({"GLOSSARY.md": GLOSSARY})
    r = run("domain-modeling", "domain.py", "--root", str(repo), "adr", "new", "Local choice", "--context", "svc", cwd=tmp_path)
    assert r.out.strip() == "svc/docs/adr/0001-local-choice.md"


def test_forms_regex_handles_plurals():
    domain = load_module("domain-modeling", "domain.py")
    assert domain.is_known("Line items", {"line item"})
    assert domain.is_known("Queries", {"query"})
    assert not domain.is_known("Parcels", {"line item"})
