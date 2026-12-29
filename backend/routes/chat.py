"""Questions and answers about a paper."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.database.db import clear_chat_history, get_all_papers, get_chat_history, save_chat
from backend.routes.papers import find_paper, paper_pages
from backend.services import chat_engine
from backend.services.analyzer import load_analysis

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatMessageRequest(BaseModel):
    message: str


def check_question(request: ChatMessageRequest) -> str:
    question = request.message.strip()
    if not question or len(question) > 2000:
        raise HTTPException(status_code=400, detail="Write a question of up to 2,000 characters.")
    return question


@router.post("/all")
async def ask_all_papers(request: ChatMessageRequest):
    """Ask one question across every paper."""
    question = check_question(request)
    papers = []
    for row in await get_all_papers():
        paper = await find_paper(row["id"])
        papers.append({
            "id": paper["id"], "title": paper["title"],
            "pages": await paper_pages(paper), "analysis": load_analysis(paper),
        })
    if not papers:
        raise HTTPException(status_code=400, detail="Add a paper first.")
    result = await chat_engine.ask_all(papers, await get_chat_history(None), question)
    await save_chat(None, question, result["answer"], result["sources"])
    return result


@router.get("/all/history")
async def get_all_history():
    """The chat about all papers, without links to deleted papers."""
    kept = {p["id"] for p in await get_all_papers()}
    return [{**m, "sources": [s for s in m["sources"] if s["paper_id"] in kept]} for m in await get_chat_history(None)]


@router.delete("/all")
async def clear_all_history():
    """Delete the chat about all papers."""
    await clear_chat_history(None)
    return {"message": "Chat deleted"}


@router.post("/{paper_id}")
async def send_chat_message(paper_id: int, request: ChatMessageRequest):
    """Ask a question. The answer comes with the sentences in the paper that support it."""
    paper = await find_paper(paper_id)
    question = check_question(request)
    history = await get_chat_history(paper_id)
    result = await chat_engine.ask(paper, await paper_pages(paper), load_analysis(paper), history, question)
    await save_chat(paper_id, question, result["answer"], result["sources"])
    return result


@router.get("/{paper_id}/history")
async def get_history(paper_id: int):
    """The whole chat about a paper."""
    return await get_chat_history(paper_id)


@router.delete("/{paper_id}")
async def clear_history(paper_id: int):
    """Delete the chat about a paper."""
    await clear_chat_history(paper_id)
    return {"message": "Chat deleted"}
