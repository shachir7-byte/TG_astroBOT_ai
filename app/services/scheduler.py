import asyncio
import logging
from datetime import datetime, timedelta
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter, TelegramNetworkError
from sqlalchemy import select

from app.config import (
    TIER_MAX,
    DEFAULT_TIMEZONE,
    DAILY_DEFAULT_TIME,
    EXPIRY_DAILY_SHIFT_MINUTES,
    EXPIRY_PUSH_DAYS,
    INFINITE_SUB_YEAR_THRESHOLD,
)
from app.models import (
    async_session_maker,
    User,
    UserRepo,
    Subscription,
    UserProfile,
    DailySettings,
    SentNotification,
    now_utc_naive,
    make_naive_utc,
)
from app.services.subscriptions import (
    to_user_local,
    has_sent_notification,
    record_sent_notification,
)
from app.services.daily_service import (
    generate_daily_horoscope_block,
    generate_daily_tarot_block,
    combine_daily_messages,
    is_tarot_paid_active,
)
from app.content.texts import (
    EXPIRY_PUSH_TEXTS,
    EXPIRY_BTN_EXTEND,
    EXPIRY_BTN_DISABLE,
    DAILY_HOROSCOPE_BTN_TIME,
    DAILY_HOROSCOPE_BTN_PAUSE,
    TAROT_DAILY_BTN_MORE,
    TAROT_DAILY_BTN_PAUSE,
    TAROT_DAILY_BTN_TIME,
)

logger = logging.getLogger(__name__)

scheduler_bot: Optional[Bot] = None
scheduler = AsyncIOScheduler()


async def init_scheduler_bot(bot: Bot):
    """Reuses main Bot instance so proxy and session timeouts apply to push notifications."""
    global scheduler_bot
    scheduler_bot = bot


async def close_scheduler_bot():
    global scheduler_bot
    scheduler_bot = None


async def _send_with_retry(user_id: int, text: str, kb: InlineKeyboardMarkup) -> bool:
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


def _shift_hhmm(hhmm: str, shift_minutes: int) -> str:
    try:
        h, m = map(int, hhmm.split(":"))
        total = (h * 60 + m + shift_minutes) % (24 * 60)
        return f"{total // 60:02d}:{total % 60:02d}"
    except Exception:
        return hhmm


async def check_subscription_expiry_job():
    """Sends 3 idempotent expiry notifications (3d / 1d / last day) in user's timezone."""
    if not scheduler_bot:
        return

    now_utc = now_utc_naive()

    async with async_session_maker() as session:
        stmt = (
            select(Subscription, UserProfile.timezone)
            .outerjoin(UserProfile, UserProfile.user_id == Subscription.user_id)
            .where(
                Subscription.tier >= TIER_MAX,
                Subscription.is_infinite == False,
                Subscription.notify_expiry == True,
                Subscription.expires_at.isnot(None),
                Subscription.expires_at > now_utc,
            )
        )
        res = await session.execute(stmt)
        rows = list(res.all())
        if not rows:
            return

        kb = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text=EXPIRY_BTN_EXTEND, callback_data="sub_screen:expiry"),
                InlineKeyboardButton(text=EXPIRY_BTN_DISABLE, callback_data="disable_expiry_notify"),
            ]
        ])

        for sub, tz_name in rows:
            exp = make_naive_utc(sub.expires_at)
            if not exp or exp.year >= INFINITE_SUB_YEAR_THRESHOLD:
                continue

            tz = tz_name or DEFAULT_TIMEZONE
            local_now = to_user_local(now_utc, tz)
            local_exp = to_user_local(exp, tz)
            if local_now.hour < 10:
                continue

            days_left = (local_exp.date() - local_now.date()).days
            if days_left not in EXPIRY_PUSH_DAYS:
                continue

            kind = f"expiry_{days_left}d"
            if await has_sent_notification(session, sub.user_id, kind, sub.id):
                continue

            text = EXPIRY_PUSH_TEXTS[days_left]
            sent = await _send_with_retry(sub.user_id, text, kb)
            if sent:
                await record_sent_notification(session, sub.user_id, kind, sub.id, local_now.date())
            await asyncio.sleep(0.05)

        await session.commit()


