"""Start reading a paper, and follow the progress."""

from fastapi import APIRouter, status

from backend import jobs
from backend.routes.papers import find_paper, paper_pages
from backend.services.analyzer import load_analysis

router = APIRouter(prefix="/api/analysis", tags=["analysis"])


@router.post("/{paper_id}/analyze", status_code=status.HTTP_202_ACCEPTED)
async def analyze_paper(paper_id: int):
    """Start reading the whole paper in the background."""
    paper = await find_paper(paper_id)
    jobs.start(paper, await paper_pages(paper))
    return jobs.progress(paper_id)


@router.get("/{paper_id}/progress")
async def get_progress(paper_id: int):
    """How far the reading is: idle, running, failed or done."""
    progress = jobs.progress(paper_id)          # first the job, then the paper: the notes are saved before a job ends
    paper = await find_paper(paper_id)
    if progress["state"] == "idle" and load_analysis(paper):
        progress["state"] = "done"
    return progress
