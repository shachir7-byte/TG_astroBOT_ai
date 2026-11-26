import os
import sys
import asyncio
import logging
from logging.handlers import RotatingFileHandler
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from app.config import BOT_TOKEN, BASE_DIR, PROXY_URL
from app.models import init_db, close_db
from app.middlewares import ActivityMiddleware
from app.handlers import start, horoscope, settings, payments, profile, admin, promo, bukvitsa, push_actions, fallback
from app.services.scheduler import start_scheduler, stop_scheduler, init_scheduler_bot, close_scheduler_bot


# ===== FLUSHING ROTATING FILE HANDLER (10 MB x 5 backups) =====
class FlushingRotatingFileHandler(RotatingFileHandler):
    """RotatingFileHandler that flushes records to logs/bot.log immediately without buffering."""
    def emit(self, record):
        super().emit(record)
        self.flush()


# ===== LOGGING SETUP =====
log_dir = BASE_DIR / "logs"
log_dir.mkdir(parents=True, exist_ok=True)
log_file_path = log_dir / "bot.log"

file_handler = FlushingRotatingFileHandler(
    log_file_path,
    maxBytes=10 * 1024 * 1024,  # 10 MB
    backupCount=5,
    encoding="utf-8"
)
console_handler = logging.StreamHandler(sys.stdout)

formatter = logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
file_handler.setFormatter(formatter)
file_handler.setLevel(logging.INFO)

console_handler.setFormatter(formatter)
console_handler.setLevel(logging.ERROR)  # Clean console: only critical/error in stdout

root_logger = logging.getLogger()
root_logger.setLevel(logging.INFO)
root_logger.handlers.clear()
root_logger.addHandler(file_handler)
root_logger.addHandler(console_handler)

# Suppress background noisy loggers
logging.getLogger("aiogram.event").setLevel(logging.WARNING)
logging.getLogger("apscheduler").setLevel(logging.WARNING)
logging.getLogger("apscheduler.executors.default").setLevel(logging.WARNING)
logging.getLogger("asyncio").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)


async def main():
    logger.info("Initializing Database...")
    await init_db()

    # Configure custom AiohttpSession with proxy support and 60s timeout
    if PROXY_URL:
        logger.info(f"Using proxy: {PROXY_URL}")
        custom_session = AiohttpSession(proxy=PROXY_URL)
    else:
        logger.info("No proxy provided, running with direct connection.")
        custom_session = AiohttpSession()
    custom_session.timeout = 60.0

    bot = Bot(
        token=BOT_TOKEN,
        session=custom_session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML)
    )
    dp = Dispatcher(storage=MemoryStorage())
    dp.update.middleware(ActivityMiddleware())

    # Include routers in proper precedence
    dp.include_router(admin.router)
    dp.include_router(start.router)
    dp.include_router(horoscope.router)
    dp.include_router(settings.router)
    dp.include_router(payments.router)
    dp.include_router(profile.router)
    dp.include_router(promo.router)
    dp.include_router(bukvitsa.router)
    dp.include_router(push_actions.router)
    dp.include_router(fallback.router)  # Fallback router must ALWAYS be last!

    # Initialize background scheduler with the same Bot/session
    await init_scheduler_bot(bot)
    start_scheduler()

    logger.info("Starting Bot Polling with 30s timeout...")
    try:
        await dp.start_polling(
            bot,
            polling_timeout=30,
            request_timeout=60,
            handle_signals=True
        )
    finally:
        logger.info("Stopping Bot...")
        stop_scheduler()
        await close_scheduler_bot()
        await bot.session.close()
        await close_db()


if __name__ == "__main__":
    asyncio.run(main())
