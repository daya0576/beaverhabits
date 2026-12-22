import io
import time
from typing import Annotated, Optional

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse, RedirectResponse, StreamingResponse
from nicegui import Client, app, ui

from beaverhabits import const, views
from beaverhabits.app.auth import (
    user_authenticate,
)
from beaverhabits.app.crud import get_user_count
from beaverhabits.app.db import User
from beaverhabits.app.dependencies import (
    current_active_user,
    current_admin_user,
    get_reset_user,
)
from beaverhabits.configs import settings
from beaverhabits.frontend import paddle_page
from beaverhabits.frontend.add_page import add_page_ui
from beaverhabits.frontend.admin import admin_page
from beaverhabits.frontend.components import (
    auth_card,
    auth_email,
    auth_forgot_password,
    auth_password,
    auth_redirect,
)
from beaverhabits.frontend.export_page import export_page
from beaverhabits.frontend.habit_page import habit_page_ui
from beaverhabits.frontend.import_page import import_ui_page
from beaverhabits.frontend.index_page import (
    index_page_ui,
    refresh_habit_list_when_today_changes,
)
from beaverhabits.frontend.layout import custom_headers, redirect
from beaverhabits.frontend.chip_sets_page import chip_sets_page
from beaverhabits.frontend.order_page import order_page_ui
from beaverhabits.frontend.settings_page import settings_page
from beaverhabits.frontend.stats_page import stats_page_ui
from beaverhabits.frontend.streaks import heatmap_page
from beaverhabits.frontend.tokens_page import tokens_page
from beaverhabits.logger import logger
from beaverhabits.routes.google_one_tap import google_one_tap_login
from beaverhabits.storage import image_storage
from beaverhabits.storage.meta import GUI_ROOT_PATH
from beaverhabits.utils import dummy_days, fetch_user_dark_mode, get_user_today_date

UNRESTRICTED_PAGE_ROUTES = ("/login", "/register")
SESSION_REFRESH_KEY = "refreshed_at"
STATIC_PATH_PREFIXES = ("/_nicegui/", "/statics/", "/_astro/", "/landing/")
AUTH_BYPASS_PATHS = ("/health", "/robots.txt", "/llms.txt", "/sitemap.xml")


def maybe_refresh_session(
    request: Request,
    *,
    now: int | None = None,
    refresh_interval: int | None = None,
) -> bool:
    if request.url.path.startswith(STATIC_PATH_PREFIXES):
        return False
    if "session" not in request.scope:
        return False
    interval = (
        settings.NICEGUI_SESSION_REFRESH_INTERVAL_SECONDS
        if refresh_interval is None
        else refresh_interval
    )
    if interval <= 0:
        return False
    current_time = int(time.time()) if now is None else now
    last_refreshed = request.session.get(SESSION_REFRESH_KEY)
    if (
        isinstance(last_refreshed, (int, float))
        and current_time - last_refreshed < interval
    ):
        return False
    request.session[SESSION_REFRESH_KEY] = current_time
    return True


@ui.page("/demo", title="Interactive Live Demo (No Sign-Up) - Beaver Habit Tracker")
async def demo_index_page() -> None:
    days = await dummy_days(settings.INDEX_HABIT_DATE_COLUMNS)
    habit_list = views.get_or_create_session_habit_list(days)
    index_page_ui(days, habit_list)
    refresh_habit_list_when_today_changes(days, habit_list)

    # Google One Tap Login
    google_one_tap_login()


@ui.page("/demo/add")
async def demo_add_page() -> None:
    days = await dummy_days(settings.INDEX_HABIT_DATE_COLUMNS)
    habit_list = views.get_or_create_session_habit_list(days)
    add_page_ui(habit_list)


@ui.page("/demo/stats")
async def demo_stats_page() -> None:
    days = await dummy_days(settings.INDEX_HABIT_DATE_COLUMNS)
    habit_list = views.get_or_create_session_habit_list(days)
    today = await get_user_today_date()
    stats_page_ui(today, habit_list)


@ui.page("/demo/order")
async def demo_order_page() -> None:
    days = await dummy_days(settings.INDEX_HABIT_DATE_COLUMNS)
    habit_list = views.get_or_create_session_habit_list(days)
    order_page_ui(habit_list)


@ui.page("/demo/habits/{habit_id}")
async def demo_habit_page(habit_id: str) -> None:
    today = await get_user_today_date()
    habit = await views.get_session_habit(habit_id)
    if habit is None:
        redirect("")
        return
    habit_page_ui(today, habit)


@ui.page("/demo/habits/{habit_id}/streak")
@ui.page("/demo/habits/{habit_id}/heatmap")
async def demo_habit_page_heatmap(habit_id: str) -> None:
    today = await get_user_today_date()
    habit = await views.get_session_habit(habit_id)
    if habit is None:
        redirect("")
        return
    heatmap_page(today, habit)


