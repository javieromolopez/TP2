"""Our loop against the deployable app over real HTTP on 127.0.0.1 (review of deploy/railway): the
token really goes with every request, and a 401 is told apart from other failures. No key; the
only network is this machine's loopback.
"""
import asyncio
import os
import socket
import sys
import threading
import time

import pytest
from mcp import Client, MCPError

import agent


@pytest.fixture(scope="module")
def url(tmp_path_factory):
    course = tmp_path_factory.mktemp("course")
    (course / "weeks" / "08").mkdir(parents=True)
    (course / "weeks" / "08" / "lab.md").write_text("# Lab\n\nText.\n", encoding="utf-8")
    saved = {k: os.environ.get(k) for k in ("MCP_TOKEN", "COURSE_REPO")}
    os.environ.update(MCP_TOKEN="right-token", COURSE_REPO=str(course))      # so importing app downloads nothing
    sys.modules.pop("app", None)
    import app
    import uvicorn
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app.app, host="127.0.0.1", port=port, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}/mcp"
    server.should_exit = True
    sys.modules.pop("app", None)
    for k, v in saved.items():
        os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def list_tools(url):
    async def go():
        async with Client(agent.server_target(url)) as client:
            return [t.name for t in (await client.list_tools()).tools]
    return asyncio.run(go())


def test_with_the_right_token_the_loop_sees_the_tools(url, monkeypatch):
    monkeypatch.setenv("MCP_TOKEN", "right-token")
    assert len(list_tools(url)) == 8


def test_with_a_wrong_token_the_server_refuses_and_the_loop_can_tell_why(url, monkeypatch):
    monkeypatch.setenv("MCP_TOKEN", "wrong-token")
    with pytest.raises(BaseException) as e:
        list_tools(url)
    assert agent.refused(e.value)                       # what came back was a protocol error...
    assert agent.token_refused(url) is True             # ...and asking again directly gets a 401


def test_the_right_token_is_not_reported_as_refused(url, monkeypatch):
    monkeypatch.setenv("MCP_TOKEN", "right-token")
    assert agent.token_refused(url) is False


def test_an_error_that_is_not_from_the_server_is_not_a_refusal():
    assert not agent.refused(ExceptionGroup("x", [ValueError("a bug in our code")]))
    assert agent.refused(ExceptionGroup("x", [ExceptionGroup("y", [MCPError(-1, "error response")])]))