async def daily_dispatch_job():
    """Sends at most 1 daily message (horoscope and/or tarot) per user in user's timezone."""
    if not scheduler_bot:
        return

    now_utc = now_utc_naive()

    async with async_session_maker() as session:
        stmt = (
            select(User, DailySettings, UserProfile.timezone)
            .join(DailySettings, DailySettings.user_id == User.user_id)
            .outerjoin(UserProfile, UserProfile.user_id == User.user_id)
        )
        res = await session.execute(stmt)
        rows = list(res.all())

        for user, ds, prof_tz in rows:
            tz = prof_tz or ds.tz or DEFAULT_TIMEZONE
            local_now = to_user_local(now_utc, tz)
            local_date = local_now.date()
            local_hhmm = local_now.strftime("%H:%M")
            day_key = int(local_date.strftime("%Y%m%d"))

            # Frequency cap: max 1 daily dispatch per user per local day
            if await has_sent_notification(session, user.user_id, "daily_dispatch", day_key):
                continue

            # Check if an expiry push was sent today -> shift daily dispatch by +15 minutes
            exp_stmt = select(SentNotification.sent_at).where(
                SentNotification.user_id == user.user_id,
                SentNotification.sent_date == local_date,
                SentNotification.kind.like("expiry_%"),
            ).limit(1)
            exp_res = await session.execute(exp_stmt)
            exp_sent_at = exp_res.scalar_one_or_none()

            shift = 0
            if exp_sent_at:
                exp_local_hhmm = to_user_local(make_naive_utc(exp_sent_at), tz).strftime("%H:%M")
                if abs(int(exp_local_hhmm[:2]) * 60 + int(exp_local_hhmm[3:]) - (int(local_hhmm[:2]) * 60 + int(local_hhmm[3:]))) <= EXPIRY_DAILY_SHIFT_MINUTES:
                    shift = EXPIRY_DAILY_SHIFT_MINUTES

            is_max = user.is_max_active()
            horoscope_block = None
            tarot_block = None
            kb = None

            if is_max:
                if not ds.enabled:
                    continue
                target_time = _shift_hhmm(ds.time_local or DAILY_DEFAULT_TIME, shift)
                if local_hhmm != target_time:
                    continue
                horoscope_block = generate_daily_horoscope_block(user, local_date, ds.filter or "my_sign")
                tarot_block = generate_daily_tarot_block(user.user_id, local_date, ds.tarot_draw_count or 0)
                kb = InlineKeyboardMarkup(inline_keyboard=[
                    [
                        InlineKeyboardButton(text=TAROT_DAILY_BTN_MORE, callback_data="tarot_more"),
                        InlineKeyboardButton(text=DAILY_HOROSCOPE_BTN_TIME, callback_data="daily_time"),
                        InlineKeyboardButton(text=DAILY_HOROSCOPE_BTN_PAUSE, callback_data="daily_pause"),
                    ]
                ])
            else:
                if not is_tarot_paid_active(ds, now_utc):
                    continue
                target_time = _shift_hhmm(ds.tarot_time_local or DAILY_DEFAULT_TIME, shift)
                if local_hhmm != target_time:
                    continue
                tarot_block = generate_daily_tarot_block(user.user_id, local_date, ds.tarot_draw_count or 0)
                kb = InlineKeyboardMarkup(inline_keyboard=[
                    [
                        InlineKeyboardButton(text=TAROT_DAILY_BTN_MORE, callback_data="tarot_more"),
                        InlineKeyboardButton(text=TAROT_DAILY_BTN_PAUSE, callback_data="tarot_pause"),
                        InlineKeyboardButton(text=TAROT_DAILY_BTN_TIME, callback_data="tarot_time"),
                    ]
                ])

            full_text = combine_daily_messages(horoscope_block, tarot_block)
            if not full_text:
                continue

            sent = await _send_with_retry(user.user_id, full_text, kb)
            if sent:
                await record_sent_notification(session, user.user_id, "daily_dispatch", day_key, local_date)
            await asyncio.sleep(0.05)

        await session.commit()


def start_scheduler():
    scheduler.add_job(
        daily_dispatch_job,
        CronTrigger(minute="*"),
        id="daily_dispatch",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.add_job(
        check_subscription_expiry_job,
        CronTrigger(minute="*/15"),
        id="sub_expiry_daily",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.start()
    logger.info("Scheduler started successfully (daily_dispatch + 3-stage expiry check)")


def stop_scheduler():
    scheduler.shutdown(wait=False)
    logger.info("Scheduler stopped")
