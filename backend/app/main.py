import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.database import POOL_SIZE
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.services.assessment_results import sweep

configure_logging()

logger = logging.getLogger(__name__)


async def expiry_loop():
    while True:
        await asyncio.sleep(60)
        try:
            await asyncio.to_thread(sweep)
        except Exception as exc:  # noqa: BLE001 - keep the periodic worker alive
            logger.warning("Attempt expiration failed (%s)", type(exc).__name__)


@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(expiry_loop())
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


def create_application() -> FastAPI:
    docs_enabled = settings.api_docs_enabled
    application = FastAPI(
        lifespan=lifespan,
        title=settings.app_name,
        version=settings.app_version,
        description="API системы адаптивного обучения.",
        debug=settings.app_debug,
        docs_url=f"{settings.api_v1_prefix}/docs" if docs_enabled else None,
        redoc_url=None,
        openapi_url=f"{settings.api_v1_prefix}/openapi.json" if docs_enabled else None,
    )

    if settings.cors_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=settings.cors_allow_methods,
            allow_headers=settings.cors_allow_headers,
        )

    # Queue before sync authentication can occupy every AnyIO thread waiting
    # for SQLAlchemy. Leave a connection for the periodic expiration worker.
    requests = asyncio.Semaphore(POOL_SIZE - 1)

    @application.middleware("http")
    async def prevent_caching(request, call_next):
        async with requests:
            response = await call_next(request)
        if request.url.path.startswith(
            tuple(
                f"{settings.api_v1_prefix}/{part}"
                for part in (
                    "auth/",
                    "admin/",
                    "users/",
                    "courses",
                    "topics/",
                    "tasks/",
                    "tests/",
                    "learning/",
                    "analytics/",
                    "notifications",
                    "questions/",
                    "materials/",
                    "submissions/",
                    "enrollments",
                )
            )
        ):
            response.headers["Cache-Control"] = "no-store"
        return response

    register_exception_handlers(application)

    @application.get("/", include_in_schema=False)
    def root() -> dict[str, str]:
        payload = {
            "name": settings.app_name,
            "version": settings.app_version,
        }
        if docs_enabled:
            payload["docs"] = f"{settings.api_v1_prefix}/docs"
        return payload

    application.include_router(api_router, prefix=settings.api_v1_prefix)

    logger.info(
        "Application initialised (env=%s, debug=%s, docs=%s)",
        settings.app_env,
        settings.app_debug,
        docs_enabled,
    )
    return application


app = create_application()
