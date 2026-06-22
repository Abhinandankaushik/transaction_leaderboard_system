from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from .controllers.health import router as health_router
from .controllers.ranking import router as ranking_router
from .controllers.summary import router as summary_router
from .controllers.transaction import router as transaction_router
from .db import lifespan
from .errors import register_exception_handlers


BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR / "static" / "frontend"

app = FastAPI(
    title="Transaction & Ranking Service",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/v1/docs",
    redoc_url="/api/v1/redoc",
    openapi_url="/api/v1/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)


@app.get("/", include_in_schema=False)
async def root():
    # Convenience redirect so visiting the server root lands on the UI.
    return RedirectResponse(url="/api/v1/frontend/")


app.mount(
    "/api/v1/frontend",
    StaticFiles(directory=FRONTEND_DIR, html=True),
    name="frontend",
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health_router)
api_router.include_router(transaction_router)
api_router.include_router(summary_router)
api_router.include_router(ranking_router)

app.include_router(api_router)
