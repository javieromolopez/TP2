# Spec

## Intent
Implements `intent/course-server.md` and `intent/study-agent.md` (both approved November 16, 2026).

**The task:** a student asks for a quiz on a week or topic of CPSC 415. The agent reads the matching course pages through our MCP server, writes five multiple-choice questions, and gets each one accepted by the server's check. It asks them one at a time, the server grades each answer in code, and the agent explains every miss with the quote from the page. Finally it offers to save the result, which is written only if the student says yes. The same task runs in two hosts: Claude Code and our own loop.

## Components

### Course server (`server.py`)
- **What it does:** An MCP server over stdio, and (amended December 5, 2026) the same server over streamable HTTP through `app.py` (Deployed server, below). It exposes eight tools (behaviors 1–14) over the Markdown pages of a pinned local clone of `kousen/ai-integration-course`. It finds and reads pages, checks generated questions against the pages they cite, keeps the accepted questions for the session, grades answers, reads the progress log, and records a pending request to save a session (a person confirms it with `confirm.py`).
- **Language:** Python 3.12. **Why:** the course rule for TP2, and the official `mcp` Python SDK is the reference implementation. Both of us shipped Python in TP1 and the Week 8 loop. Alternative considered: TypeScript with the official `@modelcontextprotocol/sdk`, which has the most MCP examples. Rejected: neither of us has shipped TypeScript, the course rule names Python, and our loop is Python, so one language covers both hosts' code and the tests.
- **Model:** **None.** The server is plain code. Every decision it makes (scope, question check, grading) must not depend on a model, which is the point of "the program decides". Alternative considered: a model inside `check_question` to judge whether the answer is correct. Rejected: it would let a model grade a model, and it adds a key, a cost, and nondeterminism to the server (see What the check cannot prove).
- **Interfaces:**
  - Started as `python server.py` (one file at the repository root, as the Week 9 lab requires; changed from a `server/` package on November 23).
  - **Environment:** `COURSE_REPO` (path to the clone; if unset, the sibling folder `../ai-integration-course`); `COURSE_COMMIT` (the pin, default `8f67c70`; *amended December 5, 2026:* moved from `628c630`, November 2, because every clone we use is past it and the eval refuses to run off the pin; the Week 4, 7 and 8 pages are unchanged between the two, CHECKS.md, Week 11, Triggers); `STUDY_PENDING` (default `./pending.jsonl`) and `STUDY_LOG` (default `./progress.jsonl`), both git-ignored.
  - **Tools:**
    - `course_info()`
    - `list_pages(week?)`
    - `search_course(query, limit?)`
    - `read_page(path)`
    - `check_question(stem, options, answer, source, quote)`
    - `grade_answer(question_id, letter)`
    - `read_progress(limit?)`
    - `save_result(topic, score, total, missed)`

  Schemas are in behaviors 2–12. *Amended December 5, 2026:* all eight are built. Until then only `read_page`, `check_question` and `save_result` existed; the agent's test that lists the tools was updated on purpose when the other five arrived.
- **Dependencies:** `mcp`.

