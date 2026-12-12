"""Every skill: valid frontmatter, links, scripts compatible with the declared Python."""

from __future__ import annotations

import ast
import re

import pytest

from conftest import SKILLS, run

SKILL_DIRS = sorted(p.parent for p in SKILLS.glob("*/SKILL.md"))
SCRIPTS = sorted(p for d in SKILL_DIRS for p in d.glob("*.py"))
FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)


def ids(paths):
    return [p.name if p.is_dir() else f"{p.parent.name}/{p.name}" for p in paths]


def test_skills_exist():
    assert len(SKILL_DIRS) >= 10


@pytest.mark.parametrize("skill", SKILL_DIRS, ids=ids(SKILL_DIRS))
def test_frontmatter(skill):
    text = (skill / "SKILL.md").read_text()
    m = FRONTMATTER.match(text)
    assert m, "SKILL.md must start with YAML frontmatter"
    fields = dict(re.findall(r"^([\w-]+):\s*(.*)$", m.group(1), re.MULTILINE))
    assert fields.get("name") == skill.name
    assert fields.get("description"), "description is required"


@pytest.mark.parametrize("skill", SKILL_DIRS, ids=ids(SKILL_DIRS))
def test_lint_skill_has_no_errors(skill):
    r = run("writing-for-agents", "lint_skill.py", str(skill))
    assert r.rc == 0, r.text


@pytest.mark.parametrize("script", SCRIPTS, ids=ids(SCRIPTS))
def test_script_syntax_is_python39(script):
    """Agents may run `python3` 3.9: no 3.10+ syntax, and tomllib only behind a guard."""
    source = script.read_text()
    tree = ast.parse(source, feature_version=(3, 9))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(a.name == "tomllib" for a in node.names):
            guarded = any(isinstance(t, ast.Try) and node in ast.walk(t) for t in ast.walk(tree))
            assert guarded, "tomllib needs a try/except ImportError fallback"


@pytest.mark.parametrize("script", SCRIPTS, ids=ids(SCRIPTS))
def test_script_help_runs(script):
    r = run(script.parent.name, script.name, "--help")
    assert r.rc == 0, r.text
    assert "usage" in r.text.lower()


def test_reverse_engineer_adr_reads_the_adr_format_without_starting_domain_modeling():
    """The domain-modeling skill is interactive (a human step); reverse-engineer-adr only reads its file and runs its script."""
    skill = SKILLS / "reverse-engineer-adr" / "SKILL.md"
    text = skill.read_text()
    assert "Skill tool" not in text and "call the Skill" not in text
    assert (skill.parent / "../domain-modeling/ADR-FORMAT.md").resolve().is_file()
    assert (skill.parent / "../domain-modeling/domain.py").resolve().is_file()
    assert "../domain-modeling/domain.py" in text
