"""Everything that touches a PDF: text, page pictures, and finding a quote on a page."""

import html
import os
import re
import threading
import unicodedata
from functools import lru_cache

import fitz  # PyMuPDF

_lock = threading.Lock()        # PyMuPDF must not be used by two threads at once

CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\ufffd]")


def clean_text(raw_text: str) -> str:
    """Fix hyphenation at line ends and remove extra spaces."""
    text = unicodedata.normalize("NFKC", CONTROL.sub(" ", raw_text or ""))
    text = re.sub(r"(\w+)-\n(\w+)", r"\1\2", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def read_pdf(file_bytes: bytes) -> dict:
    """Return the title, authors, text and page count of a PDF."""
    with _lock:
        try:
            doc = fitz.open(stream=file_bytes, filetype="pdf")
        except Exception as e:
            raise ValueError("This file could not be opened as a PDF.") from e
        with doc:
            if doc.needs_pass:
                raise ValueError("This PDF has a password. Remove the password first.")
            text = clean_text("\n".join(page.get_text() for page in doc))
            if len(text) < 100:
                raise ValueError("No text was found. This PDF may be a scan, which Cognify cannot read.")
            info = doc.metadata or {}
            title, authors = _title_and_authors(doc[0])
            return {
                "text": text,
                "title": _useful_title(info.get("title")) or title or "Untitled paper",
                "authors": _useful_authors(info.get("author")) or authors,
                "page_count": len(doc),
            }


def _useful_title(title: str | None) -> str:
    title = clean_text(title or "")
    is_file_name = re.search(r"\.(docx?|pdf|tex|dvi|indd)$|^(microsoft word|untitled)|^arxiv:", title, re.I)
    words = re.findall(r"[^\W\d_]{3,}", title)
    return "" if is_file_name or len(words) < 3 else title


def _useful_authors(authors: str | None) -> str:
    authors = clean_text(authors or "")
    return authors if " " in authors else ""        # one word is usually a computer's user name


def _title_and_authors(page) -> tuple[str, str]:
    """The title is the biggest text in the top half of the first page."""
    lines = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            text = "".join(s["text"] for s in line["spans"]).strip()
            heading = re.fullmatch(r"[\dIVX. ]*(abstract|introduction|contents|chapter.*)", text, re.I)
            if len(text) > 2 and not heading and abs(line["dir"][0]) > 0.9 and line["bbox"][1] < page.rect.height / 2:
                lines.append((round(max(s["size"] for s in line["spans"])), text))
    if not lines:
        return "", ""
    biggest = max(size for size, _ in lines)
    first = next(i for i, (size, _) in enumerate(lines) if size == biggest)
    end = first
    while end < len(lines) and lines[end][0] == biggest and end - first < 4:
        end += 1
    title = clean_text(" ".join(text for _, text in lines[first:end]))
    authors = clean_text(lines[end][1]) if end < len(lines) else ""
    return title[:300], authors[:200]


def text_to_pdf(title: str, text: str) -> bytes:
    """Make a simple PDF from pasted text, so every paper is read the same way."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", CONTROL.sub(" ", text)) if p.strip()]
    body = "".join(f"<p>{html.escape(p).replace(chr(10), '<br>')}</p>" for p in paragraphs)
    css = "body{font-family:serif;font-size:11pt;line-height:1.45} h1{font-size:17pt} p{margin:0 0 9pt 0}"
    with _lock:
        import io
        out = io.BytesIO()
        writer = fitz.DocumentWriter(out)
        story = fitz.Story(html=f"<h1>{html.escape(title)}</h1>{body}", user_css=css)
        page = fitz.paper_rect("a4")
        more = True
        while more:
            device = writer.begin_page(page)
            more, _ = story.place(page + (64, 64, -64, -64))
            story.draw(device)
            writer.end_page()
        writer.close()
        return out.getvalue()


def load_pages(path: str) -> list[dict]:
    """Every page's size, text, words and lines. Cached until the file changes."""
    return _load_pages(path, os.path.getmtime(path))


@lru_cache(maxsize=24)
def _load_pages(path: str, _changed: float) -> list[dict]:
    pages = []
    with _lock, fitz.open(path) as doc:
        for page in doc:
            width, height = page.rect.width, page.rect.height
            words, lines, last = [], [], None
            for x0, y0, x1, y1, word, block, line, _ in page.get_text("words"):
                rect = fitz.Rect(x0, y0, x1, y1) * page.rotation_matrix
                word = CONTROL.sub("", word)
                if not word:
                    continue
                words.append((rect.x0, rect.y0, rect.x1, rect.y1, word, (block, line)))
                if (block, line) == last:
                    row = lines[-1]
                    row["t"] += " " + word
                    row["r"] |= rect
                else:
                    lines.append({"t": word, "r": fitz.Rect(rect)})
                    last = (block, line)
            pages.append({
                "width": width,
                "height": height,
                "text": clean_text(page.get_text()),
                "words": words,
                "lines": [
                    {"t": row["t"], **_share(row["r"], width, height)}
                    for row in lines
                    if len(row["t"]) < 4 or row["r"].height < row["r"].width * 2     # skip sideways text
                ],
            })
    return pages


def _share(rect, width: float, height: float) -> dict:
    """A rectangle as a share of the page, so it fits at any zoom."""
    return {
        "x": round(rect.x0 / width, 4), "y": round(rect.y0 / height, 4),
        "w": round(rect.width / width, 4), "h": round(rect.height / height, 4),
    }


def render_page(path: str, number: int, width: int) -> bytes:
    """One page as a PNG picture."""
    with _lock, fitz.open(path) as doc:
        page = doc[number - 1]
        zoom = width / page.rect.width
        return page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False).tobytes("png")


def _letters(text: str) -> str:
    """Only letters and numbers, so spaces, hyphens and quote marks cannot break a match."""
    return "".join(c for c in unicodedata.normalize("NFKD", text).lower() if c.isalnum())


def find_quote(pages: list[dict], quote: str) -> dict | None:
    """
    Find where a quote really is in the paper.
    Returns the page number and the places to highlight, or None if the paper does not say it.
    """
    wanted = _letters(quote)
    if len(wanted) < 15:
        return None
    # A long quote may run over a page end or finish a little differently: accept a long exact start
    tries = [wanted] + ([wanted[:max(45, len(wanted) // 2)]] if len(wanted) > 60 else [])
    for part in tries:
        for number, page in enumerate(pages, start=1):
            joined, owners = "", []
            for i, word in enumerate(page["words"]):
                letters = _letters(word[4])
                joined += letters
                owners += [i] * len(letters)
            at = joined.find(part)
            if at < 0:
                continue
            rows: dict = {}
            for i in range(owners[at], owners[at + len(part) - 1] + 1):
                x0, y0, x1, y1, _, line = page["words"][i]
                rect = fitz.Rect(x0, y0, x1, y1)
                rows[line] = rows[line] | rect if line in rows else rect
            return {
                "page": number,
                "quote": clean_text(quote),
                "marks": [_share(r, page["width"], page["height"]) for r in rows.values()],
            }
    return None
