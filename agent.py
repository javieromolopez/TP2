"""Our own loop: the second host for server.py (Team Project 2). No agent framework.

    python agent.py "Quiz me on weeks/08/lab.md: three questions"                 # a save is denied
    python agent.py "Quiz me on weeks/08/lab.md, then save the result" --approve  # a person is asked first
    python agent.py "..." --model xiaomi/mimo-v2.6-flash
    python agent.py "..." --max-steps 1          # trip the step cap
    python agent.py "..." --max-cost 0.0001      # trip the cost cap
    python agent.py "..." --server http://localhost:8000/mcp

Started from the course's examples/agent-loop/agent.py, keeping only what plan.md ("Week 10: the
agent") chose: the two caps, the approval gate, and the repeat rule. The tools come from the
server over MCP; this file never imports server.py.

`run` returns {"answer", "stopped_by", "steps", "cost", "trace"}. `stopped_by` is one of
answer, steps, cost, repeat, error (spec.md behavior 18). The model ends a run in only the first
way; the other four are the program's.
"""
import argparse
import asyncio
import json
import os
import pathlib
import sys
import time

from mcp import Client, StdioServerParameters

HERE = pathlib.Path(__file__).resolve().parent
REASONING = {"xiaomi/mimo-v2.6-flash": {"enabled": False}}     # hidden reasoning off for MiMo (spec, Week 5)
SYSTEM = ("You are a study assistant for the CPSC 415 course. The course pages are reached only through "
          "the tools: find a week's pages with list_pages, or a topic with search_course, and read a page "
          "with read_page before writing any question about it. Write each "
          "multiple-choice question with a quote copied word for word from the page, and call "
          "check_question for every question. Ask each accepted question with ask_student, one at a time: "
          "never write a question or its options in your own text, and never say which option is correct "
          "before the student has answered. After the questions, explain each miss with the quote "
          "ask_student returned. If ask_student says there is no student, stop asking. If a question is "
          "rejected, fix every problem listed or drop it; never send the same call again. Call save_result only if the student "
          "asked for the result to be saved. If a tool call is denied, say plainly that it was not done. "
          "Answer only from tool results.")
READ_ONLY = {"course_info", "list_pages", "search_course", "read_page", "check_question",
             "read_progress"}      # decision 1: any tool NOT named here needs a person's yes
MAX_CALLS = 8              # tool calls run from one reply (a step is one reply)
MAX_RESULT = 24_000        # characters of a tool result kept: above the server's 20,000-character page cap
UNKNOWN_COST = 0.01        # charged when a reply reports no cost, so the cost cap still ends the run
ASK_STUDENT = {"type": "function", "function": {      # behavior 16: the host's own tool, not the server's
    "name": "ask_student",
    "description": ("Ask the student one accepted question and have the server grade the answer. Call this "
                    "once per accepted question, with the question_id check_question returned. The program "
                    "shows the question itself (do not write it in your text) and returns the server's "
                    "grade: correct or not, the right letter, and the quote from the page to explain a miss."),
    "parameters": {"type": "object", "properties": {"question_id": {"type": "string", "maxLength": 10}},
                   "required": ["question_id"]}}}
NO_STUDENT = "ERROR: no student to answer; stop asking questions."
SELF_GRADED = "ERROR: in this host, answers are graded through ask_student"
ASK_TRIES = 3              # times a student is asked for A to D before the question is left ungraded


def ask(llm, model, messages, tools):
    """One billed call. Returns (message, cost in dollars). Raises if the reply has no message."""
    kwargs = {"model": model, "messages": messages, "tools": tools, "max_tokens": 1500}
    if model in REASONING:
        kwargs["reasoning"] = REASONING[model]
    c = llm.chat.send(**kwargs)
    if not getattr(c, "choices", None):                  # the reply's structure is checked, not assumed
        raise ValueError("the reply had no choices")
    if getattr(c.choices[0], "message", None) is None:
        raise ValueError("the reply had no message")
    cost = getattr(getattr(c, "usage", None), "cost", None)
    if cost is None:                                     # no cost reported is not the same as free
        print(f"warning: the reply reported no cost; charging ${UNKNOWN_COST}", file=sys.stderr)
        cost = UNKNOWN_COST
    return c.choices[0].message, cost


