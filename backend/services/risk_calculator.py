from datetime import datetime, timedelta, timezone
import math


WIB = timezone(timedelta(hours=7))

FLOOD_WEIGHT = 0.55
CONGESTION_WEIGHT = 0.45

SEVERITY_BASE_IMPACT = {
    "high": 32.0,
    "medium": 20.0,
    "low": 12.0,
}

SEVERITY_LABELS_ID = {
    "high": "Tinggi",
    "medium": "Sedang",
    "low": "Rendah",
}

RAIN_TRAFFIC_PENALTY = {
    "none": 0.0,
    "light": 6.0,
    "moderate": 12.0,
    "heavy": 18.0,
}

NEARBY_BUFFER_METERS = 250.0


def _point_to_segment_distance_meters(
    point_lat: float,
    point_lng: float,
    seg_a_lng: float,
    seg_a_lat: float,
    seg_b_lng: float,
    seg_b_lat: float,
) -> float:
    """Compute approximate planar distance in meters from a point to a line segment.

    Near Pekanbaru (lat ~0.5 deg), equirectangular projection is accurate within <0.2%
    over city-scale segments and keeps the calculation fast and dependency-free.
    """
    meters_per_lat = 111_320.0
    meters_per_lng = 111_320.0 * math.cos(math.radians(point_lat))

    ax = (seg_a_lng - point_lng) * meters_per_lng
    ay = (seg_a_lat - point_lat) * meters_per_lat
    bx = (seg_b_lng - point_lng) * meters_per_lng
    by = (seg_b_lat - point_lat) * meters_per_lat

    dx = bx - ax
    dy = by - ay
    seg_len_sq = dx * dx + dy * dy

    if seg_len_sq == 0.0:
        return math.hypot(ax, ay)

    t = max(0.0, min(1.0, -(ax * dx + ay * dy) / seg_len_sq))
    closest_x = ax + t * dx
    closest_y = ay + t * dy
    return math.hypot(closest_x, closest_y)


def min_distance_to_route_meters(
    spot_lat: float,
    spot_lng: float,
    coordinates: list[list[float]],
) -> float:
    """Find minimum distance in meters from a point to a GeoJSON LineString."""
    if not coordinates:
        return float("inf")
    if len(coordinates) == 1:
        lng, lat = coordinates[0]
        return _point_to_segment_distance_meters(spot_lat, spot_lng, lng, lat, lng, lat)

    min_dist = float("inf")
    for idx in range(len(coordinates) - 1):
        a_lng, a_lat = coordinates[idx]
        b_lng, b_lat = coordinates[idx + 1]
        dist = _point_to_segment_distance_meters(spot_lat, spot_lng, a_lng, a_lat, b_lng, b_lat)
        if dist < min_dist:
            min_dist = dist
    return min_dist


def categorize_risk(score: float) -> str:
    """Categorize a 0-100 risk score into Rendah, Sedang, or Tinggi."""
    if score < 35.0:
        return "Rendah"
    if score < 65.0:
        return "Sedang"
    return "Tinggi"


def _time_of_day_traffic_factor(hour_wib: int) -> tuple[float, str]:
    """Return congestion score contribution and description for local WIB hour."""
    if 7 <= hour_wib <= 9:
        return 20.0, f"Jam sibuk pagi ({hour_wib:02d}:00 WIB) menambah potensi kepadatan."
    if 16 <= hour_wib <= 19:
        return 20.0, f"Jam sibuk sore ({hour_wib:02d}:00 WIB) menambah potensi kepadatan."
    if 11 <= hour_wib <= 14:
        return 10.0, f"Aktivitas siang ({hour_wib:02d}:00 WIB) memberi kepadatan lalu lintas sedang."
    return 4.0, f"Di luar jam puncak utama ({hour_wib:02d}:00 WIB) sehingga tekanan lalu lintas lebih ringan."


