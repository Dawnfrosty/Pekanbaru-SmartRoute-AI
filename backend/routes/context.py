from fastapi import APIRouter, Query

from backend.services.flood_service import get_flood_dataset
from backend.services.traffic_service import get_traffic_dataset
from backend.services.weather_service import WeatherMode, get_pekanbaru_weather


router = APIRouter()


@router.get("/weather")
async def weather_status(
    weather_mode: WeatherMode = Query(
        "live",
        description="Weather mode: live (Open-Meteo), rain_light (demo), or rain_heavy (demo).",
    ),
) -> dict:
    """Return current Pekanbaru weather (or demo simulation) with safe API fallback."""
    return await get_pekanbaru_weather(weather_mode=weather_mode)


@router.get("/flood-spots")
async def flood_spots() -> dict:
    """Return the historical/simulated flood-prone spots dataset in Pekanbaru."""
    return get_flood_dataset()


@router.get("/traffic-spots")
async def traffic_spots() -> dict:
    """Return the historical/simulated congestion hotspots dataset in Pekanbaru."""
    return get_traffic_dataset()
