import csv
import datetime
import json
from io import StringIO

from nicegui import events, ui

from beaverhabits import const
from beaverhabits.app.db import User
from beaverhabits.frontend import icons
from beaverhabits.frontend.layout import layout
from beaverhabits.logger import logger
from beaverhabits.storage.dict import DictHabitList
from beaverhabits.storage.storage import HabitList, HabitListBuilder, HabitStatus
from beaverhabits.views import user_storage


async def import_from_json(text: str) -> HabitList:
    """Import from JSON

    Example:
    {
        "habits": [
            {
                "name": "habit1",
                "records": [
                    {"day": "2021-01-01", "done": true},
                    {"day": "2021-01-02", "done": false}
                ]
            },
            ...
    """
    habit_list = DictHabitList(json.loads(text))
    if not habit_list.habits:
        raise ValueError("No habits found")
    return habit_list


def _parse_csv_done(raw_value: str | None, habit_name: str, day: str) -> bool:
    if raw_value is None:
        return False
    val = raw_value.strip()
    if not val:
        return False
    upper = val.upper()
    if upper in {"UNKNOWN", "NO", "FALSE", "SKIP"}:
        return False
    if upper in {"YES", "TRUE"}:
        return True
    try:
        return float(val) > 0
    except ValueError:
        raise ValueError(
            f"Invalid CSV value '{val}' for habit '{habit_name}' on {day}"
        ) from None


async def import_from_csv(text: str) -> HabitList:
    """Import from CSV

    Example:
    Date,a,b,c,d,e,
    2024-01-22,-1,-1,-1,-1,
    2024-01-21,2,-1,-1,-1,
    """
    cleaned = text.lstrip("\ufeff")
    reader = csv.DictReader(StringIO(cleaned))
    if not reader.fieldnames:
        raise ValueError("CSV file is empty or missing headers")

    headers = [h for h in reader.fieldnames if h is not None]
    date_col = next((h for h in headers if h.strip().lower() == "date"), None)
    if date_col is None:
        raise ValueError("CSV file is missing a 'Date' column")

    data = [row for row in reader if any((v or "").strip() for v in row.values())]
    if not data:
        raise ValueError("CSV file contains no habit rows")

    habit_columns = [h for h in headers if h != date_col and h.strip()]
    if not habit_columns:
        raise ValueError("CSV file contains no habit columns")

    habits = []
    for habit_name in habit_columns:
        habit = {"name": habit_name.strip(), "records": []}
        for row in data:
            raw_day = (row.get(date_col) or "").strip()
            if not raw_day:
                continue
            try:
                day = datetime.date.fromisoformat(raw_day).strftime("%Y-%m-%d")
            except ValueError:
                try:
                    day = datetime.datetime.strptime(raw_day, "%Y-%m-%d").strftime(
                        "%Y-%m-%d"
                    )
                except ValueError:
                    raise ValueError(f"Invalid date '{raw_day}' in CSV") from None
            done = _parse_csv_done(row.get(habit_name), habit_name, day)
            habit["records"].append({"day": day, "done": done})
        habits.append(habit)

    output = {"habits": habits}
    return DictHabitList(output)


def import_ui_page(user: User):
    async def handle_upload(e: events.UploadEventArguments):
        try:
            text = await e.file.text()
            if e.file.name.endswith(".json"):
                other = await import_from_json(text)
            elif e.file.name.endswith(".csv"):
                other = await import_from_csv(text)
            else:
                raise ValueError("Unsupported format")

            habit_list = await user_storage.get_user_habit_list(user)
            habits = HabitListBuilder(habit_list).status(HabitStatus.ACTIVE).build()

            added = set(other.habits) - set(habits)
            merged = set(other.habits) & set(habits)
            unchanged = set(habits) - set(other.habits)
            logger.info(f"added: {added}")
            logger.info(f"merged: {merged}")
            logger.info(f"unchanged: {unchanged}")

            with ui.dialog() as dialog, ui.card().classes("w-64"):
                ui.label(
                    "Are you sure? "
                    + f"{len(added)} habits will be added and "
                    + f"{len(merged)} habits will be merged.",
                )
                with ui.row():
                    ui.button("Yes", on_click=lambda: dialog.submit("Yes"))
                    ui.button("No", on_click=lambda: dialog.submit("No"))
            result = await dialog
            if result != "Yes":
                return

            # 1. Merge habtis with same habit id
            # 2. Add new habits
            await habit_list.merge(other)

            ui.notify(
                f"Imported {len(added) + len(merged)} habits",
                position="top",
                color="positive",
            )
        except json.JSONDecodeError:
            ui.notify("Import failed: Invalid JSON", color="negative", position="top")
        except (ValueError, UnicodeDecodeError) as error:
            logger.warning(f"Import validation failed: {error}")
            ui.notify(f"Import failed: {error}", color="negative", position="top")
        except Exception as error:
            logger.exception("Import failed")
            ui.notify(str(error), color="negative", position="top")

    with layout(title="Import"):
        with ui.column().classes("gap-2"):
            # Upload: https://nicegui.io/documentation/upload
            upload = ui.upload(on_upload=handle_upload, max_files=1)
            upload.props('accept=.json,.csv color="grey-10" flat')
            upload.classes("max-w-full")

            # Note
            with ui.row().classes("gap-1"):
                ui.label("Restore your existing setup and continue")
                with ui.link(target=const.IMPORT_WIKI_PAGE, new_tab=True):
                    ui.icon(icons.HELP)
