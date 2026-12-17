"""The BJJ Coach API and page."""
import json
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config
from .agent import Coach
from .index import Index

state = {}


@asynccontextmanager
async def lifespan(app):
    if "index" not in state:  # tests put a fake one in first
        state["index"] = Index(config.DATA_DIR)
    if "coach" not in state:
        from openai import OpenAI
        client = OpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY, timeout=120)
        state["coach"] = Coach(state["index"], client, config.LLM_MODEL, config.LLM_EXTRA)
    yield


app = FastAPI(title="BJJ Coach", lifespan=lifespan, docs_url=None, redoc_url=None)
app.add_middleware(CORSMiddleware, allow_origins=config.ALLOWED_ORIGINS,
                   allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type"])


def index() -> Index:
    return state["index"]


@app.get("/api/info")
def info():
    i = index()
    return {"videos": i.info["videos"], "windows": i.info["windows"], "built": i.info["built"],
            "model": state["coach"].model}


@app.get("/api/search")
def search(q: str = Query(..., min_length=1, max_length=300), only: str = Query("", max_length=100),
           n: int = Query(30, ge=1, le=60)):
    return index().search(q, only, n)


@app.get("/api/context/{clip_id}")
def context(clip_id: int):
    try:
        return index().context(clip_id)
    except KeyError:
        raise HTTPException(404, "no clip with that id")


class Message(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(max_length=8000)


class Chat(BaseModel):
    q: str = Field(min_length=1, max_length=1000)
    history: list[Message] = Field(default=[], max_length=40)
    only: str = Field(default="", max_length=100)


@app.post("/api/chat")
def chat(body: Chat):
    """Streams one JSON object per line: each tool the coach uses, the clips, then the answer bit by bit."""
    coach = state["coach"]

    def events():
        try:
            for e in coach.answer(body.q, [m.model_dump() for m in body.history], body.only):
                yield json.dumps(e) + "\n"
        except Exception as e:
            yield json.dumps({"error": f"the coach couldnt answer ({type(e).__name__}: {str(e)[:200]})"}) + "\n"
        yield json.dumps({"done": True}) + "\n"

    return StreamingResponse(events(), media_type="application/x-ndjson", headers={"Cache-Control": "no-cache"})


# the page itself, last so the API routes win
app.mount("/", StaticFiles(directory=config.ROOT / "web", html=True), name="web")
