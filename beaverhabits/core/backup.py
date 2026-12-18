import asyncio
import io
import json
import re
from io import BytesIO

import httpx
import requests

from beaverhabits.logger import logger
from beaverhabits.storage.dict import DictHabitList
from beaverhabits.storage.storage import HabitList

_BOT_TOKEN_RE = re.compile(r"bot[^/\s]+")


class TelegramUserConfigError(RuntimeError):
    """Raised when Telegram rejects the user's bot token or chat_id (400/401/403/404)."""


def sanitize_telegram_error(err: BaseException | str) -> str:
    return _BOT_TOKEN_RE.sub("bot***", str(err))


def send_json_file(file: BytesIO, chat_id: str, token: str):
    files = {"document": file}
    data = {"chat_id": chat_id}
    logger.debug(f"Sending file to Telegram chat {chat_id}")
    try:
        resp = requests.post(
            f"https://api.telegram.org/bot{token}/sendDocument",
            files=files,
            data=data,
            timeout=5,
        )
        resp.raise_for_status()
    except requests.HTTPError as e:
        code = e.response.status_code if e.response is not None else 0
        if code in (400, 401, 403, 404):
            raise TelegramUserConfigError(sanitize_telegram_error(e)) from None
        raise RuntimeError(sanitize_telegram_error(e)) from None
    except Exception as e:
        raise RuntimeError(sanitize_telegram_error(e)) from None


async def async_send_json_file(payload: bytes, chat_id: str, token: str) -> None:
    data = {"chat_id": chat_id}
    logger.debug(f"Sending file to Telegram chat {chat_id}")
    url = f"https://api.telegram.org/bot{token}/sendDocument"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            for attempt in range(2):
                try:
                    files = {"document": ("habits.json", payload, "application/json")}
                    resp = await client.post(url, files=files, data=data)
                    resp.raise_for_status()
                    return
                except httpx.TransportError:
                    if attempt == 0:
                        await asyncio.sleep(1.0)
                        continue
                    raise
    except httpx.HTTPStatusError as e:
        if e.response.status_code in (400, 401, 403, 404):
            raise TelegramUserConfigError(sanitize_telegram_error(e)) from None
        raise RuntimeError(sanitize_telegram_error(e)) from None
    except Exception as e:
        raise RuntimeError(sanitize_telegram_error(e)) from None


def backup_to_telegram(token: str, chat_id: str, habit_list: HabitList):
    logger.info(f"Sending backup to Telegram chat {chat_id}")
    if not isinstance(habit_list, DictHabitList):
        raise TypeError("Habit list must be of type DictHabitList")

    binary_data = io.BytesIO(json.dumps(habit_list.data).encode())
    send_json_file(file=binary_data, token=token, chat_id=chat_id)


async def async_backup_to_telegram(
    token: str, chat_id: str, habit_list: HabitList
) -> None:
    logger.info(f"Sending backup to Telegram chat {chat_id}")
    if not isinstance(habit_list, DictHabitList):
        raise TypeError("Habit list must be of type DictHabitList")

    payload = json.dumps(habit_list.data).encode()
    await async_send_json_file(payload=payload, token=token, chat_id=chat_id)
