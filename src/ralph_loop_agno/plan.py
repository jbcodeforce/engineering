"""IMPLEMENTATION_PLAN.md: a markdown task list, in priority order.

    - [ ] T1: Title (failures: 0)      pending
    - [x] T2: Title (failures: 1)      done
    - [!] T3: Title (failures: 3)      blocked

Any other line is kept verbatim.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

PENDING, DONE, BLOCKED = "pending", "done", "blocked"
_MARK_BY_STATUS = {PENDING: " ", DONE: "x", BLOCKED: "!"}
_STATUS_BY_MARK = {mark: status for status, mark in _MARK_BY_STATUS.items()}
_TASK_LINE = re.compile(
    r"^- \[(?P<mark>[ x!])\] (?P<id>[\w.-]+): (?P<title>.+?) \(failures: (?P<failures>\d+)\)\s*$"
)


@dataclass
class Task:
    id: str
    title: str
    status: str = PENDING
    failures: int = 0


class Plan:
    def __init__(self, text: str) -> None:
        self._lines: list[str | Task] = []
        for line in text.splitlines():
            m = _TASK_LINE.match(line)
            self._lines.append(
                Task(m["id"], m["title"], _STATUS_BY_MARK[m["mark"]], int(m["failures"])) if m else line
            )

    @classmethod
    def load(cls, path: Path) -> "Plan":
        return cls(path.read_text())

    def save(self, path: Path) -> None:
        path.write_text(self.render())

    @property
    def tasks(self) -> list[Task]:
        return [x for x in self._lines if isinstance(x, Task)]

    def next_pending(self) -> Optional[Task]:
        return next((t for t in self.tasks if t.status == PENDING), None)

    def mark_done(self, task: Task) -> None:
        task.status = DONE

    def block(self, task: Task, failures: int) -> None:
        task.status, task.failures = BLOCKED, failures

    def render(self) -> str:
        out = [
            f"- [{_MARK_BY_STATUS[x.status]}] {x.id}: {x.title} (failures: {x.failures})"
            if isinstance(x, Task)
            else x
            for x in self._lines
        ]
        return "\n".join(out) + "\n"
