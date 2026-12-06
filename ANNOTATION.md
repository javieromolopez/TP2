# Four-question annotation

*Written by Claude Code from CHECKS.md, spec.md, the eval traces and the commit history (December 5–6, 2026), at Javier Romo's request. Javier accepted it as the team's annotation on December 6. Every fact here can be checked in those files.*

## 1. The course server (`server.py`)

**What is this?** An MCP server over the CPSC 415 course pages, built with the `mcp` SDK v2 (`MCPServer`). It offers eight tools: find, search and read pages; check a question against its page; grade an answer; read the progress log; and ask to save a session. It calls no model. It reads only `.md` pages under `weeks/` and `assignments/`, plus `syllabus.md`. Its only write is one line in `pending.jsonl`, which a person turns into a saved session with `confirm.py`.

**Why this choice?** Python, because the course requires it and both hosts' code and the tests stay in one language. The alternative was TypeScript, which has the most MCP examples, but neither of us had shipped it. No model inside the server, because every decision it makes has to be the program's (scope, the quote check, grading). A model judging questions would let a model grade a model. A server rather than a skill, because two hosts need the same tools.

**What breaks?**
- The quote check proves a question is tied to real text. It does not prove the keyed letter is right.
- The accepted questions live in the process's memory: a restart forgets them, and on the deployed server everyone with the token shares them.
- If the course moves past the pin, every page-reading result carries a warning, and the eval refuses to run.
- One `print` breaks the protocol (Week 9).

**What did I learn?**
- With MCP, argument checks move into the schema built from the type hints. Our first spec said every tool returns `{"error": ...}` itself, as in Week 8, and the plan review corrected it.
- The SDK returns a bare list as one content item per element, and our loop reads only the first. That is why the list tools return objects.
- A reviewing agent found that a symbolic link could point a "page" at a file out of scope. Our first scope check only made sure the link stayed inside the course folder.

## 2. Our loop (`agent.py`)

**What is this?** Our own host, with no framework. It starts the server (or connects by URL with a bearer token), lists the tools, and runs the Week 8 loop with a 20-step cap and a $0.05 cost cap. It adds:
- an approval gate that denies by default;
- a repeat rule (a failed, denied or rejected call asked again unchanged ends the run);
- `ask_student`: the program shows each accepted question without the key, reads the letter and has the server grade it.

A run ends in one of five ways. Only `answer` is the model's.

**Why this choice?** It started from the course's `examples/agent-loop/agent.py` and kept only what our task needs. The approval gate is needed because `save_result` writes. The repeat rule is needed because a rejected question is a normal result that a model might resend. We did not use a plan step, memory or a context budget: summarizing a page would lose the exact text every quote must match. The models are MiMo (cheap) and MiniMax M3 (stronger). Both call tools, and the eval compares them.

