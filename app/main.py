"""The BJJ Coach API and page."""
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from . import config
from .index import Index

state = {}


@asynccontextmanager
async def lifespan(app):
    if "index" not in state:  # tests put a fake one in first
        state["index"] = Index(config.DATA_DIR)
    yield


app = FastAPI(title="BJJ Coach", lifespan=lifespan, docs_url=None, redoc_url=None)
app.add_middleware(CORSMiddleware, allow_origins=config.ALLOWED_ORIGINS,
                   allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type"])


def index() -> Index:
    return state["index"]


@app.get("/api/info")
def info():
    i = index()
    return {"videos": i.info["videos"], "windows": i.info["windows"], "built": i.info["built"]}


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


# the page itself, last so the API routes win
app.mount("/", StaticFiles(directory=config.ROOT / "web", html=True), name="web")
