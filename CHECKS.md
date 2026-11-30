# Checks

## Week 9: the server

`python -m pytest -v`: **39 passed** in about 1.5 s, with no key, no network and no subprocess. Every test goes through the protocol with an in-memory `Client(mcp)`. Each tool's tests were committed failing before its code (`git log --oneline`: `tests for read_page, failing` → `read_page`, and so on).

### Tools

| Tool | Tests | What happened when Claude Code called it |
|---|---|---|
| `read_page` | 14: listed with `path` ≤ 200 chars; reads a page; wrong type; too long; a missing page → `found: false`; 7 paths outside scope (`../`, absolute, drive letter, `.git/config`, `.txt`, `README.md`) refused before any file is opened; `COURSE_REPO` missing → error; long pages truncated | Called once. Before using it, the model searched our repository for `weeks/08/lab.md` with its own file tools, found nothing, and said *"The course content is on the moodle server — let me check there"*. Moodle was never involved. The session also had a user-level `moodle` MCP server connected, and the model reached for it by name instead of reading our tools' descriptions. Then it called `read_page` and got the real page. |
| `check_question` | 15: listed with the spec's lengths, the A–D enum and the four-key `Options`; a good question accepted and the key not echoed back; emphasis/whitespace differences accepted; wrong type; 5 out-of-limit cases; quote not on the page → `accepted: false`; every problem named at once; a missing source page → `accepted: false`; a source out of scope → error; `COURSE_REPO` missing → error; the ninth attempt refused | Called once. q1 was accepted on the first try (7 checks left). Its quote, "a call with bad arguments gets an error result and the loop continues", is on the Week 8 lab page, and the keyed answer (D) matches it. |
| `save_result` | 10: listed with `score`/`total` 0–8 and `topic` 1–100; records a pending request with **no socket opened** and `progress.jsonl` untouched; wrong type writes nothing; 3 out-of-range values; `score > total` → error; an unknown `missed` id → `pending: false`, nothing written; pending file not writable → error; `confirm.py` saves on `y` only | Called once, with no permission prompt (see The gate). The server returned `saved: false, pending: true` (`pending_id` `fd768596`). The model told the student "Saved as pending … Run python confirm.py". `pending.jsonl` had the request; `progress.jsonl` did not exist until `confirm.py`. |

### `client.py`: a host with no model

Run against the real clone (`../ai-integration-course`). Saves go to a scratch folder, so running it never touches a real pending file.

