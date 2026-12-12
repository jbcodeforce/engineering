"""The Agno agent: one configuration for both modes, only the prompt differs."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from agno.agent import Agent
from agno.models.openai.like import OpenAILike
from agno.skills import LocalSkills, Skills
from agno.tools.file import FileTools
from agno.tools.shell import ShellTools

from ralph_loop_agno.config import Config

PROMPTS = Path(__file__).resolve().parent / "prompts"
DEFAULT_SKILLS_DIR = Path(__file__).resolve().parents[2] / "skills"


def load_prompt(mode: str) -> str:
    return (PROMPTS / f"{mode}.md").read_text()


def skills_dir() -> Optional[Path]:
    path = Path(os.environ.get("RALPH_SKILLS_DIR", DEFAULT_SKILLS_DIR))
    return path if path.is_dir() else None


def build_agent(config: Config, worktree: Path, mode: str) -> Agent:
    """A fresh agent: no history, no database, no memories, tools scoped to the worktree."""
    skills_path = skills_dir()
    return Agent(
        name="RalphCoder",
        model=OpenAILike(
            id=config.llm_model,
            base_url=config.llm_base_url,
            api_key=config.llm_api_key,
            temperature=config.llm_temperature,
        ),
        tools=[FileTools(base_dir=worktree), ShellTools(base_dir=worktree)],
        skills=Skills(loaders=[LocalSkills(str(skills_path), validate=False)]) if skills_path else None,
        instructions=load_prompt(mode),
        add_history_to_context=False,
        telemetry=False,
    )
