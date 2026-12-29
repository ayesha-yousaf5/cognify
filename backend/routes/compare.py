"""Compare two papers that have been read."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.routes.papers import find_paper
from backend.services import chat_engine
from backend.services.analyzer import load_analysis

router = APIRouter(prefix="/api/compare", tags=["compare"])


class CompareRequest(BaseModel):
    paper_a_id: int
    paper_b_id: int


@router.post("/")
async def compare_papers(request: CompareRequest):
    """Compare two papers, using the notes on each."""
    a, b = await find_paper(request.paper_a_id), await find_paper(request.paper_b_id)
    notes_a, notes_b = load_analysis(a), load_analysis(b)
    if not notes_a or not notes_b:
        raise HTTPException(status_code=400, detail="Both papers must be read first.")
    return await chat_engine.compare(a["title"], notes_a, b["title"], notes_b)
