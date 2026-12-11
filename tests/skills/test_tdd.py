"""tdd: tdd.py run classifies red/green/broken, lint flags test smells."""

from __future__ import annotations

import pytest

from conftest import load_module, run

PROJECT = {
    "shop/__init__.py": "",
    "shop/cart.py": "def total(items):\n    return sum(i['price'] for i in items) + 1\n",
    "tests/test_cart.py": (
        "from shop.cart import total\n\n"
        "def test_red():\n    assert total([{'price': 10}, {'price': 5}]) == 15\n\n"
        "def test_green():\n    assert total([]) == 1\n"
    ),
    "tests/test_broken.py": "from shop.nothing import foo\n\ndef test_x():\n    assert foo() == 1\n",
}


def tdd(repo, *args):
    return run("tdd", "tdd.py", "--root", str(repo), *args)


def test_red_is_a_failing_assertion(make_repo):
    r = tdd(make_repo(PROJECT), "run", "tests/test_cart.py::test_red", "--expect", "red")
    assert r.rc == 0 and "STATE: red" in r.out


def test_green(make_repo):
    r = tdd(make_repo(PROJECT), "run", "tests/test_cart.py::test_green", "--expect", "green")
    assert r.rc == 0 and "STATE: green" in r.out


def test_expectation_not_met_exits_1(make_repo):
    r = tdd(make_repo(PROJECT), "run", "tests/test_cart.py::test_red", "--expect", "green")
    assert r.rc == 1 and "expected green, got red" in r.err


def test_import_error_is_broken_not_red(make_repo):
    """A test that never reached its assertion is not a valid red."""
    repo = make_repo(PROJECT)
    r = tdd(repo, "run", "tests/test_broken.py", "--expect", "red")
    assert r.rc == 1 and "STATE: broken" in r.out and "never reached its assertion" in r.out


def test_unknown_target_is_not_green(make_repo):
    r = tdd(make_repo(PROJECT), "run", "tests/test_cart.py::nope", "--expect", "green")
    assert r.rc == 1


def test_root_must_exist(tmp_path):
    assert run("tdd", "tdd.py", "--root", str(tmp_path / "nope"), "run").rc == 2


SMELLS = {
    "shop/__init__.py": "",
    "shop/cart.py": "def total(items):\n    return 1\n",
    "tests/test_smells.py": (
        "from unittest.mock import patch\n"
        "import shop.cart as c\n\n"
        "def test_a(items=[1]):\n    assert c.total(items) == sum(items)\n\n"
        "def test_b():\n    with patch('shop.cart.total') as m:\n        m()\n        m.assert_called_once()\n        assert c._hidden\n"
        "\ndef test_c():\n    assert c.total([1]) == 1\n"
    ),
}


@pytest.mark.parametrize("rule", ["tautology", "internal-mock", "mock-call-assertion", "private-access"])
def test_lint_python_smells(make_repo, rule):
    r = tdd(make_repo(SMELLS), "lint")
    assert f"[{rule}]" in r.out


def test_lint_clean_test_has_no_smells(make_repo):
    repo = make_repo({"shop/__init__.py": "", "tests/test_ok.py": "from shop import x\n\ndef test_ok():\n    assert x() == 3\n"})
    assert "no smells" in tdd(repo, "lint").out


def test_lint_java_smells(make_repo):
    repo = make_repo({"src/test/FooTest.java": "class FooTest { void t(){ verify(m, times(2)).go(); f.setAccessible(true);} }\n"})
    out = tdd(repo, "lint").out
    assert "[mock-call-assertion]" in out and "[private-access]" in out


def test_classify_junit_xml_for_java(tmp_path):
    """Maven/Gradle reports: an AssertionFailedError is red; any other error is broken."""
    tdd_mod = load_module("tdd", "tdd.py")
    red = tmp_path / "red.xml"
    red.write_text('<testsuite><testcase classname="a.B" name="ok"/><testcase classname="a.B" name="bad"><failure message="expected: &lt;1&gt; but was: &lt;2&gt;" type="org.opentest4j.AssertionFailedError">x</failure></testcase></testsuite>')
    broken = tmp_path / "broken.xml"
    broken.write_text('<testsuite><testcase classname="a.B" name="bad"><error message="boom" type="java.lang.NullPointerException">x</error></testcase></testsuite>')
    green = tmp_path / "green.xml"
    green.write_text('<testsuite><testcase classname="a.B" name="ok"/></testsuite>')
    assert tdd_mod.classify([red])["state"] == "red"
    assert tdd_mod.classify([broken])["state"] == "broken"
    assert tdd_mod.classify([green])["state"] == "green"
    assert tdd_mod.classify([])["state"] == "none"
