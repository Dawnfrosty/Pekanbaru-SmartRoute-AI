from datetime import datetime, timedelta, timezone
import math


WIB = timezone(timedelta(hours=7))

FLOOD_WEIGHT = 0.55
CONGESTION_WEIGHT = 0.45

FLOOD_SEVERITY_IMPACT = {
    "high": 32.0,
    "medium": 20.0,
    "low": 12.0,
}

TRAFFIC_SEVERITY_IMPACT = {
    "high": 16.0,
    "medium": 10.0,
    "low": 6.0,
}

SEVERITY_LABELS_ID = {
    "high": "Tinggi",
    "medium": "Sedang",
    "low": "Rendah",
}

RAIN_TRAFFIC_PENALTY = {
    "none": 0.0,
    "light": 5.0,
    "moderate": 10.0,
    "heavy": 15.0,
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
    """Compute approximate planar distance in meters from a point to a line segment."""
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


def _match_spots_on_route(
    spots: list[dict],
    coordinates: list[list[float]],
    severity_impacts: dict[str, float],
) -> tuple[float, list[dict]]:
    """Find spots within radius or nearby buffer of the route and sum weighted impacts."""
    matched: list[dict] = []
    raw_points = 0.0

    for spot in spots:
        dist_m = min_distance_to_route_meters(spot["lat"], spot["lng"], coordinates)
        radius_m = float(spot.get("radius_meters", 350))
        severity = spot.get("severity", "medium")
        base_impact = severity_impacts.get(severity, 10.0)

        if dist_m <= radius_m:
            proximity_factor = 1.0
            impact_type = "melintasi zona rawan"
        elif dist_m <= radius_m + NEARBY_BUFFER_METERS:
            proximity_factor = 0.45
            impact_type = "mendekati zona rawan"
        else:
            continue

        raw_points += base_impact * proximity_factor
        matched.append(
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

    matched.sort(key=lambda item: item["distance_meters"])
    return raw_points, matched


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
        return 16.0, f"Jam sibuk pagi ({hour_wib:02d}:00 WIB) menambah potensi kepadatan."
    if 16 <= hour_wib <= 19:
        return 16.0, f"Jam sibuk sore ({hour_wib:02d}:00 WIB) menambah potensi kepadatan."
    if 11 <= hour_wib <= 14:
        return 9.0, f"Aktivitas siang ({hour_wib:02d}:00 WIB) memberi kepadatan lalu lintas sedang."
    return 4.0, f"Di luar jam puncak utama ({hour_wib:02d}:00 WIB) sehingga tekanan lalu lintas lebih ringan."


def _format_spot_summary(matched: list[dict]) -> str:
    summary = ", ".join(
        f"{spot['name']} ({spot['severity_label']}, {spot['distance_meters']} m)"
        for spot in matched[:3]
    )
    extra = f" (+{len(matched) - 3} titik lain)" if len(matched) > 3 else ""
    return f"{summary}{extra}"


def score_route(
    route: dict,
    flood_spots: list[dict],
    weather: dict,
    traffic_spots: list[dict] | None = None,
    current_hour_wib: int | None = None,
) -> dict:
    """Calculate transparent flood, congestion, and total risk scores for a single route."""
    coordinates = route.get("geometry", {}).get("coordinates", [])
    rain_level = weather.get("rain_level", "none")
    rain_multiplier = float(weather.get("rain_multiplier", 1.0))
    flood_active = rain_level != "none"

    # 1. Risiko Banjir: hanya aktif ketika sedang hujan (live maupun simulasi).
    if flood_active:
        raw_flood_points, matched_flood_spots = _match_spots_on_route(
            spots=flood_spots,
            coordinates=coordinates,
            severity_impacts=FLOOD_SEVERITY_IMPACT,
        )
        flood_risk_score = min(100.0, round(raw_flood_points * rain_multiplier, 1))
    else:
        matched_flood_spots = []
        flood_risk_score = 0.0

    # 2. Risiko Kemacetan: titik macet historis, kecepatan implikasi OSRM, durasi, jam WIB, dan hujan.
    raw_traffic_points, matched_traffic_spots = _match_spots_on_route(
        spots=traffic_spots or [],
        coordinates=coordinates,
        severity_impacts=TRAFFIC_SEVERITY_IMPACT,
    )
    traffic_hotspot_points = min(36.0, round(raw_traffic_points, 1))

    distance_km = float(route.get("distance_km") or 0.0)
    duration_min = max(1.0, float(route.get("duration_minutes") or 1.0))
    avg_speed_kmh = distance_km / (duration_min / 60.0)

    if avg_speed_kmh < 22.0:
        speed_points = 30.0
        speed_note = f"Kecepatan rata-rata estimasi rendah ({avg_speed_kmh:.1f} km/jam), menandakan banyak persimpangan padat."
    elif avg_speed_kmh < 30.0:
        speed_points = 20.0
        speed_note = f"Kecepatan rata-rata estimasi moderat ({avg_speed_kmh:.1f} km/jam)."
    elif avg_speed_kmh < 40.0:
        speed_points = 12.0
        speed_note = f"Kecepatan rata-rata estimasi cukup lancar ({avg_speed_kmh:.1f} km/jam)."
    else:
        speed_points = 5.0
        speed_note = f"Kecepatan rata-rata estimasi lancar ({avg_speed_kmh:.1f} km/jam)."

    duration_points = min(20.0, round(duration_min * 0.55, 1))
    hour_wib = current_hour_wib if current_hour_wib is not None else datetime.now(WIB).hour
    time_points, time_note = _time_of_day_traffic_factor(hour_wib)
    rain_traffic_points = RAIN_TRAFFIC_PENALTY.get(rain_level, 0.0)

    congestion_risk_score = min(
        100.0,
        round(
            traffic_hotspot_points
            + speed_points
            + duration_points
            + time_points
            + rain_traffic_points,
            1,
        ),
    )

    # 3. Skor Total & Kategori Risiko.
    total_risk_score = round(
        FLOOD_WEIGHT * flood_risk_score + CONGESTION_WEIGHT * congestion_risk_score,
        1,
    )
    risk_category = categorize_risk(total_risk_score)

    # 4. Faktor Penyebab yang transparan.
    factors: list[str] = []
    if not flood_active:
        factors.append(
            f"Cuaca {weather.get('condition_label', 'tidak hujan')} tanpa hujan aktif: titik rawan banjir dinonaktifkan (risiko banjir 0)."
        )
    elif matched_flood_spots:
        factors.append(
            f"Dekat/melintasi {len(matched_flood_spots)} titik rawan banjir saat {weather.get('condition_label', 'hujan').lower()} "
            f"(pengali {rain_multiplier:.2f}x): {_format_spot_summary(matched_flood_spots)}."
        )
    else:
        factors.append(
            f"Saat {weather.get('condition_label', 'hujan').lower()}, rute ini tidak melintasi titik rawan banjir pada dataset."
        )

    if matched_traffic_spots:
        factors.append(
            f"Dekat/melintasi {len(matched_traffic_spots)} titik rawan macet historis: {_format_spot_summary(matched_traffic_spots)}."
        )
    else:
        factors.append("Tidak melintasi atau mendekati titik rawan macet utama pada dataset.")

    if rain_level != "none":
        factors.append(f"Hujan menambah potensi perlambatan lalu lintas (+{int(rain_traffic_points)} poin).")

    factors.append(speed_note)
    factors.append(time_note)

    return {
        **route,
        "avg_speed_kmh": round(avg_speed_kmh, 1),
        "flood_active": flood_active,
        "flood_risk_score": flood_risk_score,
        "congestion_risk_score": congestion_risk_score,
        "total_risk_score": total_risk_score,
        "risk_category": risk_category,
        "risk_factors": factors,
        "matched_flood_spots": matched_flood_spots,
        "matched_traffic_spots": matched_traffic_spots,
        "score_breakdown": {
            "weights": {"flood": FLOOD_WEIGHT, "congestion": CONGESTION_WEIGHT},
            "rain_multiplier": rain_multiplier,
            "traffic_hotspot_points": traffic_hotspot_points,
            "hour_wib": hour_wib,
        },
    }


def evaluate_and_rank_routes(
    routes: list[dict],
    flood_spots: list[dict],
    weather: dict,
    traffic_spots: list[dict] | None = None,
    current_hour_wib: int | None = None,
) -> list[dict]:
    """Score all route alternatives and sort ascending by total_risk_score."""
    scored = [
        score_route(
            route=route,
            flood_spots=flood_spots,
            weather=weather,
            traffic_spots=traffic_spots,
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
