import os
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.database.db import init_db
from backend.routes.papers import router as papers_router
from backend.routes.analysis import router as analysis_router
from backend.routes.chat import router as chat_router
from backend.routes.compare import router as compare_router
from backend.routes.study import router as study_router
from backend.services.groq_client import GroqError

app = FastAPI(
    title="Cognify",
    description="AI Research Paper Explorer"
)


@app.exception_handler(GroqError)
async def groq_error(request, error: GroqError):
    """Show the user why the AI could not answer."""
    return JSONResponse(status_code=502, content={"detail": str(error)})

@app.on_event("startup")
async def startup_event():
    """Run startup tasks."""
    await init_db()
    print("Database initialized.")
    print("Cognify AI Research Paper Explorer is ready.")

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

# Mount Static Files
frontend_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend")
if os.path.exists(frontend_path):
    app.mount("/", StaticFiles(directory=frontend_path, html=True), name="frontend")
else:
    print(f"Warning: Frontend directory {frontend_path} not found.")

if __name__ == "__main__":
    import uvicorn
    from backend.config import HOST, PORT
    uvicorn.run("backend.main:app", host=HOST, port=PORT, reload=True)
