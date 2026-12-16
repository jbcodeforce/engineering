"""reverse-engineer-adr: scan.py gathers static evidence."""

from __future__ import annotations

import json
import subprocess
import sys

from conftest import SKILLS, load_module, run

PYPROJECT = """[project]
name = "shop"
dependencies = ["sqlalchemy>=2", "confluent-kafka", "pydantic"]

[project.optional-dependencies]
dev = ["pytest"]

[dependency-groups]
lint = ["ruff"]
"""

FILES = {
    "pyproject.toml": PYPROJECT,
    "docker-compose.yml": "services:\n  db:\n    image: postgres:16\n",
    "infra/main.tf": 'provider "aws" {}\n',
    ".env.example": "DB_URL=x\nAPI_KEY=y\n",
    "app/events/handlers.py": "# We use raw SQL instead of an ORM here, deliberately.\nx = 1\n",
    ".agents/adr/0001-first.md": "# First decision\n\nBecause.\n",
    "tests/fixtures/noise/compose.yml": "image: ignored:1\n",
}


def scan(repo, *args):
    r = run("reverse-engineer-adr", "scan.py", "--root", str(repo), "--json", *args)
    assert r.rc == 0, r.text
    return json.loads(r.out)


def test_scan_reports_evidence(make_repo):
    info = scan(make_repo(FILES))
    deps = info["dependencies"]
    assert "sqlalchemy" in deps["orm"] and "confluent-kafka" in deps["messaging"]
    assert "pytest" in deps["other (uncategorised)"] and "ruff" in deps["other (uncategorised)"]
    assert "shop" not in str(deps), "the project's own name is not a dependency"
    infra = info["infrastructure"]
    assert infra["compose_images"] == ["postgres:16"] and infra["terraform_providers"] == ["aws"]
    assert infra["env_keys"] == ["API_KEY", "DB_URL"]
    assert any("instead of an ORM" in c["text"] for c in info["rationale_comments"])
    assert info["existing_adrs"] == [{"file": ".agents/adr/0001-first.md", "title": "First decision"}]
    assert "app/events" in info["architecture_dirs"]


def test_scan_skips_fixture_directories(make_repo):
    info = scan(make_repo(FILES))
    assert "ignored:1" not in json.dumps(info)


def test_scan_text_report(make_repo):
    r = run("reverse-engineer-adr", "scan.py", "--root", str(make_repo(FILES)))
    assert r.rc == 0 and "## Dependencies by lock-in category" in r.out and "## Existing ADRs" in r.out


def test_scan_runs_without_tomllib(make_repo):
    """Regression F14: the default python3 may be 3.9, with no tomllib."""
    repo = make_repo(FILES)
    code = (
        "import sys, runpy; sys.modules['tomllib'] = None; "
        f"sys.argv = ['scan.py', '--root', {str(repo)!r}, '--json']; "
        f"runpy.run_path({str(SKILLS / 'reverse-engineer-adr' / 'scan.py')!r}, run_name='__main__')"
    )
    p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    assert "sqlalchemy" in json.loads(p.stdout)["dependencies"]["orm"]


def test_toml_fallback_agrees_with_tomllib():
    scan_mod = load_module("reverse-engineer-adr", "scan.py")
    expected = set(scan_mod.dep_names_from_text("pyproject.toml", PYPROJECT)) if hasattr(scan_mod, "dep_names_from_text") else None
    got = set(scan_mod.toml_deps_fallback(PYPROJECT, "pyproject.toml"))
    assert got == {"sqlalchemy", "confluent-kafka", "pydantic", "pytest", "ruff"}
    assert expected is None or expected == got


def test_scan_requires_a_directory(tmp_path):
    assert run("reverse-engineer-adr", "scan.py", "--root", str(tmp_path / "nope")).rc == 2


def test_scan_skips_agent_plan_folders(make_repo):
    """F18: notes written by agents are not evidence about the code."""
    repo = make_repo({**FILES, ".bob/plans/p.md": "We chose X instead of Y deliberately.\n", ".claude/notes.md": "instead of that\n"})
    where = [c["where"] for c in scan(repo)["rationale_comments"]]
    assert where and not any(w.startswith((".bob", ".claude")) for w in where)


def test_scan_finds_adrs_under_every_context_but_not_under_noise(make_repo):
    """The SKIP_DIRS filter checks the parent directories, never the `.agents/adr` target itself."""
    repo = make_repo(
        {
            **FILES,
            "tools/flink/.agents/adr/0002-second.md": "# Second\n",
            ".scratch/x/.agents/adr/0003-ignored.md": "# Ignored\n",
        }
    )
    assert [a["file"] for a in scan(repo)["existing_adrs"]] == [
        ".agents/adr/0001-first.md",
        "tools/flink/.agents/adr/0002-second.md",
    ]
