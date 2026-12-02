from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from control_center.shared.config import Settings, get_settings

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    service: str
    environment: str


@router.get("/healthz")
async def healthz(settings: Annotated[Settings, Depends(get_settings)]) -> HealthResponse:
    """Liveness: the process is up. Never touches databases, so it stays fast and cheap."""
    return HealthResponse(status="ok", service=settings.app_name, environment=settings.environment)
