"""Tests the whole app with a pretend Groq, so no API key or internet is needed.

Run from the project folder: python tests/test_app.py
"""
import asyncio
import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

os.environ["GROQ_API_KEY"] = "test-key"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from backend import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="cognify_test_"))
config.DATABASE_PATH = str(TMP / "test.db")          # never touch the real papers
config.UPLOADS_PATH = str(TMP / "uploads")

import fitz  # noqa: E402
import httpx  # noqa: E402
from fake_groq import pretend_chat  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from groq import APIStatusError  # noqa: E402

from backend.main import app  # noqa: E402
from backend.services import paper_text, pdf_parser  # noqa: E402
from backend.services.groq_client import Pacer, groq_client  # noqa: E402

real_chat = groq_client.chat
TEXT = "\n\n".join(
    f"Paragraph {i} looks at plant number {i} and its leaves. The leaf was photographed {i} times in the morning light. "
    f"Healthy leaves were compared with sick leaves by two experts." for i in range(1, 60)
) + "\n\nReferences\n\n[1] A. Green. Plants and light in 2019. Journal of Leaves.\n\n[2] B. Brown. Leaves, 2020. Journal of Plants.\n\n[3] C. White. A study of roots. Garden Press, 2021."


def read(c, paper: int) -> dict:
    assert c.post(f"/api/analysis/{paper}/analyze").status_code == 202
    for _ in range(200):
        progress = c.get(f"/api/analysis/{paper}/progress").json()
        if progress["state"] != "running":
            return progress
        time.sleep(0.05)
    raise AssertionError("reading did not finish")