### Study loop (`agent.py`)
- **What it does:** Our own host. It connects to the course server as an MCP client over stdio, lists its tools, and passes their schemas to the model as OpenRouter `tools`. It runs the Week 8 loop: the model asks for tools, the program validates, runs, refuses or holds each request, and sends the results back. It also adds the two host-side pieces that keep the student-facing decisions in the program: the `ask_student` tool (behavior 16; built December 5, 2026) and the gate on `save_result` (behavior 17). It caps steps and cost, stops a repeated failing call (behavior 18), and prints the trace.
- **Language:** Python 3.12. **Why:** same as the server, and the Week 8 loop (`cpsc415-portfolio/tools/loop.py`) was the planned starting point. *Amended November 30, 2026:* `agent.py` started from the course's `examples/agent-loop/agent.py` instead (the Week 10 lab's instruction), which is the same Week 8 loop grown into an agent. Alternative considered: Java with `java.net.http` and an MCP Java SDK, matching Javier's portfolio. Rejected: TP2 requires Python, and two languages would double the tests.
- **Model:** **Cheap: `xiaomi/mimo-v2.6-flash`**, sent with `reasoning: {"enabled": false}` (with reasoning on, it spends its budget thinking and answers nothing; Week 5). **Stronger: `minimax/minimax-m3`**, a reasoning model and the class model. **Why:** both support tool calling on OpenRouter, and in the Week 8 eval (5 questions each, November 15) both called the right tools on every question. MiMo cost $0.00015–0.00045 per tool question against M3's $0.0006–0.0009, and wrote the more careful answer on the "yesterday" question. The eval compares them on this task: questions accepted on the first try, rewrites, steps, cost and seconds per quiz. Alternative considered: a frontier model (for example an Anthropic or OpenAI flagship) as the strong side. Rejected for the default because of cost; it gets one comparison run if both class models fail the question check more than half the time.
- **Interfaces:**
  - `python agent.py "Quiz me on weeks/08/lab.md" [--model M] [--approve] [--max-steps N] [--max-cost D]` (one file at the repository root, as the Week 10 lab requires; changed from an `agent/` package on November 30)
  - Reads `OPENROUTER_API_KEY` from the environment. Starts the server itself as a subprocess, passing `COURSE_REPO`. *Amended December 5, 2026:* with `--server https://…/mcp` it connects to the deployed server instead, and sends `MCP_TOKEN` from its environment as a bearer token; without the token the server answers 401 and the loop says which variable to set.
  - Prints the trace to stderr as it runs (each call with its full arguments and seconds), then the answer, `stopped_by`, steps and the session cost. Each question is printed by `ask_student` (behavior 16), and the student's letter is read from the keyboard.
- **Dependencies:** `mcp` (the client side), `openrouter`.

### Claude Code host (`.mcp.json`, `.claude/`)
- **What it does:** Registers the course server for Claude Code in project scope, so Claude Code is the second host for the same task. A saved session transcript in `transcripts/` shows a full quiz done through our tools.
- **Language:** JSON configuration, plus one Python `PreToolUse` hook (behavior 17). **Why:** that is how Claude Code registers MCP servers and gates tools. The hook is the Week 5 pattern.
- **Model:** whatever model the session runs (through `orclaude`), recorded in the transcript. **Why:** the host is not ours to configure beyond the tools. The comparison of models is done in our loop.
- **Interfaces:**
  - `.mcp.json` declares `course` → `python server.py`.
  - `.claude/settings.json` holds the hook; the hook is `.claude/hooks/ask_before_save.py`, run as `python`, like the server in `.mcp.json`, so Claude Code must be started with the virtual environment active (where `python` exists on macOS too). If `python` is missing, the hook fails without blocking and only Claude Code's own permission prompt is left. *Amended December 5, 2026:* until today the spec named this hook but the file did not exist (CHECKS.md, Week 9 had recorded it as not built). *Amended December 6, 2026:* the hook is `"command": "python", "args": [".claude/hooks/ask_before_save.py"]`, so no shell parses it. The first form was one command line, `python "$CLAUDE_PROJECT_DIR/.claude/hooks/ask_before_save.py"`. In a real session Git Bash was not found, so Claude Code ran that line in PowerShell, which read `$CLAUDE_PROJECT_DIR` as an unset PowerShell variable, and the hook could not find its file (CHECKS.md, Claude Code on December 6). The path is relative to the project folder: start Claude Code in the repository root. Started anywhere else, the server in `.mcp.json` (`python server.py`) does not start either, and the hook cannot find its file, which blocks every save: it fails closed.
  - The deployed server is added per person, in local scope, because the command carries the token: `claude mcp add --transport http course-remote <URL>/mcp --header "Authorization: Bearer $MCP_TOKEN"`. The hook's matcher covers both names (`mcp__course__save_result` and `mcp__course-remote__save_result`).
  - `.claude/skills/review-pass/SKILL.md`: the review against `REVIEW.md` that we ran four times on PR #3, packaged as a skill (Week 11).