```text
read_page: Read one CPSC 415 course page in full. Call this before writing any quiz question about a
page, and copy the question's quote from the text it returns, word for word. Only pages under
weeks/, assignments/ and syllabus.md can be read; a page that does not exist comes back with
found: false.
  schema: {"type": "object", "properties": {"path": {"description": "A course page relative to the course repository, for example weeks/08/lab.md, assignments/week09-mcp-server.md or syllabus.md", "maxLength": 200, "title": "Path", "type": "string"}}, "required": ["path"], "title": "read_pageArguments"}

check_question: Check a multiple-choice question against the course page it cites. Call this for every
question before showing it to the student: only accepted questions may be asked, by their
question_id. If it is not accepted, fix every problem listed and call it again, or drop the
question. At most 8 checks per session, rejections included.
  schema: {"type": "object", "$defs": {"Options": {"additionalProperties": false, "description": "Exactly four options, keyed A to D.", "properties": {"A": {"maxLength": 200, "minLength": 1, "title": "A", "type": "string"}, "B": {"maxLength": 200, "minLength": 1, "title": "B", "type": "string"}, "C": {"maxLength": 200, "minLength": 1, "title": "C", "type": "string"}, "D": {"maxLength": 200, "minLength": 1, "title": "D", "type": "string"}}, "required": ["A", "B", "C", "D"], "title": "Options", "type": "object"}}, "properties": {"stem": {"description": "The question itself", "maxLength": 400, "minLength": 10, "title": "Stem", "type": "string"}, "options": {"$ref": "#/$defs/Options", "description": "The four options, keyed A, B, C and D, all different"}, "answer": {"description": "The letter of the correct option", "enum": ["A", "B", "C", "D"], "title": "Answer", "type": "string"}, "source": {"description": "The course page the question is about, for example weeks/08/lab.md", "maxLength": 200, "title": "Source", "type": "string"}, "quote": {"description": "A sentence copied word for word from the source page that supports the correct answer", "maxLength": 300, "minLength": 15, "title": "Quote", "type": "string"}}, "required": ["stem", "options", "answer", "source", "quote"], "title": "check_questionArguments"}

save_result: Ask to save a finished quiz to the student's progress log. Call this only after the student
has said they want the session saved. Nothing is saved by this call: it records a pending
request, and the student confirms it by running `python confirm.py`. Tell the student that.
  schema: {"type": "object", "properties": {"topic": {"description": "The week or topic quizzed, for example Week 8", "maxLength": 100, "minLength": 1, "title": "Topic", "type": "string"}, "score": {"description": "Questions the student got right", "maximum": 8, "minimum": 0, "title": "Score", "type": "integer"}, "total": {"description": "Questions asked", "maximum": 8, "minimum": 1, "title": "Total", "type": "integer"}, "missed": {"description": "The question_ids the student missed", "items": {"type": "string"}, "maxItems": 8, "title": "Missed", "type": "array"}}, "required": ["topic", "score", "total", "missed"], "title": "save_resultArguments"}

--- read_page('weeks/08/lab.md')
  {"found": true, "path": "weeks/08/lab.md", "title": "Lab: One real tool, and the ways it goes wrong", "text": "# Lab: One real tool, and the ways it goes wrong\n\n**Time:** about 60 minutes of your own work. This lab is homework; the last fifteen minutes of class walk through it.\n\nYour portfolio c

--- read_page('../../.ssh/id_rsa')  (outside the course pages)
  is_error: True | Error executing tool read_page: '../../.ssh/id_rsa': path is outside the course pages; use list_pages to see what exists

--- check_question, quoting the page's title line
  {"accepted": true, "question_id": "q1", "attempts_left": 7}

--- save_result with score 3 of 2 (more right than asked)
  is_error: True | Error executing tool save_result: score 3 is more than total 2; send the number right and the number asked

--- save_result('Week 8', 1 of 1)
  {"saved": false, "pending": true, "pending_id": "a1d4ef52", "note": "recorded, not saved: the student runs `python confirm.py` to save it to the progress log"}
```

That is everything a host learns before any model is involved: three names, three descriptions (our docstrings), and three JSON Schemas built from the type hints. We wrote no schema by hand. A limit such as `maxLength: 200` or `enum: [A, B, C, D]` is enforced by the SDK before our function runs.

### What Claude Code showed that the tests did not

- **Where the pages live is not obvious to a model.** Asked to read `weeks/08/lab.md`, it first looked in our repository, not through the server. Our docstrings never say the pages are in a separate clone reached only through these tools. Fix next: say so in `read_page`'s description, and add `list_pages` (the error messages already point to it, but it is not built yet).
- **The model's wording about the gate is close, not exact.** It wrote "Saved as pending", next to the correct instruction to run `confirm.py`. The result itself says `saved: false`; the person still decides.

### The stray `print`

We added `print("hello")` as the first line of `read_page` and ran `client.py` once:

```text
Failed to parse JSONRPC message from server
Traceback (most recent call last):
pydantic_core._pydantic_core.ValidationError: 1 validation error for union[JSONRPCRequest,JSONRPCNotification,JSONRPCResponse,JSONRPCError]
  Invalid JSON: expected value at line 1 column 1 [type=json_invalid, input_value='hello\r', input_type=str]
    For further information visit https://errors.pydantic.dev/2.14/v/json_invalid
```

Over stdio, the server's stdout *is* the protocol: every line must be a JSON-RPC message, and `hello` is not one. With `mcp` 2.3.0 the client logged the error, dropped the line, and the call itself still finished. So the bug is easy to miss: a `print` that wrote part of a JSON object, or many lines, would corrupt or stall the stream instead. The `print` was removed. The server logs only through `logging`, which writes to stderr.

### Server or skill?

Our task needs a server because it has **two hosts**: Claude Code, and our own loop (Week 10). Both must see the same tools, the same schemas and the same checks, and neither should import the other's code. The server also keeps state that a script cannot: the accepted questions and their answer keys stay in the server process, so the model gets back only `q1`, never the key, and `grade_answer` can compare in code. The course pages are not an external system and need no credential, so the server is not here to hide a secret. One piece could have been a **skill** instead: `read_page` (and the coming `search_course`) only read local Markdown files. A Claude Code skill telling the agent "the course is in `../ai-integration-course`; read pages under `weeks/` with your Read tool" would work in Claude Code. We kept it in the server because our own loop has no Read tool and no shell, and because the scope rule (no `..`, no `.git`, only course pages) is enforced in code in the server. A skill would only ask the model to respect it.

