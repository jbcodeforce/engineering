"""Git operations of the loop. Only local, non-destructive-to-the-owner commands: no push, merge or force."""

from __future__ import annotations

import subprocess
from pathlib import Path

from ralph_loop_agno.errors import RalphError


class GitError(RalphError):
    pass


def git(cwd: Path, *args: str, check: bool = True) -> str:
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if check and proc.returncode != 0:
        raise GitError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout.strip()


def require_repository(path: Path) -> Path:
    if not path.is_dir():
        raise GitError(f"{path} is not a directory")
    proc = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], cwd=path, capture_output=True, text=True
    )
    if proc.returncode != 0:
        raise GitError(f"{path} is not a git repository")
    return Path(proc.stdout.strip()).resolve()


def open_worktree(repo: Path, name: str) -> tuple[str, Path]:
    """Create (or reuse) branch `ralph/<name>` in its own worktree next to the repository."""
    branch = f"ralph/{name}"
    path = repo.parent / f"{repo.name}.ralph" / name
    if path.exists():
        current = git(path, "branch", "--show-current", check=False)
        if current != branch:
            raise GitError(
                f"Worktree {path} is on branch {current or '(detached HEAD)'}, expected {branch}: "
                "remove it with `git worktree remove` or pick another --branch"
            )
        return branch, path
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}", check=False)
    if exists:
        git(repo, "worktree", "add", str(path), branch)
    else:
        git(repo, "worktree", "add", "-b", branch, str(path), "HEAD")
    return branch, path


def reset_clean(worktree: Path) -> None:
    """Back to the last commit, leaving no stray file (ignored ones included).

    Safe because the worktree is the loop's own; `clean` never touches the git dir.
    """
    git(worktree, "reset", "--hard", "HEAD")
    git(worktree, "clean", "-fdxq")


def git_dir(worktree: Path) -> Path:
    """The worktree's private git directory: state kept there is untracked and never in the tree."""
    return Path(git(worktree, "rev-parse", "--absolute-git-dir"))


def changed_paths(worktree: Path) -> list[str]:
    out = git(worktree, "status", "--porcelain", "--untracked-files=all")
    return [line[3:] for line in out.splitlines()]


def commit_all(worktree: Path, message: str) -> None:
    git(worktree, "add", "-A")
    git(worktree, "commit", "-q", "-m", message)
