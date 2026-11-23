# Plan

## Week 9: the server

Implements part of `spec.md` (Course server and Claude Code host). This is the Build milestone of TP2. The other five tools, the hook, and our own loop come after this.

### Files to create or change
| File | Purpose |
|---|---|
| `server.py` | The MCP server (`MCPServer("course")` from the `mcp` SDK v2), stdio by default. Three tools to start: `read_page`, `check_question`, `save_result`. Logs to stderr only. |
| `confirm.py` | What a person runs to finish a save: shows each pending request and moves it to `progress.jsonl` only on `y`. The server never calls it. |
| `tests/conftest.py` | A small fixture course (`weeks/08/lab.md`, `syllabus.md`, a non-`.md` file, a `.git/config`) in a temp folder. Points `COURSE_REPO`, `STUDY_PENDING` and `STUDY_LOG` at temp paths and resets session state. |
| `tests/test_read_page.py`, `tests/test_check_question.py`, `tests/test_save_result.py` | At least five no-key tests per tool through `async with Client(mcp)`. Committed failing, before the tool's code. |
| `client.py` | A host with no model: starts `server.py` over stdio, lists the tools and their schemas, and calls each tool once. |
| `.mcp.json` | Registers `course` → `python server.py` with Claude Code, in project scope. |
| `transcripts/week09-claude-code.txt` | A Claude Code session that used the tools (`/export`). |
| `CHECKS.md` | Week 9 section: the tools table, the `client.py` output, the stray `print` error, **Server or skill?** and **The gate**. |
| `requirements.txt`, `.gitignore` | `mcp`, `pytest`. `pending.jsonl`, `progress.jsonl` and `.venv/` are ignored. |

### The first tools, and why these three
- **`read_page(path)`** reads from the system our task is about (the course pages), and it carries the scope rule that every other tool relies on.
- **`check_question(stem, options, answer, source, quote)`** is the heart of "the program decides": no question reaches the student unless its quote is on the cited page.
- **`save_result(topic, score, total, missed)`** is our only tool that changes something, so its gate is the hardest part. It records a pending request and saves nothing.

### Order of work
1. Working rules, `requirements.txt` and the spec changes (done: commit `72eb21e`).
2. This plan, approved.
3. For each tool, in the order above: tests (fail) → commit → the tool → tests pass → commit.
4. `client.py`. Run it and paste its output into `CHECKS.md`. Add a `print` once, record the error, and remove it.
5. `.mcp.json`. Start Claude Code from the repo root with the venv active, check `/mcp`, ask one read question, one quiz question and one save, then `/export` the transcript.
6. `CHECKS.md` Week 9 section; tag `week09-submitted`; push.

### Who is doing what
- **Javier Romo:** all of Week 9: the plan, the tests, the server, `client.py`, `.mcp.json`, the Claude Code transcript, `CHECKS.md` and the submission.
- **Ralston Raphael:** after the submission, pulls, runs the tests and `/mcp` on his own machine (as the lab asks of every member), and walks through every tool, the gate and the `print` error with Javier before Week 10. His first pull request comes in the Deploy stage.
- Both of us must be able to explain every tool, the gate and the `print` error.

### Risks
- **Path escape in `read_page`/`check_question`.** If the scope check is wrong, the model can read any file on the student's machine. Blast radius: anything the user can read. Guarded by a check in code that runs *before* any file is opened, plus tests for `..`, an absolute path, a drive letter, `.git/config` and a non-`.md` file.
- **The clone is not at the pin.** The local clone is at `8f849fc` (November 23), not `628c630`. The server reports this as a `warning` field in its results; it does not refuse. Quotes are still checked against the page as it is on disk.
- **Module state in tests.** Accepted questions are kept in memory for the session; tests share the process, so a fixture resets them before each test.
- **The model sees `save_result` as "done".** If its result were ambiguous, the model would tell the student the result was saved. The result says `"saved": false, "pending": true` and a note naming `confirm.py`.
- **Windows vs. macOS.** On Windows `python3` is the Store stub, so `.mcp.json` uses `python`, which is right in any activated venv on both systems.
- **A `print` while debugging** breaks the protocol (the CLAUDE.md rule). Only `logging` to stderr.

### Proof
Misuse cases covered by the no-key tests (`python -m pytest -v`), per tool:

| Tool | Listed with the spec's schema | Wrong type | Out of range | Not found → normal result | Upstream failure → error result | Extra |
|---|---|---|---|---|---|---|
| `read_page` | `path` is a string, max 200 chars | `path: 42` | a 201-char path | `weeks/14/lab.md` → `found: false` | `COURSE_REPO` missing → error naming it | `../`, absolute, `C:`, `.git/config`, `.txt` all refused before opening a file |
| `check_question` | `stem` 10–400, `quote` 15–300, `answer` A–D, `options` keys A–D | `options` as a string | a 5-character stem; `answer: "E"` | quote not in the page → `accepted: false`; an existing page with emphasis/whitespace differences → accepted | `COURSE_REPO` missing → error | duplicate options; source out of scope; the ninth attempt refused |
| `save_result` | `score`, `total` 0–8, `topic` 1–100, `missed` list | `score: "five"` | `total: 9`; `score > total` | a `missed` id never accepted → `pending: false`, nothing written | the pending file not writable → error | nothing left the machine: no socket opened, `progress.jsonl` untouched, the request is on record in `pending.jsonl` |

**What registering the server in Claude Code proves that the tests do not:** that a host we did not write starts `server.py` as a real subprocess from `.mcp.json`, discovers the tools from the protocol alone, and that a model reading only our docstrings chooses to call them, and in a sensible order. It also shows what the host adds to `save_result` (its permission prompt) and what it does not: the request still waits for `confirm.py`. The tests prove the server behaves correctly for the inputs we thought of; Claude Code shows what a real model actually sends.

### Questions asked of this plan, and the corrections
- *"A host sends this tool an argument of the wrong type. What comes back, and does our function run?"* An error result built by the SDK from the schema; our function never runs. Correction: spec behavior 12 said every tool "never raises" and returns `{"error": ...}` itself, as in Week 8. With MCP the type check moves into the schema, so behavior 12 now separates schema errors, `ToolError`, and normal "not found" results, and the wrong-type tests check that nothing was written or read.
- *"The server cannot ask the user anything. For the tool that changes something, what exactly happens when the model calls it, and who finishes the job?"* It appends a pending request and returns `saved: false`. A person finishes the job with `confirm.py`. Correction: the spec had the server writing `progress.jsonl` directly and the gate only in the hosts; a careless host would have let a save through. The spec now puts the gate in the server (behavior 11).
- *"Where does this tool's credential live?"* There is no credential: the course pages are a local clone. `COURSE_REPO` is a path, not a secret, and still lives only in the server's environment.

## Subagents and parallel work
None for Week 9. The server is one file; two people editing it at once would cause conflicts, so tests are reviewed in parallel instead.

**Approved by:** Javier Romo, November 23, 2026
