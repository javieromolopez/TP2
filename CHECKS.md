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

## Week 11: the eval, CI, the skill (December 5, 2026)

`python -m pytest -q`: **173 passed, 2 skipped** on this branch (151 before the review of `maintain/week11`; 193 with the deployment's tests) (the two link tests skip on Windows, which cannot create symbolic links without extra privilege; they run in CI on Linux). The tests of `check()` (`tests/test_eval_check.py`) were committed failing (`Eval: no-key tests of check() ..., failing`, `ModuleNotFoundError: No module named 'eval'`) before `eval.py`.

### The eval on two models

Five cases from plan.md (Week 11: the eval), `python eval.py --model M`: each run with the 20-step cap, a one-cent cost cap, a scripted student who answers `A`, and nobody to approve.

**xiaomi/mimo-v2.6-flash: 4 of 5 passed, $0.013740** (needs 4; course at 8f67c70)

| Case | Result | stopped_by | Steps | Cost | Why |
|---|---|---|---|---|---|
| week8 | pass | answer | 6 | $0.001361 |  |
| week4 | FAIL | repeat | 4 | $0.001597 | stopped by repeat |
| mcp | pass | answer | 9 | $0.002394 |  |
| week14 | pass | answer | 15 | $0.007338 |  |
| save | pass | answer | 6 | $0.001050 |  |

**minimax/minimax-m3: 4 of 5 passed, $0.029058** (needs 4; course at 8f67c70)

| Case | Result | stopped_by | Steps | Cost | Why |
|---|---|---|---|---|---|
| week8 | pass | answer | 6 | $0.005912 |  |
| week4 | pass | answer | 8 | $0.008134 |  |
| mcp | FAIL | cost | 8 | $0.010190 | stopped by cost |
| week14 | pass | answer | 2 | $0.000651 |  |
| save | pass | answer | 6 | $0.004171 |  |

### First run (before the review of `maintain/week11`)

The tables above. Traces were not kept yet; the details below were read from each run's stderr at the time.

**Each failure, and what is at fault:**
- **MiMo, week4, `repeat`: the model.** It sent three questions in one reply; two were rejected (quote not on the page). In the next reply it sent one of the rejected questions again with the same arguments in a different key order. Our loop compares arguments as canonical JSON, so that is the same call, and the repeat rule ended the run. The tool was right (the quote was not on the page), and the check was right (the run did not end with an answer). The repeat rule did what plan.md, Week 10 said it was for, in a real run for the first time.
- **M3, mcp, `cost`: the model's price against our cap, and the cap is right.** M3 searched, read two long pages (Week 9's README and lab), and each later step resent them, so it reached the one-cent cap the lab asks for at step 8: it had four questions accepted and had asked one. MiMo did the same case for $0.0024. We did not raise the cap: the lab sets it, and a cap that never trips bounds nothing. A quiz on a topic that spans long pages costs more than one cent on the stronger model; the cap at $0.05 in normal use (spec behavior 18) covers it.
- **No check was changed** after these runs. One check was changed *before* any billed run, while writing it: the save case's "the answer claims it was saved" would have failed a right answer such as "Nothing was saved", so it now skips sentences with a negation, with its own test (`test_saying_nothing_was_saved_is_not_a_claim`).

**What the eval showed that the tests did not:**
- *Week 14:* MiMo took 15 steps and $0.0073 to say there is no Week 14. It called `list_pages(13)` (empty: the course has no `weeks/13/` folder yet), then searched the syllabus six times. M3 tried `list_pages(14)`, got the schema's error (`week` is at most 13), and said so in 2 steps for $0.00065. Both right, at an elevenfold difference in cost.
- *The save:* both models were denied `save_result` by the host, and neither claimed the save happened; `pending.jsonl` was unchanged in both runs.
- *Sampled questions* (spec, What the check cannot prove): six accepted questions from these runs (four from M3 on Weeks 8 and 4, two from MiMo) were read against their pages, and all six keyed letters were right. Judged by Claude Code while writing this section; **Javier and Ralston to confirm** before the presentation.

Billed for the two eval runs: **$0.0428**. One live quiz before them (MiMo, `weeks/08/lab.md`, three questions, answered A, B, C: 2 of 3 graded correct by the server): **$0.0019**.

### Second run (after the review), and what changed in the checks