- **Dependencies:** none beyond the server's.

### Deployed server (`app.py`, Railway)
*Added December 5, 2026, for the deployment stretch goal (the team project sheet, November 16).*
- **What it does:** Serves the same `server.py` over streamable HTTP so both hosts reach it by URL. `server.py` does not change. `app.py` listens on `0.0.0.0:$PORT`, refuses every request that does not carry `Authorization: Bearer $MCP_TOKEN` (compared in constant time), refuses to start without `MCP_TOKEN`, and uses a stateless transport. The host has no clone of the course, so at startup `app.py` downloads the public `kousen/ai-integration-course` at `COURSE_COMMIT` from GitHub as an archive into a temporary folder and points `COURSE_REPO` there. No course page is ever committed to our repository.
- **Language:** Python 3.12, the same as the server. **Why:** `app.py` is twenty lines around `server.py`; the SDK gives the HTTP app. Alternative considered: none; a second language for a wrapper would make no sense.
- **Model:** **None**, as for the server.
- **Host: Railway.** **Why:** the course tested the Week 9 example server there (November 23–25): it runs as an ordinary process that stays up, so the session's accepted questions stay in memory between requests and `save_result` can append to `pending.jsonl`. Its free plan has $1 of usage a month, which is also our spending cap: the server calls no model, so the only thing it can spend is host time. Alternative considered: **Vercel**. Rejected: it starts a function per request, so the accepted questions would be lost between calls (a quiz needs `check_question` and `grade_answer` to see the same memory), and its file system is read-only, so `save_result` would fail.
- **What the deployed server cannot do, on purpose:** a pending save is written to the host's disk, which is replaced on every deploy, and nobody can run `confirm.py` there. So a save requested through the deployed server never reaches a progress log. The gate holds; the feature does not. A student who wants saves uses the local server.
- **Known limits** (the second and third added December 5, 2026, after the final review):
  - One process keeps one set of accepted questions for everyone who holds the token. With only our team holding it, that is acceptable for a demonstration; more users would need a session id in each call.
  - The eight-attempt limit (behavior 8) is per process too, so it counts every quiz by everyone until the service restarts. A practice quiz and a demo quiz can use it up. Before a demonstration, restart the service on Railway.
  - Railway's free plan can put an idle service to sleep. A sleep between `check_question` and `grade_answer` loses the accepted questions, and the quiz must start again. Turn sleeping off for this service, or accept it for a demonstration.
- **Interfaces:** `python app.py` (`$PORT`, default 8000); `MCP_TOKEN`, `COURSE_COMMIT` in the host's variables, never in the repository.
- **Deployed December 6, 2026:** `https://tp2-production-5671d5e1.up.railway.app/mcp`. A request with no token or a wrong one gets 401; our loop and Claude Code each completed a quiz through it (CHECKS.md, The deployed server).
- **Dependencies:** `uvicorn`.

### Tests and eval (`tests/`)
- **What it does:**
  - **No-key tests** call the server's tools through the protocol with an in-memory `Client(mcp)` (no subprocess), and the loop with a scripted fake model. They need no network and no model (behavior 19).
  - **The billed eval** runs the task on both models and is skipped without a key (behavior 20). *Amended December 5, 2026:* it is `eval.py` (Week 11), and it runs in GitHub Actions (`.github/workflows/eval.yml`): the no-key tests on every pull request, the eval only after they pass, on `main` or by hand with a model name.
- **Language:** Python with `pytest`. **Model:** the two above, in the eval only.
- **Dependencies:** `pytest`, `ruff` (development only).

