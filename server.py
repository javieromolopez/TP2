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
from typing import Annotated, Any

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

HERE = Path(__file__).resolve().parent
PINNED = "628c630"
MAX_PAGE = 20_000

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


def require_root() -> Path:
    root = course_root()
    if root is None:
        raise ToolError("COURSE_REPO is not set or not a clone of ai-integration-course; "
                        "the student must set COURSE_REPO to the clone's folder and restart the server")
    return root


def current_commit(root: Path) -> str:
    """The clone's commit, read from .git without running git (no subprocess)."""
    try:
        head = (root / ".git" / "HEAD").read_text(encoding="utf-8").strip()
        if not head.startswith("ref: "):
            return head[:7]
        ref = head[5:]
        ref_file = root / ".git" / ref
        if ref_file.exists():
            return ref_file.read_text(encoding="utf-8").strip()[:7]
        for line in (root / ".git" / "packed-refs").read_text(encoding="utf-8").splitlines():
            if line.endswith(" " + ref):
                return line[:7]
    except OSError:
        pass
    return "unknown"


def provenance(root: Path) -> dict[str, str]:
    """The commit being read, plus a warning when it is not the pinned one (spec behavior 1)."""
    commit = current_commit(root)
    pinned = os.environ.get("COURSE_COMMIT") or PINNED
    info = {"commit": commit}
    if not commit.startswith(pinned[:7]):
        info["warning"] = f"course repo is at {commit}, pinned {pinned}"
    return info


OUT_OF_SCOPE = "path is outside the course pages; use list_pages to see what exists"


def resolve_page(root: Path, path: str) -> Path:
    """The scope rule (spec behavior 2). Runs before any file is opened; raises ToolError."""
    p = path.replace("\\", "/")
    parts = p.split("/")
    if (p.startswith("/") or ":" in p or ".." in parts or not p.endswith(".md")
            or not (parts[0] in ("weeks", "assignments") and len(parts) > 1 or p == "syllabus.md")):
        raise ToolError(f"{path!r}: {OUT_OF_SCOPE}")
    full = (root / p).resolve()
    if not full.is_relative_to(root.resolve()):
        raise ToolError(f"{path!r}: {OUT_OF_SCOPE}")
    return full


def page_title(text: str, fallback: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return fallback


@mcp.tool()
def read_page(path: Annotated[str, Field(max_length=200, description=(
        "A course page relative to the course repository, for example weeks/08/lab.md, "
        "assignments/week09-mcp-server.md or syllabus.md"))]) -> dict[str, Any]:
    """Read one CPSC 415 course page in full. Call this before writing any quiz question about a
    page, and copy the question's quote from the text it returns, word for word. Only pages under
    weeks/, assignments/ and syllabus.md can be read; a page that does not exist comes back with
    found: false."""
    root = require_root()
    full = resolve_page(root, path)
    if not full.is_file():
        return {"found": False, "path": path,
                "note": f"there is no page {path}; use list_pages to see what exists", **provenance(root)}
    text = full.read_text(encoding="utf-8", errors="replace")
    log.info("read_page %s (%d chars)", path, len(text))
    page = {"found": True, "path": path, "title": page_title(text, path), "text": text[:MAX_PAGE],
            **provenance(root)}
    if len(text) > MAX_PAGE:
        page["truncated"] = True
    return page


def pending_path() -> Path:
    return Path(os.environ.get("STUDY_PENDING") or HERE / "pending.jsonl")


def log_path() -> Path:
    return Path(os.environ.get("STUDY_LOG") or HERE / "progress.jsonl")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    mcp.run()
