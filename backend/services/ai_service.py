import json
import os

import httpx


DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_GROQ_MODEL = "llama-3.3-70b-versatile"

SYSTEM_PROMPT = (
    "Kamu adalah asisten penjelasan rute untuk Pekanbaru SmartRoute AI. "
    "Tugasmu HANYA menjelaskan hasil perhitungan risiko rute yang sudah diberikan dalam JSON input. "
    "ATURAN KETAT: "
    "1) Gunakan HANYA angka, skor, kategori, kondisi cuaca, dan faktor penyebab yang ada di data input. "
    "2) DILARANG mengarang skor baru, memprediksi cuaca/banjir di luar input, atau mengubah rute terbaik. "
    "3) Rute dengan 'is_recommended: true' adalah pilihan terbaik karena total_risk_score terendah. "
    "4) Jawab dalam Bahasa Indonesia yang jelas, ringkas (maksimal 4 kalimat), dan informatif untuk pengguna."
)


def _compact_context_for_llm(weather: dict, routes: list[dict], scenario_label: str | None = None) -> str:
    summary = {
        "skenario": scenario_label or "Pemilihan rute di peta Pekanbaru",
        "cuaca": {
            "kondisi": weather.get("condition_label"),
            "level_hujan": weather.get("rain_level"),
            "pengali_banjir": weather.get("rain_multiplier"),
            "suhu_c": weather.get("temperature_c"),
            "curah_hujan_mm": weather.get("precipitation_mm"),
            "sumber": weather.get("source"),
            "simulasi": bool(weather.get("is_simulated")),
        },
        "rute_terurut_dari_risiko_terendah": [
            {
                "rank": route.get("rank"),
                "name": route.get("name"),
                "is_recommended": bool(route.get("is_recommended")),
                "distance_km": route.get("distance_km"),
                "duration_minutes": route.get("duration_minutes"),
                "flood_active": bool(route.get("flood_active")),
                "flood_risk_score": route.get("flood_risk_score"),
                "congestion_risk_score": route.get("congestion_risk_score"),
                "total_risk_score": route.get("total_risk_score"),
                "risk_category": route.get("risk_category"),
                "matched_flood_spots": [s.get("name") for s in route.get("matched_flood_spots", [])],
                "matched_traffic_spots": [s.get("name") for s in route.get("matched_traffic_spots", [])],
                "risk_factors": route.get("risk_factors", []),
            }
            for route in routes
        ],
    }
    return (
        "Jelaskan rekomendasi rute terbaik berdasarkan data hasil perhitungan berikut. "
        "Sebutkan mengapa rute rekomendasi unggul dibanding alternatif lain (jika ada) serta catatan kehati-hatiannya:\n"
        + json.dumps(summary, ensure_ascii=False, indent=2)
    )


def build_local_fallback_explanation(weather: dict, routes: list[dict]) -> str:
    """Build a deterministic explanation strictly from calculated route & weather data."""
    if not routes:
        return "Belum ada rute yang dapat dijelaskan."

    best = routes[0]
    condition = weather.get("condition_label", "tidak diketahui")
    parts = [
        (
            f"{best['name']} direkomendasikan sebagai pilihan terbaik karena memiliki skor risiko total terendah "
            f"({best['total_risk_score']}/100, kategori {best['risk_category']}) dengan jarak {best['distance_km']} km "
            f"dan estimasi waktu {best['duration_minutes']} menit."
        ),
        (
            f"Pada kondisi cuaca {condition.lower()}, rute ini mencatat risiko banjir {best['flood_risk_score']}/100 "
            f"dan risiko kemacetan {best['congestion_risk_score']}/100."
        ),
    ]

    if len(routes) > 1:
        runner_up = routes[1]
        diff = round(runner_up["total_risk_score"] - best["total_risk_score"], 1)
        if diff > 0:
            parts.append(
                f"Dibanding {runner_up['name']} (skor {runner_up['total_risk_score']}/100, kategori {runner_up['risk_category']}), "
                f"{best['name']} lebih aman {diff} poin."
            )
        else:
            parts.append(
                f"Skor risikonya setara dengan {runner_up['name']} ({runner_up['total_risk_score']}/100), "
                f"namun {best['name']} unggul pada waktu tempuh/jarak."
            )

    matched_floods = best.get("matched_flood_spots") or []
    matched_traffic = best.get("matched_traffic_spots") or []
    if weather.get("rain_level", "none") == "none":
        parts.append("Karena tidak sedang hujan, risiko banjir bernilai 0 dan penentuan rute lebih dipengaruhi kepadatan lalu lintas.")
    elif matched_floods:
        parts.append(
            f"Tetap waspada karena rute masih dekat dengan titik rawan banjir seperti {matched_floods[0]['name']}."
        )
    else:
        parts.append("Rute ini juga tidak bersinggungan dengan titik rawan banjir historis pada dataset.")

    if matched_traffic:
        parts.append(f"Perhatikan potensi kepadatan di sekitar {matched_traffic[0]['name']}.")

    return " ".join(parts)


