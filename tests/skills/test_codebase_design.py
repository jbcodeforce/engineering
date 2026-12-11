"""codebase-design: survey.py ranks deepening candidates."""

from __future__ import annotations

import json

from conftest import run

WIDE = "\n".join(f"def op{i}(a, b):\n    return a + b + {i}\n" for i in range(18))  # 18 callables, 36 params -> surface 54

FILES = {
    "app/__init__.py": "",
    "app/core.py": "def price(items):\n    total = 0\n    for i in items:\n        if i.get('taxable'):\n            total += i['price'] * 1.2\n        else:\n            total += i['price']\n    return round(total, 2)\n",
    "app/thin.py": "from app import core\n\ndef a(x):\n    return core.price(x)\n\ndef b(x, y):\n    return core.price(x + y)\n\ndef c(x, y, z):\n    return core.price([x, y, z])\n",
    "app/wide.py": WIDE,
    "app/cli.py": "import argparse\n\ndef a(x):\n    return x\n\ndef b(x):\n    return x\n\ndef c(x, y):\n    return x\n\ndef main(a1, a2, a3, a4, a5, a6, a7, a8, a9):\n    parser = argparse.ArgumentParser()\n    return parser\n",
    "app/one.py": "def render(a):\n    return str(a) + 'x'\n",
    "app/two.py": "def render(a):\n    return str(a) + 'y'\n",
    "tests/test_x.py": "def test_x():\n    assert True\n",
}


def survey(repo):
    r = run("codebase-design", "survey.py", "--root", str(repo), "--json")
    assert r.rc == 0, r.text
    return {m["module"]: m for m in json.loads(r.out)["ranked"]}, json.loads(r.out)


def test_flags(make_repo):
    mods, _ = survey(make_repo(FILES))
    assert mods["app.thin"]["shallow"] and mods["app.thin"]["passthrough"] == ["a", "b", "c"]
    assert mods["app.wide"]["wide"]
    assert not mods["app.core"]["shallow"] and not mods["app.core"]["wide"]


def test_cli_entry_points_are_never_shallow(make_repo):
    """Regression F19: Typer/argparse shells inflate their interface by design."""
    mods, _ = survey(make_repo(FILES))
    assert mods["app.cli"]["entrypoint"] and not mods["app.cli"]["shallow"] and not mods["app.cli"]["wide"]
    assert mods["app.cli"]["wide_functions"] == ["main(9)"]


def test_duplicate_public_names_are_listed(make_repo):
    _, info = survey(make_repo(FILES))
    assert info["duplicates"]["render"] == ["app.one", "app.two"]


def test_tests_are_excluded(make_repo):
    mods, _ = survey(make_repo(FILES))
    assert not any(m.startswith("tests") for m in mods)


def test_text_report_names_empty_sections(make_repo):
    """Regression F20: an empty cluster section says `none` instead of vanishing."""
    r = run("codebase-design", "survey.py", "--root", str(make_repo({"app/core.py": FILES["app/core.py"]})))
    assert "## Clusters of shallow modules" in r.out and "none" in r.out


def test_shallow_modules_that_import_each_other_form_a_cluster(make_repo):
    files = {
        "p/__init__.py": "",
        "p/a.py": "from p import b\n\ndef f1(x):\n    return b.g1(x)\n\ndef f2(x):\n    return b.g2(x)\n\ndef f3(x, y):\n    return b.g1(y)\n",
        "p/b.py": "def g1(x):\n    return x\n\ndef g2(x):\n    return x\n\ndef g3(x, y):\n    return y\n",
    }
    _, info = survey(make_repo(files))
    assert ["p.a", "p.b"] in info["clusters"]
