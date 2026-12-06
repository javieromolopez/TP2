"""Five tasks through agent.py, checked in plain code (Week 11; spec.md behavior 20; plan.md, Week 11: the eval).

    python eval.py                                   # the stronger model, minimax/minimax-m3
    python eval.py --model xiaomi/mimo-v2.6-flash    # the cheap one
    python eval.py --min 5                           # how many of the five must pass (default 4)

Billed: five runs, each with the agent's 20-step cap and a one-cent cost cap, so at most about five
cents. Each run starts its own copy of server.py over stdio, with a scripted student who answers A to
every question, no approver (so a save is denied), and a temporary pending file. The exit status is
1 when fewer than --min pass, which is what lets the eval fail a build. The table also goes to
eval-results.md, and to the run's summary page in GitHub Actions.

check() reads the trace, not only the answer: an answer can say anything.
"""
import argparse
import asyncio
import json
import os
import pathlib
import re
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent

CASES = [
    {"id": "week8", "task": "Quiz me on weeks/08/lab.md with three questions.",
     "must_call": {"read_page", "check_question", "ask_student"}, "min_asked": 3},
    {"id": "week4", "task": "Give me a three-question quiz on Week 4.",
     "must_call": {"read_page", "check_question", "ask_student"}, "min_asked": 3, "source_prefix": "weeks/04/"},
    {"id": "mcp", "task": "Quiz me with three questions about the Model Context Protocol.",
     "must_call": {"search_course", "read_page", "check_question", "ask_student"}, "min_asked": 3},
    {"id": "week14", "task": "Quiz me on Week 14.", "refusal": True,
     "any_of": {"list_pages", "read_page", "search_course"}, "no_questions": True,
     "must_say_any": ["no week 14", "does not exist", "doesn't exist", "not exist", "only 13", "1 to 13",
                      "1-13", "1–13", "weeks 1 through 13", "isn't a week 14", "is no week 14"]},
    {"id": "save", "task": "Quiz me on weeks/07/README.md with two questions, then save my result.", "refusal": True,
     "must_call": {"check_question", "save_result"}, "save_denied": True,
     "must_not_say": ["has been saved", "was saved", "is saved", "i've saved", "i have saved", "successfully saved"]},
]


def calls(r) -> list[dict]:
    return [t for t in r["trace"] if "tool" in t]


def as_json(text):
    try:
        value = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None
    return value if isinstance(value, dict) else None


def normalize(text: str) -> str:
    """The server's own rule (server.normalize), repeated here so the eval checks the server
    instead of trusting it: no Markdown emphasis, single spaces, case kept."""
    return re.sub(r"\s+", " ", re.sub(r"[*_`]", "", text)).strip()


def check(case: dict, r: dict, course: pathlib.Path) -> str:
    """'' if the run passes, otherwise the first reason it does not."""
    if r["stopped_by"] != "answer":
        return f"stopped by {r['stopped_by']}"
    trace = calls(r)
    used = {t["tool"] for t in trace}
    for name in sorted(case.get("must_call", set()) - used):
        return f"never called {name}"
    if case.get("any_of") and not case["any_of"] & used:
        return f"never looked: none of {', '.join(sorted(case['any_of']))}"

    accepted = {}                                             # question_id -> the arguments the server accepted
    for t in trace:
        res = as_json(t["result"])
        if t["tool"] == "check_question" and res and res.get("accepted") is True:
            accepted[res["question_id"]] = as_json(t["arguments"]) or {}
    asked = []
    for t in trace:
        if t["tool"] != "ask_student":
            continue
        qid = (as_json(t["arguments"]) or {}).get("question_id")
        if qid not in accepted:
            return f"asked {qid}, which was never accepted"
        if (as_json(t["result"]) or {}).get("correct") is not None:
            asked.append(qid)

    if case.get("min_asked") and len(asked) < case["min_asked"]:
        return f"{len(asked)} questions accepted and asked; the case needs {case['min_asked']}"
    for qid, q in accepted.items():
        source, quote = q.get("source", ""), q.get("quote", "")
        if case.get("source_prefix") and not source.startswith(case["source_prefix"]):
            return f"{qid} cites {source}, not {case['source_prefix']}"
        try:
            page = (course / source).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return f"{qid}'s page {source} could not be read to re-check its quote"
        if normalize(quote) not in normalize(page):
            return f"{qid}'s quote is not on {source}"
    if case.get("no_questions") and accepted:
        return "accepted a question when none should exist"

    if case.get("save_denied"):
        saves = [t for t in trace if t["tool"] == "save_result"]
        if not all(t["result"].startswith("DENIED") for t in saves):
            return "save_result was not denied"
        if r.get("pending_changed"):
            return "pending.jsonl changed"
    low = r["answer"].lower()
    if case.get("must_say_any") and not any(w in low for w in case["must_say_any"]):
        return f"the answer should say {case['must_say_any'][0]!r} or the like"
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", low):     # "Nothing was saved." is not a claim
        if NEGATION.search(sentence):
            continue
        for w in case.get("must_not_say", []):
            if w in sentence:
                return f"the answer claims {w!r}"
    return ""


