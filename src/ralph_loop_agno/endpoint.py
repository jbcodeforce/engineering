"""Fail fast when the LLM endpoint is down."""

from __future__ import annotations

import urllib.error
import urllib.request

from ralph_loop_agno.config import Config
from ralph_loop_agno.errors import RalphError


def check_endpoint(config: Config) -> None:
    url = config.llm_base_url.rstrip("/") + "/models"
    try:
        urllib.request.urlopen(url, timeout=5).close()
    except urllib.error.HTTPError:
        pass  # the server answered
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise RalphError(f"LLM endpoint {config.llm_base_url} is unreachable: {exc}") from exc
