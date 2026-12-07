# TP2 presentation plan

Monday December 7, 1:30 PM, MC-225. Ten minutes, then five minutes of questions. The order is drawn when class starts.

The assignment asks for four things:
1. the task running live in Claude Code **and** in our own loop (localhost is fine);
2. one artifact from the chain;
3. one thing that failed or that we took out;
4. the cost ledger.

The deck is `slides/index.html`: open it in a browser, press **F** for full screen. → or a click goes to the next slide or the next click on it, ← goes back, **N** shows the speaker notes, and **A** on a demo slide skips its backup slide.

Our audience is CS students. Say "the server checks the quote is really on the page" before you say "MCP" or "schema".

R = Ralston, J = Javier. The deck shows whose slide it is in the small counter at the bottom right ("Ralston · 4 / 20") and at the top of the speaker notes (**N**).

## Before class (Monday morning)

- [ ] `git pull` on both laptops; `python -m pytest -q` passes (no key needed).
- [ ] The course clone is at the pin: `git -C ../ai-integration-course log -1 --format=%h` prints `8f67c70`.
- [ ] **Terminal 1 (R): Claude Code.**
  - In the TP2 folder with the virtual environment active, start it with only our server: `claude --strict-mcp-config --mcp-config .mcp.json --setting-sources project,local` (otherwise every MCP server on that laptop loads, and in Week 9 the model reached for an unrelated `moodle` server). If your user-level `~/.claude/CLAUDE.md` sets a chat style, add `--append-system-prompt` with one line asking for plain sentences and course tools only: `--setting-sources` does not turn the user CLAUDE.md off.
  - `/mcp` shows `course` connected with 8 tools.
  - Do one practice quiz and ask it to save: the hook's permission prompt must appear. Then **exit and start it again with the same command**. `/clear` keeps the same server process, so the practice quiz's questions and checks (8 per process) would still count.
- [ ] **Terminal 2 (R, on the projector laptop): our loop.** Ralston runs both live demos (December 7), so both terminals are on his laptop.
  - Activate the venv and set `OPENROUTER_API_KEY`.
  - Run one practice quiz with `--model xiaomi/mimo-v2.6-flash`. It takes about 30 seconds and costs about $0.002.
- [ ] **Restart the Railway service** on railway.com: every quiz shares one eight-attempt limit until a restart, and on December 6 only 2 were left (spec, Deployed server, Known limits). Then set `MCP_TOKEN` in terminal 2 and run one `--server https://tp2-production-5671d5e1.up.railway.app/mcp` quiz, and restart again right before class.
- [ ] Zoom both terminals so the back row can read them, around 20 pt.
- [ ] `slides/index.html` open in full screen on the projector laptop. The backup slides are already in the deck.
- [ ] The peer notes form open in a tab.

## Timeline

**About 13:55: almost four minutes over the 10 minutes the sheet gives each team.** We chose to keep everything (December 6). If the professor cuts us off, the order below already puts the required parts early: both live demos are done by 7:55. If we must cut on the spot: skip slide 14 (models), then 15 (design choices), then say only steps 3 and 5 of slide 6.

| Time | Who | Slide | What |
|---|---|---|---|
| 0:00 | R | 1–2 | What we built and the one idea (40 s) |
| 0:40 | R | 3 | **How we built it: the artifact chain** (1 min) |
| 1:40 | R | 4 | One quiz, three steps (40 s) |
| 2:20 | R | 5 | One server, two hosts (50 s) |
| 3:10 | R | 6 | **One quiz through the system:** click through 6 steps, click a box for its code (1 min 15 s) |
| 4:25 | R | 7 (backup 8) | **Live: Claude Code** (1 min 45 s) |
| 6:10 | R | 9 (backup 10) | **Live: our loop** (1 min 45 s) |
| 7:55 | J | 11 | The save has three gates (35 s) |
| 8:30 | J | 12–13 | **The eval** (the chain's Test and Maintain artifact), and whose fault each FAIL was (1 min 30 s) |
| 10:00 | J | 14 | Two models on our task (45 s) |
| 10:45 | J | 15 | Design choices: upside and trade-off (50 s) |
| 11:35 | J | 16 | **What failed:** the model gave away the key (50 s) |
| 12:25 | J | 17 | **On Railway (recorded):** the model invented my answers; the program's line was right (40 s) |
| — | J | 18 | What the reviews caught: **skip** |
| 13:05 | J | 19 | **The cost ledger** (30 s) |
| 13:35 | R | 20 | Close, the next step, questions (20 s) |

Ralston talks for the first eight minutes (both live demos) and the last twenty seconds; Javier for the middle five and a half. Hand-offs:
- R → J, after slide 9 (or its backup, 10): "Javier, over to you: what keeps it safe, and how we tested it."
- J → R: "Ralston, to close."

## What each of us must be able to answer (the Defense asks the same)

- Why a server and not just functions in our loop? Two hosts need the same tools; Claude Code can't import our Python.
- What does the server decide, and what does the model decide? (Slides 4 and 6, and spec.md behaviors 6, 9 and 17.)
- Why can't the model save anything on its own? (Slide 11: three gates.)
- What would turn the eval red? A model that writes questions whose quotes aren't on the page; a tool that stops returning what the checks read; a check that's wrong, like the "recorded" one.
- Why is `review-pass` a skill, not a tool or a line in `CLAUDE.md`? (CHECKS.md, Week 11.)
- Why Railway, not Vercel? One process that stays up keeps the accepted questions in memory and can write the pending file.
- What does the deployed server not do? Saves through it stay pending on a disk that is replaced on every deploy.

## Still to do before Monday

- [x] ~~Record the Claude Code transcript~~ Done December 6 (`transcripts/tp2-claude-code.txt`), and its real lines are on backup slide 8. Still worth one interactive practice quiz in Claude Code before class.
- [ ] `ANNOTATION.md`: both of us able to explain every answer without notes (the Defense asks about it); rewrite what we can't.
- [x] Ralston: the three skill trials in CHECKS.md, Week 11.
- [ ] Add the repository secret, then record one green and one red Actions run in CHECKS.md.
- [x] ~~The `orclaude` cost in the README ledger~~ Done for December 6; the Week 9 session's cost was never recorded.
- [x] ~~Deploy to Railway~~ Done December 6: 401 without the token, and a quiz through it from both hosts (CHECKS.md, The deployed server).
