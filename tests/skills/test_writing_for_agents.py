"""writing-for-agents: lint_skill.py catches the mechanical rules."""

from __future__ import annotations

import json

from conftest import run


def skill(tmp_path, name="demo", *, frontmatter=None, body="Do the thing.\n", extra=None):
    d = tmp_path / name
    d.mkdir()
    fm = frontmatter if frontmatter is not None else f'name: {name}\ndescription: "Do a thing."\ndisable-model-invocation: true'
    (d / "SKILL.md").write_text(f"---\n{fm}\n---\n\n{body}")
    for fname, text in (extra or {}).items():
        (d / fname).write_text(text)
    return d


def lint(d):
    r = run("writing-for-agents", "lint_skill.py", str(d), "--json")
    return r.rc, json.loads(r.out) if r.out.strip().startswith(("[", "{")) else r.out


def messages(result):
    return json.dumps(result)


def test_clean_skill_passes(tmp_path):
    rc, _ = lint(skill(tmp_path))
    assert rc == 0


def test_name_must_match_folder(tmp_path):
    rc, res = lint(skill(tmp_path, frontmatter='name: other\ndescription: "x"'))
    assert rc == 1 and "name" in messages(res)


def test_missing_description_is_an_error(tmp_path):
    rc, _ = lint(skill(tmp_path, frontmatter="name: demo"))
    assert rc == 1


def test_broken_relative_link_is_an_error(tmp_path):
    rc, res = lint(skill(tmp_path, body="See [more](MISSING.md).\n"))
    assert rc == 1 and "MISSING.md" in messages(res)


def test_negation_is_a_warning_not_an_error(tmp_path):
    rc, res = lint(skill(tmp_path, body="Do not do that.\n"))
    assert rc == 0 and "negation" in messages(res)


def test_unreadable_path_exits_2(tmp_path):
    assert run("writing-for-agents", "lint_skill.py", str(tmp_path / "nope")).rc == 2
