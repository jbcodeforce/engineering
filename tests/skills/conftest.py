"""Shared fixtures for the skill tests.

Scripts are run the way an agent runs them: `python3 <skill-dir>/<script> args`
in a subprocess, against throwaway repositories under `tmp_path`.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / "skills"
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}


@dataclass
class Result:
    rc: int
    out: str
    err: str

    @property
    def text(self) -> str:
        return self.out + self.err


def run(skill: str, script: str, *args: str, cwd: Path | None = None, env: dict | None = None) -> Result:
    """Run a skill script in a subprocess and capture its result."""
    full_env = {**os.environ, **GIT_ENV, **(env or {})}
    p = subprocess.run([sys.executable, str(SKILLS / skill / script), *map(str, args)], cwd=cwd, capture_output=True, text=True, env=full_env, timeout=120)
    return Result(p.returncode, p.stdout, p.stderr)


def git(repo: Path, *args: str) -> str:
    out = subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false", *args], cwd=repo, capture_output=True, text=True, env={**os.environ, **GIT_ENV})
    return out.stdout


def load_module(skill: str, script: str):
    """Import a skill script as a module (for unit tests of its functions)."""
    path = SKILLS / skill / script
    sys.path.insert(0, str(path.parent))
    try:
        spec = importlib.util.spec_from_file_location(f"{skill.replace('-', '_')}_{path.stem}", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path.remove(str(path.parent))


def write_files(root: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)


@pytest.fixture
def make_repo(tmp_path):
    """Create a git repository with the given files; commit when asked."""

    def make(files: dict[str, str] | None = None, *, commit: bool = False, name: str = "repo") -> Path:
        root = tmp_path / name
        root.mkdir()
        git(root, "init", "-q", "-b", "main")
        write_files(root, files or {})
        git(root, "add", "-A")
        if commit:
            git(root, "commit", "-q", "-m", "init")
        return root

    return make


@pytest.fixture
def fake_gh(tmp_path, monkeypatch):
    """Put a stub `gh` first on PATH. `responses` maps an argument prefix to stdout; calls are logged."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "gh.log"

    def install(responses: dict[str, str], *, native_edges: bool = False) -> Path:
        cases = "\n".join(f'  "{prefix}"*) cat <<\'EOF\'\n{out}\nEOF\n    ;;' for prefix, out in responses.items())
        script = f"""#!/bin/bash
args="$*"
if [ "$1 $2 $3" = "issue create --help" ]; then {'echo "--blocked-by --parent"' if native_edges else 'true'}; exit 0; fi
if [ "$1 $2" = "label create" ]; then echo "$args" >> "{log}"; exit 0; fi
if [ "$1 $2" = "issue create" ]; then
  echo "$args" >> "{log}"
  f=""; while [ $# -gt 0 ]; do [ "$1" = "--body-file" ] && f=$2; shift; done
  head -3 "$f" | grep -E "Part of|Blocked by" >> "{log}"
  n=$(( $(grep -c '^issue create' "{log}") + 100 )); echo "https://github.com/o/r/issues/$n"; exit 0
fi
case "$args" in
{cases}
  *) echo "unexpected gh call: $args" >&2; exit 1;;
esac
"""
        (bin_dir / "gh").write_text(script)
        (bin_dir / "gh").chmod(0o755)
        monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
        return log

    return install


VALID_SPEC = """## Problem Statement

Users cannot export data.

## Solution

Add a CSV export.

## User Stories

1. As an analyst, I want to export rows, so that I can use them elsewhere
2. As an analyst, I want headers included, so that columns are labelled
3. As an admin, I want exports logged, so that I can audit them

## Implementation Decisions

- An exporter module takes rows and returns CSV text.

### Assumptions

None

## Testing Decisions

- Test through the exporter interface only.

## Out of Scope

Scheduled exports.

## Further Notes

None
"""


@pytest.fixture
def valid_spec() -> str:
    return VALID_SPEC
