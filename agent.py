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
answer, steps, cost, repeat. The model ends a run in only the first way; the other three are ours.
"""
import argparse
import asyncio
import json
import os
import pathlib
import sys

from mcp import Client, StdioServerParameters

HERE = pathlib.Path(__file__).resolve().parent
REASONING = {"xiaomi/mimo-v2.6-flash": {"enabled": False}}     # hidden reasoning off for MiMo (spec, Week 5)
SYSTEM = ("You are a study assistant for the CPSC 415 course. The course pages are reached only through "
          "the tools: read a page with read_page before writing any question about it. Write each "
          "multiple-choice question with a quote copied word for word from the page, and call "
          "check_question for every question. Show the student only questions that were accepted, with "
          "their question_id. If a question is rejected, fix every problem listed or drop it; never send "
          "the same call again. Call save_result only if the student asked for the result to be saved. "
          "If a tool call is denied, say plainly that it was not done. Answer only from tool results.")
READ_ONLY = {"read_page", "check_question"}  # decision 1: any tool NOT named here needs a person's yes
MAX_CALLS = 8              # tool calls run from one reply (a step is one reply)
MAX_RESULT = 24_000        # characters of a tool result kept: above the server's 20,000-character page cap
UNKNOWN_COST = 0.01        # charged when a reply reports no cost, so the cost cap still ends the run


def ask(llm, model, messages, tools):
    """One billed call. Returns (message, cost in dollars)."""
    kwargs = {"model": model, "messages": messages, "tools": tools, "max_tokens": 1500}
    if model in REASONING:
        kwargs["reasoning"] = REASONING[model]
    c = llm.chat.send(**kwargs)
    cost = getattr(c.usage, "cost", None)
    if cost is None:                                     # no cost reported is not the same as free
        print(f"warning: the reply reported no cost; charging ${UNKNOWN_COST}", file=sys.stderr)
        cost = UNKNOWN_COST
    return c.choices[0].message, cost


def rejected(name: str, text: str) -> bool:
    """Decision 2, our task's own case: a question check that came back accepted: false.
    It is a normal result, not an error, but sending it again unchanged can only fail again."""
    if name != "check_question":
        return False
    try:
        return json.loads(text).get("accepted") is False
    except (json.JSONDecodeError, AttributeError):
        return False


async def run(task: str, model: str, server, llm=None, *, max_steps=20, max_cost=0.05, approve=None) -> dict:
    """`server` is anything mcp.Client accepts (an MCPServer in tests, stdio parameters, a URL).
    `approve` is a function (name, args) -> bool, or None: with nobody to ask, the answer is no."""
    if llm is None:
        from openrouter import OpenRouter
        llm = OpenRouter(api_key=os.environ["OPENROUTER_API_KEY"])
    trace, cost, failed = [], 0.0, set()

    def note(**entry):
        trace.append(entry)
        print("  ".join(f"{k}={str(v)[:110]!r}" if isinstance(v, str) else f"{k}={v}" for k, v in entry.items()),
              file=sys.stderr)

    def done(answer, stopped_by, step):
        return {"answer": answer, "stopped_by": stopped_by, "steps": step, "cost": round(cost, 6), "trace": trace}

    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": task}]
    async with Client(server) as mcp:
        tools = [{"type": "function", "function": {"name": t.name, "description": t.description,
                                                   "parameters": t.input_schema}}
                 for t in (await mcp.list_tools()).tools]          # discovered, never imported

        for step in range(1, max_steps + 1):
            if cost >= max_cost:                                   # ENDING: cost (checked before every billed call)
                return done(f"I stopped: this run reached its ${max_cost} budget.", "cost", step - 1)
            msg, c = ask(llm, model, messages, tools)
            cost += c
            if not msg.tool_calls:                                 # ENDING: answer (the only one the model controls)
                return done((msg.content or "").strip(), "answer", step)
            messages.append({"role": "assistant", "content": msg.content or "",
                             "tool_calls": [{"id": tc.id, "type": "function",
                                             "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                                            for tc in msg.tool_calls]})
            for i, tc in enumerate(msg.tool_calls):
                name, raw = tc.function.name, tc.function.arguments or "{}"
                if (name, raw) in failed:                          # ENDING: repeat (decision 2)
                    return done(f"I stopped: {name} failed, was rejected or was denied, and was asked for "
                                "again unchanged.", "repeat", step)
                try:
                    args = json.loads(raw)
                    if not isinstance(args, dict):
                        raise TypeError("the arguments must be a JSON object")
                    if i >= MAX_CALLS:
                        text = f"NOT RUN: more than {MAX_CALLS} tool calls in one reply. Ask again in the next step."
                    elif not (name in READ_ONLY or (approve and approve(name, args))):     # decision 1: the gate
                        text = "DENIED: a person did not approve this call. It was not done; do not retry."
                    else:
                        result = await mcp.call_tool(name, args)
                        text = result.content[0].text if result.content else ""
                        if len(text) > MAX_RESULT:
                            text = text[:MAX_RESULT] + " ...[truncated]"
                        if result.is_error:
                            text = "ERROR: " + text
                except (json.JSONDecodeError, TypeError) as e:
                    text = f"ERROR: bad arguments: {e}"
                if text.startswith(("ERROR", "DENIED")) or rejected(name, text):
                    failed.add((name, raw))
                note(step=step, tool=name, arguments=raw, result=text)
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": text})
        # ENDING: steps
        return done(f"I stopped: the step limit ({max_steps}) was reached before the task was finished.",
                    "steps", max_steps)


def ask_person(name, args) -> bool:
    try:
        return input(f"\nThe agent wants to run {name}({json.dumps(args)}). Allow? [y/N] ").strip().lower().startswith("y")
    except EOFError:                                               # nobody at the keyboard is a no
        return False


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
    for stream in (sys.stdout, sys.stderr):      # a model's emoji crashed the Windows console (cp1252); CHECKS.md, Week 10
        stream.reconfigure(encoding="utf-8", errors="replace")
    if a.server and a.server.startswith("http"):
        target = a.server
    else:
        path = pathlib.Path(a.server) if a.server else HERE / "server.py"
        target = StdioServerParameters(command=sys.executable, args=[path.name], cwd=str(path.resolve().parent),
                                       env={k: v for k, v in os.environ.items() if k != "OPENROUTER_API_KEY"})  # the key is the host's
    r = asyncio.run(run(a.task, a.model, target, max_steps=a.max_steps, max_cost=a.max_cost,
                        approve=ask_person if a.approve else None))
    print(f"\n{r['answer']}\n\nstopped_by={r['stopped_by']}  steps={r['steps']}  cost=${r['cost']:.6f}  [{a.model}]")
