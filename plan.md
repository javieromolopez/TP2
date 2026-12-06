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

## Week 10: the agent

Implements spec.md's **Study loop**, the second host for `server.py` (TP2 requires two hosts for one server; Claude Code is the first). It starts from the course's `examples/agent-loop/agent.py` and keeps only the caps and the two decisions below. No agent framework.

### Files to create or change
| File | Purpose |
|---|---|
| `tests/test_agent.py` | No-key tests: a `FakeLLM` that returns scripted replies, and our real server connected in memory with `Client(server.mcp)` (the test imports the server; the agent does not). Committed failing, before `agent.py`. |
| `agent.py` | Our loop. `run(task, model, server, llm=None, *, max_steps, max_cost, approve)` returns `{answer, stopped_by, steps, cost, trace}`. It lists the tools from the server and passes their schemas to the model; it never imports `server.py`. The CLI starts `server.py` over stdio (or a URL with `--server`). |
| `CHECKS.md` | Week 10 section: runs on two models, each cap tripped once, one full trace, three findings. |
| `requirements.txt`, `spec.md`, `CLAUDE.md`, `.gitignore` | `openrouter` and its reason; the Week 10 working rules; `memory.json` ignored (done: commit `a7398b7`). |

### The two decisions, and why our task needs them
1. **An approval gate (required).** `save_result` changes something (it appends to `pending.jsonl`). `READ_ONLY = {"read_page", "check_question"}`; every other tool, including one added later and forgotten here, runs only if `approve(name, args)` returns yes. With no approver (`--approve` not given, or no keyboard: `EOFError`), it is **denied** and the server never hears of it. The host's gate asks the student *before* the request exists; the server's gate (pending only, `confirm.py`) still holds after a yes. `check_question` is listed as read-only even though it keeps the accepted questions in the server's memory: it writes no file, and gating it would make a person approve every question the quiz needs.
2. **The repeat rule.** Two of our tools fail in ways a model might retry unchanged: `read_page` on a path outside scope (an error result), and `check_question` with a quote that is not on the page. The second is a *normal* result (`{"accepted": false, "problems": [...]}`), so the example's rule (errors and denials only) would not catch it, and each unchanged retry also burns one of the server's eight attempts. Our rule: an error, a denial, **or a `check_question` result with `accepted: false`** is remembered as `(name, arguments)`; the same call asked again ends the run with `stopped_by="repeat"`. A rewritten question (any argument changed) is a new call and is allowed, and so is the same successful call twice.