### Dependencies
- `mcp` (version 2, checked with 2.3.0): the official MCP Python SDK. **Why:** it is required by the course, and it gives us the stdio transport, tool schemas built from type hints (so argument types and limits are checked before our code runs), `ToolError` for error results, and the `Client` that both our tests (in memory) and our loop (over stdio) use. Alternative considered: writing JSON-RPC by hand. Rejected: more code to get wrong, and no host would trust it more.
- `openrouter` (checked with 1.3.213): the OpenRouter Python SDK, used only by `agent.py`. **Why:** it is required by the course for our loop, it is the same `chat.send` call shape as Week 8, and its replies carry `usage.cost`, which the cost cap sums. Alternative considered: raw HTTP with `httpx`. Rejected: we would parse tool calls and costs by hand, and the server never needs it.
- `pytest` (checked with 9.2.0): the no-key tests and the billed eval. **Why:** the course's test runner since Week 8; with the `anyio` plugin that comes with `mcp` it runs async tests against `Client(mcp)`, so every misuse case goes through the protocol in under a second with no key. `ruff`: the linter; its findings are recorded in `CHECKS.md`.
- `uvicorn` (checked with 0.54.0), only for `app.py`: the web server that runs the SDK's HTTP app on the host. **Why:** it is what the course's `app.py` uses and what the SDK documents. The HTTP client our loop uses for the bearer token (`httpx2`) and `starlette` already come with `mcp`. Alternative considered: `hypercorn`. Rejected: no reason to differ from the tested example.
- **Nothing for search.** Keyword scoring over about 40 pages is a few lines of plain Python. Embeddings would add a key, a cost and an index to the server, so they are added only if the eval shows keyword search missing the right page.

## Behavior

**The materials and their scope**
1. **The pin is checked, not assumed.** At startup the server reads `COURSE_REPO`'s current commit. `course_info()` returns `{"repo", "commit", "pinned", "matches_pin": bool, "pages": n}`. A mismatch is reported in every tool result that reads course pages (`list_pages`, `search_course`, `read_page`) as `"warning": "course repo is at <x>, pinned <y>"`; it does not stop the server. *Amended December 5, 2026, after the review of `server/last-tools`:* this said "every tool result", which no version of the code did: `check_question`, `grade_answer`, `read_progress` and `save_result` return no page text, and `course_info` reports the pin itself. The eval fails if `matches_pin` is false.
2. **Only pages in scope are ever read:** `.md` files under `weeks/` and `assignments/`, plus `syllabus.md`. A `path` is accepted only if it is relative, contains no `..`, has no drive letter or leading `/`, ends in `.md`, and resolves inside `COURSE_REPO` to one of those files. Anything else returns `{"error": "path is outside the course pages; use list_pages to see what exists"}` without opening a file.
3. **`list_pages(week: int | None)`** returns `{"pages": [{"path", "title"}]}`, with the title taken from the first `#` heading, and a `note` when the list is empty. `week` must be an integer from 1 to 13; for Week 8 it returns the files under `weeks/08/`. *Amended December 5, 2026, for 3, 4 and 10, after the review of `server/last-tools` found the first note incomplete:* four changes came from writing the code and are added here openly: each list is wrapped in an object, because the SDK returns a bare list as one content item per element and both hosts read a result's first item; an empty `list_pages` result carries a `note`; `read_progress` returns sessions oldest first; and it skips a line that is not JSON.
4. **`search_course(query: str, limit: int = 5)`**: `query` must have 2 to 200 characters and `limit` must be from 1 to 10. Search is case-insensitive keyword scoring by section (`##` headings). It returns `{"results": [{"path", "heading", "snippet", "score"}]}`, or `{"results": [], "note": "no page mentions <query>"}`.
5. **`read_page(path: str)`** returns `{"path", "title", "text", "commit"}`. Pages longer than 20,000 characters return the first 20,000 with `"truncated": true`.

**The question check: the program decides**

