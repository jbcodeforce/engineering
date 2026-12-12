"""Failure counts per task, persisted in the worktree's git dir.

Kept outside the tracked tree so a failed task leaves a clean worktree and no commit,
yet a resumed run still knows how many times each task failed.
"""

from __future__ import annotations

import json
from pathlib import Path

from ralph_loop_agno import gitops


class FailureCounts:
    def __init__(self, worktree: Path) -> None:
        self._path = gitops.git_dir(worktree) / "ralph-failures.json"
        try:
            self._counts: dict[str, int] = json.loads(self._path.read_text())
        except (OSError, ValueError):
            self._counts = {}

    def get(self, task_id: str) -> int:
        return self._counts.get(task_id, 0)

    def record(self, task_id: str, at_least: int = 0) -> int:
        """Count one more failure (never below `at_least`, e.g. the count already in the plan)."""
        self._counts[task_id] = max(self.get(task_id), at_least) + 1
        self._path.write_text(json.dumps(self._counts))
        return self._counts[task_id]
