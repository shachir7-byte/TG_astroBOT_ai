from datetime import datetime, timedelta, timezone, date
from typing import Optional, Dict, Any
from zoneinfo import ZoneInfo

from sqlalchemy import select, func, desc
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import (
    TIER_FREE,
    TIER_MAX,
    DEFAULT_TIMEZONE,
    INFINITE_SUB_YEAR_THRESHOLD,
)
from app.models import (
    User,
    UserProfile,
    Subscription,
    DailySettings,
    Payment,
    PaymentsLog,
    Promocode,
    PromoCode,
    PromoUsage,
    SentNotification,
    now_utc_naive,
    make_naive_utc,
)
from app.content.texts import (
    PROMO_ACTIVATED_TEXT,
    PROMO_INFINITE_NOTE,
    PROMO_ERR_NOT_FOUND,
    PROMO_ERR_INACTIVE,
    PROMO_ERR_EXPIRED,
    PROMO_ERR_LIMIT,
    PROMO_ERR_ALREADY_USED,
)
from app.services.math import get_zodiac_name_ru


def get_zoneinfo(tz_name: Optional[str]):
    target = tz_name or DEFAULT_TIMEZONE
    try:
        return ZoneInfo(target)
    except Exception:
        try:
            import pytz
            return pytz.timezone(target)
        except Exception:
            return timezone(timedelta(hours=3))


def to_user_local(dt_utc_naive: Optional[datetime], tz_name: Optional[str]) -> Optional[datetime]:
    if dt_utc_naive is None:
        return None
    dt = dt_utc_naive.replace(tzinfo=timezone.utc)
    return dt.astimezone(get_zoneinfo(tz_name))


async def get_or_create_user_profile(session: AsyncSession, user_id: int) -> UserProfile:
    prof = await session.get(UserProfile, user_id)
    if prof:
        return prof
    user = await session.get(User, user_id)
    tz = DEFAULT_TIMEZONE
    if user and user.timezone and user.timezone not in ("", "UTC"):
        tz = user.timezone
    prof = UserProfile(
        user_id=user_id,
        timezone=tz,
        birth_time=user.birth_time if user else None,
        birth_city=user.birth_city if user else None,
        zodiac_sign=user.zodiac_sign if user else None,
        updated_at=now_utc_naive(),
    )
    session.add(prof)
    await session.flush()
    return prof


async def get_latest_subscription(session: AsyncSession, user_id: int) -> Optional[Subscription]:
    stmt = (
        select(Subscription)
        .where(Subscription.user_id == user_id)
        .order_by(desc(Subscription.id))
        .limit(1)
    )
    res = await session.execute(stmt)
    sub = res.scalar_one_or_none()
    if sub:
        return sub

    user = await session.get(User, user_id)
    if user and user.is_max_active():
        exp = make_naive_utc(user.max_expires_at or user.sub_expires_at)
        is_inf = bool(exp and exp.year >= INFINITE_SUB_YEAR_THRESHOLD)
        sub = Subscription(
            user_id=user_id,
            tier=TIER_MAX,
            started_at=make_naive_utc(user.registration_date) or now_utc_naive(),
            expires_at=exp,
            is_infinite=is_inf,
            notify_expiry=True,
            source="sync",
            created_at=now_utc_naive(),
        )
        session.add(sub)
        await session.flush()
    return sub


async def grant_or_extend_subscription(
    session: AsyncSession,
    user_id: int,
    days: int,
    source: str = "payment",
) -> Subscription:
    now = now_utc_naive()
    user = await session.get(User, user_id)
    sub = await get_latest_subscription(session, user_id)
    is_inf = days >= 36500

    if sub and sub.tier == TIER_MAX and (sub.is_infinite or (sub.expires_at and sub.expires_at > now)):
        if sub.is_infinite or is_inf:
            sub.is_infinite = True
            sub.expires_at = now + timedelta(days=36500)
        else:
            base = max(now, sub.expires_at or now)
            sub.expires_at = base + timedelta(days=days)
        sub.source = source
    else:
        sub = Subscription(
            user_id=user_id,
            tier=TIER_MAX,
            started_at=now,
            expires_at=now + timedelta(days=days),
            is_infinite=is_inf,
            notify_expiry=True,
            source=source,
            created_at=now,
        )
        session.add(sub)

    if user:
        user.is_max_subscriber = True
        user.subscription_tier = TIER_MAX
        user.max_expires_at = sub.expires_at
        user.sub_expires_at = sub.expires_at
        user.unlocked_matrix = True
        user.unlocked_compatibility = True
        user.trial_forecasts_left = 999999
        user.expiry_notified_at = None

    await session.flush()
    return sub


