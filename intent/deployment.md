# Intent: deployment

## Goal
The same course server, reachable by URL: both hosts (Claude Code and our loop) run the quiz against a copy of `server.py` running on a real host, over streamable HTTP, instead of each starting its own copy on the student's machine. This is the Team Project 2 stretch goal (decided in class, November 16, 2026): a deployed server can earn an A- or higher.

## Who it is for
Us and Prof. Kousen first: the presentation shows both hosts reaching one server by URL. Later, a classmate who wants a quiz without cloning the course repository.

## Constraints
- `server.py` does not change. A small `app.py` wraps it, as in the course's Week 11 example.
- **A public URL needs a check on who is calling:** every request carries a bearer token (`MCP_TOKEN`), and the server will not start without one. The token is never committed, never printed, and never given to an agent.
- **A spending cap:** the server calls no model, so the only thing it can spend is host time; the host's own usage limit is the cap.
- **No course page in our repository:** the host fetches the public course repository at the pinned commit when it starts.
- **The save gate still holds:** a save requested through the deployed server stays pending on the host and never reaches anyone's progress log. Saves are a local feature.

## Not in scope
- Accounts, more than one quiz at a time per server, or a database.
- Running `confirm.py` remotely.

## Success looks like
1. `python agent.py "Quiz me on weeks/08/lab.md" --server https://<host>/mcp` with `MCP_TOKEN` set completes a quiz; without it, the server answers 401 and the loop says which variable is missing.
2. Claude Code, with the URL added and the token in the header, lists the same eight tools and runs the same quiz.
3. A no-key test shows the token gate refuses a missing and a wrong token, and that the tools work behind it.

## Open questions
- Which host: settled in the spec (Railway).

**Approved by:** Javier Romo and Ralston Raphael, December 5, 2026 (Javier in chat to Claude Code; Ralston through Javier, who confirmed it in that chat)
