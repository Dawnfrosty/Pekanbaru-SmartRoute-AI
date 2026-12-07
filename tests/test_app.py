import os
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient

from backend.main import app
from backend.services.ai_service import explain_route_recommendation
from backend.services.flood_service import get_flood_dataset
from backend.services.risk_calculator import evaluate_and_rank_routes
from backend.services.traffic_service import get_traffic_dataset
from backend.services.weather_service import build_simulated_weather, get_pekanbaru_weather


class SmartRouteTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_health_endpoint(self) -> None:
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_flood_spots_dataset_and_endpoint(self) -> None:
        response = self.client.get("/api/flood-spots")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["metadata"]["is_simulated"])
        self.assertIn("historis/simulasi", data["metadata"]["notice"].lower())
        self.assertGreaterEqual(len(data["spots"]), 5)

    def test_traffic_spots_dataset_and_endpoint(self) -> None:
        response = self.client.get("/api/traffic-spots")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["metadata"]["is_simulated"])
        self.assertIn("historis/simulasi", data["metadata"]["notice"].lower())
        self.assertGreaterEqual(len(data["spots"]), 5)

    def test_weather_simulated_mode(self) -> None:
        response = self.client.get("/api/weather?weather_mode=rain_heavy")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["is_simulated"])
        self.assertEqual(data["rain_level"], "heavy")
        self.assertGreater(data["rain_multiplier"], 1.0)

    async def test_weather_api_failure_returns_safe_fallback(self) -> None:
        with patch("backend.services.weather_service.httpx.AsyncClient.get", side_effect=httpx.ConnectError("offline")):
            weather = await get_pekanbaru_weather("live")

        self.assertEqual(weather["status"], "fallback")
        self.assertTrue(weather["is_fallback"])
        self.assertEqual(weather["rain_level"], "none")
        self.assertEqual(weather["rain_multiplier"], 1.0)

    def test_risk_calculator_ranks_lowest_total_score_first(self) -> None:
        flood_spots = get_flood_dataset()["spots"]
        traffic_spots = get_traffic_dataset()["spots"]
        weather = build_simulated_weather("rain_heavy")

        # Route A passes directly over Simpang Panam (0.4648, 101.3878) and Simpang SKA (0.4995, 101.4184).
        # Route B stays well east of flood & traffic spots.
        raw_routes = [
            {
                "id": "route-1",
                "name": "Rute 1",
                "distance_meters": 9000.0,
                "distance_km": 9.0,
                "duration_seconds": 1500,
                "duration_minutes": 25,
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[101.3878, 0.4648], [101.4184, 0.4995]],
                },
            },
            {
                "id": "route-2",
                "name": "Rute 2",
                "distance_meters": 10500.0,
                "distance_km": 10.5,
                "duration_seconds": 1080,
                "duration_minutes": 18,
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[101.5100, 0.4800], [101.5200, 0.5100]],
                },
            },
        ]

        ranked = evaluate_and_rank_routes(
            routes=raw_routes,
            flood_spots=flood_spots,
            traffic_spots=traffic_spots,
            weather=weather,
            current_hour_wib=10,
        )

        self.assertEqual(ranked[0]["id"], "route-2")
        self.assertTrue(ranked[0]["is_recommended"])
        self.assertFalse(ranked[1]["is_recommended"])
        self.assertLess(ranked[0]["total_risk_score"], ranked[1]["total_risk_score"])
        self.assertGreater(ranked[1]["flood_risk_score"], ranked[0]["flood_risk_score"])
        self.assertTrue(ranked[1]["matched_traffic_spots"])
        self.assertIn(ranked[0]["risk_category"], ("Rendah", "Sedang", "Tinggi"))
        self.assertTrue(ranked[0]["risk_factors"])

    def test_risk_calculator_disables_flood_when_not_raining(self) -> None:
        flood_spots = get_flood_dataset()["spots"]
        traffic_spots = get_traffic_dataset()["spots"]
        dry_weather = {
            "condition_label": "Cerah",
            "rain_level": "none",
            "rain_multiplier": 1.0,
        }
        routes = [
            {
                "id": "route-1",
                "name": "Rute 1",
                "distance_meters": 6000.0,
                "distance_km": 6.0,
                "duration_seconds": 900,
                "duration_minutes": 15,
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[101.3878, 0.4648], [101.4184, 0.4995]],
                },
            }
        ]

        ranked = evaluate_and_rank_routes(
            routes=routes,
            flood_spots=flood_spots,
            traffic_spots=traffic_spots,
            weather=dry_weather,
            current_hour_wib=8,
        )

        self.assertFalse(ranked[0]["flood_active"])
        self.assertEqual(ranked[0]["flood_risk_score"], 0.0)
        self.assertEqual(ranked[0]["matched_flood_spots"], [])
        self.assertTrue(ranked[0]["matched_traffic_spots"])
        self.assertGreater(ranked[0]["congestion_risk_score"], 0.0)

    async def test_ai_explanation_primary_backup_and_local_fallback(self) -> None:
        weather = build_simulated_weather("rain_light")
        routes = [
            {
                "id": "route-1",
                "name": "Rute 1",
                "rank": 1,
                "is_recommended": True,
                "distance_km": 7.4,
                "duration_minutes": 14,
                "flood_risk_score": 12.5,
                "congestion_risk_score": 28.0,
                "total_risk_score": 19.5,
                "risk_category": "Rendah",
                "risk_factors": ["Tidak melintasi titik rawan banjir."],
                "matched_flood_spots": [],
            },
            {
                "id": "route-2",
                "name": "Rute 2",
                "rank": 2,
                "is_recommended": False,
                "distance_km": 8.1,
                "duration_minutes": 19,
                "flood_risk_score": 40.0,
                "congestion_risk_score": 38.0,
                "total_risk_score": 39.1,
                "risk_category": "Sedang",
                "risk_factors": ["Mendekati titik rawan banjir."],
                "matched_flood_spots": [],
            },
        ]

        # 1. No API keys -> local fallback
        with patch.dict(os.environ, {"GEMINI_API_KEY": "", "GROQ_API_KEY": ""}, clear=False):
            local_res = await explain_route_recommendation(weather, routes)
        self.assertEqual(local_res["provider"], "local_fallback")
        self.assertTrue(local_res["is_fallback"])
        self.assertIn("Rute 1", local_res["explanation"])

        # 2. Gemini succeeds -> primary Gemini
        with (
            patch.dict(os.environ, {"GEMINI_API_KEY": "fake-gemini", "GROQ_API_KEY": "fake-groq"}, clear=False),
            patch("backend.services.ai_service._call_gemini", new=AsyncMock(return_value="Penjelasan dari Gemini.")),
            patch("backend.services.ai_service._call_groq", new=AsyncMock(return_value="Penjelasan dari Groq.")),
        ):
            gemini_res = await explain_route_recommendation(weather, routes)
        self.assertEqual(gemini_res["provider"], "gemini")
        self.assertFalse(gemini_res["is_fallback"])
        self.assertEqual(gemini_res["explanation"], "Penjelasan dari Gemini.")

        # 3. Gemini fails -> backup Groq
        with (
            patch.dict(os.environ, {"GEMINI_API_KEY": "fake-gemini", "GROQ_API_KEY": "fake-groq"}, clear=False),
            patch("backend.services.ai_service._call_gemini", new=AsyncMock(side_effect=ValueError("quota"))),
            patch("backend.services.ai_service._call_groq", new=AsyncMock(return_value="Penjelasan dari Groq.")),
        ):
            groq_res = await explain_route_recommendation(weather, routes)
        self.assertEqual(groq_res["provider"], "groq")
        self.assertTrue(groq_res["is_fallback"])
        self.assertEqual(groq_res["explanation"], "Penjelasan dari Groq.")

    def test_routes_endpoint_integration_with_mocked_osrm(self) -> None:
        mock_routes = [
            {
                "id": "route-1",
                "name": "Rute 1",
                "distance_meters": 6200.0,
                "distance_km": 6.2,
                "duration_seconds": 900,
                "duration_minutes": 15,
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[101.4478, 0.5071], [101.4184, 0.4995]],
                },
            },
            {
                "id": "route-2",
                "name": "Rute 2",
                "distance_meters": 6800.0,
                "distance_km": 6.8,
                "duration_seconds": 780,
                "duration_minutes": 13,
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[101.4900, 0.5000], [101.5100, 0.5200]],
                },
            },
        ]

        with patch("backend.routes.routing.get_route_alternatives", new=AsyncMock(return_value=mock_routes)):
            response = self.client.get(
                "/api/routes?source_lat=0.5071&source_lng=101.4478&destination_lat=0.4995&destination_lng=101.4184&weather_mode=rain_heavy"
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["recommended_route_id"], payload["routes"][0]["id"])
        self.assertTrue(payload["routes"][0]["is_recommended"])
        self.assertLessEqual(
            payload["routes"][0]["total_risk_score"],
            payload["routes"][1]["total_risk_score"],
        )


if __name__ == "__main__":
    unittest.main()
