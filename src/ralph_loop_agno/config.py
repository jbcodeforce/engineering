"""Loop configuration, read from the environment (and a dotenv file when no mapping is given)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional

from dotenv import load_dotenv

from ralph_loop_agno.errors import RalphError

ENV_FILE_VARIABLE = "ML_ENV_FILE"  # which dotenv file to load (default: .env)
REQUIRED_VARIABLES = ("LLM_BASE_URL", "LLM_MODEL", "WORKSPACE_DIR")


class ConfigError(RalphError):
    """A required setting is missing or invalid."""


@dataclass(frozen=True)
class Config:
    llm_base_url: str
    llm_model: str
    workspace_dir: Path
    llm_temperature: float = 0.1
    llm_api_key: str = "local-key"
    # Kept for a later feature (knowledge base); the loop does not use them.
    embedder_model: str = "bge-small-en-v1.5-8bit"
    embedder_base_url: str = ""


def load_config(env: Optional[Mapping[str, str]] = None) -> Config:
    """Build a Config. With `env=None`, load the dotenv file once, then read `os.environ`."""
    if env is None:
        load_dotenv(os.getenv(ENV_FILE_VARIABLE, ".env"))
        env = os.environ
    for name in REQUIRED_VARIABLES:
        if not env.get(name):
            raise ConfigError(f"Missing required environment variable {name}")
    try:
        temperature = float(env.get("LLM_TEMPERATURE", "0.1"))
    except ValueError:
        raise ConfigError(f"LLM_TEMPERATURE must be a number, got {env['LLM_TEMPERATURE']!r}") from None
    return Config(
        llm_base_url=env["LLM_BASE_URL"],
        llm_model=env["LLM_MODEL"],
        workspace_dir=Path(env["WORKSPACE_DIR"]).expanduser(),
        llm_temperature=temperature,
        llm_api_key=env.get("LLM_API_KEY", "local-key"),
        embedder_model=env.get("EMBEDDER_MODEL", "bge-small-en-v1.5-8bit"),
        embedder_base_url=env.get("EMBEDDER_BASE_URL", env["LLM_BASE_URL"]),
    )
