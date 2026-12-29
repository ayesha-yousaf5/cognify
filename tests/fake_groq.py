"""A pretend Groq for tests: it answers from the text it is given, and needs no key or internet."""

import json
import re


def _sentence(text: str, skip: int = 0) -> str:
    found = [s for s in re.split(r"(?<=[.!?])\s+", " ".join(text.split())) if 50 < len(s) < 220 and "[Page" not in s]
    return found[skip % len(found)] if found else text[:80]


async def pretend_chat(messages, temperature=0.3, max_tokens=800, as_json=False, on_wait=None):
    system, text = messages[0]["content"], messages[-1]["content"]
    if "taking notes" in system:
        body = text.split("[Page", 1)[1].split("]", 1)[1]
        kinds = ["problem", "method", "finding", "limitation"]
        notes = [{"kind": k, "point": f"A point about the {k}.", "quote": _sentence(body, i * 7)} for i, k in enumerate(kinds)]
        notes.append({"kind": "finding", "point": "A point the paper does not make.", "quote": "This sentence was invented by the AI and is not there."})
        return json.dumps({"notes": notes})
    if "study notes from numbered notes" in system:
        return json.dumps({
            "summary": "The paper studies a problem and **reports** a result.<img src=x onerror=\"window.HACKED=1\">",
            "simple": "Think of a librarian who sorts books.\n\nThe paper does the same with data.",
            "findings": [{"text": "The method works on the test data.", "note": 3}, {"text": "A claim with an invented quote.", "note": 5}],
            "method": [{"text": "They measured the data first.", "note": 2}],
            "limitations": [{"text": "Only a small group was studied.", "note": 4}],
            "future_work": "Test it on more people.",
            "mind_map": {"name": "A study of one problem", "children": [
                {"name": "Problem", "children": [{"name": "Work by hand is slow"}, {"name": "Experts disagree with each other on hard cases"}]},
                {"name": "Method", "children": ["Collect images", "Train a model"]},
                {"name": "Results", "children": [{"name": "Better than before"}]},
                {"name": "Contributions", "children": [{"name": "A new data set"}]}]},
            "questions": ["What was measured?", "How big was the group?", "What is new here?", "Where does it fail?"],
        })
    if "You are a chatbot" in system:
        passages = text.split("Passages:")[1].split("]", 1)[1]
        return json.dumps({"answer": "It says **this** about your question.", "quotes": [_sentence(passages, 1), "An invented quote that is in no paper at all."]})
    if "multiple-choice quiz" in system:
        again = "Do not ask these again" in text
        return json.dumps({"questions": [
            {"question": f"{'New question' if again else 'Question'} {n}?", "right": "The right answer", "wrong": ["Wrong one", "Wrong two", "Wrong three"], "why": "The paper says so.", "note": n}
            for n in range(1, 6)] + [{"question": "Broken question", "right": "Only this"}]})
    if "across several research papers" in system:
        parts = re.split(r"\[Paper (\d+), Page \d+\]", text.split("Passages:")[1].split("Question:")[0])
        first = {number: body for number, body in zip(parts[-2::-2], parts[::-2])}
        return json.dumps({"answer": "The papers **differ** on this.", "quotes": [{"paper": int(n), "quote": _sentence(b)} for n, b in sorted(first.items())][:4]
                           + [{"paper": 1, "quote": "An invented quote that is in no paper at all."}]})
    if "compare two research papers" in system:
        assert "PAPER A" in text and "PAPER B" in text
        rows = [{"topic": t, "a": "One way.", "b": "Another way."} for t in ("Question", "Method", "Main result", "Limits")]
        return json.dumps({"rows": rows, "verdict": "Read A first."})
    return "It means that the result is **not** luck."
