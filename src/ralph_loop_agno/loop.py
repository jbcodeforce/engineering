"""The Ralph loop entrypoint: `run_loop`.

Task selection, plan bookkeeping, test runs, commits and the end condition are plain code.
The model only implements one task per iteration, in a fresh agent with no history.
"""

from __future__ import annotations

import logging
import re
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Optional

from ralph_loop_agno import gitops
from ralph_loop_agno.agent import build_agent
from ralph_loop_agno.config import Config, load_config
from ralph_loop_agno.errors import RalphError
from ralph_loop_agno.plan import BLOCKED, DONE, PENDING, Plan

log = logging.getLogger("ralph")

PLAN_FILE = "IMPLEMENTATION_PLAN.md"
DEFAULT_TEST_COMMAND = "uv run pytest"
TEST_TIMEOUT_SECONDS = 1800


@dataclass
class Report:
    stop_reason: str
    branch: str
    worktree: Path
    done: list[str] = field(default_factory=list)
    blocked: list[str] = field(default_factory=list)
    remaining: list[str] = field(default_factory=list)
    iterations: int = 0

    def format(self) -> str:
        def block(title: str, items: list[str]) -> str:
            return f"{title} ({len(items)}):\n" + "".join(f"  - {i}\n" for i in items)

        return (
            f"Stopped: {self.stop_reason} after {self.iterations} iteration(s)\n"
            f"Branch: {self.branch}\nWorktree: {self.worktree}\n"
            + block("Done", self.done)
            + block("Blocked", self.blocked)
            + block("Remaining", self.remaining)
        )


def run_loop(
    repo: Optional[Path] = None,
    mode: str = "building",
    branch: Optional[str] = None,
    max_iterations: int = 20,
    max_failures: int = 3,
    env: Optional[Mapping[str, str]] = None,
) -> Report:
    """Run the Ralph loop on `repo` (default: WORKSPACE_DIR) in "planning" or "building" mode.

    Works only on branch `ralph/<branch>` in a separate worktree. Never pushes or merges.
    Raises RalphError (with a message naming the problem) when it cannot start.
    """
    if mode not in ("planning", "building"):
        raise RalphError(f"Unknown mode {mode!r}: use 'planning' or 'building'")
    config = load_config(env)
    target = gitops.require_repository(Path(repo) if repo else config.workspace_dir)
    _check_endpoint(config)
    test_command = _test_command(target) if mode == "building" else None
    name = branch or time.strftime("%Y%m%d-%H%M%S")
    branch_name, worktree = gitops.open_worktree(target, name)
    gitops.reset_clean(worktree)  # resume from the last commit
    if mode == "planning":
        report = _plan(config, worktree, branch_name)
    else:
        if not (worktree / PLAN_FILE).exists():
            raise RalphError(f"No {PLAN_FILE} on branch {branch_name}: run planning mode first")
        report = _build(config, worktree, branch_name, test_command, max_iterations, max_failures)
    log.info("\n%s", report.format())
    return report


def _check_endpoint(config: Config) -> None:
    url = config.llm_base_url.rstrip("/") + "/models"
    try:
        urllib.request.urlopen(url, timeout=5).close()
    except urllib.error.HTTPError:
        pass  # the server answered
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise RalphError(f"LLM endpoint {config.llm_base_url} is unreachable: {exc}") from exc


def _test_command(target: Path) -> str:
    agents = target / "AGENTS.md"
    if agents.exists():
        m = re.search(r"(?im)^\W*test command\W*:\s*`([^`]+)`", agents.read_text())
        if m:
            return m[1]
    if (target / "pyproject.toml").exists():
        return DEFAULT_TEST_COMMAND
    raise RalphError(
        "No test command: add a line like 'Test command: `<command>`' to AGENTS.md of the target repository"
    )