def parsed(text: str):
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None


def rejected(name: str, text: str) -> bool:
    """Decision 2, our task's own case: a question check that came back accepted: false.
    It is a normal result, not an error, but sending it again unchanged can only fail again."""
    result = parsed(text)
    return name == "check_question" and isinstance(result, dict) and result.get("accepted") is False


def shown(question_id: str, q: dict) -> str:
    """What the student sees: the stem and the four options from the accepted arguments. No key, no quote."""
    options = q["options"]
    return "\n".join([f"\n{question_id}. {q['stem']}", *(f"  {k}. {options[k]}" for k in "ABCD")])


async def ask_student(mcp, student, args: dict, accepted_args: dict, graded: set) -> str:
    """Behavior 16. The program shows the question and reads the letter; the server grades it."""
    qid = args.get("question_id")
    if not isinstance(qid, str) or qid not in accepted_args:
        return f"ERROR: {qid!r} was not accepted by check_question in this run; ask only accepted ids."
    if qid in graded:                                    # checked before the student is shown it again
        return f"ERROR: {qid} was already graded"
    if student is None:
        return NO_STUDENT
    for _ in range(ASK_TRIES):                           # a mistyped letter is asked again
        try:
            letter = str(student(shown(qid, accepted_args[qid]))).strip().upper()
        except EOFError:                                 # nobody at the keyboard
            return NO_STUDENT
        if letter in ("A", "B", "C", "D"):
            break
    else:
        return f"ERROR: the student's answer {letter!r} is not A, B, C or D after {ASK_TRIES} tries; not graded."
    graded.add(qid)
    result = await mcp.call_tool("grade_answer", {"question_id": qid, "letter": letter})
    text = result.content[0].text if result.content else ""
    if result.is_error:
        return "ERROR: " + text
    grade = parsed(text)                                 # the model is told the letter, so it need not guess
    if not isinstance(grade, dict):                      # (it once wrote "You picked A" for B)
        return json.dumps({"student_letter": letter}) + " " + text
    return json.dumps({"student_letter": letter, **grade}, indent=2)


def checked(ids: list[str]) -> str:
    """The program's own line under every answer: what the server accepted, counted in code."""
    if not ids:
        return "Checked against the pages by the server: 0 questions."
    return f"Checked against the pages by the server: {len(ids)} question{'s' if len(ids) > 1 else ''} ({', '.join(ids)})."


