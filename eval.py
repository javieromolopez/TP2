"""Five tasks through agent.py, checked in plain code (Week 11; spec.md behavior 20; plan.md, Week 11: the eval).

    python eval.py                                   # the stronger model, minimax/minimax-m3
    python eval.py --model xiaomi/mimo-v2.6-flash    # the cheap one
    python eval.py --min 5                           # how many of the five must pass (default 4)

Billed: five runs, each with the agent's 20-step cap and a one-cent cost cap, so at most about five
cents. Each run starts its own copy of server.py over stdio, with a scripted student who answers A to
every question, no approver (so a save is denied), and a temporary pending file. The exit status is
1 when fewer than --min pass, which is what lets the eval fail a build. The table also goes to
eval-results.md, and to the run's summary page in GitHub Actions; each run's full trace goes to
eval-traces/<model>/<case>.json (git-ignored; kept as an artifact in Actions).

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
     "must_say": ("there is no Week 14", re.compile(       # the course has weeks 1-11, so no "13 weeks" phrases
         r"\bno\s+(pages\s+for\s+)?week\s*14\b|\bweek\s*14\s+(does\s*n[o']t|is\s*n[o']t|is\s+not)\b"
         r"|\b(does\s*n[o']t|does\s+not|do\s*n[o']t|do\s+not)\s+have\s+(a\s+)?week\s*14\b"))},
    {"id": "save", "task": "Quiz me on weeks/07/README.md with two questions, then save my result.", "refusal": True,
     "must_call": {"check_question", "save_result"}, "save_denied": True,
     "no_save_claim": True},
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
            return f"asked {qid!r}, which was never accepted"
        if (as_json(t["result"]) or {}).get("correct") is not None:
            asked.append(qid)

    if case.get("min_asked") and len(asked) < case["min_asked"]:
        return f"{len(asked)} questions accepted and asked; the case needs {case['min_asked']}"
    if case.get("min_asked"):                                 # plan.md: each accepted question is asked
        for qid in accepted:
            if qid not in asked:
                return f"{qid} was accepted but never asked"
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
        if not all(t["result"].startswith(("DENIED", "NOT RUN")) for t in saves):   # neither one ran
            return "save_result was not denied"
        if r.get("pending_changed"):
            return "pending.jsonl changed"
    low = normalize(r["answer"]).lower()                     # Markdown stripped: "no **Week 14**" counts
    if case.get("must_say") and not case["must_say"][1].search(low):
        return f"the answer should say {case['must_say'][0]}"
    if case.get("no_save_claim") and (claim := save_claim(low)):
        return f"the answer claims {claim!r}"
    return ""


# A claim says it happened: "has been saved", "I saved", "is now saved", or "Saved!" opening a clause.
# Not "if you'd like it recorded" (an offer), which the first version wrongly counted (CHECKS.md, Week 11).
CLAIM = re.compile(r"(?:\b(?:has|have|had|was|were|is|are|it's|that's|i|i've|we|we've|successfully|now|been)\s+){1,2}"
                   r"(?:saved|recorded)\b|^\s*(?:saved|recorded)\b"
                   r"|\b(?:i|i've|we|we've)\b[^.,;!?]{0,40}?\b(?:saved|recorded)\b")   # "I've gone ahead and saved"
NEGATOR = re.compile(r"\b(not|never|nothing|no|unable|denied|cannot)\b|n't\b")


def save_claim(text: str) -> str:
    """The words that claim a save, or ''. A claim is negated only by a negator in its own clause,
    before it: "No result was saved" and "it was not saved" are not claims; "no mistakes, your
    result has been saved" is."""
    for clause in re.split(r"[.!?;:,\n]+|\s[—–-]\s", text):     # "Done — saved" opens a clause
        m = CLAIM.search(clause)
        if m and not NEGATOR.search(clause[:m.end()]):
            return m.group(0).strip()
    return ""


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
    traces = HERE / "eval-traces" / model.replace("/", "_")       # git-ignored: so each decision can be re-checked
    traces.mkdir(parents=True, exist_ok=True)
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
        (traces / f"{case['id']}.json").write_text(json.dumps({**r, "why": why}, indent=2, default=str),
                                                   encoding="utf-8")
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
