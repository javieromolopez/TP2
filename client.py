"""A host with no model: start the course server, ask what it offers, call each tool once.

    python client.py

This is everything a host does before a model is involved: launch server.py as a child process
over stdio, discover the tools and their schemas, and call them by name with JSON arguments.
Claude Code does the same, then hands the schemas to its model.

The save it asks for goes to a scratch pending file, so running this never touches your own.
"""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

from mcp import Client, StdioServerParameters

HERE = Path(__file__).resolve().parent


def show(result, limit=300):
    if result.is_error:
        print("  is_error: True |", result.content[0].text[:limit])
    else:
        print("  " + json.dumps(result.structured_content)[:limit])


async def main():
    scratch = Path(tempfile.mkdtemp())
    env = {**os.environ, "STUDY_PENDING": str(scratch / "pending.jsonl"),
           "STUDY_LOG": str(scratch / "progress.jsonl")}
    server = StdioServerParameters(command=sys.executable, args=[str(HERE / "server.py")], env=env)
    async with Client(server) as client:
        for t in (await client.list_tools()).tools:
            print(f"\n{t.name}: {t.description}")
            print("  schema:", json.dumps(t.input_schema))

        print("\n--- read_page('weeks/08/lab.md')")
        page = await client.call_tool("read_page", {"path": "weeks/08/lab.md"})
        show(page)

        print("\n--- read_page('../../.ssh/id_rsa')  (outside the course pages)")
        show(await client.call_tool("read_page", {"path": "../../.ssh/id_rsa"}))

        title = page.structured_content.get("title", "") if not page.is_error else ""
        print("\n--- check_question, quoting the page's title line")
        show(await client.call_tool("check_question", {
            "stem": "What is the title of the Week 8 lab page?",
            "options": {"A": title or "unknown", "B": "Your first agent", "C": "Voice", "D": "Vision tests"},
            "answer": "A", "source": "weeks/08/lab.md", "quote": f"# {title}" if title else "no title here"}))

        print("\n--- save_result with score 3 of 2 (more right than asked)")
        show(await client.call_tool("save_result", {"topic": "Week 8", "score": 3, "total": 2, "missed": []}))

        print("\n--- save_result('Week 8', 1 of 1)")
        show(await client.call_tool("save_result", {"topic": "Week 8", "score": 1, "total": 1, "missed": []}))


if __name__ == "__main__":
    asyncio.run(main())
