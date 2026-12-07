from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.services.ai_service import explain_route_recommendation


router = APIRouter()


class ExplainRequest(BaseModel):
    weather: dict = Field(..., description="Calculated weather object from /api/routes or /api/weather.")
    routes: list[dict] = Field(..., description="Scored and ranked routes from /api/routes.")
    scenario_label: str | None = Field(default=None, description="Optional label of the active demo/user scenario.")


@router.post("/explain")
async def explain_routes(payload: ExplainRequest) -> dict:
    """Generate an explanation strictly grounded in calculated route and weather data."""
    if not payload.routes:
        raise HTTPException(status_code=400, detail="Minimal satu rute diperlukan untuk membuat penjelasan.")

    # Pastikan urutan rute selalu konsisten dari skor terendah sebelum dijelaskan.
    sorted_routes = sorted(
        payload.routes,
        key=lambda item: (
            float(item.get("total_risk_score", 100.0)),
            float(item.get("duration_seconds", 0.0)),
            float(item.get("distance_meters", 0.0)),
        ),
    )
    return await explain_route_recommendation(
        weather=payload.weather,
        routes=sorted_routes,
        scenario_label=payload.scenario_label,
    )