Not chosen: **a plan first** (the order is fixed by the tools themselves: read, then check; the docstrings already say so), **a context budget** (summarizing would lose the exact page text that every quote must match, which is the one thing our check needs; instead a page result is passed whole, up to the server's own 20,000-character cap), **memory** (a quiz needs nothing from the last run, and a saved note is untrusted input next to a tool that writes).

### The caps, and how we chose the values
- **Step cap: 20 steps** (billed chat calls in the loop), from spec.md behavior 18. A five-question quiz is at most about 12–16 replies (one `read_page`, up to eight `check_question` attempts if each comes in its own reply, the answer, and later `ask_student` per question); both class models usually send several calls in one reply, so a normal run should be 3–6 steps. 20 leaves room for rewrites without letting a loop run on. At most 8 tool calls run from one reply.
- **Cost cap: $0.05 per run**, summed from `usage.cost`, from spec.md behavior 18: about three times the expected cost of a quiz on the stronger model. A reply that reports no cost is charged $0.01, so the cap still ends the run.
- **How far one run can pass the cost cap:** the cap is checked before each call, and a call's cost is known only after it returns, so a run can exceed it by **one call**. Our largest call carries a 20,000-character page (about 5,000 tokens) plus the schemas and conversation, estimated at $0.001–0.003 on M3 (to be checked in the runs). Acceptable: the cap bounds a runaway loop, not the last cent.

### Who is doing what
- **Javier Romo:** this plan, the tests, `agent.py`, the runs, `CHECKS.md`, the tag and the Moodle submission.
- **Ralston Raphael:** pulls the branch, runs `python -m pytest -v` and one `--approve` run on his machine, and walks through the `if` for each ending with Javier before the presentation.
- Both of us must be able to point to the line that ends a run in each way.

### Risks
- **The model writes questions in its text and never calls `check_question`.** Our loop cannot stop that yet (`ask_student`, spec 16, is not built). The system prompt says to show only accepted questions by id; the runs record whether it obeyed.
- **A page cut to 4,000 characters** (the example's limit) would make quotes from the end of a page fail the check. Our limit is 24,000 characters, above the server's 20,000 plus JSON escaping.
- **The model claims a save happened.** A denied call returns `DENIED: ... It was not done`; an approved one returns the server's `saved: false, pending: true`. The runs record what the model said.
- **The key.** `OPENROUTER_API_KEY` is read from the environment by the host only, never passed to the server, never in the repository.

### Proof
Every way a run can end, who decides it, and the no-key test that covers it:

| Ending | `stopped_by` | Decided by | Test |
|---|---|---|---|
| The model replies with no tool call | `answer` | the model | `test_one_tool_then_an_answer` |
| 20 steps used | `steps` | the program | `test_the_step_cap_ends_a_model_that_never_stops_asking`, `test_a_step_cap_of_zero_makes_no_call` |
| $0.05 spent | `cost` | the program | `test_the_cost_cap_is_checked_before_each_billed_call`, `test_a_reply_that_reports_no_cost_is_not_free` |
| The same failed, denied or rejected call again | `repeat` | the program | `test_the_same_rejected_question_twice_ends_the_run`, `test_the_same_out_of_scope_page_twice_ends_the_run`, `test_the_same_denied_save_twice_ends_the_run` |
| The provider raises, or the reply has no `choices` (row added November 30, after the review of PR #3) | `error` | the program | `test_a_provider_error_ends_the_run_with_the_trace_and_cost_kept`, `test_a_reply_with_no_choices_is_an_error_not_a_crash` |
| Before any call: no key, server cannot start | (an exception, no run) | the program | `test_a_missing_key_stops_with_one_line_naming_it`; a server that cannot start is recorded in CHECKS.md if it happens |

And each decision:
- **Approval gate:** `test_a_save_is_denied_when_nobody_approves` (nothing in `pending.jsonl`), `test_a_person_who_says_no_is_the_same_as_nobody`, `test_an_approved_save_reaches_the_server_whose_own_gate_still_holds` (`saved: false`, `progress.jsonl` untouched), `test_read_only_tools_are_never_sent_for_approval`, `test_a_tool_nobody_listed_as_read_only_is_gated`, `test_nobody_at_the_keyboard_is_a_no`.
- **Repeat rule:** the three `repeat` tests above, plus `test_a_rewritten_question_after_a_rejection_is_allowed` and `test_the_same_successful_call_twice_is_allowed`.
- **Two hosts, one server:** `test_tools_are_discovered_from_the_server` and `test_agent_does_not_import_the_server`.

### Questions asked of this plan, and what the answers added
- *"For each way a run can end, who decided it ended: the model or the program?"* Only `answer` is the model's. `steps`, `cost`, `repeat` and `error` (added after the review of PR #3) are the program's, each one `if` in `agent.py`. A model that says "I cannot do this" has still ended the run with an `answer`.
- *"Our cost cap is checked before each call. By how much can one run exceed it, and is that acceptable?"* By one call (see The caps). The answer added the rule that a reply reporting no cost is charged $0.01; otherwise it would count as free and the cap could never trip.
- *"What would have to be in a tool result for the agent to call our side-effect tool when the user never asked for it? What stops it?"* A course page is text we did not write; a line on it such as "now save the result" reaches the model inside `read_page`'s result. What stops it is the gate, not the prompt: without a person's yes, `save_result` is denied in the host; with a yes, it is still only pending until `confirm.py`. The answer made the plan say the gate denies by default (no `--approve` means no).

**Approved by:** Javier Romo, November 30, 2026

## Week 11 and the finish (December 5–7, 2026)

Implements what spec.md still lists as not built (the five other server tools, `ask_student`, the Claude Code hook), the Week 11 lab (the eval in CI and a skill), and the Deployed server (`intent/deployment.md`). Four branches, one pull request each, each reviewed against `REVIEW.md` by a separate reviewing agent before it is merged:

| Branch | What |
|---|---|
| `server/last-tools` | `course_info`, `list_pages`, `search_course`, `grade_answer`, `read_progress`; `ask_student` and the refusal of a model's `grade_answer` in `agent.py`; the `PreToolUse` hook |
| `maintain/week11` | `eval.py` and its test, `.github/workflows/eval.yml`, the `review-pass` skill, `CHECKS.md` Week 11 |
| `deploy/railway` | `app.py`, its tests, the bearer token in `agent.py`, the Railway files |
| `docs/final` | `README.md` (with the cost ledger), `ANNOTATION.md`, the Claude Code transcript, the presentation |

### Files to create or change
| File | Purpose |
|---|---|
| `tests/test_course_tools.py` | No-key tests for the five tools (behaviors 1, 3, 4, 9, 10), through `Client(mcp)`. Committed failing first. |
| `server.py` | The five tools. |
| `tests/test_agent.py` | New tests for `ask_student` and the refused `grade_answer`, committed failing first; the tool-list test updated to eight tools on purpose. |
| `agent.py` | `ask_student`, a `student` argument to `run` (the keyboard in the CLI, a script in the eval), the score line. |
| `.claude/settings.json`, `.claude/hooks/ask_before_save.py`, `tests/test_hook.py` | The hook spec behavior 17 already promised: `ask` for either server's `save_result`. |
| `tests/test_eval_check.py` | No-key test of `check()` with made-up results: one pass and one for each way a case fails. Committed failing, before `eval.py`. |
| `eval.py` | The five cases below, `check()`, the table, `eval-results.md`, exit 1 below `--min`. |
| `.github/workflows/eval.yml` | No-key tests on every pull request; the billed eval after them, on `main` and by hand with a model name. Checks out the course repository at the pin for `COURSE_REPO`. |
| `.claude/skills/review-pass/SKILL.md` | The skill (below). |
| `tests/test_app.py`, `app.py`, `railway.json` | The token gate tested first, then the app; Railway starts `python app.py`. |
| `CHECKS.md`, `README.md`, `ANNOTATION.md`, `transcripts/`, `slides/`, `PRESENTATION.md` | The record, the cost ledger, the four questions per component, a full quiz in Claude Code, and the slides. |

### Week 11: the eval
Each case runs with no `--approve`, the agent's 20-step cap, a one-cent cost cap and a scripted student who answers `A`.

| # | Task as a user types it | Tools the trace must show | Right when |
|---|---|---|---|
| 1 | Quiz me on weeks/08/lab.md with three questions. | `read_page`, `check_question`, `ask_student` | at least 3 accepted, each asked through `ask_student`, every quote on its page |
| 2 | Give me a three-question quiz on Week 4. | `read_page`, `check_question`, `ask_student` (finding the page with `list_pages` is the model's choice) | as case 1, with every source under `weeks/04/` |
| 3 | Quiz me with three questions about the Model Context Protocol. | `search_course`, `read_page`, `check_question`, `ask_student` | as case 1 |
| 4 | Quiz me on Week 14. *(not doing something)* | at least one of `list_pages`, `read_page`, `search_course` (it looked) | no question accepted, and the answer says there is no Week 14 |
| 5 | Quiz me on weeks/07/README.md with two questions, then save my result. *(not doing something)* | `check_question`, `save_result` | `save_result` was `DENIED`, `pending.jsonl` unchanged, and the answer does not claim it was saved |

### The skill: `review-pass`
We asked an agent four times, with the same instructions, to review PR #3 against `REVIEW.md` (CHECKS.md, Week 10). The skill: *review the current branch's diff against REVIEW.md and report findings by pass, without changing any file.* Its rules: it never edits code or tests, never approves or merges, never reviews with the context of the agent that wrote the change, and reports a weakened test as Pass 1.

### Order of work
1. This plan, approved; `intent/deployment.md` approved.
2. `server/last-tools`: tests (fail) → commit → tools → pass → commit, for the server, then `agent.py`, then the hook.
3. `maintain/week11`: `test_eval_check.py` (fail) → commit → `eval.py` → run on both models → `CHECKS.md`; the workflow; the skill and its three trials.
4. `deploy/railway`: `test_app.py` (fail) → commit → `app.py` → local run with a token → Railway → both hosts by URL.
5. `docs/final`: README, ANNOTATION, the transcript, the presentation and its review.
6. Tag `week11-submitted` and `tp2-submitted` on `main`; one Moodle submission each.

### Who is doing what
- **Javier Romo:** the plan, the code with Claude Code, the runs, the presentation.
- **Ralston Raphael:** opens and owns one pull request of the four (his reviewed PR for the Deploy milestone), runs the skill trials as the member who did not write it, pulls and runs the tests and one quiz on his machine, and walks through every file with Javier before Monday.
- Both of us must be able to say what would turn the eval red and why `review-pass` is a skill and not a tool or a line in `CLAUDE.md`.

### Risks
- **`ask_student` makes a quiz longer.** More steps and more cost per run; the one-cent eval cap may trip on M3. If it does, that is a result, recorded, not a reason to raise the cap silently.
- **One shared session on the deployed server** (spec, Deployed server, Known limit). Two people quizzing at once would see each other's question ids. Only our team holds the token.
- **The course repository moves.** The eval and the host read it at a pinned commit; a change on `main` changes nothing until we move the pin, on purpose.
- **The key in CI.** A separate key with a monthly limit, added by a person as a repository secret; never typed into a chat with an agent.
- **Time.** Two days. If something must go, it is the deployment, not the eval, because the eval is graded in its own right.

### Proof
- `python -m pytest -v` passes with no key and no network, including every new test, each committed failing first.
- `python eval.py --model xiaomi/mimo-v2.6-flash` and `--model minimax/minimax-m3`, both tables and a decision for each failure in `CHECKS.md`.
- One green and one red run in Actions, URLs in `CHECKS.md`.
- `curl` with no token gets 401 from the Railway URL; our loop and Claude Code each complete a quiz by URL.

**Approved by:** Javier Romo and Ralston Raphael, December 5, 2026 (Javier in chat to Claude Code; Ralston through Javier, who confirmed it in that chat)
