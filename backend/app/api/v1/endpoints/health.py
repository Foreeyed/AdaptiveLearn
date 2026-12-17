from typing import Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.database import check_database_connection

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok"] = Field(examples=["ok"])
    service: str = Field(examples=[settings.app_name])
    version: str = Field(examples=[settings.app_version])
    environment: str = Field(examples=[settings.app_env])


class ReadinessResponse(BaseModel):
    status: Literal["ready"] = Field(examples=["ready"])
    database: Literal["ok"] = Field(examples=["ok"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Проверка работоспособности API",
    description=(
        "Возвращает статус API и базовые сведения о запущенном сервисе. "
        "Не проверяет зависимости и не используется как readiness-проба."
    ),
)
def health_check() -> HealthResponse:
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
    )


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    summary="Проверка готовности сервиса",
    description=(
        "Проверяет доступность PostgreSQL. Возвращает 503, если база данных "
        "недоступна, и не сообщает о готовности в этом случае."
    ),
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "description": "База данных недоступна",
            "content": {
                "application/json": {
                    "example": {
                        "error": {
                            "code": "SERVICE_UNAVAILABLE",
                            "message": "База данных недоступна",
                            "details": [],
                        }
                    }
                }
            },
        }
    },
)
def readiness_check() -> ReadinessResponse:
    if not check_database_connection():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="База данных недоступна",
        )
    return ReadinessResponse(status="ready", database="ok")
