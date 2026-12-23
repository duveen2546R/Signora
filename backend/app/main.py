from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app.api.v1 import analysis, captures, live, rigs, signs, speech, subtitle_translation, transcript_equivalence, translate, video
from app.core.config import settings
from app.core.db import init_db
from app.services import video_plan_service


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    # A plan a previous run was preparing can never finish; fail it so a retry starts afresh.
    video_plan_service.recover_interrupted_plans()
    yield
    # Ctrl+C: stop composing at the next caption unit instead of holding the shutdown open.
    video_plan_service.stop_preparations()


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

# Composed sentences are long runs of smooth numeric series and compress to a fraction of their
# size; without this a three-sign sentence is over a megabyte of JSON.
app.add_middleware(GZipMiddleware, minimum_size=1024)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in (rigs.router, captures.router, signs.router, translate.router, live.router, speech.router, video.router, analysis.router, subtitle_translation.router, transcript_equivalence.router):
    app.include_router(router, prefix="/api/v1")


@app.get("/api/v1/health")
def health():
    return {"status": "ok", "app": settings.app_name}
