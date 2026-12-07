import os

import httpx


DEFAULT_OSRM_BASE_URL = "https://router.project-osrm.org"


class OSRMServiceError(Exception):
    """Raised when OSRM cannot provide usable route data."""


def _base_url() -> str:
    return os.getenv("OSRM_BASE_URL", DEFAULT_OSRM_BASE_URL).rstrip("/")


async def get_route_alternatives(
    source_lat: float,
    source_lng: float,
    destination_lat: float,
    destination_lng: float,
) -> list[dict]:
    """Fetch driving routes and reshape OSRM's response for the frontend."""
    coordinates = f"{source_lng},{source_lat};{destination_lng},{destination_lat}"
    url = f"{_base_url()}/route/v1/driving/{coordinates}"
    params = {
        "alternatives": "3",
        "overview": "full",
        "geometries": "geojson",
        "steps": "false",
    }

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(url, params=params)
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPError as error:
        raise OSRMServiceError("Unable to reach the routing service. Please try again.") from error
    except ValueError as error:
        raise OSRMServiceError("The routing service returned invalid data.") from error

    if payload.get("code") != "Ok" or not payload.get("routes"):
        message = payload.get("message", "No driving route was found for these points.")
        raise OSRMServiceError(message)

    routes = []
    for index, route in enumerate(payload["routes"][:3], start=1):
        geometry = route.get("geometry", {})
        coordinates = geometry.get("coordinates", [])
        if not coordinates:
            continue

        routes.append(
            {
                "id": f"route-{index}",
                "name": f"Rute {index}",
                "distance_meters": round(route["distance"], 1),
                "distance_km": round(route["distance"] / 1000, 1),
                "duration_seconds": round(route["duration"]),
                "duration_minutes": max(1, round(route["duration"] / 60)),
                "geometry": {"type": "LineString", "coordinates": coordinates},
            }
        )

    if not routes:
        raise OSRMServiceError("The routing service did not return a usable route.")

    return routes
