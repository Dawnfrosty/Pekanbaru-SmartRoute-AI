from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

from backend.routes.ai import router as ai_router
from backend.routes.context import router as context_router
from backend.routes.health import router as health_router
from backend.routes.routing import router as routing_router


FRONTEND_DIR = PROJECT_ROOT / "frontend"

app = FastAPI(
    title="Pekanbaru SmartRoute AI",
    description="Analisis rute alternatif Pekanbaru dengan data cuaca, titik rawan banjir historis, kalkulator risiko, dan penjelasan AI.",
    version="0.2.0",
)

app.include_router(health_router, prefix="/api", tags=["system"])
app.include_router(context_router, prefix="/api", tags=["context"])
app.include_router(routing_router, prefix="/api", tags=["routing"])
app.include_router(ai_router, prefix="/api", tags=["ai"])

# Keep this last so that API endpoints are never treated as static files.
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
