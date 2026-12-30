"""Public mode: every browser gets its own private space.

The browser keeps a long random code and sends it with every request in the X-Visitor header.
A cookie would be simpler, but some hosts (Streamlit) remove cookies they do not know.

On your own computer (PUBLIC is off) none of this is used, and all papers are in data/.
"""

import asyncio
import json
import os
import re
import secrets
import shutil
import time
from contextvars import ContextVar

from fastapi.responses import JSONResponse

from backend import config

KEEP_SECONDS = 3 * 3600         # a space is deleted after this time without use
MAX_VISITORS = 150
SAMPLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample")

_visitor: ContextVar[str] = ContextVar("visitor", default="")
_groq_key: ContextVar[str] = ContextVar("groq_key", default="")
_locks: dict[str, asyncio.Lock] = {}


def visitor_id() -> str:
    return _visitor.get()


def groq_key() -> str:
    """The key this visitor entered. It is only in memory, never in a file or a log."""
    return _groq_key.get()


def _root() -> str:
    return os.path.join(os.path.dirname(config.DATABASE_PATH), "visitors")


def _folder() -> str:
    if not visitor_id():
        raise RuntimeError("There is no visitor")       # never fall back to a shared space
    return os.path.join(_root(), visitor_id())


def database_path() -> str:
    return os.path.join(_folder(), "cognify.db") if config.PUBLIC else config.DATABASE_PATH


def uploads_path() -> str:
    return os.path.join(_folder(), "uploads") if config.PUBLIC else config.UPLOADS_PATH


def clean_up():
    """Delete spaces that nobody uses any more."""
    if not os.path.isdir(_root()):
        return
    spaces = sorted(((os.path.getmtime(e.path), e.name) for e in os.scandir(_root()) if e.is_dir()))
    now = time.time()
    for i, (used, name) in enumerate(spaces):
        too_many = len(spaces) - i >= MAX_VISITORS and now - used > 600
        if now - used > KEEP_SECONDS or too_many:
            shutil.rmtree(os.path.join(_root(), name), ignore_errors=True)
            _locks.pop(name, None)


async def _open_space():
    """Make the visitor's space with the sample paper, if it is not there yet."""
    from backend.database import db
    folder = _folder()
    async with _locks.setdefault(visitor_id(), asyncio.Lock()):
        if not os.path.exists(os.path.join(folder, "ready")):
            shutil.rmtree(folder, ignore_errors=True)
            await db.init_db()
            await _add_sample(db)
            with open(os.path.join(folder, "ready"), "w"):
                pass
        os.utime(folder)


async def _add_sample(db):
    path = os.path.join(SAMPLE, "sample.json")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        sample = json.load(f)
    paper_id = await db.save_paper(sample["title"], sample["authors"], sample["raw_text"], "sample.pdf", sample["page_count"])
    await db.update_paper_analysis(paper_id, json.dumps(sample["analysis"]))
    await db.save_quiz(paper_id, json.dumps(sample["quiz"]))
    for talk in sample["chat"]:
        await db.save_chat(paper_id, talk["question"], talk["answer"], talk["sources"])
    os.makedirs(uploads_path(), exist_ok=True)
    shutil.copyfile(os.path.join(SAMPLE, "sample.pdf"), os.path.join(uploads_path(), f"{paper_id}.pdf"))


def _path_of(scope) -> str:
    """The path inside Cognify, also when it runs under a longer address."""
    if scope["type"] != "http":
        return ""
    root, path = scope.get("root_path", ""), scope["path"]
    return path[len(root):] if root and path.startswith(root) else path


class Visitors:
    """Finds out which visitor a request belongs to, before anything else happens."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        path = _path_of(scope)
        if not config.PUBLIC or not path.startswith("/api/") or path == "/api/health":
            await self.app(scope, receive, send)
            return

        headers = dict(scope["headers"])
        visitor = headers.get(b"x-visitor", b"").decode("latin-1")
        new = not re.fullmatch(r"[0-9a-f]{32}", visitor)
        if new and path != "/api/session":
            await self._refuse("Reload the page to start.")(scope, receive, send)
            return
        limit = config.MAX_FILE_SIZE_BYTES + 100_000
        size = headers.get(b"content-length", b"0")
        if not size.isdigit() or int(size) > limit:
            await self._refuse(f"The file is larger than {config.MAX_FILE_SIZE_MB} MB.")(scope, receive, send)
            return
        received = 0

        async def receive_within_limit():
            """The size in the header can be missing or wrong, so count what really arrives."""
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            return {"type": "http.disconnect"} if received > limit else message

        if new:
            visitor = secrets.token_hex(16)
        if not os.path.exists(os.path.join(_root(), visitor, "ready")):
            await asyncio.to_thread(clean_up)
            if os.path.isdir(_root()) and len(os.listdir(_root())) >= MAX_VISITORS:
                await self._refuse("Too many people are using Cognify now. Try again in a few minutes.")(scope, receive, send)
                return

        key = headers.get(b"x-groq-key", b"").decode("latin-1").strip()
        tokens = (_visitor.set(visitor), _groq_key.set(key if re.fullmatch(r"[A-Za-z0-9_\-]{20,200}", key) else ""))

        try:
            await _open_space()
            await self.app(scope, receive_within_limit, send)
        finally:
            _visitor.reset(tokens[0])
            _groq_key.reset(tokens[1])

    @staticmethod
    def _refuse(text: str):
        return JSONResponse(status_code=400, content={"detail": text})      # some hosts hide the text of other codes
