"""The deployable app (spec: Deployed server; intent/deployment.md): the token gate, the tools behind
it, and fetching the course pages on a host that has no clone. No key, no network.
"""
import io
import json
import os
import sys
import tarfile

import pytest
from starlette.testclient import TestClient

LIST = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
ACCEPT = {"accept": "application/json, text/event-stream"}
TOKEN = "test-token"


def load_app(monkeypatch, token=TOKEN):
    if token is None:
        monkeypatch.delenv("MCP_TOKEN", raising=False)
    else:
        monkeypatch.setenv("MCP_TOKEN", token)
    sys.modules.pop("app", None)
    import app
    return app


@pytest.fixture
def web(monkeypatch):
    app = load_app(monkeypatch)
    with TestClient(app.app) as client:        # the `with` runs startup and shutdown, as a real server does
        yield client
    sys.modules.pop("app", None)


def post(web, body=LIST, token=TOKEN, **headers):
    auth = {"authorization": f"Bearer {token}"} if token else {}
    return web.post("/mcp", json=body, headers={**ACCEPT, **auth, **headers})


# ---- the token gate -------------------------------------------------------------------------------
def test_no_token_is_refused(web):
    r = post(web, token=None)
    assert r.status_code == 401 and "bearer" in r.text


def test_a_wrong_token_is_refused(web):
    assert post(web, token="test-toke").status_code == 401


def test_the_right_token_lists_the_eight_tools(web):
    r = post(web)
    assert r.status_code == 200
    assert len(r.json()["result"]["tools"]) == 8


def test_a_tool_runs_behind_the_gate_on_the_fixture_course(web):
    call = {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
            "params": {"name": "read_page", "arguments": {"path": "weeks/08/lab.md"}}}
    r = post(web, body=call)
    page = json.loads(r.json()["result"]["content"][0]["text"])
    assert page["found"] is True and "schema" in page["text"]


def test_a_public_hostname_is_accepted(web):
    assert post(web, host="course.up.railway.app").status_code == 200


def test_it_will_not_start_without_a_token(monkeypatch):
    with pytest.raises(SystemExit, match="MCP_TOKEN"):
        load_app(monkeypatch, token=None)
    sys.modules.pop("app", None)


def test_an_empty_token_is_no_token(monkeypatch):
    with pytest.raises(SystemExit, match="MCP_TOKEN"):
        load_app(monkeypatch, token="")
    sys.modules.pop("app", None)


# ---- the course pages on a host with no clone -----------------------------------------------------
FULL = "8f67c708f42260a94170b7f3f705ba3b4d680d50"


def archive(files):
    """A GitHub-style archive: everything under one top folder named for the commit."""
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as tar:
        for name, text in files.items():
            raw = text.encode()
            info = tarfile.TarInfo(f"ai-integration-course-{FULL}/{name}")
            info.size = len(raw)
            tar.addfile(info, io.BytesIO(raw))
    data.seek(0)
    return data


def test_fetch_course_unpacks_the_pages_and_records_the_commit(monkeypatch, tmp_path):
    app = load_app(monkeypatch)
    urls = []
    root = app.fetch_course("8f67c70", tmp_path,
                            opener=lambda url: urls.append(url) or archive({"weeks/08/lab.md": "# Lab\n"}))
    assert urls == ["https://github.com/kousen/ai-integration-course/archive/8f67c70.tar.gz"]
    assert (root / "weeks" / "08" / "lab.md").read_text() == "# Lab\n"
    assert (root / ".git" / "HEAD").read_text().strip() == FULL       # so course_info reports the pin
    sys.modules.pop("app", None)


def test_fetch_course_refuses_a_path_that_escapes(monkeypatch, tmp_path):
    app = load_app(monkeypatch)
    bad = io.BytesIO()
    with tarfile.open(fileobj=bad, mode="w:gz") as tar:
        info = tarfile.TarInfo("../escaped.md")
        info.size = 1
        tar.addfile(info, io.BytesIO(b"x"))
    bad.seek(0)
    with pytest.raises(tarfile.FilterError):
        app.fetch_course("8f67c70", tmp_path / "dest", opener=lambda url: bad)
    assert not (tmp_path / "escaped.md").exists()
    sys.modules.pop("app", None)


def test_a_host_with_a_clone_downloads_nothing(monkeypatch, course):
    app = load_app(monkeypatch)
    assert app.prepare_course(opener=lambda url: pytest.fail("downloaded with a clone present")) == course
    sys.modules.pop("app", None)



# ---- review of deploy/railway ---------------------------------------------------------------------
def test_a_host_with_no_clone_downloads_the_pin_and_points_the_server_at_it(monkeypatch, tmp_path):
    app = load_app(monkeypatch)
    monkeypatch.setenv("COURSE_REPO", str(tmp_path / "no-clone-here"))
    monkeypatch.delenv("COURSE_COMMIT", raising=False)
    urls = []
    root = app.prepare_course(opener=lambda url: urls.append(url) or archive({"syllabus.md": "# S\n"}))
    assert urls == [f"https://github.com/kousen/ai-integration-course/archive/{app.server.PINNED}.tar.gz"]
    assert os.environ["COURSE_REPO"] == str(root) and (root / "syllabus.md").exists()
    sys.modules.pop("app", None)


def test_an_archive_without_the_course_folder_is_a_clear_error(monkeypatch, tmp_path):
    app = load_app(monkeypatch)
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as tar:
        info = tarfile.TarInfo("something-else/README.md")
        info.size = 1
        tar.addfile(info, io.BytesIO(b"x"))
    data.seek(0)
    with pytest.raises(RuntimeError, match="archive/8f67c70.tar.gz"):
        app.fetch_course("8f67c70", tmp_path, opener=lambda url: data)
    sys.modules.pop("app", None)


def test_the_course_is_prepared_when_the_app_is_imported(monkeypatch, course):
    """uvicorn app:app imports the module and never runs __main__, so preparing must happen at import."""
    app = load_app(monkeypatch)
    assert app.COURSE == course
    sys.modules.pop("app", None)


def test_the_download_has_a_timeout(monkeypatch):
    app = load_app(monkeypatch)
    seen = {}
    monkeypatch.setattr(app.urllib.request, "urlopen", lambda url, timeout=None: seen.update(timeout=timeout))
    app.open_url("https://example.invalid/x")
    assert seen["timeout"] == 60
    sys.modules.pop("app", None)
