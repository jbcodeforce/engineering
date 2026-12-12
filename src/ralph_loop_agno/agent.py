"""The Agno agent: one configuration for both modes, only the prompt differs."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from agno.agent import Agent
from agno.models.openai.like import OpenAILike
from agno.skills import LocalSkills, Skills
from agno.tools.file import FileTools

from ralph_loop_agno.config import Config
from ralph_loop_agno.report import Mode
from ralph_loop_agno.shell import make_shell_tool

PROMPTS = Path(__file__).resolve().parent / "prompts"
# The skills folder of this repository. It exists only when running from a source checkout
# (editable install); otherwise pass `skills_dir` explicitly, or no skills are offered.
DEFAULT_SKILLS_DIR = Path(__file__).resolve().parents[2] / "skills"


def build_agent(config: Config, worktree: Path, mode: Mode, skills_dir: Optional[Path] = None) -> Agent:
    """A fresh agent: no history, no database, no memories, tools scoped to the worktree."""
    skills_path = Path(skills_dir) if skills_dir else DEFAULT_SKILLS_DIR
    return Agent(
        name="RalphCoder",
        model=OpenAILike(
            id=config.llm_model,
            base_url=config.llm_base_url,
            api_key=config.llm_api_key,
            temperature=config.llm_temperature,
        ),
        tools=[FileTools(base_dir=worktree), make_shell_tool(worktree)],
        skills=Skills(loaders=[LocalSkills(str(skills_path), validate=False)]) if skills_path.is_dir() else None,
        instructions=(PROMPTS / f"{Mode(mode).value}.md").read_text(),
        add_history_to_context=False,
        telemetry=False,
    )