**What breaks?**
- The model's text still reaches the student, so a model can still print a question or a key in its own words. The program's lines under the answer say what was really checked and graded.
- The cost cap is checked before each call, so a run can pass it by one call.
- M3 needs more than one cent for a topic that spans long pages (the eval's MCP case).

**What did I learn?**
- In Week 10, M3 showed the answer key in bold (run 2), and MiMo said "the three questions above" without showing them (run 6). The model controls what the student reads, so showing the questions had to become the program's job.
- The repeat rule never triggered in Week 10 and did in the eval: MiMo resent a rejected question with its keys reordered, and canonical JSON caught it.

## 3. The Claude Code host (`.mcp.json`, `.claude/settings.json`, the hook)

**What is this?** Claude Code as the second host. `.mcp.json` starts the server. A `PreToolUse` hook answers `ask` for `save_result` from either the local or the deployed server, so a person is asked even if every tool is allow-listed.

**Why this choice?** Registering the server and gating it with a hook is how Claude Code does it. The hook is the Week 5 pattern. Claude Code has no `ask_student`, so there the model asks in the chat and passes the student's letter to `grade_answer`.

**What breaks?**
- In Claude Code the letter graded is whatever the model sends. Nothing in the server can tell it from the student's.
- The hook runs `python` and uses only the standard library. If `python` is not on the PATH it fails, without blocking, and only Claude Code's own prompt is left.

**What did I learn?**
- In Week 9 Claude Code searched our repository with its own tools, reached for an unrelated `moodle` server, and ran `save_result` without asking, because of the session's permission mode.
- Our spec described a hook from November 16 on, and no hook file existed until December 5. CHECKS.md, Week 9 had recorded it as not built yet; the finish built it.

## 4. The eval and CI (`eval.py`, `.github/workflows/eval.yml`)

**What is this?** Five tasks run through `agent.py`, each checked in code from the trace: tools called, questions accepted and asked, every quote re-checked on its page, the save denied. Two cases are about not doing something (Week 14, and a save with nobody to approve). The eval exits 1 below `--min`. In GitHub Actions the no-key tests run on every pull request, and the billed eval runs after them on `main` or by hand.

**Why this choice?** It follows the Week 11 lab's shape. It checks the trace rather than the answer, because an answer can say anything. It refuses to bill off the pin, because spec behavior 1 says so and a moved course would make a failure mean nothing.

**What breaks?**
- Word lists in a check, such as "the answer claims it was saved", can fail a right answer. We found "Nothing was saved" before the first billed run.
- The secret must be a separate key with a monthly limit.

**What did I learn?**
- First run: both models passed 4 of 5 (MiMo failed `repeat`, M3 failed `cost`). Second run, after a reviewer made the checks stricter: MiMo 3 of 5 and M3 4 of 5. One of MiMo's failures was **our check's** fault: it read "if you'd like it recorded" as a claim that the save happened. With the check fixed, MiMo is 4 of 5. Each failure was assigned to the model, a tool or the check before anything changed.
- Week 14 cost MiMo eleven times what it cost M3, because MiMo searched instead of reading the schema's error.

## 5. The skill (`.claude/skills/review-pass/`)

**What is this?** The REVIEW.md pass, which we asked an agent to run four times on PR #3 and five more times on December 5, packaged as a skill. It starts a fresh reviewing agent with only the branch, reads the files on the branch, checks commit order, runs the tests in a worktree, and reports by pass. Its rules: never edit, merge or approve, and never review with the author's context.

**Why this choice?** It is a procedure for an agent with a shell, which makes it a skill. It is not a tool, because a server should not run git or start agents. It is not a `CLAUDE.md` line, because that is loaded in every session.

**What breaks?** If the description does not match how a teammate asks, it does not load: the trials in CHECKS.md, Week 11 test that.

**What did I learn?**
- The first version of the skill always reviewed a branch against `main`. For a stacked branch, such as `maintain/week11` on top of `server/last-tools`, that pulled the parent's commits into the review. The reviewer of `maintain/week11` pointed it out, and the skill now reviews against the pull request's own base (`gh pr view --json baseRefName`).
- A skill is tested like code: by description (does it load when asked in other words?), by name, and against its own rules. The three trials, run by the member who did not write it, are recorded in CHECKS.md, Week 11.
- The skill's most important rule is the one in its first step: the reviewer starts fresh, with only the branch. Every review this week found something the author had missed, including a scope hole and a check that failed a right answer.

## 6. The deployed server (`app.py`, Railway)

**What is this?** The same `server.py` served over streamable HTTP. Every request needs `Authorization: Bearer $MCP_TOKEN`, and the app will not start without one. The transport is stateless. The course pages are downloaded from GitHub at the pin at startup, so no page is in our repository.

**Why this choice?** Railway runs one process that stays up, so the accepted questions survive between requests and `save_result` can write. Vercel starts a function per request and has a read-only disk. The server calls no model, so the spending cap is the host's usage limit.

**What breaks?**
- Saves through the deployed server stay pending on a disk that is replaced on every deploy. The gate holds, but the feature does not.
- One shared session for everyone with the token.

**What did I learn?**
- A first local test failed with 401 for the right token. An earlier copy of the app was still holding the port, with a different token.
- A token written by Python on Windows ends in `\r\n`, and the shell keeps the `\r`.
