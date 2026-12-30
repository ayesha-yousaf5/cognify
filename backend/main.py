import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from backend import config
from backend.database.db import init_db
from backend.routes.papers import router as papers_router
from backend.routes.analysis import router as analysis_router
from backend.routes.chat import router as chat_router
from backend.routes.compare import router as compare_router
from backend.routes.study import router as study_router
from backend.services.groq_client import GroqError, free_requests_left
from backend.visitors import Visitors, visitor_id

@asynccontextmanager
async def lifespan(app):
    """Runs once at the start."""
    if not config.PUBLIC:           # on the public website, every visitor has a database
        await init_db()
        print("Database initialized.")
    print("Cognify AI Research Paper Explorer is ready.")
    yield


app = FastAPI(
    lifespan=lifespan,
    title="Cognify",
    description="AI Research Paper Explorer",
    openapi_url=None if config.PUBLIC else "/openapi.json",
)
app.add_middleware(Visitors)


@app.exception_handler(GroqError)
async def groq_error(request, error: GroqError):
    """Show the user why the AI could not answer."""
    return JSONResponse(status_code=400, content={"detail": str(error)})      # some hosts hide the text of 502

# Include Routers
app.include_router(papers_router)
app.include_router(analysis_router)
app.include_router(chat_router)
app.include_router(compare_router)
app.include_router(study_router)

# Health Check Endpoint
@app.get("/api/health")
async def health_check():
    """Basic health check endpoint."""
    return {"status": "ok", "version": "1.0.0"}

@app.get("/api/session")
async def session():
    """What the page needs to know. In an envelope, this also starts a visitor's private space."""
    if config.PUBLIC and not visitor_id():
        return {"public": True}
    return {
        "public": config.PUBLIC, "max_mb": config.MAX_FILE_SIZE_MB,
        "free_left": free_requests_left() if config.PUBLIC else None,
        "visitor": visitor_id() or None,
    }

# Mount Static Files
frontend_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend")
if os.path.exists(frontend_path):
    app.mount("/", StaticFiles(directory=frontend_path, html=True), name="frontend")
else:
    print(f"Warning: Frontend directory {frontend_path} not found.")

if __name__ == "__main__":
    import uvicorn
    from backend.config import HOST, PORT
    uvicorn.run("backend.main:app", host=HOST, port=PORT, reload=not config.PUBLIC)