def score_route(
    route: dict,
    flood_spots: list[dict],
    weather: dict,
    current_hour_wib: int | None = None,
) -> dict:
    """Calculate transparent flood, congestion, and total risk scores for a single route."""
    coordinates = route.get("geometry", {}).get("coordinates", [])
    rain_level = weather.get("rain_level", "none")
    rain_multiplier = float(weather.get("rain_multiplier", 1.0))

    # 1. Risiko Banjir: jarak rute ke titik rawan banjir historis x pengali cuaca hujan.
    matched_spots: list[dict] = []
    raw_flood_points = 0.0

    for spot in flood_spots:
        dist_m = min_distance_to_route_meters(spot["lat"], spot["lng"], coordinates)
        radius_m = float(spot.get("radius_meters", 350))
        severity = spot.get("severity", "medium")
        base_impact = SEVERITY_BASE_IMPACT.get(severity, 20.0)

        if dist_m <= radius_m:
            proximity_factor = 1.0
            impact_type = "melintasi zona rawan"
        elif dist_m <= radius_m + NEARBY_BUFFER_METERS:
            proximity_factor = 0.45
            impact_type = "mendekati zona rawan"
        else:
            continue

        raw_flood_points += base_impact * proximity_factor
        matched_spots.append(
            {
                "id": spot["id"],
                "name": spot["name"],
                "area": spot.get("area", ""),
                "severity": severity,
                "severity_label": SEVERITY_LABELS_ID.get(severity, severity),
                "distance_meters": round(dist_m),
                "impact_type": impact_type,
            }
        )

    matched_spots.sort(key=lambda item: item["distance_meters"])
    flood_risk_score = min(100.0, round(raw_flood_points * rain_multiplier, 1))

    # 2. Risiko Kemacetan: kecepatan rata-rata implikasi OSRM, durasi, jam sibuk WIB, dan hujan.
    distance_km = float(route.get("distance_km") or 0.0)
    duration_min = max(1.0, float(route.get("duration_minutes") or 1.0))
    avg_speed_kmh = distance_km / (duration_min / 60.0)

    if avg_speed_kmh < 22.0:
        speed_points = 35.0
        speed_note = f"Kecepatan rata-rata estimasi rendah ({avg_speed_kmh:.1f} km/jam), menandakan banyak persimpangan padat."
    elif avg_speed_kmh < 30.0:
        speed_points = 24.0
        speed_note = f"Kecepatan rata-rata estimasi moderat ({avg_speed_kmh:.1f} km/jam)."
    elif avg_speed_kmh < 40.0:
        speed_points = 14.0
        speed_note = f"Kecepatan rata-rata estimasi cukup lancar ({avg_speed_kmh:.1f} km/jam)."
    else:
        speed_points = 6.0
        speed_note = f"Kecepatan rata-rata estimasi lancar ({avg_speed_kmh:.1f} km/jam)."

    duration_points = min(25.0, round(duration_min * 0.65, 1))
    hour_wib = current_hour_wib if current_hour_wib is not None else datetime.now(WIB).hour
    time_points, time_note = _time_of_day_traffic_factor(hour_wib)
    rain_traffic_points = RAIN_TRAFFIC_PENALTY.get(rain_level, 0.0)

    congestion_risk_score = min(
        100.0,
        round(speed_points + duration_points + time_points + rain_traffic_points, 1),
    )

    # 3. Skor Total & Kategori Risiko.
    total_risk_score = round(
        FLOOD_WEIGHT * flood_risk_score + CONGESTION_WEIGHT * congestion_risk_score,
        1,
    )
    risk_category = categorize_risk(total_risk_score)

    # 4. Faktor Penyebab yang transparan.
    factors: list[str] = []
    if matched_spots:
        spot_summary = ", ".join(
            f"{spot['name']} ({spot['severity_label']}, {spot['distance_meters']} m)"
            for spot in matched_spots[:3]
        )
        extra = f" (+{len(matched_spots) - 3} titik lain)" if len(matched_spots) > 3 else ""
        factors.append(
            f"Dekat/melintasi {len(matched_spots)} titik rawan banjir historis: {spot_summary}{extra}."
        )
    else:
        factors.append("Tidak melintasi atau mendekati titik rawan banjir historis pada dataset.")

    if rain_level != "none":
        factors.append(
            f"Kondisi cuaca {weather.get('condition_label', 'hujan')} menaikkan faktor banjir ({rain_multiplier:.2f}x) dan kepadatan (+{int(rain_traffic_points)} poin)."
        )
    else:
        factors.append(
            f"Cuaca {weather.get('condition_label', 'tidak hujan')} menjaga faktor pengali banjir di angka dasar (1.00x)."
        )

    factors.append(speed_note)
    factors.append(time_note)

    return {
        **route,
        "avg_speed_kmh": round(avg_speed_kmh, 1),
        "flood_risk_score": flood_risk_score,
        "congestion_risk_score": congestion_risk_score,
        "total_risk_score": total_risk_score,
        "risk_category": risk_category,
        "risk_factors": factors,
        "matched_flood_spots": matched_spots,
        "score_breakdown": {
            "weights": {"flood": FLOOD_WEIGHT, "congestion": CONGESTION_WEIGHT},
            "rain_multiplier": rain_multiplier,
            "hour_wib": hour_wib,
        },
    }


def evaluate_and_rank_routes(
    routes: list[dict],
    flood_spots: list[dict],
    weather: dict,
    current_hour_wib: int | None = None,
) -> list[dict]:
    """Score all route alternatives and sort ascending by total_risk_score."""
    scored = [
        score_route(
            route=route,
            flood_spots=flood_spots,
            weather=weather,
            current_hour_wib=current_hour_wib,
        )
        for route in routes
    ]

    scored.sort(
        key=lambda item: (
            item["total_risk_score"],
            item["duration_seconds"],
            item["distance_meters"],
        )
    )

    for index, route in enumerate(scored):
        route["rank"] = index + 1
        route["is_recommended"] = index == 0

    return scored
