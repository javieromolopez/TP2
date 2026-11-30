"""No-key tests for agent.py: a scripted model on one side, our real server (in memory) on the other.

    python -m pytest tests/test_agent.py -v        # no key, no network

Each test scripts what the model "did" and asserts what the program did about it. Every way a run
can end (answer, steps, cost, repeat) and both of our decisions (the approval gate and the repeat
rule) are tested here, because a real model produces those cases only now and then, and each one
costs money when it does. See plan.md, "Week 10: the agent", Proof.

The test imports server.py to connect it in memory. agent.py itself never imports it.
"""
import copy
import inspect
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

import server  # conftest put the repository root on sys.path
from test_check_question import question

import agent  # noqa: E402
from agent import run  # noqa: E402

pytestmark = pytest.mark.anyio
M = "test-model"
PAGE = {"path": "weeks/08/lab.md"}
SAVE = {"topic": "Week 8", "score": 1, "total": 1, "missed": []}


# ---- a scripted model, as in Week 8 and the course's agent-loop example ----------------------------
def call(name, args, id="call_1"):
    """One tool request. `args` is a dict, or a string sent exactly as written."""
    return NS(id=id, function=NS(name=name, arguments=args if isinstance(args, str) else json.dumps(args)))


def tool_calls(*calls, cost=0.0001):
    """One reply holding several tool requests. Real models send content=None with them."""
    return NS(choices=[NS(message=NS(content=None, tool_calls=list(calls)))], usage=NS(cost=cost))


def tool_call(name, args, cost=0.0001):
    return tool_calls(call(name, args), cost=cost)


def says(text, cost=0.0001):
    return NS(choices=[NS(message=NS(content=text, tool_calls=None))], usage=NS(cost=cost))


class FakeLLM:
    def __init__(self, *replies):
        self.replies, self.sent = list(replies), []     # sent: the kwargs of every call the agent made

    @property
    def chat(self):
        return self

    def send(self, **kwargs):
        self.sent.append(copy.deepcopy(kwargs))
        assert self.replies, "the agent asked the model again after the script ran out"
        return self.replies.pop(0)


def tool_results(llm):
    """Every tool result the model was shown, in order."""
    return [m["content"] for m in llm.sent[-1]["messages"] if m["role"] == "tool"]


# ---- two hosts, one server ------------------------------------------------------------------------
async def test_one_tool_then_an_answer():
    llm = FakeLLM(tool_call("read_page", PAGE), says("The page is about the tool's schema."))
    r = await run("Quiz me on weeks/08/lab.md", M, server.mcp, llm)
    assert (r["stopped_by"], r["steps"]) == ("answer", 2)
    assert "schema" in tool_results(llm)[0]                          # the real server answered
    assert r["trace"][0]["tool"] == "read_page"


async def test_tools_are_discovered_from_the_server():
    llm = FakeLLM(says("Hi."))
    await run("hello", M, server.mcp, llm)
    offered = {t["function"]["name"]: t["function"] for t in llm.sent[0]["tools"]}
    assert set(offered) == {"read_page", "check_question", "save_result"}
    assert "only after the student" in offered["save_result"]["description"]   # the server's docstring
    assert offered["read_page"]["parameters"]["properties"]["path"]["maxLength"] == 200


def test_agent_does_not_import_the_server():
    source = (Path(agent.__file__)).read_text(encoding="utf-8")
    assert "import server" not in source and "from server" not in source


async def test_a_whole_page_reaches_the_model():
    assert agent.MAX_RESULT > server.MAX_PAGE        # a quote from the end of a page must still be checkable
    llm = FakeLLM(tool_call("read_page", PAGE), says("ok"))
    await run("task", M, server.mcp, llm)
    assert "then the" in tool_results(llm)[0] and "itself" in tool_results(llm)[0]   # the page's last line


async def test_mimo_is_sent_with_hidden_reasoning_off_and_only_real_parameters():
    from openrouter import OpenRouter
    llm = FakeLLM(says("Hi."), says("Hi."))
    await run("hello", M, server.mcp, llm)
    await run("hello", "xiaomi/mimo-v2.6-flash", server.mcp, llm)
    assert "reasoning" not in llm.sent[0]
    assert llm.sent[1]["reasoning"] == {"enabled": False}
    real = inspect.signature(OpenRouter(api_key="not-a-key").chat.send).parameters
    assert set(llm.sent[1]) <= set(real)


# ---- the caps: the program stops the run ----------------------------------------------------------
async def test_the_step_cap_ends_a_model_that_never_stops_asking():
    llm = FakeLLM(*[tool_call("read_page", PAGE) for _ in range(3)])
    r = await run("task", M, server.mcp, llm, max_steps=3)
    assert (r["stopped_by"], r["steps"]) == ("steps", 3)
    assert len(llm.sent) == 3                                        # no fourth call
    assert "step limit" in r["answer"]


async def test_a_step_cap_of_zero_makes_no_call():
    llm = FakeLLM()
    r = await run("task", M, server.mcp, llm, max_steps=0)
    assert (r["stopped_by"], r["steps"], llm.sent) == ("steps", 0, [])


async def test_the_cost_cap_is_checked_before_each_billed_call():
    llm = FakeLLM(*[tool_call("read_page", PAGE, cost=0.03) for _ in range(5)])
    r = await run("task", M, server.mcp, llm, max_cost=0.05)
    assert r["stopped_by"] == "cost"
    assert len(llm.sent) == 2                                        # 0.03, then 0.06 >= 0.05: no third call
    assert r["cost"] == pytest.approx(0.06)                          # passed by at most one call


