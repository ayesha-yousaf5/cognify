"""Splits a paper into parts, finds the passages for a question, and lists the references."""

import math
import re
from collections import Counter

REFERENCES = re.compile(r"^\s*(?:\d+\.?|[IVX]+\.?)?\s*(references|bibliography|works cited)\s*:?\s*$", re.I | re.M)
AFTER_REFERENCES = re.compile(r"^\s*(?:[A-Z]\.?\s+)?(appendix|appendices|supplementary material)\b.*$", re.I | re.M)
COMMON = set("a an and are as at be by can did do does for from has have how in is it its of on or paper "
             "than that the their they this to use used was were what when where which who why will with you".split())


def split_references(pages: list[dict]) -> tuple[list[str], str]:
    """Return the text of each page without the reference list, and the reference list."""
    texts = [p["text"] for p in pages]
    total, seen, last = sum(map(len, texts)), 0, None
    for i, text in enumerate(texts):
        for match in REFERENCES.finditer(text):
            if seen + match.start() > total * 0.35:
                last = (i, match)              # the last one: earlier ones may be the end of a chapter
        seen += len(text)
    if not last:
        return texts, ""
    i, match = last
    references = "\n".join([texts[i][match.end():]] + texts[i + 1:])
    end = AFTER_REFERENCES.search(references)
    return texts[:i] + [texts[i][:match.start()]], references[:end.start()] if end else references


def list_references(text: str) -> list[dict]:
    """Split a reference list into single references."""
    text = "\n" + text.strip()
    for pattern in (r"\n\s*\[\d{1,3}\]\s*", r"\n\s*\d{1,3}\.\s+(?=\D)"):
        items = re.split(pattern, text)[1:]
        if len(items) > 2:
            break
    else:
        # No numbers: a new one starts after a full stop, with a surname and an initial or a first name
        items = re.split(r"(?<=[.\d])\n(?=[A-Z][\w'’\-]+(?:,| [A-Z][\w.]*(?:,| and )))", text)
    found = []
    for item in items:
        item = re.sub(r"\s+", " ", item).strip()[:500]
        if len(item) < 25:
            continue
        year = re.findall(r"\b(?:19|20)\d{2}\b", item)
        found.append({"text": item, "year": year[-1] if year else ""})
    return found[:300]


def make_parts(texts: list[str], size: int) -> list[dict]:
    """Group pages into parts that fit in one request. Every page keeps its number."""
    parts: list[dict] = []
    for number, text in enumerate(texts, start=1):
        for start in range(0, len(text), size - 200):
            piece = f"[Page {number}]\n{text[start:start + size - 200]}\n\n"
            if parts and len(parts[-1]["text"]) + len(piece) <= size:
                parts[-1]["text"] += piece
                parts[-1]["last"] = number
            else:
                parts.append({"text": piece, "first": number, "last": number})
    return parts


def halve(text: str) -> tuple[str, str]:
    """Cut a part in two, between pages if possible. Both halves keep their page numbers."""
    middle = len(text) // 2
    starts = [m.start() for m in re.finditer(r"^\[Page \d+\]$", text, re.M) if m.start() > 0]
    if starts:
        cut = min(starts, key=lambda s: abs(s - middle))
        return text[:cut], text[cut:]
    label, body = text.split("\n", 1)
    return f"{label}\n{body[:len(body) // 2]}", f"{label}\n{body[len(body) // 2:]}"


def _words(text: str) -> list[str]:
    words = re.findall(r"[^\W_]{2,}", text.lower())
    return [w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w for w in words if w not in COMMON]


def cut_passages(texts: list[str], label: str = "") -> list[tuple[str, str]]:
    """Short overlapping passages, each with the page it is on."""
    return [
        (f"[{label}Page {number}]", text[start:start + 1400])
        for number, text in enumerate(texts, start=1) for start in range(0, len(text), 1200)
    ]


def score_passages(passages: list[tuple[str, str]], question: str) -> list[float]:
    """How well each passage fits the question (BM25)."""
    counts = [Counter(_words(p[1])) for p in passages]
    lengths = [sum(c.values()) or 1 for c in counts]
    average = sum(lengths) / max(1, len(lengths))
    scores = [0.0] * len(passages)
    for word in set(_words(question)):
        having = sum(word in c for c in counts)
        weight = math.log(1 + (len(passages) - having + 0.5) / (having + 0.5))
        for i, c in enumerate(counts):
            scores[i] += weight * c[word] * 2.2 / (c[word] + 1.2 * (0.25 + 0.75 * lengths[i] / average))
    return scores


def find_passages(texts: list[str], question: str, size: int) -> str:
    """The parts of the paper that fit the question best, in reading order."""
    passages = cut_passages(texts)
    if sum(len(p[1]) for p in passages) <= size:
        chosen = range(len(passages))
    else:
        scores = score_passages(passages, question)
        ranked = sorted(range(len(passages)), key=lambda i: (-scores[i], i))
        start = [0, 1]                 # the beginning says what the paper is about
        chosen = sorted(start + [i for i in ranked if i not in start][:size // 1450 - 2])
    return "\n\n".join("\n".join(passages[i]) for i in chosen)


def find_in_all(papers: list[tuple[int, list[str]]], question: str, size: int) -> str:
    """The best passages from many papers. No paper may take more than half of the space."""
    passages, owners = [], []
    for number, texts in papers:
        cut = cut_passages(texts, f"Paper {number}, ")
        passages += cut
        owners += [number] * len(cut)
    scores = score_passages(passages, question)
    room, used, chosen = max(2, size // 1450), Counter(), []
    for i in sorted(range(len(passages)), key=lambda i: (-scores[i], i)):
        if len(chosen) == room or not scores[i]:
            break
        if len(papers) == 1 or used[owners[i]] < room // 2 + 1:
            used[owners[i]] += 1
            chosen.append(i)
    return "\n\n".join("\n".join(passages[i]) for i in sorted(chosen))
