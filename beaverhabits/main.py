import asyncio
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import Response

from beaverhabits.app.app import init_auth_routes
from beaverhabits.app.db import create_db_and_tables
from beaverhabits.configs import settings
from beaverhabits.logger import logger
from beaverhabits.routes.api import init_api_routes
from beaverhabits.routes.metrics import init_metrics_routes
from beaverhabits.routes.routes import init_gui_routes
from beaverhabits.scheduler import daily_backup_task

logger.info("Starting BeaverHabits...")


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Validate configuration
    if settings.REQUIRE_ADMIN_FOR_REGISTRATION and not settings.ADMIN_EMAIL:
        raise RuntimeError(
            "ADMIN_EMAIL must be set when REQUIRE_ADMIN_FOR_REGISTRATION is enabled"
        )

    # Enable warning msg
    if settings.DEBUG:
        logger.info("Debug mode enabled")
        loop = asyncio.get_running_loop()
        loop.set_debug(True)
        loop.slow_callback_duration = 0.01

    # Create new database and tables if they don't exist
    await create_db_and_tables()

    # Start scheduler
    if settings.ENABLE_DAILY_BACKUP:
        loop = asyncio.get_event_loop()
        loop.create_task(daily_backup_task())

    yield


app = FastAPI(lifespan=lifespan)


# auth
init_metrics_routes(app)
init_auth_routes(app)
init_api_routes(app)
if settings.ENABLE_PLAN:
    from beaverhabits.plan.paddle import init_paddle_routes
    from beaverhabits.routes.astro import init_astro_routes

    init_astro_routes(app)
    init_paddle_routes(app)

init_gui_routes(app)


if settings.SENTRY_DSN:
    logger.info("Setting up Sentry...")
    import sentry_sdk
    from sentry_sdk.integrations.fastapi import FastApiIntegration
    from sentry_sdk.integrations.logging import ignore_logger
    from sentry_sdk.integrations.loguru import LoguruIntegration
    from sentry_sdk.integrations.starlette import StarletteIntegration

    from beaverhabits.version import IDENTITY

    for noisy_logger in ("engineio.server", "socketio.server"):
        ignore_logger(noisy_logger)

    def _sentry_before_send(event: dict, hint: dict) -> dict | None:
        exc_info = hint.get("exc_info")
        if exc_info:
            exc_type, _, exc_tb = exc_info
            type_name = getattr(exc_type, "__name__", "")
            if type_name in (
                "ConnectionClosed",
                "ConnectionClosedOK",
                "ConnectionClosedError",
            ):
                return None
            if exc_type is KeyError and exc_tb is not None:
                tb = exc_tb
                while tb.tb_next is not None:
                    tb = tb.tb_next
                code = tb.tb_frame.f_code
                if code.co_name == "delete" and code.co_filename.endswith(
                    "nicegui/client.py"
                ):
                    return None
        return event

    # Auto-enabled integrations (anthropic, aiohttp, httpx, sqlalchemy, ...)
    # cost ~25 MB RSS per worker; enable only the ones we rely on.
    sentry_sdk.init(
        settings.SENTRY_DSN,
        release=IDENTITY,
        environment=settings.ENV,
        send_default_pii=True,
        auto_enabling_integrations=False,
        before_send=_sentry_before_send,
        integrations=[
            StarletteIntegration(),
            FastApiIntegration(),
            LoguruIntegration(),
        ],
    )


PUBLIC_HEAD_PATHS = {"/demo", "/privacy", "/terms", "/login", "/register"}
NOINDEX_API_DOC_PATHS = {"/docs", "/redoc", "/openapi.json"}


@app.middleware("http")
async def Digest(request: Request, call_next):
    start_time = time.perf_counter()
    original_method = request.method
    is_public_head = original_method == "HEAD" and request.url.path in PUBLIC_HEAD_PATHS
    if is_public_head:
        request.scope["method"] = "GET"
    response = await call_next(request)
    if request.url.path in NOINDEX_API_DOC_PATHS:
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
    if is_public_head:
        if hasattr(response, "body_iterator") and response.body_iterator is not None:
            async for _ in response.body_iterator:
                pass
        headers = {k: v for k, v in response.headers.items() if k.lower() != "content-length"}
        response = Response(status_code=response.status_code, headers=headers)
    process_time = (time.perf_counter() - start_time) * 1000
    response.headers["X-Process-Time"] = str(process_time)
    logger.info(
        f"DIGEST {original_method} {request.url.path} {response.status_code} {process_time:.0f}ms"
    )
    return response


if __name__ == "__main__":
    import uvicorn

    if settings.DEBUG:
        # start fastapi app
        logger.info("Starting in debug mode")
        uvicorn.run(app=app, host="0.0.0.0", port=9001, workers=1)
    else:
        raise RuntimeError("This script should not be run directly in production.")
