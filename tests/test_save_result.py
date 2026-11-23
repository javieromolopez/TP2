"""save_result: the one tool with a side effect. It records a pending request and saves nothing
(spec 11, 17). A person finishes the save with confirm.py."""
import json
import socket

import pytest

from conftest import call, listed, text
from test_check_question import question

pytestmark = pytest.mark.anyio


def result_args(**changes):
    args = {"topic": "Week 8", "score": 4, "total": 5, "missed": []}
    args.update(changes)
    return args


async def test_listed_with_the_spec_schema():
    tools = await listed()
    assert "save_result" in tools
    props = tools["save_result"].input_schema["properties"]
    assert (props["score"]["minimum"], props["score"]["maximum"]) == (0, 8)
    assert (props["total"]["minimum"], props["total"]["maximum"]) == (1, 8)
    assert (props["topic"]["minLength"], props["topic"]["maxLength"]) == (1, 100)
    assert props["missed"]["type"] == "array" and props["missed"]["items"]["type"] == "string"
    assert "only after the student" in tools["save_result"].description


async def test_records_a_pending_request_and_nothing_leaves_the_machine(pending, progress, monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("save_result tried to open a network connection")
    monkeypatch.setattr(socket.socket, "connect", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)

    await call("check_question", question())                       # q1, so it can be listed as missed
    result = await call("save_result", result_args(missed=["q1"]))

    assert not result.is_error
    assert result.structured_content["saved"] is False
    assert result.structured_content["pending"] is True
    assert "confirm.py" in result.structured_content["note"]
    record = json.loads(pending.read_text(encoding="utf-8"))
    assert (record["topic"], record["score"], record["total"], record["missed"]) == ("Week 8", 4, 5, ["q1"])
    assert record["id"] == result.structured_content["pending_id"]
    assert not progress.exists()                                    # the log changes only on confirm


async def test_wrong_type_is_an_error_result_and_writes_nothing(pending):
    result = await call("save_result", result_args(score="five"))
    assert result.is_error and not pending.exists()


@pytest.mark.parametrize("changes", [{"total": 9}, {"score": -1}, {"topic": ""}])
async def test_values_outside_the_limits_are_error_results(changes, pending):
    result = await call("save_result", result_args(**changes))
    assert result.is_error and not pending.exists()


async def test_score_above_total_is_an_error_result(pending):
    result = await call("save_result", result_args(score=5, total=3))
    assert result.is_error and "score" in text(result) and not pending.exists()


async def test_a_missed_question_the_server_never_accepted_is_a_normal_result(pending):
    result = await call("save_result", result_args(missed=["q7"]))
    assert not result.is_error
    assert result.structured_content["pending"] is False
    assert result.structured_content["unknown_ids"] == ["q7"]
    assert not pending.exists()


async def test_pending_file_not_writable_is_an_error_result(monkeypatch, tmp_path):
    folder = tmp_path / "a-folder-not-a-file"
    folder.mkdir()
    monkeypatch.setenv("STUDY_PENDING", str(folder))
    result = await call("save_result", result_args())
    assert result.is_error and "could not record" in text(result)


async def test_confirm_moves_a_request_only_on_yes(pending, progress):
    import confirm                                                  # what a person runs; never the server
    await call("save_result", result_args(topic="Week 7"))
    await call("save_result", result_args(topic="Week 8"))
    answers = iter(["n", "y"])
    confirm.main(ask=lambda prompt: next(answers), out=lambda *a: None)
    saved = [json.loads(line) for line in progress.read_text(encoding="utf-8").splitlines()]
    assert [s["topic"] for s in saved] == ["Week 8"]
    assert pending.read_text(encoding="utf-8") == ""                 # both requests were answered