async def _call_gemini(prompt_text: str, api_key: str, model: str) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    headers = {
        "x-goog-api-key": api_key,
        "Content-Type": "application/json",
    }
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": prompt_text}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 450},
    }

    async with httpx.AsyncClient(timeout=8.0) as client:
        response = await client.post(url, headers=headers, json=body)
        response.raise_for_status()
        payload = response.json()

    candidates = payload.get("candidates") or []
    if not candidates:
        raise ValueError("Gemini tidak mengembalikan kandidat jawaban.")

    parts = candidates[0].get("content", {}).get("parts", [])
    text = "".join(part.get("text", "") for part in parts if not part.get("thought")).strip()
    if not text:
        raise ValueError("Gemini mengembalikan teks kosong.")
    return text


async def _call_groq(prompt_text: str, api_key: str, model: str) -> str:
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt_text},
        ],
        "temperature": 0.2,
        "max_tokens": 450,
    }

    async with httpx.AsyncClient(timeout=8.0) as client:
        response = await client.post(url, headers=headers, json=body)
        response.raise_for_status()
        payload = response.json()

    choices = payload.get("choices") or []
    if not choices:
        raise ValueError("Groq tidak mengembalikan pilihan jawaban.")

    text = (choices[0].get("message", {}).get("content") or "").strip()
    if not text:
        raise ValueError("Groq mengembalikan teks kosong.")
    return text


async def explain_route_recommendation(
    weather: dict,
    routes: list[dict],
    scenario_label: str | None = None,
) -> dict:
    """Explain calculated route recommendation via Gemini (primary), Groq (backup), or local fallback."""
    if not routes:
        return {
            "provider": "local_fallback",
            "provider_label": "Ringkasan Lokal",
            "model": None,
            "is_fallback": True,
            "explanation": "Belum ada data rute untuk dijelaskan.",
            "notice": "Data rute kosong.",
        }

    prompt_text = _compact_context_for_llm(weather, routes, scenario_label=scenario_label)
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    gemini_model = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    groq_model = os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL).strip() or DEFAULT_GROQ_MODEL

    gemini_error: str | None = None

    if gemini_key:
        candidate_models = list(dict.fromkeys([gemini_model, "gemini-3.5-flash"]))
        for model_name in candidate_models:
            try:
                text = await _call_gemini(prompt_text, api_key=gemini_key, model=model_name)
                return {
                    "provider": "gemini",
                    "provider_label": "Gemini AI (Utama)",
                    "model": model_name,
                    "is_fallback": False,
                    "explanation": text,
                    "notice": "Penjelasan dihasilkan dari data skor terhitung oleh Gemini.",
                }
            except (httpx.HTTPError, ValueError, KeyError) as err:
                gemini_error = str(err)
    else:
        gemini_error = "GEMINI_API_KEY belum diisi"

    if groq_key:
        try:
            text = await _call_groq(prompt_text, api_key=groq_key, model=groq_model)
            return {
                "provider": "groq",
                "provider_label": "Groq AI (Cadangan)",
                "model": groq_model,
                "is_fallback": True,
                "explanation": text,
                "notice": f"Gemini tidak tersedia ({gemini_error}); menggunakan cadangan Groq.",
            }
        except (httpx.HTTPError, ValueError, KeyError) as groq_err:
            fallback_reason = (
                f"Gemini ({gemini_error}) dan cadangan Groq ({groq_err}) gagal dijangkau. "
                "Menampilkan ringkasan lokal berbasis perhitungan."
            )
    else:
        fallback_reason = (
            f"Layanan AI belum aktif ({gemini_error}). "
            "Menampilkan ringkasan lokal berbasis data hasil perhitungan."
        )

    return {
        "provider": "local_fallback",
        "provider_label": "Ringkasan Lokal (Fallback)",
        "model": "deterministic-template",
        "is_fallback": True,
        "explanation": build_local_fallback_explanation(weather, routes),
        "notice": fallback_reason,
    }