def test_read_ask_explain_compare_delete():
    groq_client.chat = pretend_chat
    with TestClient(app) as c:
        assert c.get("/api/health").json()["status"] == "ok" and "Cognify" in c.get("/").text
        first = c.post("/api/papers/paste", json={"text": TEXT, "title": "Sick leaves"}).json()["id"]
        assert c.post("/api/papers/paste", json={"text": "too short"}).status_code == 400

        pdf = fitz.open()
        page = pdf.new_page()
        page.insert_text((72, 90), "A Second Paper About Crops", fontsize=20)
        page.insert_text((72, 120), "Some Author", fontsize=11)
        page.insert_text((72, 150), "This paper studies many crops in dry fields over ten long years of careful work.", fontsize=11)
        page.insert_text((72, 170), "The crops grew faster when they were given water early in the morning every day.", fontsize=11)
        r = c.post("/api/papers/upload", files={"file": ("second.pdf", pdf.tobytes(), "application/pdf")})
        assert r.status_code == 201 and r.json()["title"] == "A Second Paper About Crops", r.text
        assert r.json()["authors"] == "Some Author"
        second = r.json()["id"]
        blank = fitz.open()
        blank.new_page()
        for name, data in (("x.txt", b"x"), ("bad.pdf", b"not a pdf"), ("scan.pdf", blank.tobytes())):
            assert c.post("/api/papers/upload", files={"file": (name, data)}).status_code == 400, name

        layout = c.get(f"/api/papers/{first}/layout").json()
        assert len(layout) > 2 and layout[0]["lines"][0]["t"] == "Sick leaves"
        picture = c.get(f"/api/papers/{first}/pages/1.png")
        assert picture.content[:4] == b"\x89PNG" and c.get(f"/api/papers/{first}/pages/99.png").status_code == 404

        assert c.get(f"/api/papers/{first}/notes.md").status_code == 404
        assert c.post("/api/compare/", json={"paper_a_id": first, "paper_b_id": second}).status_code == 400
        assert read(c, first)["state"] == "done" and read(c, second)["state"] == "done"

        notes = c.get(f"/api/papers/{first}").json()["analysis"]
        good, invented = notes["findings"]
        assert good["source"]["page"] >= 1 and good["source"]["marks"]
        assert invented["source"] is None, "an invented quote must not get a page number"
        assert [r["year"] for r in notes["references"]] == ["2019", "2020", "2021"], notes["references"]
        assert notes["pages_read"] == len(layout)

        reply = c.post(f"/api/chat/{first}", json={"message": "Who compared the leaves?"}).json()
        assert "this" in reply["answer"] and len(reply["sources"]) == 1
        history = c.get(f"/api/chat/{first}/history").json()
        assert [m["role"] for m in history] == ["user", "assistant"] and history[1]["sources"] == reply["sources"]

        r = c.post(f"/api/papers/{first}/explain", json={"text": "photographed 3 times", "page": 1})
        assert "luck" in r.json()["explanation"]
        assert c.post(f"/api/papers/{first}/explain", json={"text": "x" * 2000}).status_code == 400

        # quiz
        assert c.get(f"/api/study/{first}/quiz").json() == []
        quiz = c.post(f"/api/study/{first}/quiz").json()
        assert len(quiz) == 5 and all(q["options"][q["right"]] == "The right answer" and len(q["options"]) == 4 for q in quiz)
        assert quiz[2]["source"]["page"] >= 1 and quiz[4]["source"] is None
        assert c.get(f"/api/study/{first}/quiz").json() == quiz
        assert c.post(f"/api/study/{first}/quiz").json()[0]["question"].startswith("New")

        # my highlights
        mark = {"x": 0.1, "y": 0.5, "w": 0.4, "h": 0.02}
        late = c.post(f"/api/study/{first}/highlights", json={"page": 2, "quote": "late", "marks": [mark]}).json()
        early = c.post(f"/api/study/{first}/highlights", json={"page": 1, "quote": "early  one", "marks": [mark]}).json()
        assert c.post(f"/api/study/{first}/highlights", json={"page": 1, "quote": "x", "marks": [{**mark, "x": 7}]}).status_code == 422
        assert c.post(f"/api/study/{first}/highlights", json={"page": 99, "quote": "x", "marks": [mark]}).status_code == 400
        assert c.put(f"/api/study/{first}/highlights/{early['id']}", json={"note": "My own thought"}).status_code == 200
        assert c.put(f"/api/study/{second}/highlights/{early['id']}", json={"note": "no"}).status_code == 404
        mine = c.get(f"/api/study/{first}/highlights").json()
        assert [h["source"]["quote"] for h in mine] == ["early one", "late"] and mine[0]["note"] == "My own thought"
        c.delete(f"/api/study/{first}/highlights/{late['id']}")
        assert len(c.get(f"/api/study/{first}/highlights").json()) == 1

        # all papers together
        reply = c.post("/api/chat/all", json={"message": "How were the leaves and the crops in dry fields studied?"}).json()
        assert {s["paper_id"] for s in reply["sources"]} == {first, second}, reply
        assert len(c.get("/api/chat/all/history").json()) == 2 and len(c.get(f"/api/chat/{first}/history").json()) == 2

        compared = c.post("/api/compare/", json={"paper_a_id": first, "paper_b_id": second}).json()
        assert len(compared["rows"]) == 4 and compared["verdict"]

        r = c.get(f"/api/papers/{first}/notes.md")
        assert "## Findings" in r.text and f"(page {good['source']['page']})" in r.text and "Who compared" in r.text and "no matching sentence" in r.text and "My own thought" in r.text
        assert "attachment" in r.headers["content-disposition"]

        assert c.delete(f"/api/papers/{first}").status_code == 200
        assert c.get(f"/api/papers/{first}").status_code == 404 and c.get(f"/api/chat/{first}/history").json() == []
        assert not (TMP / "uploads" / f"{first}.pdf").exists() and c.get(f"/api/study/{first}/highlights").json() == []
        assert {s["paper_id"] for s in c.get("/api/chat/all/history").json()[1]["sources"]} == {second}
        assert c.delete("/api/chat/all").status_code == 200 and c.get("/api/chat/all/history").json() == []