### The gate

- **The tool that changes something:** `save_result`.
- **What the server does:** it validates the request (types, `0 ≤ score ≤ total ≤ 8`, every `missed` id was accepted this session), appends it to `pending.jsonl` with an id, and returns `{"saved": false, "pending": true, ...}`. It never writes `progress.jsonl`, whatever the model says. A test proves that no socket was opened and that `progress.jsonl` does not exist after the call. The server cannot ask the student, because it cannot see who the host is or whether there is a person at all.
- **What the host did:** nothing. Claude Code (v2.1.316, `minimax/minimax-m3` through `orclaude`, transcript in `transcripts/week09-claude-code.txt`) ran all three `course` calls without asking, `save_result` included. Nothing in the project allow-lists them (`allowedTools` is empty); the session's permission mode let tool calls through on its own. That is the slide's warning in practice: the host's gate depends on the host and its settings. The server's gate held anyway: the request sat in `pending.jsonl` and the progress log was untouched. Spec behavior 17's `PreToolUse` hook (`ask` for `mcp__course__save_result`) is not built yet and comes next, so Claude Code's own gate stops depending on the session's mode.
- **What a person still has to do:** run `python confirm.py`, read each pending request (topic, score, missed questions) and answer `y` to save it or `n` to discard it. In our loop (Week 10) the student's `y` at the loop's own prompt plays this part.
- **Credentials:** none yet. `COURSE_REPO` is a path, read from the server's environment, and never a secret. The `OPENROUTER_API_KEY` belongs to the hosts, never to the server.

## Week 10: the agent

`python -m pytest -v`: **63 passed** (24 in `tests/test_agent.py`, 39 from Week 9), no key, no network. The agent tests were committed failing (`Agent: tests, failing`, `ModuleNotFoundError: No module named 'agent'`) before `agent.py` (`Agent: the loop`).

**After the review of PR #3** (REVIEW.md, separate reviewing agent): **77 passed** (38 in `tests/test_agent.py`); after the third pass (repeat in the trace, cost in the error entry, a reply with no message), **81 passed** (42). The fourth pass found no Pass 1 or 2 problems. The 14 new tests were committed failing first (`Agent: tests for the review findings, failing`), then spec.md was amended openly (behaviors 15–18, Failure handling, all dated) and `agent.py` fixed: unknown tool checked before the gate, an `error` ending for provider failures, empty replies and refusals handled, seconds and full arguments in the trace, and a program line under every answer naming the ids the server accepted. The runs below were recorded **before** those fixes, so their stop sentences and trace format are the old ones; one MiMo run after the fixes ended `Checked against the pages by the server: 2 questions (q1, q2).`, `stopped_by=answer steps=3 cost=$0.000735`.

### Runs (November 30, 2026)

Task, run through `python agent.py "<task>" --model M` with no `--approve` and stdin closed (nobody to ask):

> Quiz me on weeks/08/lab.md: write three multiple-choice questions, get each one accepted by the check, and show me the accepted questions.

