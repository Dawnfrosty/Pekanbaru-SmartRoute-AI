from datetime import datetime, timezone, timedelta
import os
from typing import Literal

import httpx


PEKANBARU_LAT = 0.5071
PEKANBARU_LNG = 101.4478
DEFAULT_WEATHER_API_URL = "https://api.open-meteo.com/v1/forecast"
WIB = timezone(timedelta(hours=7))

WeatherMode = Literal["live", "rain_light", "rain_heavy"]

RAIN_MULTIPLIERS = {
    "none": 1.0,
    "light": 1.25,
    "moderate": 1.5,
    "heavy": 1.85,
}

# Ringkasan kode cuaca WMO (Open-Meteo) dalam Bahasa Indonesia.
WMO_WEATHER_LABELS = {
    0: ("Cerah", "none"),
    1: ("Cerah berawan", "none"),
    2: ("Berawan sebagian", "none"),
    3: ("Mendung", "none"),
    45: ("Berkabut", "none"),
    48: ("Kabut tipis", "none"),
    51: ("Gerimis ringan", "light"),
    53: ("Gerimis sedang", "light"),
    55: ("Gerimis lebat", "moderate"),
    61: ("Hujan ringan", "light"),
    63: ("Hujan sedang", "moderate"),
    65: ("Hujan deras", "heavy"),
    80: ("Hujan lokal ringan", "light"),
    81: ("Hujan lokal sedang", "moderate"),
    82: ("Hujan lokal sangat deras", "heavy"),
    95: ("Badai petir", "heavy"),
    96: ("Badai petir & hujan es", "heavy"),
    99: ("Badai petir lebat", "heavy"),
}


def _now_wib_iso() -> str:
    return datetime.now(WIB).isoformat(timespec="seconds")


def _classify_weather(weather_code: int | None, precipitation_mm: float | None) -> tuple[str, str]:
    label, rain_level = WMO_WEATHER_LABELS.get(weather_code, ("Kondisi cuaca terpantau", "none"))
    rain_mm = precipitation_mm or 0.0

    # Pastikan curah hujan terukur ikut menaikkan level bila kode WMO lebih ringan.
    if rain_mm >= 7.5:
        rain_level = "heavy"
        if "deras" not in label.lower() and "badai" not in label.lower():
            label = "Hujan deras"
    elif rain_mm >= 2.5 and rain_level in ("none", "light"):
        rain_level = "moderate"
        if "hujan" not in label.lower():
            label = "Hujan sedang"
    elif rain_mm > 0.1 and rain_level == "none":
        rain_level = "light"
        label = "Hujan ringan"

    return label, rain_level


def build_simulated_weather(mode: Literal["rain_light", "rain_heavy"]) -> dict:
    """Return an explicitly labeled simulated weather state for demo scenarios."""
    if mode == "rain_heavy":
        return {
            "status": "simulated",
            "is_fallback": False,
            "is_simulated": True,
            "mode": mode,
            "source": "simulasi-demo",
            "location": "Pekanbaru, Riau",
            "condition_label": "Simulasi Hujan Deras",
            "weather_code": 65,
            "rain_level": "heavy",
            "rain_multiplier": RAIN_MULTIPLIERS["heavy"],
            "temperature_c": 25.0,
            "precipitation_mm": 14.5,
            "wind_speed_kmh": 18.0,
            "humidity_pct": 93,
            "fetched_at": _now_wib_iso(),
            "notice": "Mode simulasi demo aktif (bukan cuaca live) untuk menguji skenario risiko banjir tinggi.",
        }

    return {
        "status": "simulated",
        "is_fallback": False,
        "is_simulated": True,
        "mode": mode,
        "source": "simulasi-demo",
        "location": "Pekanbaru, Riau",
        "condition_label": "Simulasi Hujan Ringan",
        "weather_code": 61,
        "rain_level": "light",
        "rain_multiplier": RAIN_MULTIPLIERS["light"],
        "temperature_c": 27.5,
        "precipitation_mm": 1.8,
        "wind_speed_kmh": 11.0,
        "humidity_pct": 84,
        "fetched_at": _now_wib_iso(),
        "notice": "Mode simulasi demo aktif (bukan cuaca live) untuk menguji skenario hujan ringan.",
    }


def _fallback_weather(reason: str) -> dict:
    return {
        "status": "fallback",
        "is_fallback": True,
        "is_simulated": False,
        "mode": "live",
        "source": "open-meteo (tidak tersedia)",
        "location": "Pekanbaru, Riau",
        "condition_label": "Cuaca tidak tersedia (mode aman)",
        "weather_code": None,
        "rain_level": "none",
        "rain_multiplier": RAIN_MULTIPLIERS["none"],
        "temperature_c": None,
        "precipitation_mm": None,
        "wind_speed_kmh": None,
        "humidity_pct": None,
        "fetched_at": _now_wib_iso(),
        "notice": reason,
    }


async def get_pekanbaru_weather(weather_mode: WeatherMode = "live") -> dict:
    """Fetch current Pekanbaru weather from Open-Meteo with safe fallback on API failure."""
    if weather_mode in ("rain_light", "rain_heavy"):
        return build_simulated_weather(weather_mode)

    api_url = os.getenv("WEATHER_API_URL", DEFAULT_WEATHER_API_URL)
    params = {
        "latitude": PEKANBARU_LAT,
        "longitude": PEKANBARU_LNG,
        "current": "temperature_2m,relative_humidity_2m,precipitation,rain,weather_code,wind_speed_10m",
        "timezone": "Asia/Jakarta",
    }

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.get(api_url, params=params)
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError):
        return _fallback_weather(
            "Layanan prakiraan cuaca sedang tidak dapat dijangkau. Sistem memakai kondisi dasar aman agar rute tetap dapat dihitung."
        )

    current = payload.get("current")
    if not isinstance(current, dict):
        return _fallback_weather(
            "Respons layanan cuaca tidak lengkap. Sistem memakai kondisi dasar aman."
        )

    weather_code = current.get("weather_code")
    precipitation = current.get("precipitation")
    if precipitation is None:
        precipitation = current.get("rain")

    label, rain_level = _classify_weather(weather_code, precipitation)

    return {
        "status": "ok",
        "is_fallback": False,
        "is_simulated": False,
        "mode": "live",
        "source": "Open-Meteo",
        "location": "Pekanbaru, Riau",
        "condition_label": label,
        "weather_code": weather_code,
        "rain_level": rain_level,
        "rain_multiplier": RAIN_MULTIPLIERS[rain_level],
        "temperature_c": current.get("temperature_2m"),
        "precipitation_mm": round(float(precipitation), 1) if precipitation is not None else 0.0,
        "wind_speed_kmh": current.get("wind_speed_10m"),
        "humidity_pct": current.get("relative_humidity_2m"),
        "fetched_at": current.get("time") or _now_wib_iso(),
        "notice": "Prakiraan cuaca terkini untuk wilayah Pekanbaru.",
    }
