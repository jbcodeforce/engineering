"""IMPLEMENTATION_PLAN.md: a markdown task list, in priority order.

    - [ ] T1: Title (failures: 0)      pending
    - [x] T2: Title (failures: 1)      done
    - [!] T3: Title (failures: 3)      blocked

Any other line is kept verbatim.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

PENDING, DONE, BLOCKED = "pending", "done", "blocked"
_MARK = {PENDING: " ", DONE: "x", BLOCKED: "!"}
_STATUS = {v: k for k, v in _MARK.items()}
_TASK = re.compile(r"^- \[(?P<m>[ x!])\] (?P<id>[\w.-]+): (?P<title>.+?) \(failures: (?P<f>\d+)\)\s*$")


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
            m = _TASK.match(line)
            self._lines.append(
                Task(m["id"], m["title"], _STATUS[m["m"]], int(m["f"])) if m else line
            )

    @property
    def tasks(self) -> list[Task]:
        return [x for x in self._lines if isinstance(x, Task)]

    def next_pending(self) -> Optional[Task]:
        return next((t for t in self.tasks if t.status == PENDING), None)

    def render(self) -> str:
        out = [
            f"- [{_MARK[x.status]}] {x.id}: {x.title} (failures: {x.failures})" if isinstance(x, Task) else x
            for x in self._lines
        ]
        return "\n".join(out) + "\n"
