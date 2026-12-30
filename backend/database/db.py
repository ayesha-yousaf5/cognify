import json
import logging
import os

import aiosqlite

from backend.visitors import database_path

logger = logging.getLogger(__name__)


async def init_db():
    """Create the tables, and add what older databases are missing."""
    os.makedirs(os.path.dirname(database_path()), exist_ok=True)
    async with get_db() as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS papers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT,
                authors TEXT,
                raw_text TEXT,
                file_name TEXT,
                page_count INTEGER,
                upload_date TEXT DEFAULT CURRENT_TIMESTAMP,
                analysis_json TEXT,
                quiz_json TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS chats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                paper_id INTEGER,
                role TEXT CHECK( role IN ('user','assistant') ),
                message TEXT,
                timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
                sources_json TEXT,
                FOREIGN KEY(paper_id) REFERENCES papers(id) ON DELETE CASCADE
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS highlights (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                paper_id INTEGER NOT NULL,
                source_json TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                FOREIGN KEY(paper_id) REFERENCES papers(id) ON DELETE CASCADE
            )
        """)
        for table, column in (("chats", "sources_json"), ("papers", "quiz_json")):
            async with db.execute(f"PRAGMA table_info({table})") as cursor:
                columns = [row[1] for row in await cursor.fetchall()]
            if column not in columns:
                await db.execute(f"ALTER TABLE {table} ADD COLUMN {column} TEXT")
        await db.commit()


def get_db():
    """Return an aiosqlite connection."""
    return aiosqlite.connect(database_path())


async def save_paper(title: str, authors: str, raw_text: str, file_name: str, page_count: int) -> int:
    """Insert a new paper into the database and return its ID."""
    async with get_db() as db:
        cursor = await db.execute(
            """INSERT INTO papers (title, authors, raw_text, file_name, page_count)
               VALUES (?, ?, ?, ?, ?)""",
            (title, authors, raw_text, file_name, page_count),
        )
        await db.commit()
        return cursor.lastrowid


async def get_paper(paper_id: int) -> dict | None:
    """Fetch a paper by its ID."""
    async with get_db() as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM papers WHERE id = ?", (paper_id,)) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def get_all_papers() -> list[dict]:
    """Fetch all papers without their full text, newest first."""
    async with get_db() as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT id, title, authors, page_count, upload_date, analysis_json FROM papers ORDER BY id DESC"
        ) as cursor:
            return [dict(row) for row in await cursor.fetchall()]


async def update_paper_analysis(paper_id: int, analysis_json: str):
    """Save the analysis of a paper. An older quiz no longer fits it."""
    async with get_db() as db:
        await db.execute("UPDATE papers SET analysis_json = ?, quiz_json = NULL WHERE id = ?", (analysis_json, paper_id))
        await db.commit()


async def delete_paper(paper_id: int):
    """Delete a paper and its chat."""
    async with get_db() as db:
        await db.execute("PRAGMA foreign_keys = ON;")
        await db.execute("DELETE FROM papers WHERE id = ?", (paper_id,))
        await db.commit()


async def save_quiz(paper_id: int, quiz_json: str):
    async with get_db() as db:
        await db.execute("UPDATE papers SET quiz_json = ? WHERE id = ?", (quiz_json, paper_id))
        await db.commit()


async def get_highlights(paper_id: int) -> list[dict]:
    """The student's highlights, in the order of the paper."""
    async with get_db() as db:
        async with db.execute("SELECT id, source_json, note FROM highlights WHERE paper_id = ?", (paper_id,)) as cursor:
            found = [{"id": r[0], "source": json.loads(r[1]), "note": r[2]} for r in await cursor.fetchall()]
    return sorted(found, key=lambda h: (h["source"]["page"], h["source"]["marks"][0]["y"]))


async def save_highlight(paper_id: int, source: dict) -> int:
    async with get_db() as db:
        cursor = await db.execute(
            "INSERT INTO highlights (paper_id, source_json) VALUES (?, ?)", (paper_id, json.dumps(source))
        )
        await db.commit()
        return cursor.lastrowid


async def update_highlight(paper_id: int, highlight_id: int, note: str) -> bool:
    async with get_db() as db:
        cursor = await db.execute(
            "UPDATE highlights SET note = ? WHERE id = ? AND paper_id = ?", (note, highlight_id, paper_id)
        )
        await db.commit()
        return cursor.rowcount > 0


async def delete_highlight(paper_id: int, highlight_id: int):
    async with get_db() as db:
        await db.execute("DELETE FROM highlights WHERE id = ? AND paper_id = ?", (highlight_id, paper_id))
        await db.commit()


# In the chat functions, paper_id None means the chat about all papers.

async def save_chat(paper_id: int | None, question: str, answer: str, sources: list[dict]):
    """Save a question together with its answer."""
    async with get_db() as db:
        await db.executemany(
            "INSERT INTO chats (paper_id, role, message, sources_json) VALUES (?, ?, ?, ?)",
            [(paper_id, "user", question, None), (paper_id, "assistant", answer, json.dumps(sources))],
        )
        await db.commit()


async def get_chat_history(paper_id: int | None) -> list[dict]:
    """Fetch the chat about a paper, oldest first."""
    async with get_db() as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT role, message, sources_json FROM chats WHERE paper_id IS ? ORDER BY id", (paper_id,)
        ) as cursor:
            return [
                {"role": r["role"], "message": r["message"], "sources": json.loads(r["sources_json"] or "[]")}
                for r in await cursor.fetchall()
            ]


async def clear_chat_history(paper_id: int | None):
    """Delete the chat about a paper."""
    async with get_db() as db:
        await db.execute("DELETE FROM chats WHERE paper_id IS ?", (paper_id,))
        await db.commit()
