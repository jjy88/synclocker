from fastapi import APIRouter

from app.api.common import errors
from app.schemas import HealthResponse
from app.services import health_service

router = APIRouter(tags=["health"])


@router.get("/health/live", response_model=HealthResponse)
def live():
    return {"status": "ok"}


@router.get("/health/ready", response_model=HealthResponse, responses=errors(503))
def ready():
    health_service.check_ready()
    return {"status": "ready"}