async def run(task: str, model: str, server, llm=None, *, max_steps=20, max_cost=0.05, approve=None,
              student=None) -> dict:
    """`server` is anything mcp.Client accepts (an MCPServer in tests, stdio parameters, a URL).
    `approve` is a function (name, args) -> bool, or None: with nobody to ask, the answer is no.
    `student` is a function (question text) -> letter, or None: with nobody to answer, nothing is graded."""
    if llm is None:
        if not os.environ.get("OPENROUTER_API_KEY"):
            raise SystemExit("OPENROUTER_API_KEY is not set: export it in this terminal (the no-key tests still run).")
        from openrouter import OpenRouter
        llm = OpenRouter(api_key=os.environ["OPENROUTER_API_KEY"])
    trace, cost, failed, accepted = [], 0.0, set(), []
    accepted_args, grades, graded = {}, [], set()        # accepted arguments by id; each grade; ids asked

    def note(**entry):
        trace.append(entry)
        print("  ".join(f"{k}={str(v)[:110]!r}" if k == "result" else f"{k}={v!r}" for k, v in entry.items()),
              file=sys.stderr)

    def done(answer, stopped_by, step):
        if stopped_by == "answer":
            answer = f"{answer}\n\n{checked(accepted)}".strip()
            if grades:
                answer += f"\nGraded by the server: {sum(grades)} of {len(grades)} correct."
        return {"answer": answer, "stopped_by": stopped_by, "steps": step, "cost": round(cost, 6), "trace": trace}

    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": task}]
    async with Client(server) as mcp:
        tools = [{"type": "function", "function": {"name": t.name, "description": t.description,
                                                   "parameters": t.input_schema}}
                 for t in (await mcp.list_tools()).tools]          # discovered, never imported
        tools.append(ASK_STUDENT)                                  # the host's own tool (behavior 16)
        known = {t["function"]["name"] for t in tools}

        for step in range(1, max_steps + 1):
            if cost >= max_cost:                                   # ENDING: cost (checked before every billed call)
                return done(f"I stopped this quiz at the cost limit (${max_cost}).", "cost", step - 1)
            try:
                msg, c = ask(llm, model, messages, tools)
            except Exception as e:                                 # ENDING: error (provider, timeout, malformed reply)
                note(step=step, error=f"{e.__class__.__name__}: {e}", cost=round(cost, 6))
                return done(f"I stopped: the model call failed ({e.__class__.__name__}: {e}). Nothing was saved.",
                            "error", step)
            cost += c
            calls = getattr(msg, "tool_calls", None)
            if not calls:
                content = (getattr(msg, "content", None) or "").strip()
                refusal = getattr(msg, "refusal", None)
                if not content and refusal:                        # the model declined: say so, as the model's
                    return done(f"The model declined: {refusal}", "answer", step)
                if not content:                                    # an empty reply is a step, not an answer
                    note(step=step, empty="the model returned nothing")
                    messages.append({"role": "user", "content": "Your reply was empty. Continue the task."})
                    continue
                return done(content, "answer", step)               # ENDING: answer (the only one the model controls)
            messages.append({"role": "assistant", "content": getattr(msg, "content", None) or "",
                             "tool_calls": [{"id": tc.id, "type": "function",
                                             "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                                            for tc in calls]})
            for i, tc in enumerate(calls):
                name, raw = tc.function.name, tc.function.arguments or "{}"
                args = parsed(raw)
                key = (name, json.dumps(args, sort_keys=True) if isinstance(args, dict) else raw)
                if key in failed:                                  # ENDING: repeat (decision 2)
                    note(step=step, tool=name, arguments=raw, result="REPEAT: not run; asked for again unchanged")
                    return done(f"I stopped: {name} failed, was rejected or was denied, and was asked for "
                                "again unchanged.", "repeat", step)
                started = time.monotonic()
                if not isinstance(args, dict):
                    text = "ERROR: bad arguments: the arguments must be a JSON object"
                elif name not in known:                            # behavior 15: checked before the gate
                    text = f"ERROR: unknown tool {name!r}; the tools are {', '.join(sorted(known))}."
                elif i >= MAX_CALLS:
                    text = f"NOT RUN: more than {MAX_CALLS} tool calls in one reply. Ask again in the next step."
                elif name == "ask_student":                        # behavior 16: the program asks, the server grades
                    text = await ask_student(mcp, student, args, accepted_args, graded)
                    if (r := parsed(text)) and isinstance(r, dict) and "correct" in r:
                        grades.append(bool(r["correct"]))
                elif name == "grade_answer":                       # a model never grades in this host
                    text = SELF_GRADED
                elif not (name in READ_ONLY or (approve and approve(name, args))):     # decision 1: the gate
                    text = "DENIED: a person did not approve this call. It was not done; do not retry."
                else:
                    result = await mcp.call_tool(name, args)
                    text = result.content[0].text if result.content else ""
                    if len(text) > MAX_RESULT:
                        text = text[:MAX_RESULT] + " ...[truncated]"
                    if result.is_error:
                        text = "ERROR: " + text
                    elif name == "check_question" and (r := parsed(text)) and r.get("accepted") is True:
                        accepted.append(r["question_id"])
                        accepted_args[r["question_id"]] = args
                if text.startswith(("ERROR", "DENIED")) or rejected(name, text):
                    failed.add(key)
                note(step=step, tool=name, arguments=raw, seconds=round(time.monotonic() - started, 3), result=text)
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": text})
        # ENDING: steps
        return done(f"I stopped this quiz at the step limit ({max_steps}).", "steps", max_steps)


def ask_person(name, args) -> bool:
    try:
        return input(f"\nThe agent wants to run {name}({json.dumps(args)}). Allow? [y/N] ").strip().lower().startswith("y")
    except EOFError:                                               # nobody at the keyboard is a no
        return False


def keyboard_student(question: str) -> str:
    """The student at the keyboard: shown the question, one answer read. ask_student checks it and
    asks again (ASK_TRIES in all). EOFError (nobody there) goes up to ask_student, which says so."""
    print(question)
    return input("Your answer (A, B, C or D): ")


def bearer_headers() -> dict:
    """The deployed server's token (intent/deployment.md), from this host's environment, if set."""
    token = os.environ.get("MCP_TOKEN")
    return {"Authorization": f"Bearer {token}"} if token else {}


def refused(e: BaseException) -> bool:
    """True if the server answered with a protocol error, which is how a 401 reaches the client.
    Errors raised inside the client arrive wrapped in groups, so look through them."""
    from mcp import MCPError
    inner = getattr(e, "exceptions", None)
    return any(refused(x) for x in inner) if inner else isinstance(e, MCPError)


def token_refused(url: str) -> bool:
    """Ask the server once, directly, whether it refuses our token: a 500 also arrives as a protocol
    error, and only a 401 means MCP_TOKEN is missing or wrong."""
    import httpx2
    try:
        r = httpx2.post(url, headers={**bearer_headers(), "accept": "application/json, text/event-stream"},
                        json={"jsonrpc": "2.0", "id": 0, "method": "tools/list"}, timeout=15)
    except Exception:
        return False
    return r.status_code == 401


def server_target(server: str | None):
    """A URL (with MCP_TOKEN sent as a bearer token when it is set), or stdio parameters that start
    server.py. The API key is the host's: never passed on to either."""
    if server and server.startswith("http"):
        if not bearer_headers():
            return server
        import httpx2
        from mcp.client.streamable_http import streamable_http_client
        return streamable_http_client(server, http_client=httpx2.AsyncClient(headers=bearer_headers(), timeout=30))
    path = pathlib.Path(server) if server else HERE / "server.py"
    return StdioServerParameters(command=sys.executable, args=[path.name], cwd=str(path.resolve().parent),
                                 env={k: v for k, v in os.environ.items() if k != "OPENROUTER_API_KEY"})


def utf8_console(streams=None) -> None:
    """A model's emoji crashed the Windows console (cp1252) in CHECKS.md, Week 10, run 4."""
    for stream in streams or (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("task")
    p.add_argument("--model", default=os.environ.get("CHAT_MODEL", "minimax/minimax-m3"),
                   help="default: $CHAT_MODEL if set, otherwise minimax/minimax-m3")
    p.add_argument("--server", default=None, help="a path to a server.py (default: ./server.py) or an http(s) URL")
    p.add_argument("--approve", action="store_true", help="ask a person before any tool not in READ_ONLY (default: deny)")
    p.add_argument("--max-steps", type=int, default=20)
    p.add_argument("--max-cost", type=float, default=0.05, help="dollars")
    a = p.parse_args()
    utf8_console()
    try:
        r = asyncio.run(run(a.task, a.model, server_target(a.server), max_steps=a.max_steps, max_cost=a.max_cost,
                            approve=ask_person if a.approve else None, student=keyboard_student))
    except Exception as e:
        if a.server and a.server.startswith("http") and refused(e) and token_refused(a.server):
            sys.exit(f"{a.server} answered 401: MCP_TOKEN is missing or wrong. Set it to the value the "
                     "server was started with.")
        raise
    print(f"\n{r['answer']}\n\nstopped_by={r['stopped_by']}  steps={r['steps']}  cost=${r['cost']:.6f}  [{a.model}]")
