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
