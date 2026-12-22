import os

from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse, RedirectResponse
from nicegui import app, ui

from beaverhabits import views
from beaverhabits.app.db import User
from beaverhabits.app.dependencies import current_admin_user
from beaverhabits.configs import settings
from beaverhabits.frontend import paddle_page
from beaverhabits.frontend.admin import admin_page
from beaverhabits.frontend.paddle_page import PRIVACY, TERMS
from beaverhabits.logger import logger


# Add NiceGUI pages for terms, privacy, and admin
@ui.page("/terms", title="Terms of Service - Beaver Habit Tracker")
def terms_page():
    ui.add_head_html(
        '<meta name="description" content="Terms of Service for Beaver Habit Tracker.">'
        '<meta name="robots" content="index, follow">'
        '<link rel="canonical" href="https://beaverhabits.com/terms">'
        '<meta property="og:type" content="website">'
        '<meta property="og:url" content="https://beaverhabits.com/terms">'
        '<meta property="og:title" content="Terms of Service - Beaver Habit Tracker">'
        '<meta property="og:description" content="Terms of Service for Beaver Habit Tracker.">'
        '<meta property="og:site_name" content="Beaver Habit Tracker">'
        '<meta name="twitter:card" content="summary">'
        '<meta name="twitter:title" content="Terms of Service - Beaver Habit Tracker">'
        '<meta name="twitter:description" content="Terms of Service for Beaver Habit Tracker.">'
    )
    paddle_page.markdown(TERMS)


@ui.page("/privacy", title="Privacy Policy - Beaver Habit Tracker")
def privacy_page():
    ui.add_head_html(
        '<meta name="description" content="Privacy Policy for Beaver Habit Tracker.">'
        '<meta name="robots" content="index, follow">'
        '<link rel="canonical" href="https://beaverhabits.com/privacy">'
        '<meta property="og:type" content="website">'
        '<meta property="og:url" content="https://beaverhabits.com/privacy">'
        '<meta property="og:title" content="Privacy Policy - Beaver Habit Tracker">'
        '<meta property="og:description" content="Privacy Policy for Beaver Habit Tracker.">'
        '<meta property="og:site_name" content="Beaver Habit Tracker">'
        '<meta name="twitter:card" content="summary">'
        '<meta name="twitter:title" content="Privacy Policy - Beaver Habit Tracker">'
        '<meta name="twitter:description" content="Privacy Policy for Beaver Habit Tracker.">'
    )
    paddle_page.markdown(PRIVACY)


@ui.page("/admin", include_in_schema=False)
async def admin(user: User = Depends(current_admin_user)):
    await admin_page(user)


@ui.page("/admin/backup", include_in_schema=False)
async def manual_backup(user: User = Depends(current_admin_user)):
    logger.info(f"Starting backup, triggered by {user.email}")
    await views.backup_all_users()


def init_astro_routes(fastapi_app: FastAPI) -> None:
    """Mount Astro static files using NiceGUI"""
    ASTRO_DIST_PATH = "statics/astro/dist"

    @fastapi_app.api_route("/robots.txt", methods=["GET", "HEAD"])
    async def robots():
        return FileResponse("statics/robots.txt", media_type="text/plain")

    @fastapi_app.api_route("/llms.txt", methods=["GET", "HEAD"])
    async def llms():
        return FileResponse("statics/llms.txt", media_type="text/plain")

    @fastapi_app.api_route("/sitemap.xml", methods=["GET", "HEAD"])
    async def sitemap():
        return FileResponse("statics/sitemap.xml", media_type="application/xml")

    if os.path.exists(ASTRO_DIST_PATH):
        logger.info(f"Mounting Astro static files from {ASTRO_DIST_PATH}")
        # Use NiceGUI's add_static_files to serve Astro static files
        app.add_static_files(
            "/_astro", "statics/astro/dist/_astro", max_cache_age=7 * 24 * 60 * 60
        )
        app.add_static_files(
            "/landing", "statics/astro/dist/landing", max_cache_age=7 * 24 * 60 * 60
        )

        # Add explicit routes for landing page
        @fastapi_app.api_route("/", methods=["GET", "HEAD"])
        async def landing_index():
            return FileResponse("statics/astro/dist/index.html", media_type="text/html")

        @fastapi_app.api_route("/pricing", methods=["GET", "HEAD"])
        @fastapi_app.api_route("/pricing/", methods=["GET", "HEAD"])
        async def pricing_redirect():
            return RedirectResponse(url="/#pricing", status_code=301)

        @fastapi_app.api_route("/privacy/ios", methods=["GET", "HEAD"])
        @fastapi_app.api_route("/privacy/ios/", methods=["GET", "HEAD"])
        async def ios_privacy():
            return FileResponse("statics/astro/dist/privacy/ios/index.html", media_type="text/html")

        for guide_slug in ("self-hosted", "without-goals", "ios"):
            guide_html = f"statics/astro/dist/{guide_slug}/index.html"
            if os.path.isfile(guide_html):
                def _register_guide(slug: str, html_path: str) -> None:
                    @fastapi_app.api_route(f"/{slug}", methods=["GET", "HEAD"])
                    async def _guide_page():
                        return FileResponse(html_path, media_type="text/html")

                    @fastapi_app.api_route(f"/{slug}/", methods=["GET", "HEAD"])
                    async def _guide_redirect():
                        return RedirectResponse(url=f"/{slug}", status_code=301)

                _register_guide(guide_slug, guide_html)

    else:
        logger.warning(
            f"Astro dist path not found: {ASTRO_DIST_PATH}, skipping static file mount"
        )
