"""The target repository's test command: discovery and execution."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from ralph_loop_agno.errors import RalphError

DEFAULT_TEST_COMMAND = "uv run pytest"
TEST_TIMEOUT_SECONDS = 1800


def discover_test_command(target: Path) -> str:
    """`Test command: `...`` in AGENTS.md, else `uv run pytest` for a pyproject project."""
    agents = target / "AGENTS.md"
    if agents.exists():
        match = re.search(r"(?im)^\W*test command\W*:\s*`([^`]+)`", agents.read_text())
        if match:
            return match[1]
    if (target / "pyproject.toml").exists():
        return DEFAULT_TEST_COMMAND
    raise RalphError(
        "No test command: add a line like 'Test command: `<command>`' to AGENTS.md of the target repository"
    )


def run_tests(worktree: Path, command: str) -> tuple[bool, str]:
    try:
        proc = subprocess.run(
            command, shell=True, cwd=worktree, capture_output=True, text=True, timeout=TEST_TIMEOUT_SECONDS
        )
    except subprocess.TimeoutExpired:
        return False, "test command timed out"
    return proc.returncode == 0, proc.stdout + proc.stderr
