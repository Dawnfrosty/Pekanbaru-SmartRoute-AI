from fastapi import APIRouter, HTTPException, Query

from backend.services.flood_service import get_flood_dataset
from backend.services.osrm_service import OSRMServiceError, get_route_alternatives
from backend.services.risk_calculator import evaluate_and_rank_routes
from backend.services.traffic_service import get_traffic_dataset
from backend.services.weather_service import WeatherMode, get_pekanbaru_weather


router = APIRouter()


@router.get("/routes")
async def route_alternatives(
    source_lat: float = Query(..., ge=-90, le=90, description="Origin latitude"),
    source_lng: float = Query(..., ge=-180, le=180, description="Origin longitude"),
    destination_lat: float = Query(..., ge=-90, le=90, description="Destination latitude"),
    destination_lng: float = Query(..., ge=-180, le=180, description="Destination longitude"),
    weather_mode: WeatherMode = Query(
        "live",
        description="Weather mode: live (Open-Meteo), rain_light (demo), or rain_heavy (demo).",
    ),
) -> dict:
    """Fetch OSRM routes, compute flood & congestion risks, and rank best recommendation."""
    try:
        raw_routes = await get_route_alternatives(
            source_lat=source_lat,
            source_lng=source_lng,
            destination_lat=destination_lat,
            destination_lng=destination_lng,
        )
    except OSRMServiceError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error

    weather = await get_pekanbaru_weather(weather_mode=weather_mode)
    flood_dataset = get_flood_dataset()
    traffic_dataset = get_traffic_dataset()
    ranked_routes = evaluate_and_rank_routes(
        routes=raw_routes,
        flood_spots=flood_dataset["spots"],
        weather=weather,
        traffic_spots=traffic_dataset["spots"],
    )

    recommended = ranked_routes[0] if ranked_routes else None

    return {
        "source": {"lat": source_lat, "lng": source_lng},
        "destination": {"lat": destination_lat, "lng": destination_lng},
        "weather": weather,
        "flood_active": weather.get("rain_level", "none") != "none",
        "flood_metadata": flood_dataset["metadata"],
        "traffic_metadata": traffic_dataset["metadata"],
        "recommended_route_id": recommended["id"] if recommended else None,
        "routes": ranked_routes,
        "data_notice": (
            "Durasi adalah estimasi OSRM (tanpa sensor lalu lintas real-time) dan titik banjir/macet bersifat historis/simulasi."
        ),
    }
