"""to-spec: lint_spec.py, preflight.py and publish.py."""

from __future__ import annotations

import json

from conftest import run

LOCAL = {".agents/issue-tracker.md": "# Issue tracker: Local Markdown\n"}


def lint(tmp_path, text, *args):
    p = tmp_path / "spec.md"
    p.write_text(text)
    return run("to-spec", "lint_spec.py", str(p), "--json", *args)


def test_valid_spec_passes(tmp_path, valid_spec):
    r = lint(tmp_path, valid_spec)
    assert r.rc == 0 and json.loads(r.out)["stories"] == 3


def test_missing_section_is_an_error(tmp_path, valid_spec):
    r = lint(tmp_path, valid_spec.replace("## Out of Scope\n\nScheduled exports.\n\n", ""))
    assert r.rc == 1 and "missing section: ## Out of Scope" in r.out


def test_sections_out_of_order(tmp_path, valid_spec):
    swapped = valid_spec.replace("## Problem Statement", "## TMP").replace("## Solution", "## Problem Statement").replace("## TMP", "## Solution")
    assert "out of order" in lint(tmp_path, swapped).out


def test_story_form_and_count(tmp_path, valid_spec):
    r = lint(tmp_path, valid_spec.replace("1. As an analyst, I want to export rows, so that I can use them elsewhere", "1. Export rows"))
    assert r.rc == 1 and "story not in 'As a X, I want Y, so that Z' form" in r.out


def test_file_paths_in_decisions_are_flagged(tmp_path, valid_spec):
    r = lint(tmp_path, valid_spec.replace("An exporter module", "The file src/export/csv.py"))
    assert "src/export/csv.py" in r.out


def test_preflight_reports_tracker_labels_glossary_and_adrs(make_repo):
    repo = make_repo({**LOCAL, "GLOSSARY.md": "# C\n\nD.\n\n## Language\n\n**Order**:\nA buy.\n", ".agents/adr/0001-x.md": "# X\n\nBecause.\n",
                      ".agents/triage-labels.md": "| Label in skills | Label in our tracker | M |\n|--|--|--|\n| `ready-for-agent` | `afk` | x |\n"})
    r = run("to-spec", "preflight.py", "--json", cwd=repo)
    info = json.loads(r.out)
    assert r.rc == 0 and info["tracker"] == "local"
    assert info["labels"]["ready-for-agent"] == "afk" and "Order" in info["glossary"]["terms"]
    assert info["adrs"] == [".agents/adr/0001-x.md"]


def test_publish_local_files_the_spec_with_ready_for_agent(make_repo, tmp_path, valid_spec):
    repo = make_repo(LOCAL)
    spec = tmp_path / "spec.md"
    spec.write_text(valid_spec)
    r = run("to-spec", "publish.py", str(spec), "--title", "CSV export", cwd=repo)
    assert r.rc == 0 and r.out.strip() == ".scratch/csv-export/spec.md"
    assert (repo / r.out.strip()).read_text().startswith("Status: ready-for-agent\n\n# CSV export")


def test_open_questions_file_the_spec_as_needs_info(make_repo, tmp_path, valid_spec):
    repo = make_repo(LOCAL)
    spec = tmp_path / "spec.md"
    spec.write_text(valid_spec + "\n### Open Questions\n\n- Which delimiter?\n")
    run("to-spec", "publish.py", str(spec), "--title", "Needs answers", cwd=repo)
    assert (repo / ".scratch/needs-answers/spec.md").read_text().startswith("Status: needs-info\n")


def test_publish_refuses_a_spec_with_lint_errors(make_repo, tmp_path):
    spec = tmp_path / "spec.md"
    spec.write_text("# nothing\n")
    r = run("to-spec", "publish.py", str(spec), "--title", "Bad", cwd=make_repo(LOCAL))
    assert r.rc == 1 and "refusing to publish" in r.err


def test_publish_requires_a_configured_tracker(make_repo, tmp_path, valid_spec):
    spec = tmp_path / "spec.md"
    spec.write_text(valid_spec)
    r = run("to-spec", "publish.py", str(spec), "--title", "X", cwd=make_repo({"a.txt": "x"}))
    assert r.rc == 2 and "setup-skills" in r.err



def test_preflight_reads_glossaries_and_adrs_of_every_context_in_the_map(make_repo):
    """Regression F25: contexts listed in DOMAIN_MAP.md can live anywhere, not only under src/."""
    repo = make_repo({**LOCAL, "DOMAIN_MAP.md": "- [Svc](./tools/svc/GLOSSARY.md): s\n",
                      "tools/svc/GLOSSARY.md": "# S\n\nD.\n\n## Language\n\n**Widget**:\nA part.\n", "tools/svc/.agents/adr/0001-x.md": "# X\n\nBecause.\n"})
    info = json.loads(run("to-spec", "preflight.py", "--json", cwd=repo).out)
    assert "Widget" in info["glossary"]["terms"] and info["adrs"] == ["tools/svc/.agents/adr/0001-x.md"]