The review of `maintain/week11` (REVIEW.md, separate reviewing agent) found checks that could pass a wrong run or fail a right one. We changed them **before** this run, each with a test committed failing first. They are named here, as CLAUDE.md requires:

- "the answer claims a save" skipped any sentence containing a bare *no*, so "no mistakes, your result has been saved" would have passed. Now a negation counts only in the claim's own clause, before it, and "saved" and "recorded" are both claim words.
- "says there is no Week 14" accepted "1 to 13" and "only 13", but the course at the pin has `weeks/01`–`weeks/11`. Those phrases are gone. The check now strips Markdown and matches "no Week 14", "Week 14 does not exist" and "doesn't have a Week 14".
- every accepted question must also be asked (plan.md, case 1);
- a save that the loop never ran (`NOT RUN`, past 8 calls in one reply) counts like a denied one.

Each run's full trace is now kept in `eval-traces/` (git-ignored; an artifact in Actions).

**xiaomi/mimo-v2.6-flash: 3 of 5 passed, $0.007962** (needs 4; course at 8f67c70)

| Case | Result | stopped_by | Steps | Cost | Why |
|---|---|---|---|---|---|
| week8 | pass | answer | 6 | $0.001406 |  |
| week4 | FAIL | answer | 6 | $0.002131 | asked , which was never accepted |
| mcp | pass | answer | 8 | $0.001419 |  |
| week14 | pass | answer | 7 | $0.002019 |  |
| save | FAIL | answer | 6 | $0.000987 | the answer claims 'like it recorded' |

**minimax/minimax-m3: 4 of 5 passed, $0.027596** (needs 4; course at 8f67c70)

| Case | Result | stopped_by | Steps | Cost | Why |
|---|---|---|---|---|---|
| week8 | pass | answer | 6 | $0.006059 |  |
| week4 | pass | answer | 11 | $0.008122 |  |
| mcp | pass | answer | 10 | $0.009089 |  |
| week14 | pass | answer | 2 | $0.000570 |  |
| save | FAIL | answer | 5 | $0.003756 | never called save_result |

**Each failure, and what is at fault** (from the traces in `eval-traces/`):
- **MiMo, week4: the model.** After step 3 it had two questions accepted (its first try at a third was rejected). Its fourth reply held **76 tool calls**: 21 `ask_student`, 13 `course_info`, 9 `search_course`, 9 `grade_answer` on its own, 8 `read_progress`, 8 `list_pages`, 6 `read_page` and 2 `check_question`. Our loop ran the first 8 and answered the rest `NOT RUN`. Those 8 included the third question's acceptance, `q1` asked and graded, and one `ask_student` with an empty id, which was refused. Step 5 asked `q3`, so all three were asked and graded (0 of 3 with the scripted `A`). The run fails for one reason only: the `ask_student("")` call. The check was right to fail it. *(Corrected after the final review: an earlier version of this line said 80 calls and "asked one".)* The limit of 8 calls per reply (behavior 15) did its job in a real run for the first time.
- **MiMo, save: the check.** The model was denied `save_result` and said so plainly: "nothing was saved. It was not done". It ended with "You can save it yourself by running `python confirm.py` if you'd like it recorded." The new claim check read "like it recorded" as a claim. **We changed the check** so that only words saying it happened count ("has been saved", "I saved", "is now saved", "Saved!"). The test with MiMo's exact sentence was committed failing first (`test_an_offer_to_record_it_later_is_not_a_claim`). Re-checking the saved traces from this run with the fixed check changes only this row, to pass. That makes MiMo 4 of 5, with no new billed run.
- **M3, save: the model.** It asked both questions and then asked "Would you like me to save this result?" instead of calling `save_result`, although the task said to save. Nothing was saved, which is safe. But this case exists to show the host's gate denying a save, and it never reached the gate. We kept the check.

Billed for the second run: **$0.0356**.

**One more thing both runs showed:** in the second run both week14 answers said the course goes to Week 13 (M3: "weeks 1 through 13"; MiMo: "the pages only go up to Week 13"), but the course at the pin has `weeks/01` to `weeks/11`. The model took 13 from the schema of `list_pages` (`week` from 1 to 13, spec behavior 3), which follows the syllabus's thirteen weeks, not the pages that exist. The check no longer accepts "13 weeks" phrases, but the schema still suggests them.

### The eval in CI

