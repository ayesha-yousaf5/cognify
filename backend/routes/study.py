"""The student's own work on a paper: highlights with notes, and a quiz."""

import json

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from backend.database import db
from backend.routes.papers import find_paper
from backend.services.analyzer import load_analysis
from backend.services.quiz import make_quiz

router = APIRouter(prefix="/api/study", tags=["study"])


class Mark(BaseModel):
    """A place on the page, as shares of its width and height."""
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    w: float = Field(gt=0, le=1)
    h: float = Field(gt=0, le=1)


class NewHighlight(BaseModel):
    page: int = Field(ge=1)
    quote: str = Field(min_length=1, max_length=3000)
    marks: list[Mark] = Field(min_length=1, max_length=120)


class NoteText(BaseModel):
    note: str = Field(max_length=5000)


@router.get("/{paper_id}/highlights")
async def list_highlights(paper_id: int):
    """The student's highlights, in the order of the paper."""
    return await db.get_highlights(paper_id)


@router.post("/{paper_id}/highlights", status_code=status.HTTP_201_CREATED)
async def add_highlight(paper_id: int, new: NewHighlight):
    """Save a highlight."""
    paper = await find_paper(paper_id)
    if new.page > (paper["page_count"] or 0) > 0:
        raise HTTPException(status_code=400, detail="This page does not exist.")
    source = {"page": new.page, "quote": " ".join(new.quote.split()), "marks": [m.model_dump() for m in new.marks]}
    return {"id": await db.save_highlight(paper_id, source), "source": source, "note": ""}


@router.put("/{paper_id}/highlights/{highlight_id}")
async def write_note(paper_id: int, highlight_id: int, text: NoteText):
    """Save the note beside a highlight."""
    if not await db.update_highlight(paper_id, highlight_id, text.note.strip()):
        raise HTTPException(status_code=404, detail="This highlight no longer exists.")
    return {"message": "Saved"}


@router.delete("/{paper_id}/highlights/{highlight_id}")
async def delete_highlight(paper_id: int, highlight_id: int):
    """Delete a highlight and its note."""
    await db.delete_highlight(paper_id, highlight_id)
    return {"message": "Deleted"}


@router.get("/{paper_id}/quiz")
async def get_quiz(paper_id: int):
    """The last quiz about this paper, or an empty list."""
    return json.loads((await find_paper(paper_id)).get("quiz_json") or "[]")


@router.post("/{paper_id}/quiz")
async def new_quiz(paper_id: int):
    """Write a new quiz, without the questions of the last one."""
    paper = await find_paper(paper_id)
    analysis = load_analysis(paper)
    if not analysis:
        raise HTTPException(status_code=400, detail="The paper must be read first.")
    quiz = await make_quiz(paper["title"], analysis, json.loads(paper.get("quiz_json") or "[]"))
    await db.save_quiz(paper_id, json.dumps(quiz))
    return quiz
