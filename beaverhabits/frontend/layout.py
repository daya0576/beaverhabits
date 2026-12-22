import time
from contextlib import contextmanager

from nicegui import background_tasks, ui

from beaverhabits import const, views
from beaverhabits.app.auth import user_logout
from beaverhabits.configs import settings
from beaverhabits.frontend import css, icons
from beaverhabits.frontend.components import (
    compat_card,
    habit_edit_dialog,
    menu_header,
    menu_icon_button,
    menu_icon_item,
    redirect,
    separator,
)
from beaverhabits.frontend.javascript import PREVENT_CONTEXT_MENU
from beaverhabits.frontend.menu import add_menu, sort_menu, stats_date_pick_menu
from beaverhabits.plan import plan
from beaverhabits.storage.meta import (
    get_root_path,
    is_page_demo,
    page_path,
    page_title,
)
from beaverhabits.storage.storage import Habit, HabitList
from beaverhabits.version import IDENTITY


def pwa_headers():
    # Extend background to iOS notch
    ui.add_head_html(
        """
        <link rel="apple-touch-icon" href="/statics/images/apple-touch-icon-v4.png">
        
        <meta name="apple-mobile-web-app-title" content="Beaver">
        <meta name="application-name" content="Beaver">
        
        <meta name="theme-color" content="#F9F9F9" media="(prefers-color-scheme: light)" />
        <meta name="theme-color" content="#121212" media="(prefers-color-scheme: dark)" />
        """
    )

    # Experimental PWA
    if settings.ENABLE_IOS_STANDALONE:
        # Hiding Safari User Interface Components
        ui.add_head_html('<meta name="mobile-web-app-capable" content="yes">')
        ui.add_head_html('<link rel="manifest" href="/statics/pwa/manifest.json">')


def custom_headers(
    *,
    title: str | None = None,
    description: str | None = None,
    robots: str | None = None,
):
    # Get current page info
    path = page_path()
    page_url = "https://beaverhabits.com" + path
    is_demo_home = path == "/demo"
    meta_title = title or ("Interactive Live Demo (No Sign-Up) - Beaver Habit Tracker" if is_demo_home else const.PAGE_TITLE)
    meta_description = description or (
        "Try Beaver Habit Tracker live in your browser with no sign-up required. Check off daily habits, press-and-hold to add notes, and explore streak heatmaps in this minimalist open-source & iOS habit tracker."
        if is_demo_home
        else "A minimal habit tracking app without Goals. Track your daily habits with a simple, privacy-focused interface."
    )
    meta_robots = robots or ("index, follow" if is_demo_home else "noindex, nofollow")

    # SEO meta tags
    ui.add_head_html(
        f"""
        <!-- Basic Meta Tags -->
        <meta name="description" content="{meta_description}">
        <meta name="keywords" content="habit tracker, habit tracking, self-hosted, productivity, daily habits, habit building, open source">
        <meta name="author" content="daya0576">
        <meta name="robots" content="{meta_robots}">
        <link rel="canonical" href="{page_url}">
        
        <!-- Open Graph / Facebook -->
        <meta property="og:type" content="website">
        <meta property="og:url" content="{page_url}">
        <meta property="og:title" content="{meta_title}">
        <meta property="og:description" content="{meta_description}">
        <meta property="og:image" content="https://beaverhabits.com/landing/statics/screenshot-1.jpg">
        <meta property="og:site_name" content="Beaver Habit Tracker">
        
        <!-- Twitter -->
        <meta name="twitter:card" content="summary_large_image">
        <meta name="twitter:url" content="{page_url}">
        <meta name="twitter:title" content="{meta_title}">
        <meta name="twitter:description" content="{meta_description}">
        <meta name="twitter:image" content="https://beaverhabits.com/landing/statics/screenshot-1.jpg">
        
        <!-- Structured Data (JSON-LD) -->
        <script type="application/ld+json">
        {{
            "@context": "https://schema.org",
            "@type": "WebApplication",
            "name": "Beaver Habit Tracker",
            "url": "https://beaverhabits.com",
            "description": "A minimal habit tracking app without Goals",
            "applicationCategory": "ProductivityApplication",
            "operatingSystem": "Web, iOS, iPadOS",
            "offers": {{
                "@type": "Offer",
                "price": "0",
                "priceCurrency": "USD"
            }},
            "author": {{
                "@type": "Person",
                "@id": "https://changchen.me/#person",
                "name": "Henry Zhu",
                "alternateName": "daya0576",
                "url": "https://changchen.me/",
                "sameAs": [
                    "https://changchen.me/",
                    "https://github.com/daya0576",
                    "https://www.linkedin.com/in/daya0576/",
                    "https://cn.linkedin.com/in/daya0576",
                    "https://x.com/daya0576"
                ]
            }}
        }}
        </script>
        """
    )

    # Long-press event
    ui.add_head_html('<script src="/statics/libs/long-press-event.min.js"></script>')

    # Analytics
    if settings.UMAMI_ANALYTICS_ID:
        ui.add_head_html(
            f'<script defer src="{settings.UMAMI_SCRIPT_URL}" data-website-id="{settings.UMAMI_ANALYTICS_ID}"></script>'
        )

    # Prevent white flash on page load
    ui.add_css(css.WHITE_FLASH_PREVENT)
    ui.add_css(css.TEXTAREA_CSS)

    # prevent context menu
    ui.add_body_html(f"<script>{PREVENT_CONTEXT_MENU}</script>")

    # custom css styles
    views.apply_theme_style()


