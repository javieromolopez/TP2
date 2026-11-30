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
import json
import logging
import os
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Any, Literal

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, ConfigDict, Field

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


MAX_ATTEMPTS = 8
Letter = Literal["A", "B", "C", "D"]
OptionText = Annotated[str, Field(min_length=1, max_length=200)]


class Options(BaseModel):
    """Exactly four options, keyed A to D."""
    model_config = ConfigDict(extra="forbid")
    A: OptionText
    B: OptionText
    C: OptionText
    D: OptionText


def normalize(text: str) -> str:
    """The same normalization for page and quote: no Markdown emphasis, single spaces, case kept."""
    return re.sub(r"\s+", " ", re.sub(r"[*_`]", "", text)).strip()


@mcp.tool()
def check_question(
        stem: Annotated[str, Field(min_length=10, max_length=400, description="The question itself")],
        options: Annotated[Options, Field(description="The four options, keyed A, B, C and D, all different")],
        answer: Annotated[Letter, Field(description="The letter of the correct option")],
        source: Annotated[str, Field(max_length=200, description="The course page the question is about, "
                                                                 "for example weeks/08/lab.md")],
        quote: Annotated[str, Field(min_length=15, max_length=300, description=(
            "A sentence copied word for word from the source page that supports the correct answer"))],
) -> dict[str, Any]:
    """Check a multiple-choice question against the course page it cites. Call this for every
    question before showing it to the student: only accepted questions may be asked, by their
    question_id. If it is not accepted, fix every problem listed and call it again, or drop the
    question. At most 8 checks per session, rejections included."""
    global ATTEMPTS
    root = require_root()
    page = resolve_page(root, source)
    if ATTEMPTS >= MAX_ATTEMPTS:
        raise ToolError("question limit reached; quiz with the accepted questions")
    ATTEMPTS += 1

    problems = []
    texts = [options.A, options.B, options.C, options.D]
    if len({t.strip().lower() for t in texts}) < 4:
        problems.append("the four options must all be different")
    if not page.is_file():
        problems.append(f"there is no page {source}; use read_page on a page that exists")
    elif normalize(quote) not in normalize(page.read_text(encoding="utf-8", errors="replace")):
        problems.append(f"quote not found in {source}; copy a sentence from the page exactly")
    if problems:
        log.info("check_question rejected (%d problems)", len(problems))
        return {"accepted": False, "problems": problems, "attempts_left": MAX_ATTEMPTS - ATTEMPTS}

    question_id = f"q{len(QUESTIONS) + 1}"
    QUESTIONS[question_id] = {"stem": stem, "options": options.model_dump(), "answer": answer,
                              "source": source, "quote": quote}
    log.info("check_question accepted %s", question_id)
    return {"accepted": True, "question_id": question_id, "attempts_left": MAX_ATTEMPTS - ATTEMPTS}


def pending_path() -> Path:
    return Path(os.environ.get("STUDY_PENDING") or HERE / "pending.jsonl")


def log_path() -> Path:
    return Path(os.environ.get("STUDY_LOG") or HERE / "progress.jsonl")


@mcp.tool()
def save_result(
        topic: Annotated[str, Field(min_length=1, max_length=100, description="The week or topic quizzed, "
                                                                              "for example Week 8")],
        score: Annotated[int, Field(ge=0, le=8, description="Questions the student got right")],
        total: Annotated[int, Field(ge=1, le=8, description="Questions asked")],
        missed: Annotated[list[str], Field(max_length=8, description="The question_ids the student missed")],
) -> dict[str, Any]:
    """Ask to save a finished quiz to the student's progress log. Call this only after the student
    has said they want the session saved. Nothing is saved by this call: it records a pending
    request, and the student confirms it by running `python confirm.py`. Tell the student that."""
    if score > total:
        raise ToolError(f"score {score} is more than total {total}; send the number right and the number asked")
    unknown = [q for q in missed if q not in QUESTIONS]
    if unknown:
        return {"pending": False, "saved": False, "unknown_ids": unknown,
                "note": "these question_ids were never accepted by check_question; send only accepted ids"}

    root = course_root()
    request = {"id": uuid.uuid4().hex[:8], "when": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "topic": topic, "score": score, "total": total, "missed": missed,
               "commit": current_commit(root) if root else "unknown"}
    try:
        with open(pending_path(), "a", encoding="utf-8") as f:
            f.write(json.dumps(request) + "\n")
    except OSError as e:
        raise ToolError(f"could not record the request ({e.__class__.__name__}); "
                        "the student should check STUDY_PENDING, and nothing was saved") from e
    log.info("save_result pending %s", request["id"])
    return {"saved": False, "pending": True, "pending_id": request["id"],
            "note": "recorded, not saved: the student runs `python confirm.py` to save it to the progress log"}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    mcp.run()
