"""Tests the public website: private spaces, own keys and limits. Uses a pretend Groq.

Run from the project folder: python tests/test_public.py
"""
import io
import json
import logging
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

os.environ.update(PUBLIC="1", GROQ_API_KEY="website-key-000000000000", FREE_REQUESTS_PER_VISITOR="2", FREE_REQUESTS_PER_DAY="5")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from backend import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="cognify_public_"))
config.DATABASE_PATH = str(TMP / "cognify.db")
config.UPLOADS_PATH = str(TMP / "uploads")

from fake_groq import pretend_chat  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend import jobs, visitors  # noqa: E402
from backend.main import app  # noqa: E402
from backend.services import groq_client as groq  # noqa: E402

TEXT = "\n\n".join(f"The secret plan number {i} says that the leaf was measured {i} times by two experts." for i in range(1, 40))
KEY_A, KEY_B = "gsk_visitorAAAAAAAAAAAAAAAA", "gsk_visitorBBBBBBBBBBBBBBBB"
used: list[str] = []


def pretend_client(key):
    """A pretend Groq that writes down whose key was used."""
    class Completions:
        @staticmethod
        async def create(messages, **_):
            used.append(key)
            text = await pretend_chat(messages)
            message = type("M", (), {"content": text})
            return type("R", (), {"usage": None, "choices": [type("C", (), {"message": message})]})
    return type("G", (), {"chat": type("Chat", (), {"completions": Completions})})


real_init = groq.GroqClient.__init__


def init(self, key=config.GROQ_API_KEY):
    real_init(self, key)
    self.client, self.pacer = pretend_client(key), groq.Pacer(10**9, 10**6)


groq.GroqClient.__init__ = init
groq.groq_client.__init__()


def visitor() -> TestClient:
    c = TestClient(app)
    session = c.get("/api/session").json()
    assert session["public"] is True
    c.headers["X-Visitor"] = session["visitor"]
    return c


def add(c, key=None) -> int:
    return c.post("/api/papers/paste", json={"text": TEXT, "title": "My secret paper"}, headers={"X-Groq-Key": key} if key else {}).json()["id"]


def finish(c, paper: int) -> dict:
    for _ in range(200):
        p = c.get(f"/api/analysis/{paper}/progress").json()
        if p["state"] != "running":
            return p
        time.sleep(0.05)
    raise AssertionError("reading did not finish")


def test_visitors_cannot_see_each_other():
    with TestClient(app):           # keeps background reading alive
        a, b = visitor(), visitor()
        assert a.headers["X-Visitor"] != b.headers["X-Visitor"]
        with a, b:
            paper = add(a, KEY_A)
            a.post(f"/api/analysis/{paper}/analyze", headers={"X-Groq-Key": KEY_A})
            assert finish(a, paper)["state"] == "done"
            a.post(f"/api/chat/{paper}", json={"message": "What is secret?"}, headers={"X-Groq-Key": KEY_A})
            a.post("/api/chat/all", json={"message": "What is secret?"}, headers={"X-Groq-Key": KEY_A})
            mark = {"x": 0.1, "y": 0.5, "w": 0.4, "h": 0.02}
            a.post(f"/api/study/{paper}/highlights", json={"page": 1, "quote": "secret", "marks": [mark]})

            assert "secret" not in b.get("/api/papers/").text
            for path in (f"papers/{paper}", f"papers/{paper}/layout", f"papers/{paper}/pages/1.png", f"papers/{paper}/notes.md",
                         f"analysis/{paper}/progress", f"study/{paper}/quiz"):
                assert b.get(f"/api/{path}").status_code == 404, path
            assert b.get(f"/api/chat/{paper}/history").json() == [] and b.get("/api/chat/all/history").json() == []
            assert b.get(f"/api/study/{paper}/highlights").json() == []
            assert b.delete(f"/api/papers/{paper}").status_code == 404
            b.delete("/api/chat/all")
            assert len(a.get("/api/chat/all/history").json()) == 2 and a.get(f"/api/papers/{paper}").status_code == 200
            # both have a paper with the same number, and still get their own
            mine = b.post("/api/papers/paste", json={"text": TEXT.replace("secret", "public"), "title": "Paper of B"}).json()["id"]
            assert mine == paper and b.get(f"/api/papers/{paper}").json()["title"] == "Paper of B"
            assert a.get(f"/api/papers/{paper}").json()["title"] == "My secret paper"
            assert not b.get(f"/api/papers/{mine}").json()["analysis"]


def test_a_bad_or_missing_code_gets_nothing():
    c = TestClient(app)
    assert c.get("/api/papers/").status_code == 400 and c.post("/api/papers/paste", json={"text": TEXT}).status_code == 400
    for bad in ("../../data", "..", "A" * 32, "0" * 31, "x"):
        assert c.get("/api/papers/", headers={"X-Visitor": bad}).status_code == 400, bad
        assert c.get("/api/session", headers={"X-Visitor": bad}).json()["visitor"] != bad
    assert not (TMP / "cognify.db").exists(), "the shared database must never be used"
    a = visitor()
    assert a.get("/api/session").json()["visitor"] == a.headers["X-Visitor"], "a known visitor keeps the space"
    assert c.get("/openapi.json").status_code == 404