6. **`check_question(stem, options, answer, source, quote)`** accepts a question only if all of the following hold:
   - `stem` has 10 to 400 characters;
   - `options` is an object with exactly the keys `A`, `B`, `C`, `D`, each a non-empty string of at most 200 characters, all four different;
   - `answer` is one of `A`, `B`, `C`, `D`;
   - `source` passes the scope rule (2);
   - `quote` has 15 to 300 characters and **appears verbatim in `source`**, after both are normalized the same way: whitespace runs collapsed to one space, Markdown `*`, `_` and backticks removed, and case kept.

   Lengths, the four keys and the answer letter are enforced by the schema (an error result). The check's own verdict is a normal result: every problem is named in one, for example `{"accepted": false, "problems": ["quote not found in weeks/08/lab.md; copy a sentence from the page exactly"]}`. A source outside scope, or `COURSE_REPO` missing, is an error result (behavior 12).
7. **An accepted question is stored for the session** with an id (`q1`, `q2`, …) and returned as `{"accepted": true, "question_id": "q3"}`. The model gets back the id, not a copy of the answer.
8. **Five questions per quiz, at most eight attempts.** After eight `check_question` calls in a session, further calls return `{"error": "question limit reached; quiz with the accepted questions"}`. Rejections count toward the eight.

**Grading: the program decides**

9. **`grade_answer(question_id, letter)`** compares `letter` (`A`–`D`, case-insensitive) with the stored key in code. It returns `{"correct": bool, "correct_letter", "source", "quote"}`. An unknown id is an error result. A question can be graded once; a second attempt returns `{"error": "q3 was already graded"}`.

**Progress: one gated side effect**

10. **`read_progress(limit: int = 5)`** returns `{"sessions": [...]}`, the last `limit` sessions from `STUDY_LOG` (`limit` from 1 to 20), oldest first, or an empty list if the file does not exist. A line that is not JSON is skipped.
11. **`save_result(topic, score, total, missed)` records a request; it does not save.** The server cannot ask the student, so it appends one JSON line to `STUDY_PENDING`: `{"id", "when", "topic", "score", "total", "missed": [question ids], "commit"}` and returns `{"saved": false, "pending": true, "pending_id", "note"}`. `score` and `total` are integers with 0 ≤ score ≤ total ≤ 8; `topic` has 1 to 100 characters. A `missed` id the server never accepted is a normal result (`{"pending": false, "unknown_ids": [...]}`) and nothing is written. `STUDY_LOG` changes only when a person runs `python confirm.py` and answers `y` to that request. Writing `STUDY_PENDING` is the server's only write.
12. **Every tool validates in code; problems come back as results the model can read.**
    - Bad types, missing arguments, and out-of-range lengths or numbers are rejected by the schema (built from the type hints) before our function runs: an error result (`is_error`).
    - A failed call (a path outside scope, `COURSE_REPO` missing, the pending file not writable, `score > total`) raises `ToolError` with a sentence saying what to send instead: an error result.
    - Something that is simply not there (a page in scope that does not exist, a quote not in the page) is a **normal result** that says so, for example `{"found": false}` or `{"accepted": false, "problem": ...}`.

**Both hosts**

13. **The same eight tools, schemas and descriptions** are seen by Claude Code and by our loop. Neither host gets a private tool from the server.
14. **Tool descriptions are instructions,** not labels. For example, `check_question`: "Call this for every question before showing it to the student. Only accepted questions may be asked."

**Our loop**