@ui.page("/demo/completion-status")
async def demo_chip_sets() -> None:
    await chip_sets_page()


@ui.page("/demo/export")
async def demo_export() -> None:
    habit_list = views.get_session_habit_list()
    if not habit_list:
        ui.notify("No habits to export", color="negative")
        return
    await views.export_user_habit_list(habit_list, "demo")


@ui.page("/gui")
@ui.page("/")
async def index_page(
    user: User = Depends(current_active_user),
) -> None:
    days = await dummy_days(settings.INDEX_HABIT_DATE_COLUMNS)
    habit_list = await views.get_user_habit_list(user)
    index_page_ui(days, habit_list)
    refresh_habit_list_when_today_changes(days, habit_list)

    await views.set_user_cookies(user)


@ui.page("/gui/add")
async def add_page(user: User = Depends(current_active_user)) -> None:
    habit_list = await views.get_user_habit_list(user)
    add_page_ui(habit_list)


@ui.page("/gui/stats")
async def stats_page(user: User = Depends(current_active_user)) -> None:
    habit_list = await views.get_user_habit_list(user)
    today = await get_user_today_date()
    stats_page_ui(today, habit_list)


@ui.page("/gui/order")
async def order_page(user: User = Depends(current_active_user)) -> None:
    habit_list = await views.get_user_habit_list(user)
    order_page_ui(habit_list)


@ui.page("/gui/habits/{habit_id}")
async def habit_page(habit_id: str, user: User = Depends(current_active_user)) -> None:
    today = await get_user_today_date()
    habit = await views.get_user_habit(user, habit_id)
    habit_page_ui(today, habit)


@ui.page("/gui/habits/{habit_id}/streak")
@ui.page("/gui/habits/{habit_id}/heatmap")
async def gui_habit_page_heatmap(
    habit_id: str, user: User = Depends(current_active_user)
) -> None:
    habit = await views.get_user_habit(user, habit_id)
    today = await get_user_today_date()
    heatmap_page(today, habit)


@ui.page("/gui/export")
async def gui_export(user: User = Depends(current_active_user)) -> None:
    habit_list = await views.get_user_habit_list(user)
    if not habit_list:
        ui.notify("No habits to export", color="negative")
        return
    await export_page(habit_list, user)


@ui.page("/gui/import")
async def gui_import(user: User = Depends(current_active_user)) -> None:
    import_ui_page(user)


@ui.page("/settings")
@ui.page("/gui/settings")
async def gui_settings(user: User = Depends(current_active_user)) -> None:
    await settings_page(user)


@ui.page("/gui/tokens")
async def gui_tokens(user: User = Depends(current_active_user)) -> None:
    await tokens_page(user)


@ui.page("/gui/completion-status")
async def gui_chip_sets(user: User = Depends(current_active_user)) -> None:
    await chip_sets_page(user)


@ui.page("/login", title="Sign In - Beaver Habit Tracker")
async def login_page(client: Client) -> Optional[RedirectResponse]:
    if await views.is_gui_authenticated():
        return RedirectResponse(GUI_ROOT_PATH)

    custom_headers(
        title="Sign In - Beaver Habit Tracker",
        description="Sign in to your Beaver Habit Tracker account.",
        robots="noindex, nofollow",
    )

    # Google One Tap Login
    google_one_tap_login()

    async def try_login():
        if not email.value:
            ui.notify("Email is required", color="negative")
            return
        if not password.value:
            ui.notify("Password is required", color="negative")
            return

        logger.info(f"Trying to login with {email.value}")
        user = await user_authenticate(email=email.value, password=password.value)
        if user:
            await views.login_user(user)
            ui.navigate.to(GUI_ROOT_PATH)
        else:
            ui.notify("email or password wrong!", color="negative")

    try:
        # Wait for the handshake before sending events to the server
        await client.connected(timeout=3)
    except TimeoutError:
        # Ignore weak dependency
        logger.warning("Client not connected, skipping...")

    with auth_card(title="Sign in", func=try_login):
        email = auth_email()
        password = auth_password().on("keydown.enter", try_login)

        with ui.row().classes("gap-2 w-full items-center"):
            auth_forgot_password(email, views.forgot_password)
            ui.space()
            if not await get_user_count() >= settings.MAX_USER_COUNT > 0:
                auth_redirect("Create account", "/register")


