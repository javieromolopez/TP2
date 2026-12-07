# Course study assistant (CPSC 415, Team Project 2)

Javier Romo and Ralston Raphael.

A student asks for a quiz on a week or topic of CPSC 415. An agent reads the course pages through **our MCP server**, writes multiple-choice questions, and gets each one **accepted by the server's check**: the quote must be on the cited page. The program, not the model, shows each question and reads the student's letter. The server grades it in code. The agent explains each miss with the quote. A save to the progress log is only ever a pending request until a person confirms it.

One task, one server, two hosts:

1. **Claude Code**, with the server registered in `.mcp.json`.
2. **Our own loop**, `agent.py`, which discovers the same tools over MCP.

The server runs locally over stdio, and is **deployed on Railway** over streamable HTTP with a bearer token (`app.py`): `https://tp2-production-5671d5e1.up.railway.app/mcp`. Without the token it answers 401. Both hosts completed a quiz through it on December 6 (CHECKS.md, The deployed server).

| | |
|---|---|
| What and why | [`intent/`](intent/), [`spec.md`](spec.md) |
| How it was built | [`plan.md`](plan.md), the pull requests |
| What we checked and what broke | [`CHECKS.md`](CHECKS.md) |
| The four questions per component | [`ANNOTATION.md`](ANNOTATION.md) |
| Review policy and the skill that runs it | [`REVIEW.md`](REVIEW.md), [`.claude/skills/review-pass/`](.claude/skills/review-pass/SKILL.md) |

## Run it

```
python -m venv .venv; .venv\Scripts\activate; pip install -r requirements.txt   # macOS: source .venv/bin/activate
python -m pytest -q          # no key, no network: every tool's misuse cases, every way a run ends
python client.py             # a host with no model: list the tools, call each once
```

The server reads a clone of the course repository next to this one (`../ai-integration-course`), or the folder in `COURSE_REPO`. It should be at the pin, `8f67c70`.

**Our loop** (needs `OPENROUTER_API_KEY`):

```
python agent.py "Quiz me on weeks/08/lab.md with three questions."
python agent.py "Quiz me on Week 4, then save my result" --approve          # a person is asked before the save
python confirm.py                                                           # ...and confirms it here
python agent.py "..." --model xiaomi/mimo-v2.6-flash                        # the cheap model (default: minimax/minimax-m3)
```

**Claude Code:** start it from this folder with the virtual environment active, approve the `course` server, then check `/mcp` and ask for a quiz. A `PreToolUse` hook (`.claude/settings.json`) makes Claude Code ask before every `save_result`.

**The deployed server.** Both hosts can use it instead of a local copy. The token is never committed; ask a teammate for it.

```
$env:MCP_TOKEN = "..."
python agent.py "Quiz me on weeks/08/lab.md" --server https://tp2-production-5671d5e1.up.railway.app/mcp
claude mcp add --transport http course-remote https://tp2-production-5671d5e1.up.railway.app/mcp --header "Authorization: Bearer $env:MCP_TOKEN"
```

To deploy it again on Railway:

1. Create a project from this GitHub repository.
2. Set the variables `MCP_TOKEN` (`python -c "import secrets; print(secrets.token_urlsafe(32))"`) and `COURSE_COMMIT=8f67c70`.
3. Generate a domain.

`railway.json` starts `python app.py`. The app downloads the course pages at the pin when it starts.

**The eval** (billed; at most 5 cents a model, measured $0.008–0.014 for MiMo and $0.028–0.029 for M3): `python eval.py --model M`. It also runs in GitHub Actions after the no-key tests, on `main` or with **Run workflow**.

## The tools

| Tool | What it does | Changes anything? |
|---|---|---|
| `course_info` | the clone, its commit, the pin, page count | no |
| `list_pages(week?)` | pages for a week (1–13), with titles | no |
| `search_course(query, limit?)` | keyword search by section | no |
| `read_page(path)` | one page in scope (`weeks/`, `assignments/`, `syllabus.md`) | no |
| `check_question(stem, options, answer, source, quote)` | accepts a question only if its quote is on the page; at most 8 per session | keeps the accepted questions in memory |
| `grade_answer(question_id, letter)` | grades in code, once per question | marks the question graded |
| `read_progress(limit?)` | the confirmed sessions | no |
| `save_result(topic, score, total, missed)` | **records a pending request**; `confirm.py` finishes it | appends to `pending.jsonl` only |
| `ask_student(question_id)` *(our loop only)* | the program shows the question and reads the letter, then calls `grade_answer` | no |

## Cost ledger

Every billed call so far, all through OpenRouter. The server itself calls no model.

| Date | What | Cost |
|---|---|---|
| Nov 30 | Week 10: five runs with a recorded cost, and two cap runs (CHECKS.md, Week 10) | $0.0095 |
| Nov 30 | Week 10: run 4, cost lost in the crash (estimated from its steps) | ~$0.0010 |
| Nov 30 | Week 10: one MiMo run after the review fixes | $0.0007 |
| Dec 5 | One live quiz with `ask_student` (MiMo) | $0.0019 |
| Dec 5 | The eval, both models, first run (CHECKS.md, Week 11) | $0.0428 |
| Dec 5 | One quiz through the deployed app, run locally over HTTP (MiMo) | $0.0012 |
| Dec 5 | The eval, both models, second run after the review's check fixes | $0.0356 |
| Dec 6 | Claude Code runs for the transcript (three turns, `orclaude minimax/minimax-m3`): at most, from the key's real daily usage (CHECKS.md, Claude Code on December 6) | ≤$0.26 |
| Dec 6 | One quiz through the Railway server in our loop (Javier, MiMo) | $0.0019 |
| Dec 6 | Claude Code quiz through the Railway server: at most, from the key's total usage | ≤$0.09 |
| Dec 6 | The eval in GitHub Actions: four billed runs (green, red, and two with `--min 5` that stayed green), on the separate `tp2-ci` key | $0.0477 |
| Dec 6 | The eval in GitHub Actions: the push that merged PR #10 (M3, 3 of 5, red), on the same key | $0.0181 |
| | **Recorded total** (two rows are upper bounds) | **≤ ~$0.51** |

Not in the table: the Week 9 Claude Code session, whose cost was not recorded at the time. A quiz in Claude Code costs far more than in our loop: one Claude Code quiz sent about 84,000 input tokens plus 64,000 cached (its own system prompt and tools, with every call), where a quiz in our loop costs $0.001–0.01. Claude Code's own cost estimates for these runs ($0.16 to $0.38) are not prices: it reported the model as unrecognized and guessed; the upper bounds above come from OpenRouter. The spec estimated $5–8 for the whole project. The recorded runs are far below that because a quiz costs $0.001–0.01, not the $0.005–0.045 spec.md estimated (MiMo $0.005–0.015, M3 two to three times that).

## What's next

Read the pages from Moodle instead of a local clone. Every student already has Moodle, so any student in any course could point the server at their own classes with their own Moodle token, with nothing to clone or upload. For CPSC 415 it would reach the same pages: the course's Moodle sections link each week's README, setup, lab and slides to the course repository, `kousen/ai-integration-course`. Building it means changing the spec first, since live Moodle is out of scope today (spec.md, Out of scope). And the Moodle token, unlike `MCP_TOKEN`, must never reach the deployed server: it acts as the student on Moodle, so it stays in the student's own environment, on their own machine.

## Submitting

Tags: `tp2-intent-spec`, `week09-submitted`, `week10-submitted`, then `week11-submitted` and `tp2-submitted` on `main` after the last pull request is merged. One Moodle submission each, for the team.
