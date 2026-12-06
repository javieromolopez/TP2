# Project conventions

<!-- The agent reads this at the start of every session. Keep it short and current.
     Graded: does it reflect how the team actually works? -->

## What this repository is
A study assistant for CPSC 415: an MCP server (`server.py`) over a local clone of the course repository, and (from Week 10) our own agent loop as its second host. See [`spec.md`](spec.md).

## Commands
```
python -m venv .venv; .venv\Scripts\activate; pip install -r requirements.txt   # setup (macOS: source .venv/bin/activate)
python -m pytest -v          # no-key tests, through the protocol
python client.py             # a host with no model: list and call each tool
python server.py             # the server over stdio (hosts start it; .mcp.json registers it)
python confirm.py            # a person confirms or discards pending saves
python agent.py "Quiz me on weeks/08/lab.md" --approve   # our own loop (needs OPENROUTER_API_KEY)
python eval.py --model xiaomi/mimo-v2.6-flash            # the five-task eval (billed, at most 5 cents)
MCP_TOKEN=... python app.py                              # the server over HTTP with a bearer token (Railway runs this)
```

## Conventions
- Python 3.12. Logging to stderr, never `print` in `server.py`. Tool docstrings say *when* to call the tool; argument limits live in the type hints (`Annotated[..., Field(...)]`).
- A tool returns a normal result for "not there", raises `ToolError` for a call that cannot work, and lets the schema reject bad types (spec behavior 12).
- Tests live in `tests/`, named `test_<what it proves, as a sentence>`. They go through the protocol (`Client(server.mcp)`), use the fixture course in `conftest.py`, and need no key. Each is committed failing, with "failing" in the message, before the code.
- One feature per branch, named `<area>/<feature>` (`server/last-tools`, `maintain/week11`, `deploy/railway`, `docs/final`). Stacked branches are merged forward, never rebased once pushed.
- Every pull request gets a `review-pass` (a separate agent, REVIEW.md); each finding is fixed with a test first or answered in the PR.
- A spec change that follows the code is marked *Amended <date>* with its reason, never silent.

## Working rules

For an introductory lab, follow its explicitly assigned stages; the full chain below applies to major projects. Week 1 uses its own minimal repository.

- Write or update `intent/` and `spec.md` before code. Get `plan.md` approved before implementing.
- One feature per branch and pull request. Never push to `main` directly.
- Never commit `.env` or `.claude/settings.local.json`.
- Week 9: the MCP server is server.py, built with the mcp SDK version 2
  (MCPServer from mcp.server; not FastMCP). Stages assigned: plan, tests.
- Tests for a tool are written before the tool's code, and go through the
  protocol with an in-memory Client, with no model and no network.
- Nothing is printed to stdout: the host reads it as protocol. Use logging.
- Credentials are read from the server's environment and never returned in a
  result. A tool with a side effect records a pending request; it never
  completes the effect on a model's request.
- Week 10: agent.py is our own loop and the second host for server.py. No
  agent framework. It discovers the tools from the server; it does not
  import them.
- The loop always has a step cap and a cost cap. Every way a run can end
  has a no-key test with a scripted model, written before the code.
- A tool that changes something runs only after a person approves it in the
  host. With nobody to ask, it is denied.
- memory.json and any pending file are in .gitignore.
- Week 11: eval.py runs five tasks through agent.py and checks each one in
  code, reading the trace and not only the answer. It exits 1 when too few
  pass.
- Nobody, person or agent, edits eval.py or a test to make a failure pass
  without saying so in the pull request.
- The key in GitHub Actions is a separate key with a monthly limit. It is a
  repository secret and is never printed.
- A skill says what it must not do as well as what it does.

## Common mistakes
Things the agent got wrong before and must not repeat. Add to this list as they happen.
- Writing facts into CHECKS.md or the slides from memory. "80 tool calls" was 76, and "asked one" was all three: read the trace in `eval-traces/` first.
- Describing a feature as done in the spec before it exists. The Claude Code hook was in `spec.md` from November 16 and built on December 5.
- Adding a tool without adding it to the loop's `READ_ONLY` set, so the loop denied every lookup.
- A word-list check that passes or fails the wrong answers: "no mistakes, your result has been saved" (passed), and "if you'd like it recorded" (failed).
- Doubled backslashes when editing code through the shell: write the edit to a file, or use the editor.
- Calling the server "deployed" before it is. Until there is a URL and a recorded 401 and quiz, it is "deployable".
