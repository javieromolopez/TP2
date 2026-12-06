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
    if not lands_in_scope(root, full):
        raise ToolError(f"{path!r}: {OUT_OF_SCOPE}")
    return full


def lands_in_scope(root: Path, full: Path) -> bool:
    """Where a path really points, links followed, must itself be a page in scope (behavior 2):
    a .md file under weeks/ or assignments/, or syllabus.md, inside COURSE_REPO."""
    base = root.resolve()
    full = full.resolve()
    return full.suffix == ".md" and (full == base / "syllabus.md" or full.is_relative_to(base / "weeks")
                                     or full.is_relative_to(base / "assignments"))


def page_title(text: str, fallback: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return fallback


def pages_in_scope(root: Path) -> list[str]:
    """Every page the scope rule allows, as relative paths, sorted: syllabus.md, weeks/, assignments/."""
    syllabus = root / "syllabus.md"
    found = ["syllabus.md"] if syllabus.is_file() and lands_in_scope(root, syllabus) else []
    for folder in ("weeks", "assignments"):
        for f in (root / folder).rglob("*.md") if (root / folder).is_dir() else []:
            if f.is_file() and lands_in_scope(root, f):
                found.append(f.relative_to(root).as_posix())
    return sorted(found)


def read_text(root: Path, path: str) -> str:
    return (root / path).read_text(encoding="utf-8", errors="replace")


@mcp.tool()
def course_info() -> dict[str, Any]:
    """Which copy of the course the server reads: its folder, its commit, the pinned commit, whether
    they match, and how many pages are in scope. Call this when a student asks what the quiz is
    based on, or when a tool result carries a warning about the pin."""
    root = require_root()
    commit = current_commit(root)
    pinned = os.environ.get("COURSE_COMMIT") or PINNED
    return {"repo": str(root), "commit": commit, "pinned": pinned,
            "matches_pin": commit.startswith(pinned[:7]), "pages": len(pages_in_scope(root))}


@mcp.tool()
def list_pages(week: Annotated[int | None, Field(ge=1, le=13, description=(
        "A week of the course, 1 to 13. Leave it out to list every page"))] = None) -> dict[str, Any]:
    """List the course pages that can be read, with their titles. Call this to find the page for a
    week (for example week 8 lists the files under weeks/08/) before reading it. The course has
    weeks 1 to 13; a week outside that range does not exist."""
    root = require_root()
    paths = pages_in_scope(root)
    if week is not None:
        paths = [p for p in paths if p.startswith(f"weeks/{week:02d}/")]
    pages = [{"path": p, "title": page_title(read_text(root, p), p)} for p in paths]
    result: dict[str, Any] = {"pages": pages, **provenance(root)}
    if not pages:
        result["note"] = f"there are no pages for week {week}" if week else "there are no course pages"
    return result


WORD = re.compile(r"[a-z0-9]+")


def sections(text: str) -> list[tuple[str, str]]:
    """A page split at its ## headings: (heading, body). Text before the first ## goes under the title."""
    heading, body, out = page_title(text, ""), [], []
    for line in text.splitlines():
        if line.startswith("## "):
            out.append((heading, "\n".join(body)))
            heading, body = line[3:].strip(), []
        else:
            body.append(line)
    out.append((heading, "\n".join(body)))
    return out


@mcp.tool()
def search_course(
        query: Annotated[str, Field(min_length=2, max_length=200, description="Words to look for")],
        limit: Annotated[int, Field(ge=1, le=10, description="How many sections to return")] = 5,
) -> dict[str, Any]:
    """Search the course pages for a topic, by keyword, and return the best-matching sections with
    the page path to read next. Call this when the student names a topic rather than a week or a
    page, then read_page the path before writing questions."""
    root = require_root()
    words = set(WORD.findall(query.lower()))
    results = []
    for path in pages_in_scope(root):
        for heading, body in sections(read_text(root, path)):
            section = heading + " " + body
            found = [re.compile(rf"\b{re.escape(w)}\b", re.IGNORECASE) for w in words]
            score = sum(len(f.findall(section)) for f in found)
            if score:                                 # positions in the original text, so the snippet lines up
                first = min((m.start() for f in found if (m := f.search(section))), default=0)
                snippet = " ".join(section[max(0, first - 60):first + 140].split())
                results.append({"path": path, "heading": heading, "snippet": snippet, "score": score})
    results.sort(key=lambda r: (-r["score"], r["path"]))
    if not results:
        return {"results": [], "note": f"no page mentions {query}", **provenance(root)}
    return {"results": results[:limit], **provenance(root)}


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
                              "source": source, "quote": quote, "graded": False}
    log.info("check_question accepted %s", question_id)
    return {"accepted": True, "question_id": question_id, "attempts_left": MAX_ATTEMPTS - ATTEMPTS}


@mcp.tool()
def grade_answer(
        question_id: Annotated[str, Field(max_length=10, description="The id check_question returned, "
                                                                     "for example q3")],
        letter: Annotated[str, Field(pattern="^[A-Da-d]$", description="The student's answer, A to D")],
) -> dict[str, Any]:
    """Grade the student's answer to an accepted question, in code, against the stored key. Call
    this with the letter the student chose, never one you chose. It returns whether it was right,
    the right letter, and the quote from the page to explain a miss. Each question is graded once."""
    q = QUESTIONS.get(question_id)
    if q is None:
        raise ToolError(f"{question_id} was never accepted by check_question in this session; "
                        "grade only ids that check_question returned")
    if q["graded"]:
        raise ToolError(f"{question_id} was already graded")
    q["graded"] = True
    correct = letter.upper() == q["answer"]
    log.info("grade_answer %s %s", question_id, "correct" if correct else "wrong")
    return {"correct": correct, "correct_letter": q["answer"], "source": q["source"], "quote": q["quote"]}


def pending_path() -> Path:
    return Path(os.environ.get("STUDY_PENDING") or HERE / "pending.jsonl")


def log_path() -> Path:
    return Path(os.environ.get("STUDY_LOG") or HERE / "progress.jsonl")


@mcp.tool()
def read_progress(limit: Annotated[int, Field(ge=1, le=20, description="How many recent sessions")] = 5
                  ) -> dict[str, Any]:
    """Read the student's most recent saved quiz sessions (topic, score, total, missed), oldest
    first. Call this when the student asks how they have been doing or what to study next. Only
    sessions a person confirmed with confirm.py are here."""
    try:
        lines = log_path().read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return {"sessions": []}
    except (OSError, UnicodeDecodeError) as e:
        raise ToolError(f"could not read the progress log ({e.__class__.__name__}); "
                        "the student should check STUDY_LOG") from e
    sessions = []
    for line in lines:
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue                      # a broken line is skipped, not fatal
        if isinstance(entry, dict):
            sessions.append(entry)
    return {"sessions": sessions[-limit:]}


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
