"""The course server as a web service (spec: Deployed server; intent/deployment.md).

    MCP_TOKEN=... python app.py      # listens on $PORT if the host sets it, otherwise 8000

server.py does not change. What differs from `python server.py`:
  1. The host chooses the port and the address is public: listen on 0.0.0.0 and $PORT.
  2. Anyone who finds the URL can call it, so every request must carry `Authorization: Bearer
     <MCP_TOKEN>`. Without MCP_TOKEN this file refuses to start: an open server is not a default.
  3. The transport is stateless: nothing about a connection is kept between requests. (The accepted
     questions are kept by the process, so the host must run one process that stays up: Railway.)
  4. The host has no clone of the course, so the public course repository is downloaded at the pin
     into a temporary folder when the app starts. No course page is in our repository.

What it does not do: a save requested here stays pending on the host's disk, which is replaced on
every deploy, and nobody can run confirm.py there. The gate holds; saves are a local feature.
"""
import hmac
import logging
import os
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

import server

log = logging.getLogger("course.app")
logging.basicConfig(level=logging.INFO, stream=sys.stderr)   # before prepare_course() runs at import
REPO = "kousen/ai-integration-course"

TOKEN = os.environ.get("MCP_TOKEN", "")
if not TOKEN:
    raise SystemExit("MCP_TOKEN is not set: the deployed server refuses to start without a bearer token.")


def open_url(url: str):
    """GitHub's archive, with a timeout: a stalled download must fail, so the host restarts it."""
    return urllib.request.urlopen(url, timeout=60)


def fetch_course(commit: str, dest: Path, opener=open_url) -> Path:
    """Download the course repository at `commit` as GitHub's archive and unpack it under `dest`.
    The archive has no .git folder, so the commit it holds (the top folder's name) is written to
    .git/HEAD, which is what server.current_commit reads: course_info then reports the pin honestly."""
    url = f"https://github.com/{REPO}/archive/{commit}.tar.gz"
    dest.mkdir(parents=True, exist_ok=True)
    with opener(url) as response, tarfile.open(fileobj=response, mode="r|gz") as tar:
        tar.extractall(dest, filter="data")              # "data" refuses absolute paths, .. and links out
    top = next((p for p in dest.iterdir() if p.is_dir() and p.name.startswith("ai-integration-course-")), None)
    if top is None:
        raise RuntimeError(f"{url} did not hold an ai-integration-course-<commit> folder")
    (top / ".git").mkdir(exist_ok=True)
    (top / ".git" / "HEAD").write_text(top.name.removeprefix("ai-integration-course-") + "\n", encoding="utf-8")
    log.info("course pages from %s at %s", REPO, top.name)
    return top


def prepare_course(opener=open_url) -> Path:
    """The clone if there is one (COURSE_REPO, or the sibling folder); otherwise the archive at the pin."""
    root = server.course_root()
    if root is not None:
        return root
    commit = os.environ.get("COURSE_COMMIT") or server.PINNED
    root = fetch_course(commit, Path(tempfile.mkdtemp(prefix="course-")), opener)
    os.environ["COURSE_REPO"] = str(root)
    return root


class BearerToken:
    """Refuse any request whose Authorization header is not `Bearer <MCP_TOKEN>`."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            sent = dict(scope["headers"]).get(b"authorization", b"")
            if not hmac.compare_digest(sent, b"Bearer " + TOKEN.encode()):   # constant time: no hint how close
                await send({"type": "http.response.start", "status": 401,
                            "headers": [(b"content-type", b"text/plain"), (b"www-authenticate", b"Bearer")]})
                await send({"type": "http.response.body", "body": b"missing or wrong bearer token\n"})
                return
        await self.app(scope, receive, send)


# At import, not under __main__: `uvicorn app:app` imports this module and never runs __main__.
COURSE = prepare_course()

# host="0.0.0.0": with the default, 127.0.0.1, the SDK rejects requests addressed to a public hostname.
app = server.mcp.streamable_http_app(stateless_http=True, json_response=True, host="0.0.0.0")
app.add_middleware(BearerToken)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
