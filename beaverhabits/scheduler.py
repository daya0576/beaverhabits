import asyncio
import datetime

from loguru import logger

from beaverhabits import views
from beaverhabits.configs import settings


DEFAULT_DAILY_SECONDS = 60 * 60 * 24


async def daily_backup_task():
    logger.info("Starting daily backup task")
    while True:
        now = datetime.datetime.now()

        # Default to run at midnight
        next_run = (now + datetime.timedelta(days=1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        wait_time = (next_run - now).total_seconds()

        if (
            settings.DAILY_BACKUP_INTERVAL > 0
            and settings.DAILY_BACKUP_INTERVAL != DEFAULT_DAILY_SECONDS
        ):
            # Only override midnight alignment when a custom interval is set
            wait_time = settings.DAILY_BACKUP_INTERVAL

        await asyncio.sleep(wait_time)

        # Call the function to backup all users' data
        try:
            await views.backup_all_users()
        except Exception:
            logger.exception("Error during daily backup task")
