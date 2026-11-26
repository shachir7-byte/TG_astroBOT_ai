import asyncio
import logging
from datetime import datetime, timedelta
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter, TelegramNetworkError

from app.config import PUSH_SCHEDULE, PUSH_ANTI_SPAM_HOURS, PRICE_MAX_SUB_STARS
from app.models import async_session_maker, User, UserRepo, now_utc_naive, make_naive_utc
from app.services.push_scenarios import pick_scenario_for_user
from sqlalchemy import select

logger = logging.getLogger(__name__)

scheduler_bot: Optional[Bot] = None
scheduler = AsyncIOScheduler()

WEEKDAY_INTROS = {
    0: "🚀 <b>Старт недели: энергия, карьера и баланс</b>",
    2: "⚖️ <b>Экватор недели: отношения и интуиция</b>",
    4: "🌿 <b>Пятница: перезагрузка и планы на выходные</b>",
}


async def init_scheduler_bot(bot: Bot):
    """Reuses main Bot instance so proxy and session timeouts apply to push notifications."""
    global scheduler_bot
    scheduler_bot = bot


async def close_scheduler_bot():
    """Detaches scheduler bot reference (session is closed by main bot shutdown)."""
    global scheduler_bot
    scheduler_bot = None


async def _send_with_retry(user_id: int, text: str, kb: InlineKeyboardMarkup) -> bool:
    """Sends a push message with retry on TelegramRetryAfter or transient network errors."""
    if not scheduler_bot:
        return False

    for attempt in range(2):
        try:
            await scheduler_bot.send_message(user_id, text, reply_markup=kb, parse_mode="HTML")
            return True
        except TelegramForbiddenError:
            async with async_session_maker() as session:
                repo = UserRepo(session)
                await repo.update(user_id, notifications_enabled=False)
                await session.commit()
            logger.warning(f"User {user_id} blocked bot. Disabled notifications.")
            return False
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after)
        except TelegramNetworkError as e:
            if attempt == 0:
                await asyncio.sleep(2)
            else:
                logger.error(f"Network error sending push to {user_id}: {e}")
                return False
        except Exception as e:
            logger.error(f"Error sending push notification to {user_id}: {e}")
            return False
    return False


async def send_daily_teaser(user, weekday: int) -> Optional[str]:
    user_id = user.user_id
    if not scheduler_bot or user_id == scheduler_bot.id:
        return None

    scenario = pick_scenario_for_user(getattr(user, "last_command_id", None), weekday)
    first_name = user.first_name.strip() if user.first_name else "Друг"
    intro = WEEKDAY_INTROS.get(weekday, "✨ <b>Космическое напоминание</b>")
    text_content = f"{intro}\n\n{first_name}, {scenario.push_text[0].lower()}{scenario.push_text[1:]}" if scenario.push_text[0].isalpha() else f"{intro}\n\n{first_name}!\n{scenario.push_text}"

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=scenario.button_text, callback_data=f"push_cmd:{scenario.id}")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="cb_main_menu")],
    ])

    sent = await _send_with_retry(user_id, text_content, kb)
    return scenario.id if sent else None


async def daily_notification_job():
    now_local = datetime.now()
    weekday = now_local.weekday()  # 0=Mon, 2=Wed, 4=Fri
    target_time = PUSH_SCHEDULE.get(weekday)
    if not target_time or now_local.strftime("%H:%M") != target_time:
        return

    now_utc = now_utc_naive()
    anti_spam_cutoff = now_utc - timedelta(hours=PUSH_ANTI_SPAM_HOURS)
    today_utc = now_utc.date()

    async with async_session_maker() as session:
        repo = UserRepo(session)
        all_users = await repo.get_active_push_users()

    eligible_users = []
    for u in all_users:
        last_push = make_naive_utc(getattr(u, "last_push_sent_at", None))
        if last_push and last_push.date() == today_utc:
            continue
        last_active = make_naive_utc(getattr(u, "last_active_at", None) or getattr(u, "updated_at", None))
        if last_active and last_active >= anti_spam_cutoff:
            continue
        eligible_users.append(u)

    if not eligible_users:
        logger.info(f"Push job {now_local.strftime('%A %H:%M')}: 0 eligible users (skipped/anti-spam).")
        return

    logger.info(f"Sending scheduled pushes ({now_local.strftime('%A %H:%M')}) to {len(eligible_users)} users.")

    sent_updates = []
    batch_size = 25
    for i in range(0, len(eligible_users), batch_size):
        batch = eligible_users[i:i + batch_size]
        for u in batch:
            cmd_id = await send_daily_teaser(u, weekday)
            if cmd_id:
                sent_updates.append((u.user_id, cmd_id))
            await asyncio.sleep(0.05)  # Respect Telegram API 30 msg/sec limit

    if sent_updates:
        async with async_session_maker() as session:
            repo = UserRepo(session)
            for uid, cmd_id in sent_updates:
                u = await repo.get(uid)
                if u:
                    u.last_command_id = cmd_id
                    u.last_push_sent_at = now_utc
            await session.commit()
        logger.info(f"Push job complete: {len(sent_updates)}/{len(eligible_users)} delivered.")


async def check_subscription_expiry_job():
    """Sends a 24h reminder before MAX subscription expires with 1-click renewal."""
    if not scheduler_bot:
        return

    now_utc = now_utc_naive()
    window_end = now_utc + timedelta(hours=24)

    async with async_session_maker() as session:
        stmt = select(User).where(
            User.is_max_subscriber == True,
            User.max_expires_at.isnot(None),
            User.max_expires_at > now_utc,
            User.max_expires_at <= window_end,
            User.expiry_notified_at.is_(None),
        )
        res = await session.execute(stmt)
        users = list(res.scalars().all())

        if not users:
            return

        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=f"🔄 Продлить на 30 дней ({PRICE_MAX_SUB_STARS} ⭐)", callback_data="buy_sub:30")],
            [InlineKeyboardButton(text="👑 Все тарифы", callback_data="sub_screen:profile")],
        ])

        for u in users:
            exp_str = u.max_expires_at.strftime("%d.%m.%Y %H:%M") if u.max_expires_at else "завтра"
            text = (
                f"⏳ <b>До окончания подписки 👑 MAX осталось меньше 24 часов</b>\n\n"
                f"Подписка завершится: <b>{exp_str} UTC</b>.\n"
                f"Продли доступ в 1 клик, чтобы не потерять расширенные биоритмы, натальную карту и синастрию!"
            )
            sent = await _send_with_retry(u.user_id, text, kb)
            if sent:
                u.expiry_notified_at = now_utc
            await asyncio.sleep(0.05)

        await session.commit()


def start_scheduler():
    scheduler.add_job(
        daily_notification_job,
        CronTrigger(minute="*"),
        id="daily_forecast",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.add_job(
        check_subscription_expiry_job,
        CronTrigger(minute="5"),
        id="sub_expiry_24h",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.start()
    logger.info("Scheduler started successfully (Mon 20:00, Wed 19:00, Fri 20:00 + 24h expiry check)")


def stop_scheduler():
    scheduler.shutdown(wait=False)
    logger.info("Scheduler stopped")