def _plan(config: Config, worktree: Path, branch: str) -> Report:
    start = time.monotonic()
    _run_agent(config, worktree, "planning", f"Write {PLAN_FILE}.")
    changed = gitops.changed_paths(worktree)
    reason = "planned"
    if set(changed) - {PLAN_FILE}:
        # Local models may ignore "no code changes": enforce it in code.
        reason = "planning_changed_code"
        gitops.reset_clean(worktree)
    elif PLAN_FILE not in changed or not Plan((worktree / PLAN_FILE).read_text()).tasks:
        reason = "no_plan"
        gitops.reset_clean(worktree)
    else:
        gitops.commit_all(worktree, "docs: add implementation plan")
    log.info("planning: %s in %.1fs", reason, time.monotonic() - start)
    return _report(reason, branch, worktree, 1)


def _build(
    config: Config, worktree: Path, branch: str, test_command: str, max_iterations: int, max_failures: int
) -> Report:
    iterations = 0
    failures: dict[str, int] = {}
    try:
        while True:
            plan = Plan((worktree / PLAN_FILE).read_text())
            task = plan.next_pending()
            if task is None:
                passed, _ = _run_tests(worktree, test_command)
                gitops.reset_clean(worktree)
                return _report("complete" if passed else "tests_failing", branch, worktree, iterations)
            if iterations >= max_iterations:
                return _report("iteration_cap", branch, worktree, iterations)
            iterations += 1
            start = time.monotonic()
            outcome = _attempt(config, worktree, test_command, plan, task.id)
            if outcome == PENDING:
                failures[task.id] = failures.get(task.id, task.failures) + 1
                if failures[task.id] >= max_failures:
                    outcome = BLOCKED
                    task.status, task.failures = BLOCKED, failures[task.id]
                    (worktree / PLAN_FILE).write_text(plan.render())
                    gitops.commit_all(worktree, f"chore: block {task.id} after {task.failures} failures")
            log.info("iteration %d: %s: %s (%.1fs)", iterations, task.id, outcome, time.monotonic() - start)
    except KeyboardInterrupt:
        gitops.reset_clean(worktree)
        return _report("interrupted", branch, worktree, iterations)


def _attempt(config: Config, worktree: Path, test_command: str, plan: Plan, task_id: str) -> str:
    """One iteration for one task. Returns DONE (committed) or PENDING (reset, nothing committed)."""
    task = next(t for t in plan.tasks if t.id == task_id)
    try:
        _run_agent(config, worktree, "building", f"Task {task.id}: {task.title}")
    except Exception as exc:  # a flaky local model must not kill the loop
        log.warning("agent run failed: %s", exc)
    changed = [p for p in gitops.changed_paths(worktree) if p != PLAN_FILE]
    passed, output = _run_tests(worktree, test_command)
    if not changed or not passed:
        log.info("rejected %s: %s", task.id, "no changes" if not changed else output[-500:])
        gitops.reset_clean(worktree)
        return PENDING
    task.status = DONE
    (worktree / PLAN_FILE).write_text(plan.render())  # our bookkeeping, not the model's edits
    gitops.commit_all(worktree, f"feat: {task.title} ({task.id})")
    return DONE


def _run_agent(config: Config, worktree: Path, mode: str, message: str) -> None:
    build_agent(config, worktree, mode).run(message)


def _run_tests(worktree: Path, command: str) -> tuple[bool, str]:
    try:
        proc = subprocess.run(
            command, shell=True, cwd=worktree, capture_output=True, text=True, timeout=TEST_TIMEOUT_SECONDS
        )
    except subprocess.TimeoutExpired:
        return False, "test command timed out"
    return proc.returncode == 0, proc.stdout + proc.stderr


def _report(reason: str, branch: str, worktree: Path, iterations: int) -> Report:
    tasks = Plan((worktree / PLAN_FILE).read_text()).tasks if (worktree / PLAN_FILE).exists() else []
    label = lambda status: [f"{t.id}: {t.title}" for t in tasks if t.status == status]  # noqa: E731
    return Report(reason, branch, worktree, label(DONE), label(BLOCKED), label(PENDING), iterations)