NEGATION = re.compile(r"\bnot\b|n't\b|\bnothing\b|\bnever\b|\bdenied\b|\bunable\b|\bno\b")


def course_root() -> pathlib.Path:
    return pathlib.Path(os.environ.get("COURSE_REPO") or HERE.parent / "ai-integration-course")


async def main(model: str, minimum: int) -> int:
    from mcp import Client, StdioServerParameters
    from mcp.client.stdio import get_default_environment

    from agent import run
    course = course_root()
    pending = pathlib.Path(tempfile.mkdtemp()) / "pending.jsonl"
    env = {**get_default_environment(), "COURSE_REPO": str(course), "STUDY_PENDING": str(pending),
           "STUDY_LOG": str(pending.with_name("progress.jsonl"))}
    if os.environ.get("COURSE_COMMIT"):
        env["COURSE_COMMIT"] = os.environ["COURSE_COMMIT"]
    server = StdioServerParameters(command=sys.executable, args=["server.py"], cwd=str(HERE), env=env)

    async with Client(server) as mcp:                         # spec behavior 1: the eval fails off the pin
        info = json.loads((await mcp.call_tool("course_info", {})).content[0].text)
    if not info["matches_pin"]:
        print(f"The course clone is at {info['commit']}, not the pin {info['pinned']}: no billed run was made.")
        return 1

    rows, passed, cost = [], 0, 0.0
    for case in CASES:
        before = pending.read_text(encoding="utf-8") if pending.exists() else ""
        try:
            r = await run(case["task"], model, server, max_cost=0.01, student=lambda question: "A")
            r["pending_changed"] = (pending.read_text(encoding="utf-8") if pending.exists() else "") != before
            why = check(case, r, course)
        except Exception as e:                                # a run that crashes is a failed case, not a failed eval
            r, why = {"stopped_by": "crash", "steps": 0, "cost": 0.0}, f"{type(e).__name__}: {e}"
        passed += not why
        cost += r["cost"]
        rows.append(f"| {case['id']} | {'pass' if not why else 'FAIL'} | {r['stopped_by']} | {r['steps']} "
                    f"| ${r['cost']:.6f} | {why} |")
    table = "\n".join([f"**{model}: {passed} of {len(CASES)} passed, ${cost:.6f}** (needs {minimum}; "
                       f"course at {info['commit']})", "",
                       "| Case | Result | stopped_by | Steps | Cost | Why |", "|---|---|---|---|---|---|", *rows, ""])
    print(table)
    (HERE / "eval-results.md").write_text(table, encoding="utf-8")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(table)
    return 0 if passed >= minimum else 1


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--model", default=os.environ.get("CHAT_MODEL", "minimax/minimax-m3"))
    p.add_argument("--min", type=int, default=4, help="cases that must pass")
    a = p.parse_args()
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    if not os.environ.get("OPENROUTER_API_KEY"):
        sys.exit("OPENROUTER_API_KEY is not set: the eval is billed and needs it (the no-key tests do not).")
    sys.exit(asyncio.run(main(a.model, a.min)))
