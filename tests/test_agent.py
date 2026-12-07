"""No-key tests for agent.py: a scripted model on one side, our real server (in memory) on the other.

    python -m pytest tests/test_agent.py -v        # no key, no network

Each test scripts what the model "did" and asserts what the program did about it. Every way a run
can end (answer, steps, cost, repeat, error) and both of our decisions (the approval gate and the repeat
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
    assert set(offered) == {"course_info", "list_pages", "search_course", "read_page", "check_question",
                            "grade_answer", "read_progress", "save_result",   # the server's eight (updated on purpose)
                            "ask_student"}                                     # and the host's own (behavior 16)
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


async def test_the_same_rejected_question_with_its_keys_reordered_still_ends_the_run():
    q = question(quote="This sentence is not on the page at all.")
    first = tool_call("check_question", json.dumps(q))
    reordered = tool_call("check_question", json.dumps(dict(reversed(list(q.items())))))
    r = await run("task", M, server.mcp, FakeLLM(first, reordered))
    assert r["stopped_by"] == "repeat"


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


# ---- review fixes (PR #3, REVIEW.md pass): spec behaviors 15, 18 and Failure handling ---------------
async def test_an_unknown_tool_is_an_error_result_and_never_sent_for_approval():
    llm = FakeLLM(tool_call("delete_everything", {}), says("That tool does not exist."))
    await run("task", M, server.mcp, llm, approve=lambda name, args: pytest.fail("asked about an unknown tool"))
    assert tool_results(llm)[0].startswith("ERROR: unknown tool")


async def test_a_provider_error_ends_the_run_with_the_trace_and_cost_kept():
    class Boom(FakeLLM):
        def send(self, **kwargs):
            if len(self.sent) == 1:
                self.sent.append(kwargs)
                raise TimeoutError("read timed out")
            return super().send(**kwargs)
    llm = Boom(tool_call("read_page", PAGE, cost=0.002))
    r = await run("task", M, server.mcp, llm)
    assert r["stopped_by"] == "error"
    assert "TimeoutError" in r["answer"]
    assert r["cost"] == pytest.approx(0.002)
    assert r["trace"][0]["tool"] == "read_page" and "TimeoutError" in r["trace"][-1]["error"]


async def test_a_reply_with_no_choices_is_an_error_not_a_crash():
    empty = NS(choices=[], usage=NS(cost=0.0001))
    r = await run("task", M, server.mcp, FakeLLM(empty))
    assert r["stopped_by"] == "error"


async def test_an_empty_reply_counts_as_a_step_and_the_run_goes_on():
    llm = FakeLLM(says(""), says("Here is the quiz."))
    r = await run("task", M, server.mcp, llm)
    assert (r["stopped_by"], r["steps"]) == ("answer", 2)
    assert r["trace"][0]["empty"] == "the model returned nothing"


async def test_a_refusal_is_reported_as_the_models_refusal():
    refusal = NS(choices=[NS(message=NS(content=None, tool_calls=None, refusal="I can't help with that."))],
                 usage=NS(cost=0.0001))
    r = await run("task", M, server.mcp, FakeLLM(refusal))
    assert r["stopped_by"] == "answer"
    assert r["answer"].startswith("The model declined:")


async def test_the_answer_ends_with_the_ids_the_server_accepted():
    llm = FakeLLM(tool_call("check_question", question()), says("Here is q1 and q2 and q3."))
    r = await run("Quiz me", M, server.mcp, llm)
    assert r["answer"].endswith("Checked against the pages by the server: 1 question (q1).")


async def test_no_accepted_question_is_said_by_the_program():
    llm = FakeLLM(tool_call("read_page", PAGE), says("Here are five questions: ..."))
    r = await run("Quiz me", M, server.mcp, llm)
    assert r["answer"].endswith("Checked against the pages by the server: 0 questions.")


async def test_the_trace_records_seconds_and_full_arguments(capsys):
    long_args = {"path": "weeks/08/" + "x" * 150 + ".md"}
    llm = FakeLLM(tool_call("read_page", long_args), says("ok"))
    r = await run("task", M, server.mcp, llm)
    assert isinstance(r["trace"][0]["seconds"], float)
    assert json.dumps(long_args) in capsys.readouterr().err       # arguments are not cut in the printed trace


async def test_a_missing_key_stops_with_one_line_naming_it(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(SystemExit) as e:
        await run("task", M, server.mcp)
    assert "OPENROUTER_API_KEY" in str(e.value) and "\n" not in str(e.value)


async def test_only_so_many_calls_in_one_reply_are_run(monkeypatch):
    monkeypatch.setattr(agent, "MAX_CALLS", 2)
    llm = FakeLLM(tool_calls(*[call("read_page", PAGE, id=f"c{i}") for i in range(3)]), says("ok"))
    await run("task", M, server.mcp, llm)
    results = tool_results(llm)
    assert len(results) == 3 and not results[1].startswith("NOT RUN") and results[2].startswith("NOT RUN")


async def test_a_long_tool_result_is_cut_short(monkeypatch):
    monkeypatch.setattr(agent, "MAX_RESULT", 100)
    llm = FakeLLM(tool_call("read_page", PAGE), says("ok"))
    await run("task", M, server.mcp, llm)
    assert tool_results(llm)[0].endswith("[truncated]") and len(tool_results(llm)[0]) < 130


def test_the_server_is_started_without_the_api_key(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test-not-real")
    target = agent.server_target(None)
    assert target.args == ["server.py"] and Path(target.cwd) == Path(agent.__file__).resolve().parent
    assert "OPENROUTER_API_KEY" not in target.env
    assert agent.server_target("http://localhost:8000/mcp") == "http://localhost:8000/mcp"


def test_the_console_prints_a_models_emoji_on_windows():
    import io
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="cp1252")              # what the Windows console used in run 4
    agent.utf8_console([stream])
    stream.write("All accepted ✅\n")
    stream.flush()
    assert "✅".encode("utf-8") in raw.getvalue()


# ---- third review pass (PR #3) ----------------------------------------------------------------------
async def test_the_repeated_call_is_in_the_trace():
    bad = tool_call("read_page", {"path": "../secret.md"})
    r = await run("task", M, server.mcp, FakeLLM(bad, bad))
    assert r["stopped_by"] == "repeat"
    assert len(r["trace"]) == 2 and r["trace"][-1]["result"].startswith("REPEAT")


async def test_the_error_trace_entry_keeps_the_cost_so_far():
    class Boom(FakeLLM):
        def send(self, **kwargs):
            if len(self.sent) == 1:
                raise TimeoutError("x")
            return super().send(**kwargs)
    r = await run("task", M, server.mcp, Boom(tool_call("read_page", PAGE, cost=0.002)))
    assert r["trace"][-1]["cost"] == pytest.approx(0.002)


@pytest.mark.parametrize("message", [None, NS(content="hi")])     # no message; a message with no tool_calls field
async def test_a_reply_with_a_broken_message_is_an_error_not_a_crash(message):
    reply = NS(choices=[NS(message=message)], usage=NS(cost=0.0001))
    r = await run("task", M, server.mcp, FakeLLM(reply, says("unused")))
    if message is None:
        assert r["stopped_by"] == "error"
    else:                                       # no tool_calls field: read as a reply with no tool call
        assert r["stopped_by"] == "answer" and r["answer"].startswith("hi")


# ---- ask_student: the program shows the question and grades the student's letter (behavior 16) ---
Q = question()
ASK = {"question_id": "q1"}


class Student:
    """A scripted student: answers from a list and keeps what it was shown."""
    def __init__(self, *letters):
        self.letters, self.shown = list(letters), []

    def __call__(self, text):
        self.shown.append(text)
        return self.letters.pop(0)


async def test_ask_student_shows_the_accepted_question_without_the_key_and_grades_the_letter():
    student = Student("A")
    llm = FakeLLM(tool_call("check_question", Q), tool_call("ask_student", ASK), says("Well done."))
    r = await run("Quiz me", M, server.mcp, llm, student=student)
    shown = student.shown[0]
    assert Q["stem"] in shown and all(Q["options"][k] in shown for k in "ABCD")
    assert Q["quote"] not in shown and "answer" not in shown.lower()           # no key, no quote
    graded = json.loads(tool_results(llm)[-1])
    assert graded["correct"] is True and graded["correct_letter"] == "A"       # the server graded it
    assert server.QUESTIONS["q1"]["graded"] is True


async def test_the_answer_ends_with_the_score_counted_in_code():
    llm = FakeLLM(tool_call("check_question", Q), tool_call("ask_student", ASK),
                  says("You got it wrong, but I'll say 1 of 1 anyway."))
    r = await run("Quiz me", M, server.mcp, llm, student=Student("C"))
    assert r["answer"].endswith("Graded by the server: 0 of 1 correct.")


async def test_ask_student_with_an_id_the_server_never_accepted_is_an_error():
    student = Student("A")
    llm = FakeLLM(tool_call("ask_student", {"question_id": "q9"}), says("Sorry."))
    await run("Quiz me", M, server.mcp, llm, student=student)
    assert tool_results(llm)[0].startswith("ERROR") and "q9" in tool_results(llm)[0]
    assert student.shown == []                                                  # nobody was asked


async def test_ask_student_with_nobody_at_the_keyboard_is_an_error():
    llm = FakeLLM(tool_call("check_question", Q), tool_call("ask_student", ASK), says("No student."))
    await run("Quiz me", M, server.mcp, llm)                                    # student=None
    assert tool_results(llm)[-1] == "ERROR: no student to answer; stop asking questions."
    assert "graded" not in server.QUESTIONS["q1"] or server.QUESTIONS["q1"]["graded"] is False


async def test_a_student_answer_that_is_not_a_to_d_is_not_graded():
    llm = FakeLLM(tool_call("check_question", Q), tool_call("ask_student", ASK), says("Hm."))
    student = Student("Z", "Q", "X")
    await run("Quiz me", M, server.mcp, llm, student=student)
    assert len(student.shown) == 3                                             # asked again, three times in all
    assert tool_results(llm)[-1].startswith("ERROR")
    assert server.QUESTIONS["q1"].get("graded") is not True


async def test_a_student_who_mistypes_is_asked_again_and_graded():
    llm = FakeLLM(tool_call("check_question", Q), tool_call("ask_student", ASK), says("Good."))
    await run("Quiz me", M, server.mcp, llm, student=Student("Z", "a"))
    assert json.loads(tool_results(llm)[-1])["correct"] is True


async def test_ask_student_needs_no_approval():
    asked = []
    llm = FakeLLM(tool_call("check_question", Q), tool_call("ask_student", ASK), says("Done."))
    await run("Quiz me", M, server.mcp, llm, student=Student("A"),
              approve=lambda name, args: asked.append(name) or False)
    assert asked == [] and json.loads(tool_results(llm)[-1])["correct"] is True


async def test_a_model_cannot_grade_a_question_itself():
    llm = FakeLLM(tool_call("check_question", Q), tool_call("grade_answer", {"question_id": "q1", "letter": "A"}),
                  says("Graded."))
    await run("Quiz me", M, server.mcp, llm, student=Student("A"), approve=lambda n, a: True)
    assert tool_results(llm)[-1] == "ERROR: in this host, answers are graded through ask_student"
    assert server.QUESTIONS["q1"].get("graded") is not True                    # still there for the student


async def test_the_same_question_asked_twice_is_graded_once():
    llm = FakeLLM(tool_call("check_question", Q), tool_call("ask_student", ASK),
                  tool_call("ask_student", ASK, cost=0.0001), says("Done."))
    student = Student("A")
    r = await run("Quiz me", M, server.mcp, llm, student=student)
    assert tool_results(llm)[-1].startswith("ERROR") and "already graded" in tool_results(llm)[-1]
    assert len(student.shown) == 1                                             # not shown a second time
    assert r["answer"].endswith("Graded by the server: 1 of 1 correct.")


# ---- review of server/last-tools: lookups need no approval ----------------------------------------
@pytest.mark.parametrize("name, args", [("course_info", {}), ("list_pages", {"week": 8}),
                                        ("search_course", {"query": "schema"}), ("read_progress", {})])
async def test_tools_that_only_read_run_without_a_person(name, args):
    asked = []
    llm = FakeLLM(tool_call(name, args), says("Done."))
    await run("Look something up", M, server.mcp, llm, approve=lambda n, a: asked.append(n) or False)
    assert asked == [] and not tool_results(llm)[0].startswith(("DENIED", "ERROR"))


def test_the_system_prompt_names_the_lookup_tools():
    assert "list_pages" in agent.SYSTEM and "search_course" in agent.SYSTEM


# ---- the deployed server: the token goes with every request (intent/deployment.md) ---------------
def test_a_url_with_no_token_is_passed_as_it_is(monkeypatch):
    monkeypatch.delenv("MCP_TOKEN", raising=False)
    assert agent.server_target("https://course.example/mcp") == "https://course.example/mcp"


def test_a_url_with_a_token_gets_a_transport_that_sends_it(monkeypatch):
    monkeypatch.setenv("MCP_TOKEN", "t0ken")
    target = agent.server_target("https://course.example/mcp")
    assert not isinstance(target, str)                       # a transport carrying the header, not the bare URL
    assert agent.bearer_headers() == {"Authorization": "Bearer t0ken"}


# ---- second review of server/last-tools: the keyboard path uses the same three tries --------------
async def test_a_student_at_the_keyboard_gets_three_tries_then_the_question_is_left_ungraded(monkeypatch, capsys):
    answers = iter(["x", "maybe", "7"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    llm = FakeLLM(tool_call("check_question", Q), tool_call("ask_student", ASK), says("Ok."))
    await run("Quiz me", M, server.mcp, llm, student=agent.keyboard_student)
    assert tool_results(llm)[-1].startswith("ERROR") and "3 tries" in tool_results(llm)[-1]
    assert server.QUESTIONS["q1"].get("graded") is not True
    assert capsys.readouterr().out.count(Q["stem"]) == 3                      # shown before each try


# ---- the Railway run of December 6: the model wrote "You picked A" when the student picked B and C --
async def test_the_model_is_told_which_letter_the_student_chose():
    llm = FakeLLM(tool_call("check_question", Q), tool_call("ask_student", ASK), says("Ok."))
    await run("Quiz me", M, server.mcp, llm, student=Student("c"))
    graded = json.loads(tool_results(llm)[-1])
    assert graded["student_letter"] == "C"                                     # the letter the server graded
    assert graded["correct"] is False and graded["correct_letter"] == "A"


async def test_a_grade_that_is_not_json_does_not_crash_the_run():
    """Review of PR #10: ask_student parses the grade to add the letter; a reply it cannot parse is passed on."""
    class FakeMCP:
        async def call_tool(self, name, args):
            return NS(content=[NS(text="not json")], is_error=False)

    text = await agent.ask_student(FakeMCP(), Student("B"), ASK, {"q1": Q}, set())
    assert "not json" in text and '"student_letter": "B"' in text