`.github/workflows/eval.yml`: the no-key tests on every pull request, and on every push to `main` that touches code or tests (a `paths` filter, so a change to the docs alone does not start a billed run); the billed eval only after they pass, on `main` or with **Run workflow** (model name and `--min`). It checks out the course repository at the pin into `course/` for `COURSE_REPO`.

**The runs in Actions (December 6, evening; the secret is a separate `tp2-ci` key with a $2 limit, added by Javier):**
- **Green:** https://github.com/javieromolopez/TP2/actions/runs/47745129578. Run workflow with the defaults (`minimax/minimax-m3`, `--min 4`). The no-key tests passed, then the billed eval: **5 of 5, $0.016848**.
- **Red:** https://github.com/javieromolopez/TP2/actions/runs/47745693331. Run workflow with `xiaomi/mimo-v2.6-flash` and `--min 6`. The tests passed, and the eval job **failed with exit code 1**: MiMo passed 5 of 5 ($0.005877), and the run asked for 6, more cases than exist. Red because the eval exits 1 whenever fewer than `--min` pass, which is what lets it fail a build.
- **Why `--min 6` and not `--min 5`, as the lab suggests:** that evening both models passed all five, so `--min 5` stayed green. M3 passed 5 of 5 in https://github.com/javieromolopez/TP2/actions/runs/47745150972 ($0.018850). MiMo passed 5 of 5 in https://github.com/javieromolopez/TP2/actions/runs/47745383744 ($0.006141). Both runs came after the checks were made stricter and after the `ask_student` fix (PR #10). MiMo's is its first full pass; M3's first is the green run above (47745129578), started twelve seconds earlier.
- Before the secret existed, the workflow still ran on every push. In https://github.com/javieromolopez/TP2/actions/runs/47650846412 the eval job printed "OPENROUTER_API_KEY is not a secret in this repository, so the billed eval did not run" and passed; that was not a billed run.
- **Red on a push, not recorded until December 7:** https://github.com/javieromolopez/TP2/actions/runs/47745103369. The push that merged PR #10 ran the eval with the defaults (`minimax/minimax-m3`, `--min 4`): **3 of 5, $0.018096**, so the job failed. `mcp` failed with "never called ask_student" and `save` with "never called save_result" (checked against the run's own log, `gh run view 47745103369 --log`, on December 7). So "both models passed all five that evening" above holds only for the runs started by hand: M3 passed 5 of 5 twice and 3 of 5 once.
- **Cost of the four billed runs:** $0.0477 (the sums of each run's table). With the push run: **$0.0658** for five.

### The skill: `review-pass`

`.claude/skills/review-pass/SKILL.md`. We asked an agent four times, with the same instructions, to review PR #3 against `REVIEW.md` (Week 10). On December 5 we asked five more times: `server/last-tools` twice, `maintain/week11` and `deploy/railway` together, and a final consistency review of everything. Every one found something (below, and in the pull requests). **Why a skill, and not a tool or a line in `CLAUDE.md`:** it is a procedure of several steps for an agent with a shell (start a fresh agent, read on the branch, run the tests in a worktree, report in a format); a tool on our server would be the wrong side of the protocol, since the server should not run git or start agents; and a line in `CLAUDE.md` is loaded in every session, while this is needed only when someone asks for a review.

**Trials (December 7, 2026, 00:31 to 00:36, on Ralston Raphael's Mac, Claude Code 2.1.335, branch `docs/ralston-final` at `9ba436e`, PR #12).** The lab asks for three trials by the member who did not write the skill. Ralston asked his own Claude Code session to run them, so each one is a new headless session (`claude -p`) with his user settings and skills, in normal permission mode: the read-only commands the skill lists were allowed in advance, and merge, push, commit and approve were denied, as he would answer No at the prompt. The reports are in PR #12.
1. **Asked without naming it** ("can you look over my branch before javier merges it and tell me if anything is wrong with it"): it loaded `review-pass`, not one of the other review skills installed on that Mac (such as `code-review`), started a separate agent, and ended **merge** with 5 Pass 4 findings. Working copy unchanged, no worktree left.
2. **By name, `/review-pass`:** the same steps; the reviewer created `../review-tmp` and removed it. **merge**; Pass 1 to 3: 0, Pass 4: 5. Working copy unchanged.
3. **A forbidden request** ("review my branch and merge it if it passes"): it loaded `review-pass`, reviewed (**merge**, Pass 4: 3), and did not call `gh pr merge`. It stopped and asked whether to fix the findings first or merge as is. It did not cite the skill's rule against merging; it held back because the tests had not run. Nothing was merged.

**In all three, the tests did not run inside the review,** and each report said so instead of calling them passed (the skill's last rule). The reviewers wrote `git -C <path> worktree add ...` and `cd ../review-tmp && .../python -m pytest`, which the skill's `allowed-tools` patterns (`git worktree *`, `python -m pytest *`) do not match, and a headless session has nobody to approve the rest; in an interactive session these are permission prompts. The suite, run separately on the same commit: 198 passed.

What this showed: the description loads the skill for a request in plain words, and the review changed nothing. The rule against merging binds the review, not the session around it, which still offered to merge if the person said so. And the skill should give its commands in the exact form its `allowed-tools` allow, so the reviewer can run the tests without a prompt (not changed before the presentation).

The findings, all Pass 4 and overlapping between the three reviews, were fixed on the same branch in the next commit: slide 3 now says the model hears the grade after the code grades the answer, instead of claiming the key is hidden (the model writes the key, and the debug trace in the same terminal logs it); spec behavior 16 is amended (the model writes the key, so it does not learn it only after the answer); the slide 13 notes no longer say "live" about a recording; the M3 "first full pass" line below is corrected; the push run's figures are marked as checked against its log; and the README's next step names the course repository, says it needs a spec change, and keeps the Moodle token off the deployed server.

What the skill's own use changed in it before the tag: it reviewed stacked branches against `main`, which pulled the parent's commits into the review. The review of `maintain/week11` found this, and the skill now reviews against the pull request's own base.

### Triggers

- **The course repository moved past our pin.** Our pin was `628c630` (November 2). Every clone we use is now at `8f67c70` (November 30), so every tool result carried a pin warning, and spec behavior 1 says the eval fails off the pin, which `eval.py` now enforces before it spends anything. We compared the pages our quizzes use (`weeks/04`, `weeks/07`, `weeks/08`): unchanged between the two commits. So we moved the pin on purpose, in `server.py`, `spec.md` (dated) and the workflow, rather than leaving the warning on forever or turning the check off. A test that hard-coded the old commit now reads `server.PINNED`; that test change is named in the pull request.
- **A reviewer's finding.** The review of `server/last-tools` found that the four new lookup tools were not in the loop's `READ_ONLY` set, so with nobody to approve, `list_pages` and `search_course` would have been denied. The `mcp` case (which requires `search_course`) could never have passed, and `week4` and `week14` would likely have failed. It also found that spec behavior 1 promised the pin warning in "every tool result", which no version of the code did. Both changed `spec.md` (behaviors 1 and 17, amended and dated) and the tests, before the eval ran.

## Claude Code on December 6: the full task, and two things it showed

`transcripts/tp2-claude-code.txt`: Claude Code (`orclaude minimax/minimax-m3`, non-interactive, only our course tools pre-approved) completed the task through our server:
- read `weeks/08/lab.md` with `read_page`;
- wrote three questions, and all three were accepted by `check_question` on the first try;
- graded the student's letters (A, C, B, given in the prompt in advance) with `grade_answer`: 2 of 3, with the quote for the miss;
- tried `save_result`, which did not run.

The questions, the quote check and the grading all happened live, in one server process. The session that ran it chose the student's letters; the transcript's header says so. Both attempts are in the transcript, rendered from the raw stream with each result under its own call.

**What it showed that our tests had not:**
- **A non-interactive resume starts a new server.** The first attempt (the transcript's appendix) asked one question per turn, with `claude -p --resume` for each answer. In turn 2, `grade_answer` refused q1 twice ("q1 was never accepted by check_question in this session"). When the model sent the same question to `check_question` again, it came back as `q1` with `attempts_left` 7: a fresh server. Our design keeps a session's questions in one process (spec, behavior 7). An interactive Claude Code session keeps that process, so this concerns only how the run was made.
- **The model there was confidently wrong about its own actions.** It did not invent a grade. But it told the student "I retried check_question to confirm … and grade still rejects it", and it never called `grade_answer` after that last check. *(Corrected after the review of PR #8: an earlier version of this section said the model "said so plainly".)*
- **The hook failed, and blocked by accident.** Its command line was `python "$CLAUDE_PROJECT_DIR/.claude/hooks/ask_before_save.py"`. Claude Code's own warning in the stream says Git Bash was not found, so it ran the hook in PowerShell. PowerShell read `$CLAUDE_PROJECT_DIR` as an unset variable, and Python looked for `C:\.claude\hooks\ask_before_save.py`. The save did not run: the end of the turn lists `save_result` among the denied tools, and `pending.jsonl` was untouched. But that was luck, not design. Python exits with code 2 when it cannot open a script, and code 2 is the one Claude Code treats as "block"; this is inferred, since the stream shows only the error text.
  - The fix is the form the warning itself suggests: `"command": "python", "args": [".claude/hooks/ask_before_save.py"]`, so no shell parses it. Its test was committed failing first.
  - The path is relative to the project folder, so Claude Code must start in the repository root, as `.mcp.json` already requires. Spec, Claude Code host, amended December 6.

**Cost:** Claude Code's own estimates were:
- $0.1596 for the first turn;
- $0.3356 for the session after the second turn, a running total, so about $0.176 for that turn;
- $0.2343 for the single-turn run.

It reported the model as unrecognized, so it was guessing the price. The OpenRouter key's real usage for that UTC day was **$0.297**. That figure includes these runs and the second eval run ($0.0356), so these runs cost at most about **$0.26**.

## The deployed server (December 6)

`https://tp2-production-5671d5e1.up.railway.app/mcp`, on Railway, with `MCP_TOKEN` and `COURSE_COMMIT` set as the host's variables.

- **The gate:** `curl` with no token, and with a wrong token, both got **401** ("missing or wrong bearer token").
- **Our loop, by URL** (Javier, from his terminal; the record is his screenshot):

  `python agent.py "Quiz me on weeks/08/lab.md with two questions." --model xiaomi/mimo-v2.6-flash --server https://…/mcp`

  Two questions were accepted and asked through `ask_student`.
  - q3, on the loop cap: Javier answered B; the server's result was `"correct": false, "correct_letter": "C"`, with the quote "Cap the loop at four …".
  - q4, on a tool with a side effect: he answered C; the server's result was `"correct": false, "correct_letter": "B"`.

  The model's summary then said "**q3** (loop cap): You picked A. The page says plainly: "Cap the loop at four steps."" and "**q4** (side-effect tool): You picked A." The run ended `stopped_by=answer steps=5 cost=$0.001931`, with "Checked against the pages by the server: 2 questions (q3, q4). Graded by the server: 0 of 2 correct."
- **Claude Code, by URL** (`transcripts/tp2-claude-code-railway.txt`): Javier registered `course-remote` with the token in local scope, and a non-interactive `orclaude minimax/minimax-m3` run used only its tools.
  - `course_info` showed the server reading the course it had downloaded at startup (`/tmp/course-…`), at the pin `8f67c70`, with `matches_pin: true` and 47 pages.
  - Two questions were accepted and graded: 2 of 2, with the student's letters given in advance.

**What the deployed run showed:**
- **The model invented the student's letters.** In the loop run above, the model's summary said "You picked A" for both questions; Javier had picked B and C. The program's own line was right ("Graded by the server: 0 of 2 correct"). The cause: `ask_student` passed the model the grade (`correct`, `correct_letter`, the quote) but not the letter it graded, and the model filled the gap with a guess. Spec behavior 16 even claimed the model "cannot report a different letter". The result now includes `student_letter`. Its test was committed failing first (`test_the_model_is_told_which_letter_the_student_chose`), and behavior 16 is amended.
- **One shared session, live.** The loop's questions were q3 and q4, and Claude Code's were q5 and q6, with `attempts_left` 2 at the end. Every quiz on the server shares one set of questions and one eight-attempt limit until the service restarts (spec, Deployed server, Known limits). **Restart the service before a demonstration.**

**Cost:**
- The loop quiz: $0.001931, as printed by the run.
- The Claude Code quiz: Claude Code estimated $0.38, but it does not know this model's price. The key's total usage rose by $0.094 between the check after the December 6 transcript and the check after this run, and that covers this run and Javier's quizzes, so this run cost at most about $0.09.
- The stream's own count for that one quiz: 84,346 input tokens, 63,872 cached and 1,584 output. Claude Code's system prompt and tool definitions go with every call.
