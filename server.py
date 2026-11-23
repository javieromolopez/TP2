"""The course server: checked access to the CPSC 415 course pages for a study agent.

    python server.py            # stdio: a host (Claude Code, client.py, our loop) starts this file
    python client.py            # a host with no model: list the tools, call each once
    python -m pytest -v         # no key, no network, no subprocess

Rules this file follows (CLAUDE.md, spec.md):
  - The schemas come from the type hints; each docstring tells the model WHEN to call the tool.
  - Nothing is printed to stdout: stdout is the protocol. Logging goes to stderr.
  - The server cannot ask the student anything, so `save_result` only records a pending request.
    A person finishes it with `python confirm.py`.
"""
import logging
import os
import sys
from pathlib import Path

from mcp.server import MCPServer

HERE = Path(__file__).resolve().parent
PINNED = "628c630"

log = logging.getLogger("course")       # stderr; stdout belongs to the protocol

mcp = MCPServer("course")

# Accepted questions for this session (one server process = one session), and attempts so far.
QUESTIONS: dict[str, dict] = {}
ATTEMPTS = 0


def reset_session() -> None:
    """Forget the session's questions. Used by the tests; a new server process starts empty."""
    global ATTEMPTS
    QUESTIONS.clear()
    ATTEMPTS = 0


def course_root() -> Path | None:
    """COURSE_REPO from the environment, or the sibling clone ../ai-integration-course."""
    root = Path(os.environ.get("COURSE_REPO") or HERE.parent / "ai-integration-course")
    return root if root.is_dir() else None


def pending_path() -> Path:
    return Path(os.environ.get("STUDY_PENDING") or HERE / "pending.jsonl")


def log_path() -> Path:
    return Path(os.environ.get("STUDY_LOG") or HERE / "progress.jsonl")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    mcp.run()