def groq_that_fails(status, headers=None):
    class Failing:
        calls = 0

        class chat:
            class completions:
                @staticmethod
                async def create(**_):
                    Failing.calls += 1
                    request = httpx.Request("POST", "https://groq.test")
                    raise APIStatusError("no", response=httpx.Response(status, request=request, headers=headers), body=None)

    return Failing


def test_errors_are_shown_and_finished_parts_are_kept():
    async def no_wait(*_):
        pass

    old_client, old_wait, old_pacer = groq_client.client, groq_client._wait, groq_client.pacer
    groq_client._wait, groq_client.pacer = no_wait, Pacer(tokens=10**9, requests=10**6)
    try:
        with TestClient(app) as c:
            paper = c.post("/api/papers/paste", json={"text": TEXT + TEXT}).json()["id"]
            for status, headers, words, calls in (
                (401, None, "API key", 1), (404, None, "model", 1), (429, None, "Wait a minute", 3),
                (429, {"retry-after": "1800"}, "30 minutes", 1), (429, {"retry-after": "20"}, "Wait a minute", 11),
            ):
                groq_client.chat, groq_client.client = real_chat, groq_that_fails(status, headers)
                progress = read(c, paper)
                assert progress["state"] == "failed" and words in progress["error"], progress
                assert groq_client.client.calls == calls, (status, groq_client.client.calls)
            assert c.post(f"/api/chat/{paper}", json={"message": "hi"}).status_code == 502
            assert c.get(f"/api/chat/{paper}/history").json() == []
            assert c.get(f"/api/papers/{paper}").json()["analysis"] is None

            reads = []

            async def stops_once(messages, **options):
                if "taking notes" in messages[0]["content"]:
                    reads.append(1)
                    if len(reads) == 2:
                        return await real_chat(messages, **options)      # fails
                return await pretend_chat(messages, **options)

            groq_client.chat = stops_once
            failed = read(c, paper)
            assert failed["state"] == "failed" and failed["steps"][0]["state"] == "done", failed
            assert read(c, paper)["state"] == "done"
            assert len(reads) == len(failed["steps"]) + 1, "a finished part was read again"
    finally:
        groq_client.client, groq_client._wait, groq_client.pacer = old_client, old_wait, old_pacer


def test_the_moment_reading_ends_is_not_missed():
    from backend import jobs
    from backend.routes import analysis as route
    old = route.find_paper

    async def ends_now(paper_id):
        """The notes are saved, and the job ends, while the paper is being looked up."""
        jobs._jobs.pop(paper_id, None)
        return {"analysis_json": None}

    jobs._jobs[77] = {"state": "running", "writing": True, "wait_until": 0, "error": None}
    route.find_paper = ends_now
    try:
        assert asyncio.run(route.get_progress(77))["state"] == "running"        # the next look says "done"
    finally:
        route.find_paper = old


def test_no_branch_of_the_map_is_empty():
    from backend.services.analyzer import clean_map, load_analysis, VERSION
    tree = clean_map({"name": "Study", "children": [
        {"name": "Problem", "children": ["Plain text point", {"name": "Usual point"}]},
        {"name": "Results", "children": []}, {"name": "Contributions"}]})
    assert [c["name"] for c in tree["children"][0]["children"]] == ["Plain text point", "Usual point"]
    saved = {"version": VERSION, "mind_map": tree, "method": [], "findings": [{"text": "A long result " * 20, "source": None}]}
    branches = load_analysis({"analysis_json": json.dumps(saved)})["mind_map"]["children"]
    assert [b["name"] for b in branches] == ["Problem", "Results"] and branches[1]["children"][0]["name"].endswith("…")


def test_limits_are_respected():
    pacer = Pacer(tokens=8000, requests=3)
    assert pacer.wait_time(6000, 100) == 0
    pacer.sent.append([100, 6000])
    assert pacer.wait_time(2000, 110) == 0
    assert pacer.wait_time(3000, 110) == 50
    pacer.sent += [[105, 100], [108, 100]]
    assert pacer.wait_time(100, 110) == 50              # three requests already sent
    assert pacer.wait_time(8000, 110) == 58             # must wait for all of them
    assert pacer.wait_time(8000, 169) == 0


