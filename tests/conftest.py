"""Shared fixtures: a tiny fake course, temp study files, and a fresh session for every test.

No test touches the real clone, the real pending or progress files, the network, or a model.
"""
import sys
from pathlib import Path

import pytest
from mcp import Client

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server  # noqa: E402

LAB = """# Lab: Your first tool

The tool's **schema** is what the model reads before it calls anything.

## Steps

Write the   tests first,
then the `tool` itself.
"""


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def course(tmp_path, monkeypatch):
    """A fake course repository with one lab page, the syllabus, and files that are out of scope."""
    root = tmp_path / "course"
    (root / "weeks" / "08").mkdir(parents=True)
    (root / "weeks" / "08" / "lab.md").write_text(LAB, encoding="utf-8")
    (root / "weeks" / "08" / "notes.txt").write_text("not a page", encoding="utf-8")
    (root / "syllabus.md").write_text("# Syllabus\n\nWeekly labs.\n", encoding="utf-8")
    (root / ".git").mkdir()
    (root / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    (tmp_path / "secret.md").write_text("# Secret\n\nTOP-SECRET-VALUE\n", encoding="utf-8")

    monkeypatch.setenv("COURSE_REPO", str(root))
    monkeypatch.setenv("STUDY_PENDING", str(tmp_path / "pending.jsonl"))
    monkeypatch.setenv("STUDY_LOG", str(tmp_path / "progress.jsonl"))
    server.reset_session()
    yield root
    server.reset_session()


@pytest.fixture
def pending(tmp_path):
    return tmp_path / "pending.jsonl"


@pytest.fixture
def progress(tmp_path):
    return tmp_path / "progress.jsonl"


async def call(name, args):
    """Call a tool through the protocol, in memory, exactly as a host would.

    A host only calls tools the server lists, so the tool must be listed first; otherwise an
    "Unknown tool" error would make the error-result tests pass for the wrong reason.
    """
    async with Client(server.mcp) as client:
        names = [t.name for t in (await client.list_tools()).tools]
        assert name in names, f"{name} is not listed by the server"
        return await client.call_tool(name, args)


async def listed():
    async with Client(server.mcp) as client:
        return {t.name: t for t in (await client.list_tools()).tools}


def text(result):
    return " ".join(getattr(c, "text", "") for c in result.content)
