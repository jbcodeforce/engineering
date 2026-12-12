"""Command line: `ralph [planning|building] [--repo DIR] [--branch NAME] [--max-iterations N] [--max-failures N] [--skills-dir DIR]`."""

from __future__ import annotations

import argparse
import logging
import sys

from ralph_loop_agno.errors import RalphError
from ralph_loop_agno.loop import run_loop
from ralph_loop_agno.report import SUCCESS, Mode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ralph", description="Ralph loop on Agno with a local OpenAI-compatible LLM")
    parser.add_argument("mode", choices=[m.value for m in Mode])
    parser.add_argument("--repo", help="target repository (default: WORKSPACE_DIR)")
    parser.add_argument("--branch", help="name for branch ralph/<name> (default: generated)")
    parser.add_argument("--max-iterations", type=int, default=20)
    parser.add_argument(
        "--max-failures", type=int, default=3, help="failures after which a task is blocked (default: 3)"
    )
    parser.add_argument("--skills-dir", help="folder of skills offered to the model (default: this repository's skills/)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")  # run_loop logs on "ralph_loop_agno"
    try:
        report = run_loop(
            repo=args.repo,
            mode=args.mode,
            branch=args.branch,
            max_iterations=args.max_iterations,
            max_failures=args.max_failures,
            skills_dir=args.skills_dir,
        )
    except RalphError as exc:
        print(f"ralph: {exc}", file=sys.stderr)
        return 2
    return 0 if report.stop_reason in SUCCESS else 1


if __name__ == "__main__":
    sys.exit(main())
