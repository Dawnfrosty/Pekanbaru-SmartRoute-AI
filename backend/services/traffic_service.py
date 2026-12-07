import json
from functools import lru_cache
from pathlib import Path


DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "traffic_spots.json"


@lru_cache(maxsize=1)
def get_traffic_dataset() -> dict:
    """Load the historical/simulated congestion hotspots dataset for Pekanbaru."""
    with DATA_FILE.open("r", encoding="utf-8") as handle:
        data = json.load(handle)

    metadata = data.get("metadata", {})
    spots = data.get("spots", [])
    return {
        "metadata": {
            "city": metadata.get("city", "Pekanbaru, Riau"),
            "data_type": metadata.get("data_type", "historical_simulation"),
            "is_simulated": bool(metadata.get("is_simulated", True)),
            "notice": metadata.get(
                "notice",
                "Data titik rawan macet bersifat historis/simulasi untuk edukasi dan demo.",
            ),
            "total_spots": len(spots),
        },
        "spots": spots,
    }