def test_made_up_codes_cannot_fill_the_disk():
    old, visitors.MAX_VISITORS = visitors.MAX_VISITORS, len(os.listdir(TMP / "visitors")) + 2
    try:
        codes = [TestClient(app).get("/api/papers/", headers={"X-Visitor": f"{i:032x}"}).status_code for i in range(5)]
        assert codes == [200, 200, 400, 400, 400], codes
    finally:
        visitors.MAX_VISITORS = old


def test_it_works_under_a_longer_address():
    """On Streamlit, Cognify runs under /cognify/."""
    from starlette.applications import Starlette
    from starlette.routing import Mount
    site = Starlette(routes=[Mount("/cognify", app=app)])
    c = TestClient(site)
    assert c.get("/cognify/api/papers/").status_code == 400 and "Cognify" in c.get("/cognify/").text
    c.headers["X-Visitor"] = c.get("/cognify/api/session").json()["visitor"]
    papers = c.get("/cognify/api/papers/").json()
    assert len(papers) == 1 and c.get(f"/cognify/api/papers/{papers[0]['id']}/pages/1.png").status_code == 200
    page = c.get("/cognify/").text
    assert 'src="/' not in page and 'href="/' not in page, "links must not start at the top of the address"


def test_a_file_without_a_size_is_stopped_at_the_limit():
    with TestClient(app):
        a = visitor()

        def endless():
            for _ in range(config.MAX_FILE_SIZE_BYTES // 100_000 + 20):
                yield b"0" * 100_000

        with a:
            try:
                r = a.post("/api/papers/upload", content=endless(), headers={"content-type": "multipart/form-data; boundary=x"})
                assert r.status_code >= 400
            except Exception as error:
                assert "Disconnect" in type(error).__name__, error


def test_each_key_is_used_only_for_its_owner():
    with TestClient(app):
        a, b = visitor(), visitor()
        with a, b:
            used.clear()
            papers = [(c, add(c), key) for c, key in ((a, KEY_A), (b, KEY_B))]
            for c, paper, key in papers:
                assert c.post(f"/api/analysis/{paper}/analyze", headers={"X-Groq-Key": key}).status_code == 202
            for c, paper, _ in papers:
                assert finish(c, paper)["state"] == "done"
            assert set(used) == {KEY_A, KEY_B}
            used.clear()
            b.post(f"/api/chat/{papers[1][1]}", json={"message": "How often?"}, headers={"X-Groq-Key": KEY_B})
            assert used == [KEY_B]


def test_free_questions_are_limited_and_reading_needs_a_key():
    groq._free.update(day="", used=groq.Counter())
    with TestClient(app):
        a, b, d = visitor(), visitor(), visitor()
        with a, b, d:
            used.clear()
            sample = a.get("/api/papers/").json()[0]
            assert sample["has_analysis"] and a.get(f"/api/papers/{sample['id']}/pages/1.png").status_code == 200
            ask = lambda c: c.post(f"/api/chat/{sample['id']}", json={"message": "What was found?"})  # noqa: E731
            assert [ask(a).status_code for _ in range(3)] == [200, 200, 400] and "key" in ask(a).json()["detail"]
            assert a.get("/api/session").json()["free_left"] == 0 and b.get("/api/session").json()["free_left"] == 2
            assert [ask(b).status_code for _ in range(2)] == [200, 200]
            assert [ask(d).status_code for _ in range(2)] == [200, 400], "the limit for the whole website"
            assert used == [config.GROQ_API_KEY] * 5
            paper = add(d)
            d.post(f"/api/analysis/{paper}/analyze")
            stopped = finish(d, paper)
            assert stopped["state"] == "failed" and "key" in stopped["error"] and len(used) == 5


def test_keys_are_never_stored_or_logged():
    log = io.StringIO()
    handler = logging.StreamHandler(log)
    logging.getLogger().addHandler(handler)
    with TestClient(app):
        a = visitor()
        with a:
            paper = add(a, KEY_A)
            a.post(f"/api/analysis/{paper}/analyze", headers={"X-Groq-Key": KEY_A})
            finish(a, paper)
    logging.getLogger().removeHandler(handler)
    assert KEY_A not in log.getvalue()
    for file in TMP.rglob("*"):
        if file.is_file():
            assert KEY_A.encode() not in file.read_bytes(), file


def test_limits_and_clean_up():
    with TestClient(app):
        a = visitor()
        with a:
            codes = [a.post("/api/papers/paste", json={"text": TEXT}).status_code for _ in range(config.MAX_PAPERS)]
            assert codes == [201] * (config.MAX_PAPERS - 1) + [400]
            big = b"%PDF" + b"0" * (config.MAX_FILE_SIZE_BYTES + 200_000)
            assert a.post("/api/papers/upload", files={"file": ("big.pdf", big)}).status_code == 400
            space = TMP / "visitors" / a.headers["X-Visitor"]
            assert space.exists()
            os.utime(space, (1, 1))
            visitor()
            assert not space.exists()
            assert len(a.get("/api/papers/").json()) == 1, "a deleted space starts again with the sample"


if __name__ == "__main__":
    failed = 0
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            try:
                test()
                print("PASSED", name)
            except Exception:
                failed += 1
                print("FAILED", name)
                traceback.print_exc()
    sys.exit(bool(failed))
