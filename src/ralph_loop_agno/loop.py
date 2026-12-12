"""The Ralph loop entrypoint: `run_loop`.

Task selection, plan bookkeeping, test runs, commits and the end condition are plain code.
The model only implements one task per iteration, in a fresh agent with no history.

Logging: progress goes to the `ralph_loop_agno` logger at INFO. The command line configures
it; a library caller calls `logging.basicConfig(level=logging.INFO)` to see it.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Mapping, Optional

from ralph_loop_agno import gitops
from ralph_loop_agno.agent import build_agent
from ralph_loop_agno.config import Config, load_config
from ralph_loop_agno.endpoint import check_endpoint
from ralph_loop_agno.errors import RalphError
from ralph_loop_agno.failures import FailureCounts
from ralph_loop_agno.plan import BLOCKED, DONE, PENDING, Plan, Task
from ralph_loop_agno.report import Mode, Report, StopReason
from ralph_loop_agno.testing import discover_test_command, run_tests

log = logging.getLogger("ralph_loop_agno")

PLAN_FILE = "IMPLEMENTATION_PLAN.md"


def run_loop(
    repo: Optional[Path] = None,
    mode: Mode | str = Mode.BUILDING,
    branch: Optional[str] = None,
    max_iterations: int = 20,
    max_failures: int = 3,
    env: Optional[Mapping[str, str]] = None,
    skills_dir: Optional[Path] = None,
) -> Report:
    """Run the Ralph loop on `repo` (default: WORKSPACE_DIR) in planning or building mode.

    Works only on branch `ralph/<branch>` in a separate worktree. Never pushes or merges.
    `skills_dir` is the folder of skills offered to the model (default: this repository's
    `skills/` when running from a source checkout). Failure counts persist in the worktree's
    git dir, so a rerun on the same branch resumes them.
    Raises RalphError (with a message naming the problem) when it cannot start.
    """
    try:
        mode = Mode(mode)
    except ValueError:
        raise RalphError(f"Unknown mode {mode!r}: use 'planning' or 'building'") from None
    config = load_config(env)
    target = gitops.require_repository(Path(repo) if repo else config.workspace_dir)
    check_endpoint(config)
    test_command = discover_test_command(target) if mode is Mode.BUILDING else None
    name = branch or time.strftime("%Y%m%d-%H%M%S")
    branch_name, worktree = gitops.open_worktree(target, name)
    gitops.reset_clean(worktree)  # resume from the last commit
    if mode is Mode.PLANNING:
        report = _plan(config, worktree, branch_name, skills_dir)
    else:
        if not (worktree / PLAN_FILE).exists():
            raise RalphError(f"No {PLAN_FILE} on branch {branch_name}: run planning mode first")
        report = _build(config, worktree, branch_name, test_command, max_iterations, max_failures, skills_dir)
    log.info("\n%s", report.format())
    return report


def _plan(config: Config, worktree: Path, branch: str, skills_dir: Optional[Path]) -> Report:
    start = time.monotonic()
    try:
        build_agent(config, worktree, Mode.PLANNING, skills_dir).run(f"Write {PLAN_FILE}.")
        changed = gitops.changed_paths(worktree)
        reason = StopReason.PLANNED
        if set(changed) - {PLAN_FILE}:
            # Local models may ignore "no code changes": enforce it in code.
            reason = StopReason.PLANNING_CHANGED_CODE
            gitops.reset_clean(worktree)
        elif PLAN_FILE not in changed or not Plan.load(worktree / PLAN_FILE).tasks:
            reason = StopReason.NO_PLAN
            gitops.reset_clean(worktree)
        else:
            gitops.commit_all(worktree, "docs: add implementation plan")
    except KeyboardInterrupt:
        gitops.reset_clean(worktree)
        reason = StopReason.INTERRUPTED
    log.info("planning: %s in %.1fs", reason.value, time.monotonic() - start)
    return _report(reason, branch, worktree, 1)


def _build(
    config: Config,
    worktree: Path,
    branch: str,
    test_command: str,
    max_iterations: int,
    max_failures: int,
    skills_dir: Optional[Path],
) -> Report:
    iterations = 0
    failures = FailureCounts(worktree)
    try:
        while True:
            plan = Plan.load(worktree / PLAN_FILE)
            task = plan.next_pending()
            if task is None:
                passed, _ = run_tests(worktree, test_command)
                gitops.reset_clean(worktree)
                reason = StopReason.COMPLETE if passed else StopReason.TESTS_FAILING
                return _report(reason, branch, worktree, iterations)
            if iterations >= max_iterations:
                return _report(StopReason.ITERATION_CAP, branch, worktree, iterations)
            iterations += 1
            start = time.monotonic()
            outcome = _attempt(config, worktree, test_command, plan, task, skills_dir)
            if outcome == PENDING:
                count = failures.record(task.id, at_least=task.failures)
                if count >= max_failures:
                    outcome = BLOCKED
                    plan.block(task, count)
                    plan.save(worktree / PLAN_FILE)
                    gitops.commit_all(worktree, f"chore: block {task.id} after {count} failures")
            log.info("iteration %d: %s: %s (%.1fs)", iterations, task.id, outcome, time.monotonic() - start)
    except KeyboardInterrupt:
        gitops.reset_clean(worktree)
        return _report(StopReason.INTERRUPTED, branch, worktree, iterations)


def _attempt(
    config: Config, worktree: Path, test_command: str, plan: Plan, task: Task, skills_dir: Optional[Path]
) -> str:
    """One iteration for one task. Returns DONE (one commit) or PENDING (reset, nothing committed).

    Tests passing is what makes a task done: a task that needs no file change (already
    satisfied) is committed with the plan update alone.
    """
    try:
        build_agent(config, worktree, Mode.BUILDING, skills_dir).run(f"Task {task.id}: {task.title}")
    except Exception as exc:  # a flaky local model must not kill the loop
        log.warning("agent run failed: %s", exc)
    changed = [p for p in gitops.changed_paths(worktree) if p != PLAN_FILE]
    passed, output = run_tests(worktree, test_command)
    if not passed:
        log.info("rejected %s: %s", task.id, output[-500:])
        gitops.reset_clean(worktree)
        return PENDING
    plan.mark_done(task)
    plan.save(worktree / PLAN_FILE)  # our bookkeeping, not the model's edits
    if changed:
        gitops.commit_all(worktree, f"feat: {task.title} ({task.id})")
    else:
        log.info("%s needed no change: tests pass, marking it done", task.id)
        gitops.commit_all(worktree, f"chore: {task.title} already satisfied ({task.id})")
    return DONE


def _report(reason: StopReason, branch: str, worktree: Path, iterations: int) -> Report:
    plan_path = worktree / PLAN_FILE
    tasks = Plan.load(plan_path).tasks if plan_path.exists() else []
    label = lambda status: [f"{t.id}: {t.title}" for t in tasks if t.status == status]  # noqa: E731
    return Report(reason, branch, worktree, label(DONE), label(BLOCKED), label(PENDING), iterations)