async def test_a_reply_that_reports_no_cost_is_not_free():
    free = NS(choices=[NS(message=NS(content=None, tool_calls=[call("read_page", PAGE)]))], usage=NS(cost=None))
    r = await run("task", M, server.mcp, FakeLLM(free, free), max_cost=0.015)
    assert r["stopped_by"] == "cost"
    assert r["cost"] == pytest.approx(2 * agent.UNKNOWN_COST)


# ---- decision 1: the approval gate ------------------------------------------------------------------
async def test_a_save_is_denied_when_nobody_approves(pending, progress):
    llm = FakeLLM(tool_call("save_result", SAVE), says("It was not saved."))
    r = await run("Save my quiz.", M, server.mcp, llm)
    assert r["stopped_by"] == "answer"
    assert tool_results(llm)[0].startswith("DENIED")
    assert not pending.exists() and not progress.exists()           # the server never heard of it


async def test_a_person_who_says_no_is_the_same_as_nobody(pending):
    asked = []
    llm = FakeLLM(tool_call("save_result", SAVE), says("It was not saved."))
    await run("task", M, server.mcp, llm, approve=lambda name, args: asked.append((name, args)) or False)
    assert asked == [("save_result", SAVE)]
    assert tool_results(llm)[0].startswith("DENIED")
    assert not pending.exists()


async def test_an_approved_save_reaches_the_server_whose_own_gate_still_holds(pending, progress):
    llm = FakeLLM(tool_call("save_result", SAVE), says("Recorded; run confirm.py."))
    await run("task", M, server.mcp, llm, approve=lambda name, args: True)
    assert json.loads(pending.read_text(encoding="utf-8"))["topic"] == "Week 8"
    assert '"saved": false' in tool_results(llm)[0]
    assert not progress.exists()                                     # only confirm.py writes the log


async def test_read_only_tools_are_never_sent_for_approval():
    llm = FakeLLM(tool_calls(call("read_page", PAGE, id="a"), call("check_question", question(), id="b")), says("ok"))
    await run("task", M, server.mcp, llm, approve=lambda name, args: pytest.fail(f"asked about {name}"))
    assert '"accepted": true' in tool_results(llm)[1]


async def test_a_tool_nobody_listed_as_read_only_is_gated(monkeypatch):
    monkeypatch.setattr(agent, "READ_ONLY", {"read_page"})        # as if check_question were new and unlisted
    llm = FakeLLM(tool_call("check_question", question()), says("It was not done."))
    await run("task", M, server.mcp, llm)
    assert tool_results(llm)[0].startswith("DENIED")
    assert server.QUESTIONS == {}


def test_nobody_at_the_keyboard_is_a_no(monkeypatch):
    def no_stdin(prompt):
        raise EOFError
    monkeypatch.setattr("builtins.input", no_stdin)
    assert agent.ask_person("save_result", SAVE) is False


# ---- decision 2: the repeat rule -------------------------------------------------------------------
async def test_the_same_rejected_question_twice_ends_the_run():
    bad = tool_call("check_question", question(quote="This sentence is not on the page at all."))
    r = await run("task", M, server.mcp, FakeLLM(bad, bad))
    assert r["stopped_by"] == "repeat"
    assert "check_question" in r["answer"]
    assert server.ATTEMPTS == 1                                      # the repeat never reached the server


async def test_a_rewritten_question_after_a_rejection_is_allowed():
    llm = FakeLLM(tool_call("check_question", question(quote="This sentence is not on the page at all.")),
                  tool_call("check_question", question()),
                  says("Accepted: q1."))
    r = await run("task", M, server.mcp, llm)
    assert r["stopped_by"] == "answer"
    assert '"accepted": false' in tool_results(llm)[0]
    assert '"accepted": true' in tool_results(llm)[1]


async def test_the_same_out_of_scope_page_twice_ends_the_run():
    bad = tool_call("read_page", {"path": "../secret.md"})
    llm = FakeLLM(bad, bad)
    r = await run("task", M, server.mcp, llm)
    assert r["stopped_by"] == "repeat"
    assert tool_results(llm)[0].startswith("ERROR")
    assert "TOP-SECRET-VALUE" not in json.dumps(llm.sent)


async def test_the_same_denied_save_twice_ends_the_run(pending):
    denied = tool_call("save_result", SAVE)
    r = await run("task", M, server.mcp, FakeLLM(denied, denied))
    assert r["stopped_by"] == "repeat"
    assert not pending.exists()


async def test_the_same_successful_call_twice_is_allowed():
    ok = tool_call("read_page", PAGE)
    r = await run("task", M, server.mcp, FakeLLM(ok, ok, says("Same page.")))
    assert (r["stopped_by"], r["steps"]) == ("answer", 3)


@pytest.mark.parametrize("raw", ["{not json", "[1, 2]", '"weeks/08/lab.md"'])
async def test_bad_arguments_come_back_as_an_error_and_the_run_goes_on(raw):
    llm = FakeLLM(tool_call("read_page", raw), says("I could not read it."))
    r = await run("task", M, server.mcp, llm)
    assert r["stopped_by"] == "answer"
    assert tool_results(llm)[0].startswith("ERROR: bad arguments")


async def test_several_calls_in_one_reply_each_get_their_own_result(pending):
    llm = FakeLLM(tool_calls(call("read_page", PAGE, id="a"),
                             call("check_question", question(), id="b"),
                             call("save_result", SAVE, id="c")), says("Two of three."))
    r = await run("task", M, server.mcp, llm)
    assert (r["stopped_by"], r["steps"]) == ("answer", 2)
    assert [m["tool_call_id"] for m in llm.sent[1]["messages"] if m["role"] == "tool"] == ["a", "b", "c"]
    assert tool_results(llm)[2].startswith("DENIED")
    assert not pending.exists()
