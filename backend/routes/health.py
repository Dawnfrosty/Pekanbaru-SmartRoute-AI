from fastapi import APIRouter


router = APIRouter()


@router.get("/health")
async def health_check() -> dict[str, str]:
    """Return a small response that confirms the API is available."""
    return {"status": "ok", "service": "Pekanbaru SmartRoute AI"}