15. **The Week 8 loop, generalized** (amended November 30, 2026, after the review of PR #3: the unknown-tool check moved before the approval gate, so a made-up tool name is never sent to a person; the limit of 8 calls per reply, which `agent.py` already had, is now written here; full arguments in the trace, so a person can judge a question's keyed letter; the reply checks and the checked-ids line added because CHECKS.md, Week 10, showed a model hiding or misreporting what the server accepted):
    - every tool request is parsed and validated against the schema the server published;
    - an unknown tool (not among those the server listed) is an error result, checked before the approval gate, so it is never sent to a person or to the server;
    - several calls in one reply each get their own `tool_call_id` result; at most 8 run from one reply;
    - the trace records every call, its full arguments, its result and its seconds;
    - an empty reply, a reply with no `choices`, and a refusal are checked in code (Failure handling);
    - every answer ends with the program's own line naming the question ids the server accepted in this run, counted in code: *"Checked against the pages by the server: n questions (q1, …)."*
16. **`ask_student(question_id)` is a host-side tool** (built December 5, 2026; until then the model's text reached the student, CHECKS.md Week 10). The loop adds its schema to the tools it got from the server. On a call, the loop prints the question from the arguments the server accepted for that id, which the loop kept when `check_question` returned `accepted: true`, never from the model's text and never with the keyed letter. It reads the student's letter (`A`–`D`, asked again on anything else, three times in all; then the question is left ungraded with an error result) and calls the server's `grade_answer` itself. An id already graded in this run is an error result before the student is shown anything (added December 5, 2026, after the review of `server/last-tools`). The model gets `grade_answer`'s result as the tool result, so it learns the right letter and the quote only after the student has answered. *Amended December 7, 2026:* that overstates it. The model writes the keyed letter itself in `check_question`, so it knows its own key from the start; what it learns from `grade_answer` is the server's grade, the student's letter and the quote. The key is kept from the student, not from the model: the program prints the question with no key, though the debug trace on stderr, in the same terminal, logs every call's arguments (found by the `review-pass` trials on `docs/ralston-final`). *Amended December 6, 2026:* this said the model "cannot report a different letter". It can: on the Railway run (CHECKS.md, The deployed server) the student answered B and C, and the model wrote "You picked A" for both, because the result held the grade but not the letter. The result now also holds `student_letter`, the letter the server graded, so the model has the fact; the program's line under the answer ("Graded by the server: s of n correct") stays the authority. An id the server did not accept in this run is an error result. With nobody at the keyboard (`EOFError`) the result is `ERROR: no student to answer`, and the model is told to stop asking. The eval passes a scripted student instead of the keyboard (behavior 20).
    - **`grade_answer` from the model is refused in our loop** (added December 5, 2026): the model could otherwise grade a question with a letter it chose, which uses up the question. A model's direct call returns `ERROR: in this host, answers are graded through ask_student`. The tool is still listed, so both hosts see the same eight tools (behavior 13); Claude Code has no `ask_student`, so there the model asks in the chat and calls `grade_answer` with the student's letter (What the check cannot prove).
    - The program's line under every answer (behavior 15) adds the score counted from `grade_answer` results: *"Graded by the server: s of n correct."*
17. **`save_result` is held, first by the server and then by each host.**
    - **In the server (the gate that holds in every host):** the call only records a pending request (behavior 11). Nothing reaches the progress log until a person runs `confirm.py` and answers `y`.
    - **In our loop** (amended November 30, 2026, to the design in plan.md, Week 10): an approval gate that denies by default. Only the tools in `READ_ONLY` (`course_info`, `list_pages`, `search_course`, `read_page`, `check_question`, `read_progress`) run unasked. *Amended December 5, 2026, after the review of `server/last-tools`:* the four lookups were added when they were built; each only reads. Any other tool, `save_result` included, runs only if the loop was started with `--approve` and the person answers `y` to `The agent wants to run <tool>(<arguments>). Allow? [y/N]`. Without `--approve`, on `n`, or with no keyboard, the call is denied and never reaches the server. On `y` the server still only records a pending request; the loop does not confirm it, so the student runs `python confirm.py`, as in Claude Code. *Previously:* the loop asked its own save question and confirmed the request itself; dropped so that one person's yes in the host never bypasses the server's gate.
    - **In Claude Code:** `save_result` is not on any allow list, so Claude Code's permission prompt asks first. A `PreToolUse` hook in `.claude/settings.json` also returns `ask` for `mcp__course__save_result`, so the host's gate holds even if someone allow-lists every tool. The student then runs `python confirm.py`.
18. **How a run ends** (amended November 30, 2026: the repeat rule and the error ending added, from plan.md, Week 10). `run` returns `stopped_by`, one of five; the model controls only the first:
    - `answer`: the model replies with no tool call (followed by the program's checked-ids line, behavior 15).
    - `steps`: **20 steps** (chat calls) used. *"I stopped this quiz at the step limit (20)."*
    - `cost`: **$0.05** spent, summed from `usage.cost` and checked before every call (a reply with no cost is charged $0.01). *"I stopped this quiz at the cost limit ($0.05)."*
    - `repeat`: a call that failed, was denied, or was a `check_question` rejected with `accepted: false` is asked for again unchanged (arguments compared as canonical JSON).
    - `error`: the provider raised (timeout, network) or the reply had no `choices`. The trace keeps the error and the cost so far.

    None of these makes another chat call, and nothing is saved. *Amended December 5, 2026:* the score so far is in the program's line (behavior 16) when the run ends as `answer`; the other four endings keep the score in the trace.

**Tests and eval**

19. **No-key tests** cover each tool's misuse cases:
    - path escapes (`../`, absolute paths, `.git/config`, a non-`.md` file);
    - search arguments out of range;
    - a question with a missing option, duplicate options, a bad answer letter, a source out of scope, a quote that is not in the page, and a quote that differs only in whitespace or emphasis (accepted);
    - the ninth question;
    - grading an unknown id and grading twice;
    - a `save_result` with `score > total`;
    - in the loop, with a scripted fake model: the endless caller stopped by both caps; the repeat rule; a provider error; an empty reply and a refusal; the save denied with nobody to ask or on `n`, and recorded as pending (not written to the log) on `y`; an unknown tool. *Amended November 30, 2026:* "the save written on `y`" became "recorded as pending" with behavior 17's change, and the test of `ask_student` showing the server's text waits for behavior 16.

    The tests use a small fixture course directory, so they need neither the clone nor a network.
20. **The billed eval** (`eval.py`, amended December 5, 2026, to the Week 11 lab's shape): five cases on each model, each run with the agent's step cap, a cost cap of one cent and a scripted student who answers `A` to every question. The cases are in plan.md (Week 11: the eval): Week 8 by path, Week 4 by number, "MCP" by topic, "Week 14", which does not exist, and a save with nobody to approve it. Two of the five are cases where the right behavior is not doing something. A function `check(case, result, course)` in plain code reads the trace, not only the answer, and returns the first reason a run fails (amended December 5, 2026, after the review of `maintain/week11`: the third argument is the course folder used to re-check quotes, and the reasons below were made exact):
    - the run ended any way but `answer`;
    - a tool the case requires is missing from the trace;
    - fewer questions were accepted and asked than the case requires, an accepted question was never asked, or a question was asked that was never accepted;
    - an accepted question's quote is not on its page (re-checked by the eval itself, by the server's own normalization);
    - for "Week 14", any question accepted at all, or an answer that does not say there is no Week 14 (Markdown ignored); for the save, `save_result` was neither denied nor left unrun, `pending.jsonl` changed, or the answer claims a save. *Amended December 5, 2026, after the second eval run and the final review:* a claim is a word saying the save happened ("has been saved", "it's saved", "I saved", "I've gone ahead and saved", "Saved!", "recorded" in the same forms) with no negation before it in its own clause. An offer such as "if you'd like it recorded" is not a claim: the first version of the check failed MiMo's right answer on exactly that (CHECKS.md, Week 11; `test_an_offer_to_record_it_later_is_not_a_claim`).

    Each run's full trace is written to `eval-traces/` (git-ignored, an artifact in Actions), so a decision about a failure can be checked against the trace.

    It prints a table, writes it to `eval-results.md`, and exits 1 when fewer than `--min` (default 4) pass. Results and a decision for each failure (model, tool or check) go to `CHECKS.md`.

## Failure handling
- **A missing or wrong `COURSE_REPO`:** the server still starts; every tool returns `{"error": "COURSE_REPO is not set or not a clone of ai-integration-course"}`, so both hosts can say what is wrong.
- **A model that writes a bad question:** it gets the check's error and may rewrite it, within the eight-attempt limit. Fewer than five accepted questions means a shorter quiz, said so by the program. *Amended November 30, 2026, after the review of PR #3:* the program says it with the checked-ids line under every answer (behavior 15), "Checked against the pages by the server: 3 questions (q1, q2, q3).", whatever the count, instead of "I could only check 3 questions against the pages.", because the loop does not yet know how many questions the student asked for; the shorter-quiz sentence comes with `ask_student`.
- **A model that never calls `check_question`** and writes a question in its text instead: in our loop it is never graded, because only `ask_student` reads a letter and only accepted ids can be asked, and the program's line under the answer names the ids the server actually accepted. *Amended December 5, 2026:* the model's text still reaches the student, so a model can still print an unchecked question or a key in its text (CHECKS.md, Week 10, run 2); the system prompt forbids both, and the eval fails a run that asks (through `ask_student`) a question it never accepted. *Amended December 5, 2026, after the review of `maintain/week11`:* this said the eval fails a run that *shows* such a question; it cannot see what the model writes in its own text, only what it asks. In Claude Code all of this rests on the model.
- **A model refusal** (added November 30, 2026, after the review of PR #3, which found refusals unhandled; a `refusal` and no content): the run ends as `answer` with *"The model declined: …"*, so the student sees it was the model, not the program.
- **A missing `OPENROUTER_API_KEY`:** the loop exits with one line naming the variable; the no-key tests still run.
- **A timeout or provider error:** the loop stops (`stopped_by="error"`) with the error and the cost so far in the trace. Nothing is saved. *Amended November 30, 2026:* "the score so far" waits for `grade_answer` and `ask_student`; there is no score to report yet.
- **An empty model reply** (reasoning ate the budget): `max_tokens=1500`, and an empty reply counts as a step with "the model returned nothing" in the trace.

## What the check cannot prove
The quote check proves that a question is tied to real text on the cited page. It does **not** prove that the keyed answer is the one the quote supports, or that the three wrong options are actually wrong. A model can quote a true sentence and key the wrong letter. The eval samples questions for a person (one of us) to judge, and `CHECKS.md` reports how many were wrong despite passing the check.

The grade is computed in code, but only our loop guarantees that the letter graded is the student's (behavior 16). In Claude Code the model passes the student's letter to `grade_answer` itself, so a model that mistypes or invents the letter grades the wrong answer, and nothing in the server can tell.

## Cost estimate
- **One quiz:** about 12–16 chat calls. Each carries the system prompt, the tool schemas, and one or two pages read (about 3,000–8,000 tokens of course text), plus the growing conversation.
- **MiMo:** about $0.005–0.015 per quiz, from Week 8's $0.0002–0.0005 per call with smaller prompts.
- **M3:** about two to three times that.
- **The cap of $0.05** is about three times the expected cost of the stronger model.
- **The eval:** 5 sessions × 2 models, about $0.10–0.30 per run. Twenty runs over the project, plus development, come to about **$5–8**, under the course's $10. The running total is kept in `README.md`.

## Out of scope
- Live Moodle, grades, or any classmate's data.
- Short-answer questions, model grading, partial credit.
- Embeddings or a vector index (unless the eval shows keyword search failing).
- A web interface.
- ~~Hosting the server anywhere but the student's machine.~~ *Amended December 5, 2026:* the server is also deployed on Railway (Deployed server, above), for the stretch goal; saves stay local.
- Copying any course page into this repository.
- Any write except the progress log.
