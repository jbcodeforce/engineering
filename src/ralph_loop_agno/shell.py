"""A shell tool for the agent that is confined to the worktree, as far as is practical.

This is a guard against a model wandering out of the worktree, not a sandbox. The command
text is checked before it runs: no `..` path segment, no `~` or `$`/backtick expansion, no
absolute path outside the worktree (`/dev/null` excepted), no `git` (the loop owns git).
Residual limit: a program the model runs (`python -c ...`, a script it wrote) can still build
a path at run time and reach anywhere the OS user can. Use an OS-level sandbox for that.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Callable

COMMAND_TIMEOUT_SECONDS = 300
_ALLOWED_ABSOLUTE = {Path("/dev/null")}
_PARENT_SEGMENT = re.compile(r"(?:^|[/\s'\"=:])\.\.(?:$|[/\s'\";|&<>()])")
_HOME_OR_EXPANSION = re.compile(r"(?:^|[\s'\"=:<>|&;(])~|[$`]")
_ABSOLUTE_PATH = re.compile(r"(?:^|[\s'\"=:<>|&;(])(/[^\s'\";|&<>()]*)")
_GIT_COMMAND = re.compile(r"(?<![\w.-])git(?![\w-])")


def confinement_violation(command: str, worktree: Path) -> str | None:
    """Why `command` may not run in `worktree`, or None."""
    if _PARENT_SEGMENT.search(command):
        return "paths containing '..' are not allowed"
    if _HOME_OR_EXPANSION.search(command):
        return "'~', '$' and backtick expansion are not allowed"
    if _GIT_COMMAND.search(command):
        return "git is not allowed: the loop commits for you"
    root = worktree.resolve()
    for found in _ABSOLUTE_PATH.findall(command):
        path = Path(found)
        if path in _ALLOWED_ABSOLUTE or path == root or root in path.parents:
            continue
        return f"absolute path {found} is outside the worktree"
    return None


def make_shell_tool(worktree: Path) -> Callable[[str], str]:
    root = worktree.resolve()

    def run_shell_command(command: str) -> str:
        """Run a shell command in the project directory and return its output.

        Use relative paths only. Paths outside the project directory, '..', '~', '$' expansion
        and git are refused.
        """
        violation = confinement_violation(command, root)
        if violation:
            return f"error: command refused: {violation}"
        try:
            proc = subprocess.run(
                command, shell=True, cwd=root, capture_output=True, text=True, timeout=COMMAND_TIMEOUT_SECONDS
            )
        except subprocess.TimeoutExpired:
            return "error: command timed out"
        return f"exit code {proc.returncode}\n{proc.stdout}{proc.stderr}"

    return run_shell_command