@ui.page("/register", title="Sign Up - Beaver Habit Tracker")
async def register_page():
    if await views.is_gui_authenticated():
        return RedirectResponse(GUI_ROOT_PATH)

    custom_headers(
        title="Sign Up - Beaver Habit Tracker",
        description="Create a free Beaver Habit Tracker account.",
        robots="noindex, nofollow",
    )

    # Google One Tap Login
    google_one_tap_login()

    async def try_register():
        if not email.value:
            ui.notify("Email is required", color="negative")
            return
        if (
            not password1.value
            or not password2.value
            or password1.value != password2.value
        ):
            ui.notify("Passwords do not match", color="negative")
            return

        try:
            await views.validate_max_user_count()
            user = await views.register_user(
                email=email.value, password=password2.value
            )
            await views.login_user(user)
        except Exception as e:
            ui.notify(str(e), color="negative")
        else:
            ui.navigate.to(GUI_ROOT_PATH)

    await views.validate_max_user_count()

    with auth_card(title="Sign up", func=try_register):
        email = auth_email()
        password1 = auth_password().on("keydown.enter", try_register)
        password2 = auth_password("Confirm password").on("keydown.enter", try_register)

        with ui.row().classes("gap-2 w-full items-center"):
            auth_forgot_password(email, views.forgot_password)
            ui.space()
            auth_redirect("Sign in", "/login")


@ui.page("/reset-password", title="Reset Password - Beaver Habit Tracker")
async def forgot_password_page(user: User = Depends(get_reset_user)):
    custom_headers(
        title="Reset Password - Beaver Habit Tracker",
        description="Reset your Beaver Habit Tracker password.",
        robots="noindex, nofollow",
    )

    async def try_reset():
        if not password1.value or not password2.value:
            ui.notify("Password is required", color="negative")
            return
        if password1.value != password2.value:
            ui.notify("Passwords do not match", color="negative")
            return

        logger.info(f"Trying to reset password for {user.email}")
        await views.reset_password(user, password1.value)

    with auth_card(title="Reset password", func=try_reset):
        auth_email(user.email).disable()
        password1 = auth_password("New password")
        password2 = auth_password("Confirm password")


@app.post("/assets")
async def upload_note_image(
    file: Annotated[bytes, File()], user: User = Depends(current_active_user)
):
    if not file:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="No file provided"
        )

    return await image_storage.save(file, user)


@app.get("/assets/{image_id}")
async def get_note_image(image_id: str, user: User = Depends(current_active_user)):
    img = await image_storage.get(image_id, user)
    if not (img and img.blob):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Image not found"
        )
    return StreamingResponse(io.BytesIO(img.blob), media_type="image/png")


def init_gui_routes(fastapi_app: FastAPI):
    def handle_exception(exception: Exception):
        if isinstance(exception, HTTPException):
            if exception.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
                ui.notify(f"An error occurred: {exception}", type="negative")

    async def _get_auth_token_safe(request: Request) -> str | None:
        try:
            return app.storage.user.get("auth_token")
        except AssertionError:
            session = request.scope.get("session")
            if isinstance(session, dict) and (session_id := session.get("id")):
                await app.storage._create_user_storage(session_id)
                return app.storage.user.get("auth_token")
            return None
        except RuntimeError:
            return None

    @app.middleware("http")
    async def AuthMiddleware(request: Request, call_next):
        path = request.url.path
        if path.startswith(STATIC_PATH_PREFIXES) or path in AUTH_BYPASS_PATHS:
            response = await call_next(request)
            if path.startswith("/_nicegui/"):
                response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
            return response

        logger.debug(f"AuthMiddleware: {path}")
        if token := await _get_auth_token_safe(request):
            # Remove original authorization header
            request.scope["headers"] = [
                e for e in request.scope["headers"] if e[0] != b"authorization"
            ]
            # add new authorization header
            request.scope["headers"].append(
                (b"authorization", f"Bearer {token}".encode())
            )

        response = await call_next(request)
        if response.status_code == 401:
            return RedirectResponse("/login")

        if response.status_code < 400 and (token or await _get_auth_token_safe(request)):
            maybe_refresh_session(request)

        return response

    oneyear = 365 * 24 * 60 * 60
    app.add_static_files("/statics", "statics", max_cache_age=oneyear)
    app.on_exception(handle_exception)
    app.on_connect(fetch_user_dark_mode)
    # app.on_connect(views.apply_theme_style)

    session_middleware_kwargs = {
        "max_age": settings.NICEGUI_SESSION_MAX_AGE_SECONDS,
        "https_only": settings.NICEGUI_SESSION_HTTPS_ONLY,
    }
    ui.run_with(
        fastapi_app,
        title=const.PAGE_TITLE,
        storage_secret=settings.NICEGUI_STORAGE_SECRET,
        session_middleware_kwargs=session_middleware_kwargs,
        favicon="statics/images/favicon.svg",
        dark=settings.DARK_MODE,
        reconnect_timeout=10,
        # Viewport Settings for Web Applications
        # https://developer.apple.com/library/archive/documentation/AppleApplications/Reference/SafariWebContent/UsingtheViewport/UsingtheViewport.html#//apple_ref/doc/uid/TP40006509-SW19
        viewport="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no",
    )
