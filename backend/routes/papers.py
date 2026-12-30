"""Upload, open, explain, download and delete papers."""

import asyncio
import os
import re
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, File, HTTPException, Response, UploadFile, status
from pydantic import BaseModel

from backend import config, jobs
from backend.config import MAX_FILE_SIZE_BYTES, MAX_FILE_SIZE_MB
from backend.database.db import delete_paper, get_all_papers, get_chat_history, get_highlights, get_paper, save_paper
from backend.services import chat_engine
from backend.services.analyzer import load_analysis
from backend.services.notes_file import make_notes
from backend.services.pdf_parser import load_pages, read_pdf, render_page, text_to_pdf
from backend.visitors import uploads_path

router = APIRouter(prefix="/api/papers", tags=["papers"])


class PasteRequest(BaseModel):
    text: str
    title: Optional[str] = None


class ExplainRequest(BaseModel):
    text: str
    page: int = 1


async def find_paper(paper_id: int) -> dict:
    paper = await get_paper(paper_id)
    if not paper:
        raise HTTPException(status_code=404, detail="Paper not found")
    return paper


async def pdf_path(paper: dict) -> str:
    """Where the paper's PDF is. Papers pasted into older versions have none yet, so make it."""
    path = os.path.join(uploads_path(), f"{paper['id']}.pdf")
    if not os.path.exists(path):
        store(path, await asyncio.to_thread(text_to_pdf, paper["title"], paper["raw_text"] or ""))
    return path


def store(path: str, data: bytes):
    os.makedirs(uploads_path(), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


async def paper_pages(paper: dict) -> list[dict]:
    return await asyncio.to_thread(load_pages, await pdf_path(paper))


async def add_paper(data: bytes, file_name: str, title: str = "") -> dict:
    if config.MAX_PAPERS and len(await get_all_papers()) >= config.MAX_PAPERS:
        raise HTTPException(status_code=400, detail=f"You can have {config.MAX_PAPERS} papers here. Delete one first.")
    try:
        parsed = await asyncio.to_thread(read_pdf, data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if config.MAX_PAGES and parsed["page_count"] > config.MAX_PAGES:
        raise HTTPException(status_code=400, detail=f"This website reads papers of up to {config.MAX_PAGES} pages.")
    title = title or parsed["title"]
    authors = parsed["authors"] if file_name else ""
    paper_id = await save_paper(title, authors, parsed["text"], file_name, parsed["page_count"])
    store(os.path.join(uploads_path(), f"{paper_id}.pdf"), data)
    return {"id": paper_id, "title": title, "authors": authors, "page_count": parsed["page_count"]}


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_paper(file: UploadFile = File(...)):
    """Upload a PDF paper."""
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files can be added.")
    data = await file.read(MAX_FILE_SIZE_BYTES + 1)
    if len(data) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(status_code=400, detail=f"The file is larger than {MAX_FILE_SIZE_MB} MB.")
    return await add_paper(data, file.filename)


@router.post("/paste", status_code=status.HTTP_201_CREATED)
async def paste_paper(request: PasteRequest):
    """Save pasted text as a paper."""
    text = request.text.strip()
    if len(text) < 100:
        raise HTTPException(status_code=400, detail="Paste at least 100 characters.")
    title = (request.title or "").strip() or re.split(r"\n|(?<=[.!?])\s", text)[0][:120]
    return await add_paper(await asyncio.to_thread(text_to_pdf, title, text), "", title)


@router.get("/")
async def list_papers():
    """List all saved papers."""
    return [
        {
            "id": p["id"], "title": p["title"], "authors": p["authors"], "page_count": p["page_count"],
            "upload_date": p["upload_date"],
            "has_analysis": load_analysis(p) is not None, "reading": jobs.is_running(p["id"]),
        }
        for p in await get_all_papers()
    ]


@router.get("/{paper_id}")
async def get_single_paper(paper_id: int):
    """One paper with its notes."""
    paper = await find_paper(paper_id)
    keys = ("id", "title", "authors", "page_count", "upload_date")
    return {**{k: paper[k] for k in keys}, "analysis": load_analysis(paper)}


@router.get("/{paper_id}/layout")
async def get_layout(paper_id: int):
    """The size of each page and where its lines of text are, for selecting text."""
    pages = await paper_pages(await find_paper(paper_id))
    return [{"width": p["width"], "height": p["height"], "lines": p["lines"]} for p in pages]


@router.get("/{paper_id}/pages/{number}.png")
async def get_page_picture(paper_id: int, number: int, width: int = 1400):
    """A picture of one page."""
    paper = await find_paper(paper_id)
    path = await pdf_path(paper)
    if not 1 <= number <= len(await asyncio.to_thread(load_pages, path)):
        raise HTTPException(status_code=404, detail="Page not found")
    picture = await asyncio.to_thread(render_page, path, number, max(200, min(width, 2400)))
    return Response(picture, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


@router.post("/{paper_id}/explain")
async def explain_passage(paper_id: int, request: ExplainRequest):
    """Explain a selected passage in simple words."""
    paper = await find_paper(paper_id)
    text = " ".join(request.text.split())
    if not 3 <= len(text) <= 1500:
        raise HTTPException(status_code=400, detail="Select between a few words and one paragraph.")
    pages = await paper_pages(paper)
    page_text = pages[request.page - 1]["text"] if 1 <= request.page <= len(pages) else ""
    return {"explanation": await chat_engine.explain(paper, page_text, text)}


@router.get("/{paper_id}/notes.md")
async def download_notes(paper_id: int):
    """All notes about a paper in one Markdown file."""
    paper = await find_paper(paper_id)
    analysis = load_analysis(paper)
    if not analysis:
        raise HTTPException(status_code=404, detail="This paper has no notes yet.")
    name = re.sub(r"[^\w\- ]", "", paper["title"])[:60].strip() or "paper"
    return Response(
        make_notes(paper, analysis, await get_chat_history(paper_id), await get_highlights(paper_id)),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name + ' notes.md')}"},
    )


@router.delete("/{paper_id}")
async def delete_single_paper(paper_id: int):
    """Delete a paper, its notes, its chat and its file."""
    await find_paper(paper_id)
    jobs.stop(paper_id)
    await delete_paper(paper_id)
    path = os.path.join(uploads_path(), f"{paper_id}.pdf")
    if os.path.exists(path):
        os.remove(path)
    return {"message": "Paper deleted"}