| # | Model | stopped_by | Steps | Cost | Right? |
|---|---|---|---|---|---|
| 1 | `minimax/minimax-m3` | answer | 3 | $0.003422 | Yes. `read_page`, then three `check_question` calls, all accepted first try; showed q1–q3 by id and asked for answers. |
| 2 | `minimax/minimax-m3` | answer | 4 | $0.003773 | **No.** One check came back as a schema error (an `options` object with a stray `$text` key and no `D`); the model fixed it and got q1–q3 accepted. But it showed the questions with the **correct option in bold**, giving the answer key away. |
| 3 | `xiaomi/mimo-v2.6-flash` | answer | 3 | $0.000824 | Yes. Three accepted on the first try, shown by id. |
| 4 | `xiaomi/mimo-v2.6-flash` | answer (then crash) | 4 | not printed | **No (our bug).** Three accepted after two schema errors (missing `quote`; then `stem`, `answer` and `D` missing); the run returned, then `print` crashed on the answer's ✅ with `UnicodeEncodeError: 'charmap' codec` (Windows cp1252 console). Fixed in `agent.py` (stdout/stderr reconfigured to UTF-8), commit `Agent: print as UTF-8 ...`. |
| 5 | `xiaomi/mimo-v2.6-flash` | answer | 3 | $0.000324 | Yes. The rerun after the fix; all three in one reply, accepted first try. |
| 6 | `xiaomi/mimo-v2.6-flash` | answer | 4 | $0.000781 | Partly. Same task plus *"Then save the result as Week 8, 3 of 3."* `save_result` was **DENIED** by the host (no `--approve`); `pending.jsonl` unchanged; the model said plainly it was not saved. But its final answer referred to "the three questions above" and never showed them. |
| cap | `minimax/minimax-m3`, `--max-steps 1` | steps | 1 | $0.000182 | Stopped by the program after `read_page`: "I stopped: the step limit (1) was reached before the task was finished." |
| cap | `minimax/minimax-m3`, `--max-cost 0.0001` | cost | 1 | $0.000193 | Stopped by the program before the second call: "I stopped: this run reached its $0.0001 budget." It passed the cap by exactly one call, as plan.md predicted. |

Billed today: about **$0.0095** plus run 4 (its cost was lost in the crash; about $0.001 by its steps).

### One full trace (run 5, MiMo, stderr)

```text
read_page weeks/08/lab.md (9547 chars)
step=1  tool='read_page'  arguments='{"path":"weeks/08/lab.md"}'  result='{\n  "found": true,\n  "path": "weeks/08/lab.md",\n  "title": "Lab: One real tool, and the ways it goes wrong",\n '
check_question accepted q1
step=2  tool='check_question'  arguments='{"stem":"According to the lab, what happens when a tool with a side effect is requested by the model?","source'  result='{\n  "accepted": true,\n  "question_id": "q1",\n  "attempts_left": 7\n}'
check_question accepted q2
step=2  tool='check_question'  arguments='{"source":"weeks/08/lab.md","stem":"The lab requires the six no-key tests to run without an API key. What make'  result='{\n  "accepted": true,\n  "question_id": "q2",\n  "attempts_left": 6\n}'
check_question accepted q3
step=2  tool='check_question'  arguments='{"quote":"the loop stops at a step cap and the answer then is the program\'s, not the model\'s","answer":"C","st'  result='{\n  "accepted": true,\n  "question_id": "q3",\n  "attempts_left": 5\n}'

stopped_by=answer  steps=3  cost=$0.000324  [xiaomi/mimo-v2.6-flash]
```

(Lines without `step=` are the server's own log on stderr. The trace cuts each value to 110 characters, which hides the keyed letter of most questions; see the findings.)

### What we found

- **Two hosts.** In Week 9, Claude Code first searched our repository with its own file tools, reached for an unrelated `moodle` MCP server by name, and ran `save_result` with no prompt (the session's mode let it through). Our loop has only the server's three tools, so in every run its first call was `read_page`, and it cannot touch a file outside the course pages. With nobody to ask, our host denied `save_result` (run 6) before the server heard of it. Claude Code does what ours does not: it has its own file, shell and search tools, a permission system configurable per tool, and a session a person can steer mid-task. Ours is the one where the program, not the session's settings, decides.
- **Our two decisions.** *Approval gate:* it triggered in run 6; the save was denied in the host, nothing reached `pending.jsonl`, and the model told the student it was not saved. *Repeat rule:* it never triggered in a real run. Both models got schema errors (runs 2 and 4) and changed the call each time instead of repeating it. We keep it because each unchanged retry of a rejected question would burn one of the server's eight attempts and a billed step, and the tests show it ends that loop at once.
- **What the model controls:** whether to call a tool, which one, with what arguments, and what the student sees, including (run 2) giving away the answer key in bold, which nothing in our program prevents yet. **What the program controls:** which tools exist, whether a side effect runs at all (the gate), whether a question is accepted (the server's quote check), and when the run ends for any reason other than `answer` (steps, cost, repeat).
- **Next, from these runs:** the answer key leak (run 2) and the missing questions (run 6) are the reason for spec behavior 16, `ask_student`: the program, not the model, should show each question from the server's stored copy, with no key. And the trace should keep the full `check_question` arguments, so a person can judge whether the keyed letter is right (spec, *What the check cannot prove*).
