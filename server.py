"""
FastAPI server for the Text-to-SQL dashboard.
Serves the frontend and exposes SSE endpoints for the query pipeline.
"""
import json
import asyncio

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from database import init_database, get_engine, get_db_schema
from agent import run_query_pipeline

app = FastAPI(title="Text-to-SQL Helper", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize demo DB on startup
@app.on_event("startup")
async def startup():
    init_database()
    print("✓ Demo database ready")


# Serve static files
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/", response_class=HTMLResponse)
async def root():
    with open("static/index.html", "r") as f:
        return HTMLResponse(content=f.read())


@app.get("/api/health")
async def health():
    return {"status": "ok", "model": "minimax-m2.5:cloud"}


@app.get("/api/schema")
async def schema():
    engine = get_engine()
    return get_db_schema(engine)


@app.post("/api/query")
async def query(request: Request):
    """SSE endpoint — streams pipeline events as server-sent events."""
    body = await request.json()
    natural_query = body.get("query", "")

    if not natural_query.strip():
        return {"error": "Empty query"}

    async def event_stream():
        try:
            async for event in run_query_pipeline(natural_query):
                data = json.dumps(event, default=str)
                yield f"data: {data}\n\n"
                # Small delay for non-streaming events so the UI can animate
                if event.get("status") != "streaming":
                    await asyncio.sleep(0.15)
            yield "data: {\"stage\": \"end\", \"status\": \"done\"}\n\n"
        except Exception as e:
            error_event = json.dumps({"stage": "error", "status": "error", "data": {"error": str(e)}})
            yield f"data: {error_event}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server:app", host="0.0.0.0", port=8000, reload=True)
