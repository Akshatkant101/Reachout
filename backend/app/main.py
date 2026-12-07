"""FastAPI entry point for Reachout MVP."""

from contextlib import asynccontextmanager
import threading

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app.config import get_settings
from app.db import init_db
from app.routers import emails, founders, matches, outreach, profile
from app.services.embeddings import _load_model
from app.services.llm import get_llm_health, get_provider_order, warm_ollama

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    threading.Thread(target=_load_model, daemon=True).start()
    if "ollama" in get_provider_order():
        threading.Thread(target=warm_ollama, daemon=True).start()
    yield


app = FastAPI(
    title="Reachout API",
    description="AI Cold-Email Tool for Indian Startups (MVP)",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(profile.router)
app.include_router(matches.router)
app.include_router(founders.router)
app.include_router(emails.router)
app.include_router(outreach.router)


@app.get("/health")
def health() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "ok"}


@app.get("/health/llm")
def health_llm() -> dict[str, list[dict]]:
    """Report each configured LLM provider, its model, and reachability in order."""
    return {"providers": get_llm_health()}
