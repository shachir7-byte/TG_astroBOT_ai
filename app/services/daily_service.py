import hashlib
from datetime import date, datetime, timedelta
from typing import Optional, Tuple

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import (
    DEFAULT_TIMEZONE,
    DAILY_DEFAULT_TIME,
    TAROT_DAILY_DAYS,
)
from app.models import DailySettings, User, now_utc_naive, make_naive_utc
from app.services.access import DIVIDER
from app.services.math import get_zodiac_name_ru
from app.services.renderers import TAROT_DETAILS
from app.services.subscriptions import get_or_create_user_profile, to_user_local


HOROSCOPE_FOCUS = [
    "Хороший момент, чтобы сфокусироваться на одном главном деле и не распыляться.",
    "День благоволит переговорам, коротким звонкам и быстрой фиксации договорённостей.",
    "Доверяй первому спокойному ощущению — интуиция сегодня точнее долгих сомнений.",
    "Удачное время для наведения порядка в задачах, финансах и личных границах.",
    "Неожиданная идея во второй половине дня подскажет короткий путь к цели.",
    "Сбавь темп там, где чувствуешь сопротивление, и сделай ставку на качество.",
]

HOROSCOPE_ADVICE = [
    "Вечером дай себе 30 минут тишины без экранов.",
    "Перепроверь важные цифры и не обещай лишнего на эмоциях.",
    "Поддержи инициативу близкого человека — это вернётся теплом.",
    "Закрой одну старую мелочь, которая давно оттягивает внимание.",
]


async def get_or_create_daily_settings(session: AsyncSession, user_id: int) -> DailySettings:
    ds = await session.get(DailySettings, user_id)
    if ds:
        return ds
    prof = await get_or_create_user_profile(session, user_id)
    ds = DailySettings(
        user_id=user_id,
        enabled=True,
        time_local=DAILY_DEFAULT_TIME,
        tz=prof.timezone or DEFAULT_TIMEZONE,
        filter="my_sign",
        tarot_enabled=False,
        tarot_until=None,
        tarot_time_local=DAILY_DEFAULT_TIME,
        tarot_demo_shown=False,
        tarot_draw_count=0,
    )
    session.add(ds)
    await session.flush()
    return ds


def _det_idx(seed_str: str, modulo: int) -> int:
    digest = hashlib.sha256(seed_str.encode("utf-8")).hexdigest()
    return int(digest[:12], 16) % modulo


def generate_daily_horoscope_block(user: User, local_date: date, filter_mode: str = "my_sign") -> str:
    """Deterministic daily horoscope block: seed = sha256(user_id + date)."""
    sign_key = user.zodiac_sign or "aries"
    sign_ru = get_zodiac_name_ru(sign_key)
    seed = f"horoscope:{user.user_id}:{local_date.isoformat()}:{filter_mode}"
    focus = HOROSCOPE_FOCUS[_det_idx(seed + ":f", len(HOROSCOPE_FOCUS))]
    advice = HOROSCOPE_ADVICE[_det_idx(seed + ":a", len(HOROSCOPE_ADVICE))]
    header_sign = sign_ru if filter_mode == "my_sign" else "Все знаки • Общий фон"
    return (
        f"☀️ <b>Ежедневный гороскоп ({local_date.strftime('%d.%m.%Y')})</b>\n"
        f"Знак: <b>{header_sign}</b>\n"
        f"{focus}\n"
        f"<blockquote>💡 Совет: {advice}</blockquote>"
    )


def generate_daily_tarot_block(user_id: int, local_date: date, draw_count: int = 0) -> str:
    """Deterministic daily tarot spread: seed = sha256(user_id + date + count)."""
    seed = f"tarot:{user_id}:{local_date.isoformat()}:{draw_count}"
    card_num = _det_idx(seed + ":card", 22) + 1
    name, theme, pos, tags, essence, advice, warn = TAROT_DETAILS[card_num]
    return (
        f"🃏 <b>Ежедневный расклад Таро ({local_date.strftime('%d.%m.%Y')})</b>\n"
        f"Карта: <b>{card_num} — {name}</b> ({pos})\n"
        f"<code>{tags}</code>\n"
        f"• <b>Суть:</b> {essence}\n"
        f"• <b>Совет:</b> {advice}\n"
        f"<blockquote>⚠️ {warn}</blockquote>"
    )


def generate_tarot_demo_block() -> str:
    """Demo tarot spread in the exact same format as the real daily spread."""
    name, theme, pos, tags, essence, advice, warn = TAROT_DETAILS[17]
    return (
        f"✨ <b>Пример ежедневного расклада (Демо):</b>\n"
        f"{DIVIDER}\n"
        f"🃏 <b>Ежедневный расклад Таро (пример)</b>\n"
        f"Карта: <b>17 — {name}</b> ({pos})\n"
        f"<code>{tags}</code>\n"
        f"• <b>Суть:</b> {essence}\n"
        f"• <b>Совет:</b> {advice}\n"
        f"<blockquote>⚠️ {warn}</blockquote>"
    )


def combine_daily_messages(horoscope_block: Optional[str], tarot_block: Optional[str]) -> str:
    parts = [p for p in (horoscope_block, tarot_block) if p]
    return f"\n{DIVIDER}\n".join(parts)


def is_tarot_paid_active(ds: Optional[DailySettings], now_utc: Optional[datetime] = None) -> bool:
    if not ds or not ds.tarot_enabled or not ds.tarot_until:
        return False
    now = now_utc or now_utc_naive()
    until = make_naive_utc(ds.tarot_until)
    return bool(until and until > now)


async def activate_daily_tarot(
    session: AsyncSession,
    user_id: int,
    time_local: Optional[str] = None,
    days: int = TAROT_DAILY_DAYS,
) -> Tuple[DailySettings, str]:
    ds = await get_or_create_daily_settings(session, user_id)
    now = now_utc_naive()
    current_until = make_naive_utc(ds.tarot_until)
    base = max(now, current_until) if (current_until and current_until > now) else now
    ds.tarot_enabled = True
    ds.tarot_until = base + timedelta(days=days)
    if time_local:
        ds.tarot_time_local = time_local
    await session.flush()

    local_until = to_user_local(ds.tarot_until, ds.tz)
    until_str = local_until.strftime("%d.%m.%Y") if local_until else ds.tarot_until.strftime("%d.%m.%Y")
    return ds, until_str