def show_help_dialog():
    with ui.context.client.content:
        with ui.dialog() as dialog:
            with compat_card().classes("w-[360px]"):
                title = IDENTITY.replace("/", " ")
                title = title.split("@")[0] if "@" in title else title
                ui.label(title).classes("text-lg font-bold")
                ui.separator()

                items = {
                    "Documentation": "https://github.com/daya0576/beaverhabits/wiki",
                    "Supporter": "https://beaverhabits.com/#pricing",
                    "YouTube": "https://www.youtube.com/@beaverhabits",
                    "Bugs & Feature Requests": "https://github.com/daya0576/beaverhabits/issues",
                }

                with ui.grid(columns=2).classes("gap-2"):
                    for name, link in items.items():
                        ui.link(name, link, new_tab=True)

        dialog.props('backdrop-filter="blur(4px)"')
        dialog.open()


@ui.refreshable
def menu_component():
    """Dropdown menu for the top-right corner of the page."""
    with ui.menu().props('role="menu" transition-duration="50"'):
        add_menu()
        separator()

        with menu_icon_item("Tools", auto_close=False).classes("pr-1"):
            with ui.item_section().props("side").classes("pl-[1px]"):
                ui.icon(icons.CHEVRON_RIGHT)
            with ui.menu().props('anchor="top end" self="top start" auto-close'):
                # Stats for all habtis
                menu_icon_item("Reorder", lambda: redirect("order"))
                separator()

                # Export & import
                menu_icon_item("Export", lambda: redirect("export"))
                separator()
                imp = menu_icon_item("Import", lambda: redirect("import"))
                if is_page_demo():
                    imp.classes("disabled")
                separator()

                # Stats for all habtis
                menu_icon_item("Stats", lambda: redirect("stats"))
                separator()

        separator()

        # About page
        menu_icon_item("Help", show_help_dialog)
        separator()

        # Login & Logout
        menu_icon_item("Logout", lambda: user_logout() and ui.navigate.to("/login"))


@contextmanager
def layout(
    title: str | None = None,
    habit: Habit | None = None,
    habit_list: HabitList | None = None,
    page_ui: ui.refreshable | None = None,
):
    # Standard headers
    custom_headers()
    pwa_headers()

    # Center the content on small screens
    with ui.column().classes("mx-auto mx-0"):

        # Layout wrapper
        with ui.row().classes("w-full gap-x-1"):
            title, target = title or page_title(), get_root_path()
            menu_header(title, target=target)
            ui.space()

            if habit:
                edit_dialog: ui.dialog | None = None

                def open_edit_dialog() -> None:
                    nonlocal edit_dialog
                    if edit_dialog is None:
                        with edit_btn.client.content:
                            edit_dialog = habit_edit_dialog(habit)
                    edit_dialog.open()

                edit_btn = menu_icon_button("sym_r_pen_size_3", tooltip="Edit habit")
                edit_btn.on_click(open_edit_dialog)
            elif habit_list and "add" in page_path():
                with menu_icon_button("sym_o_swap_vert", tooltip="Sort"):
                    sort_menu(habit_list)
            elif "stats" in page_path() and page_ui:
                with menu_icon_button("sym_o_expand_content", tooltip="Date"):
                    stats_date_pick_menu()

            with menu_icon_button("sym_o_menu"):
                menu_component()

        yield
