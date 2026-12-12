"""Command line: `ralph [planning|building] [--repo DIR] [--branch NAME] [--max-iterations N]`."""

from __future__ import annotations

import argparse
import logging
import sys

from ralph_loop_agno.errors import RalphError
from ralph_loop_agno.loop import run_loop


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ralph", description="Ralph loop on Agno with a local OpenAI-compatible LLM")
    parser.add_argument("mode", choices=["planning", "building"])
    parser.add_argument("--repo", help="target repository (default: WORKSPACE_DIR)")
    parser.add_argument("--branch", help="name for branch ralph/<name> (default: generated)")
    parser.add_argument("--max-iterations", type=int, default=20)
    parser.add_argument("--max-failures", type=int, default=3)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        report = run_loop(
            repo=args.repo,
            mode=args.mode,
            branch=args.branch,
            max_iterations=args.max_iterations,
            max_failures=args.max_failures,
        )
    except RalphError as exc:
        print(f"ralph: {exc}", file=sys.stderr)
        return 2
    return 0 if report.stop_reason in ("planned", "complete") else 1


if __name__ == "__main__":
    sys.exit(main())