async def set_notify_expiry(session: AsyncSession, user_id: int, enabled: bool) -> None:
    sub = await get_latest_subscription(session, user_id)
    if sub:
        sub.notify_expiry = enabled
        await session.flush()


async def get_profile_summary(session: AsyncSession, user_id: int) -> Dict[str, Any]:
    user = await session.get(User, user_id)
    profile = await get_or_create_user_profile(session, user_id)
    sub = await get_latest_subscription(session, user_id)
    tz_name = profile.timezone or DEFAULT_TIMEZONE
    now = now_utc_naive()

    is_max = False
    is_infinite = False
    started_local = None
    expires_local = None
    days_left = None

    if sub and sub.tier >= TIER_MAX:
        exp = make_naive_utc(sub.expires_at)
        is_infinite = bool(sub.is_infinite or (exp and exp.year >= INFINITE_SUB_YEAR_THRESHOLD))
        if is_infinite or (exp and exp > now):
            is_max = True
            started_local = to_user_local(make_naive_utc(sub.started_at), tz_name)
            if not is_infinite and exp:
                expires_local = to_user_local(exp, tz_name)
                local_today = to_user_local(now, tz_name).date()
                days_left = max(0, (expires_local.date() - local_today).days)

    if not is_max and user and user.is_max_active():
        is_max = True
        exp = make_naive_utc(user.max_expires_at or user.sub_expires_at)
        is_infinite = bool(exp and exp.year >= INFINITE_SUB_YEAR_THRESHOLD)
        started_local = to_user_local(make_naive_utc(user.registration_date), tz_name)
        if not is_infinite and exp:
            expires_local = to_user_local(exp, tz_name)
            local_today = to_user_local(now, tz_name).date()
            days_left = max(0, (expires_local.date() - local_today).days)

    if is_infinite:
        tier_status = "MAX ∞"
    elif is_max:
        tier_status = "MAX"
    else:
        tier_status = "FREE"

    res_stars_old = await session.execute(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.user_id == user_id)
    )
    stars_old = int(res_stars_old.scalar() or 0)

    res_stars_log = await session.execute(
        select(func.coalesce(func.sum(PaymentsLog.amount), 0)).where(
            PaymentsLog.user_id == user_id,
            PaymentsLog.status == "completed",
        )
    )
    stars_log = int(res_stars_log.scalar() or 0)
    stars_spent = max(stars_old, stars_log)

    res_promos = await session.execute(
        select(func.count(PromoUsage.id)).where(PromoUsage.user_id == user_id)
    )
    promos_count = int(res_promos.scalar() or 0)

    first_name = (user.first_name if user else None) or "Пользователь"
    last_name = f" {user.last_name}" if (user and user.last_name) else ""
    full_name = f"{first_name}{last_name}".strip()

    sun_sign = user.natal_sun if (user and user.natal_sun) else (
        get_zodiac_name_ru(user.zodiac_sign) if (user and user.zodiac_sign) else "Не указан"
    )
    dob_str = user.dob.strftime("%d.%m.%Y") if (user and user.dob) else "Не указана"
    reg_local = to_user_local(make_naive_utc(user.registration_date), tz_name) if (user and user.registration_date) else None
    reg_str = reg_local.strftime("%d.%m.%Y") if reg_local else "—"

    return {
        "user": user,
        "profile": profile,
        "sub": sub,
        "full_name": full_name,
        "sun_sign": sun_sign,
        "dob": dob_str,
        "reg_date": reg_str,
        "tier_status": tier_status,
        "is_max": is_max,
        "is_infinite": is_infinite,
        "started_at": started_local.strftime("%d.%m.%Y") if started_local else None,
        "expires_at": "бессрочно" if is_infinite else (expires_local.strftime("%d.%m.%Y") if expires_local else None),
        "days_left": days_left,
        "stars_spent": stars_spent,
        "promos_count": promos_count,
        "timezone": tz_name,
    }


