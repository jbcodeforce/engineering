"""Loop modes, stop reasons and the final report, shared by the loop and the command line."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path


class Mode(str, Enum):
    PLANNING = "planning"
    BUILDING = "building"


class StopReason(str, Enum):
    PLANNED = "planned"
    COMPLETE = "complete"
    TESTS_FAILING = "tests_failing"
    ITERATION_CAP = "iteration_cap"
    INTERRUPTED = "interrupted"
    PLANNING_CHANGED_CODE = "planning_changed_code"
    NO_PLAN = "no_plan"


SUCCESS = (StopReason.PLANNED, StopReason.COMPLETE)


@dataclass
class Report:
    stop_reason: StopReason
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
            f"Stopped: {self.stop_reason.value} after {self.iterations} iteration(s)\n"
            f"Branch: {self.branch}\nWorktree: {self.worktree}\n"
            + block("Done", self.done)
            + block("Blocked", self.blocked)
            + block("Remaining", self.remaining)
        )
