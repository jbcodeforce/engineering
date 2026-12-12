"""Fixtures for the Ralph loop tests.

The loop is run through its entrypoint against a throwaway git repository and a
stub OpenAI-compatible server that replies with scripted tool calls.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from ralph_loop_agno import gitops

GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@t",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@t",
}


git = gitops.git  # one git helper for the loop and its tests; identity comes from `git_identity`


def save_file(file_name: str, contents: str) -> tuple[str, dict]:
    return "save_file", {"file_name": file_name, "contents": contents}


class StubLLM:
    """OpenAI-compatible chat server.

    `script(*calls)` queues one agent run: the stub answers the run's first request with
    these tool calls, then answers with plain text once it sees the tool results. When no
    run is queued it answers "DONE" without any tool call.
    """

    def __init__(self) -> None:
        self.runs: list[list[tuple[str, dict]]] = []
        self.requests: list[dict] = []
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self.base_url = f"http://127.0.0.1:{self._server.server_port}/v1"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def script(self, *calls: tuple[str, dict]) -> None:
        self.runs.append(list(calls))

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()

    def _handler(self):
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):  # silence
                pass

            def _send(self, payload: dict) -> None:
                body = json.dumps(payload).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                self._send({"object": "list", "data": [{"id": "stub-model", "object": "model"}]})

            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                stub.requests.append(request)
                message: dict = {"role": "assistant", "content": "DONE"}
                if request["messages"][-1]["role"] != "tool" and stub.runs:
                    calls = stub.runs.pop(0)
                    if calls:
                        message = {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": f"call_{i}",
                                    "type": "function",
                                    "function": {"name": name, "arguments": json.dumps(args)},
                                }
                                for i, (name, args) in enumerate(calls)
                            ],
                        }
                self._send(
                    {
                        "id": "x",
                        "object": "chat.completion",
                        "created": 0,
                        "model": request.get("model", "stub-model"),
                        "choices": [
                            {
                                "index": 0,
                                "message": message,
                                "finish_reason": "tool_calls" if message.get("tool_calls") else "stop",
                            }
                        ],
                        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                    }
                )

        return Handler


@pytest.fixture(autouse=True)
def git_identity(monkeypatch):
    for key, value in GIT_ENV.items():
        monkeypatch.setenv(key, value)


@pytest.fixture
def llm():
    stub = StubLLM()
    yield stub
    stub.close()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A throwaway target repository on branch main with a passing test command."""
    root = tmp_path / "target"
    root.mkdir()
    git(root, "init", "-b", "main")
    (root / "AGENTS.md").write_text("# Target\n\nTest command: `sh check.sh`\n")
    (root / "check.sh").write_text("test ! -e BROKEN\n")
    (root / "specs").mkdir()
    (root / "specs" / "app.md").write_text("The app greets.\n")
    (root / "app.txt").write_text("v0\n")
    git(root, "add", "-A")
    git(root, "commit", "-m", "chore: init")
    return root


@pytest.fixture
def env(llm, repo):
    """Environment for run_loop: nothing is read from the real process environment."""
    return {"LLM_BASE_URL": llm.base_url, "LLM_MODEL": "stub-model", "WORKSPACE_DIR": str(repo)}


def plan_text(*titles: str, done: tuple[str, ...] | list[str] = ()) -> str:
    """A plan with tasks T1..Tn in the given order; ids in `done` are marked done."""
    lines = ["# Implementation plan", ""]
    for i, title in enumerate(titles, 1):
        mark = "x" if f"T{i}" in done else " "
        lines.append(f"- [{mark}] T{i}: {title} (failures: 0)")
    return "\n".join(lines) + "\n"


def commit_plan(repo: Path, text: str, extra: dict[str, str] | None = None) -> None:
    """Commit IMPLEMENTATION_PLAN.md (and any extra files) on the target repository's branch."""
    (repo / "IMPLEMENTATION_PLAN.md").write_text(text)
    for name, content in (extra or {}).items():
        (repo / name).write_text(content)
    git(repo, "add", "-A")
    git(repo, "commit", "-m", "docs: add plan")
