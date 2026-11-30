from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api import analysis, clips, export, matches, projects, segments
from backend.database.db import init_db
from backend.services.analysis_runner import analysis_manager
from backend.utils.file_utils import ensure_directories

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("valo_pov")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_directories()
    init_db()
    analysis_manager.set_event_loop(asyncio.get_running_loop())
    logger.info("Valorant POV Extractor backend started.")
    yield
    logger.info("Valorant POV Extractor backend shutting down.")


app = FastAPI(
    title="Valorant POV Extractor API",
    version="1.0.0",
    description="Local AI-assisted Valorant Mobile POV detection and clip extraction backend.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:4173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(matches.router)
app.include_router(analysis.router)
app.include_router(segments.router)
app.include_router(clips.router)
app.include_router(export.router)
app.include_router(projects.router)


@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": "Valorant POV Extractor"}