def test_questions_go_before_background_reading():
    order = []

    class Answers:
        class chat:
            class completions:
                @staticmethod
                async def create(messages, **_):
                    order.append(messages[0]["content"])
                    message = type("M", (), {"content": "ok"})
                    return type("R", (), {"usage": None, "choices": [type("C", (), {"message": message})]})

    async def both():
        groq_client.pacer.sent = [[time.monotonic() - 59, 7900]]        # full for one more second
        reading = asyncio.create_task(real_chat([{"role": "user", "content": "reading"}], on_wait=lambda s: None))
        await asyncio.sleep(0.05)
        await asyncio.gather(reading, real_chat([{"role": "user", "content": "question"}]))

    old, groq_client.client = groq_client.client, Answers
    try:
        asyncio.run(both())
    finally:
        groq_client.client, groq_client.pacer.sent = old, []
    assert order == ["question", "reading"], order


def test_pages_full_of_numbers_are_read_in_smaller_pieces():
    from backend.services.analyzer import PaperAnalyzer
    from backend.services.groq_client import TooLongError
    seen = []

    async def small_plan(messages, **options):
        if len(messages[-1]["content"]) > 6000:
            raise TooLongError("too long")
        seen.append(messages[-1]["content"])
        return await pretend_chat(messages, **options)

    numbers = "".join(f"[Page {n}]\n" + " ".join(f"{n}.{i}" for i in range(900)) + "\n\n" for n in range(18, 22))
    old, groq_client.chat = groq_client.chat, small_plan
    try:
        notes = asyncio.run(PaperAnalyzer().read_part("Tables", numbers, [], {}))
    finally:
        groq_client.chat = old
    assert notes and all("[Page" in s for s in seen)
    assert all(any(f"{n}.{i}" in s.split() for s in seen) for n in range(18, 22) for i in (0, 899))


def test_every_page_is_read():
    texts = [f"word{i} " * 900 for i in range(1, 31)] + ["x" * 50000]
    parts = paper_text.make_parts(texts, 18000)
    joined = "".join(p["text"] for p in parts)
    assert all(joined.count(f"word{i} ") == 900 for i in range(1, 31)) and joined.count("x") == 50000
    assert max(len(p["text"]) for p in parts) <= 18000 and parts[-1]["last"] == 31
    found = paper_text.find_passages(texts[:30], "tell me about word17", 13000)
    assert "[Page 17]" in found and len(found) <= 13500


def test_old_database_still_opens():
    import sqlite3
    path = TMP / "old.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE papers (id INTEGER PRIMARY KEY, title TEXT, authors TEXT, raw_text TEXT, file_name TEXT, page_count INTEGER, upload_date TEXT, analysis_json TEXT)")
        db.execute("CREATE TABLE chats (id INTEGER PRIMARY KEY, paper_id INTEGER, role TEXT, message TEXT, timestamp TEXT)")
        db.execute("INSERT INTO papers VALUES (900, 'Old', '', ?, '', 0, '', ?)", (TEXT, json.dumps({"summary": "old"})))
        db.execute("INSERT INTO chats VALUES (1, 900, 'user', 'Old question', '')")
    db.close()
    from backend.database import db as database
    new, database.DATABASE_PATH = database.DATABASE_PATH, str(path)
    groq_client.chat = pretend_chat
    try:
        with TestClient(app) as c:
            assert c.get("/api/papers/900").json()["analysis"] is None and c.get("/api/study/900/quiz").json() == []
            assert c.get("/api/chat/900/history").json()[0]["message"] == "Old question"
            assert len(c.get("/api/papers/900/layout").json()) > 1 and read(c, 900)["state"] == "done"
    finally:
        database.DATABASE_PATH = new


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
