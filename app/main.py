import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.core.clickhouse import close_client
from app.routers import analytics, chat, composio

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.routers.chat import _session_users
    from app.services.persistence import ensure_tables, get_active_sessions

    ensure_tables()
    for s in get_active_sessions():
        _session_users[s["session_id"]] = s["user_id"]
    logger.info("Restored %d session mappings from ClickHouse", len(_session_users))

    yield
    close_client()


app = FastAPI(title="ClickHouse Analytics Agent", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(analytics.router)
app.include_router(chat.router)
app.include_router(composio.router)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def root() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/hex")
def hex_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "hex.html")