async def has_sent_notification(
    session: AsyncSession, user_id: int, kind: str, subscription_id: int
) -> bool:
    stmt = select(SentNotification.id).where(
        SentNotification.user_id == user_id,
        SentNotification.kind == kind,
        SentNotification.subscription_id == subscription_id,
    )
    res = await session.execute(stmt)
    return res.scalar_one_or_none() is not None


async def record_sent_notification(
    session: AsyncSession,
    user_id: int,
    kind: str,
    subscription_id: int,
    sent_date: date,
) -> bool:
    """Idempotently records notification; returns False if already sent."""
    notif = SentNotification(
        user_id=user_id,
        kind=kind,
        subscription_id=subscription_id,
        sent_date=sent_date,
        sent_at=now_utc_naive(),
    )
    try:
        async with session.begin_nested():
            session.add(notif)
            await session.flush()
        return True
    except IntegrityError:
        return False


async def apply_promocode_v2(
    session: AsyncSession,
    user_id: int,
    raw_code: str,
    now_override: Optional[datetime] = None,
) -> tuple[bool, str]:
    """Applies promocode from `promocodes` table (\STAR etc.) with full validation and expiry stacking."""
    code_input = raw_code.strip()
    if not code_input:
        return False, PROMO_ERR_NOT_FOUND

    now = now_override or now_utc_naive()
    candidates = {code_input, code_input.upper(), code_input.lstrip("\\").upper(), "\\" + code_input.lstrip("\\").upper()}

    stmt = select(Promocode).where(Promocode.code.in_(candidates)).limit(1)
    res = await session.execute(stmt)
    promo = res.scalar_one_or_none()

    if not promo:
        return False, PROMO_ERR_NOT_FOUND
    if not promo.active:
        return False, PROMO_ERR_INACTIVE

    exp_at = make_naive_utc(promo.expires_at)
    if exp_at and now > exp_at:
        return False, PROMO_ERR_EXPIRED

    used_stmt = select(PromoUsage.id).where(
        PromoUsage.user_id == user_id,
        PromoUsage.promo_code == promo.code.lower(),
    )
    if (await session.execute(used_stmt)).scalar_one_or_none():
        return False, PROMO_ERR_ALREADY_USED

    if promo.activations_used >= promo.max_activations:
        return False, PROMO_ERR_LIMIT

    prof = await get_or_create_user_profile(session, user_id)
    current_sub = await get_latest_subscription(session, user_id)
    is_inf = bool(
        current_sub and (
            current_sub.is_infinite
            or (current_sub.expires_at and current_sub.expires_at.year >= INFINITE_SUB_YEAR_THRESHOLD)
        )
    )

    promo.activations_used += 1
    session.add(PromoUsage(promo_code=promo.code.lower(), user_id=user_id, used_at=now))

    remaining = max(0, promo.max_activations - promo.activations_used)

    if is_inf:
        await session.flush()
        return True, (
            f"{PROMO_INFINITE_NOTE}\n"
            f"Осталось активаций: <b>{remaining}/{promo.max_activations}</b>"
        )

    sub = await grant_or_extend_subscription(session, user_id, days=promo.duration_days, source=f"promo:{promo.code}")
    local_exp = to_user_local(sub.expires_at, prof.timezone)
    exp_str = local_exp.strftime("%d.%m.%Y") if local_exp else sub.expires_at.strftime("%d.%m.%Y")
    await session.flush()

    return True, PROMO_ACTIVATED_TEXT.format(
        expires_str=exp_str,
        remaining=remaining,
        max_act=promo.max_activations,
    )
