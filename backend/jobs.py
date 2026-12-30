"""Reads papers in the background, so the page stays usable while a long paper is read."""

import asyncio
import json
import logging
import time

from backend.database.db import update_paper_analysis
from backend.services.analyzer import PaperAnalyzer
from backend.services.groq_client import GroqError
from backend.visitors import visitor_id

logger = logging.getLogger(__name__)
analyzer = PaperAnalyzer()
_jobs: dict[tuple[str, int], dict] = {}


def _key(paper_id: int) -> tuple[str, int]:
    """Visitors have the same paper numbers, so the visitor is part of the key."""
    return visitor_id(), paper_id


def is_running(paper_id: int) -> bool:
    return _jobs.get(_key(paper_id), {}).get("state") == "running"


def start(paper: dict, pages: list[dict]):
    """Start reading. After an error, parts that were already read are kept."""
    if is_running(paper["id"]):
        return
    job = _jobs.setdefault(_key(paper["id"]), {})
    job.update(state="running", error=None, writing=False, wait_until=0)

    def on_wait(seconds: float):
        job["wait_until"] = time.monotonic() + seconds if seconds else 0

    job["on_wait"] = on_wait
    job["task"] = asyncio.create_task(_run(paper, pages, job))


async def _run(paper: dict, pages: list[dict], job: dict):
    try:
        analysis = await analyzer.analyze(paper["title"], pages, job)
        await update_paper_analysis(paper["id"], json.dumps(analysis))
        _jobs.pop(_key(paper["id"]), None)
    except GroqError as e:
        job.update(state="failed", error=str(e))
    except Exception:
        logger.exception("Reading the paper failed")
        job.update(state="failed", error="Something went wrong while reading this paper. Try again.")


def stop(paper_id: int):
    job = _jobs.pop(_key(paper_id), None)
    if job and job.get("task"):
        job["task"].cancel()


def progress(paper_id: int) -> dict:
    job = _jobs.get(_key(paper_id))
    if not job:
        return {"state": "idle"}
    return {
        "state": job["state"],
        "steps": job.get("steps", []),
        "writing": job["writing"],
        "wait": max(0, round(job["wait_until"] - time.monotonic())) if job["wait_until"] else 0,
        "error": job["error"],
    }
