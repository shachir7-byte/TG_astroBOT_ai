from enum import IntEnum
from datetime import datetime, date, timedelta, timezone
from typing import Optional, List, Dict, Any, Tuple
from sqlalchemy import BigInteger, String, Date, DateTime, Integer, Boolean, ForeignKey, UniqueConstraint, func, select, desc, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.ext.asyncio import AsyncAttrs, create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.exc import IntegrityError, OperationalError

from app.config import (
    DATABASE_URL, TIER_FREE, TIER_MEDIUM, TIER_MAX,
    FREE_USES_PER_PERIOD, FREE_PERIOD_DAYS, TIER_NAMES,
    DOB_CHANGE_COOLDOWN_DAYS, MAX_DOB_CHANGES_TOTAL, FREE_TRIALS_DEFAULT,
    MASTER_PROMO_CODE, DEFAULT_TIMEZONE, DAILY_DEFAULT_TIME, PROMO_STAR_CODE
)


def make_naive_utc(dt: Optional[datetime]) -> Optional[datetime]:
    """Ensures datetime is offset-naive in UTC to prevent tz subtraction crashes in SQLite/PostgreSQL."""
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def now_utc_naive() -> datetime:
    """Returns current naive UTC datetime."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(AsyncAttrs, DeclarativeBase):
    pass


class SubscriptionTier(IntEnum):
    FREE = 0
    MEDIUM = 1
    MAX = 2


class User(Base):
    __tablename__ = "users"

    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    first_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    last_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    username: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    gender: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    dob: Mapped[Optional[Date]] = mapped_column(Date, nullable=True)
    zodiac_sign: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)

    registration_date: Mapped[datetime] = mapped_column(
        DateTime, default=now_utc_naive
    )

    # Trial & Stars system (v6.0)
    trial_forecasts_left: Mapped[int] = mapped_column(Integer, default=FREE_TRIALS_DEFAULT)
    stars_balance: Mapped[int] = mapped_column(Integer, default=0)
    is_max_subscriber: Mapped[bool] = mapped_column(Boolean, default=False)
    max_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    free_uses_left: Mapped[int] = mapped_column(Integer, default=FREE_USES_PER_PERIOD)
    free_period_start: Mapped[datetime] = mapped_column(
        DateTime, default=now_utc_naive
    )
    last_free_reset: Mapped[datetime] = mapped_column(
        DateTime, default=now_utc_naive
    )

    last_forecast_date: Mapped[Optional[Date]] = mapped_column(Date, nullable=True)
    last_forecast_sign: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)

    # Anti-Sharing DOB change tracking (v5.0 & v5.1 Tier Limits)
    last_dob_change: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    dob_change_count: Mapped[int] = mapped_column(Integer, default=0)

    subscription_tier: Mapped[int] = mapped_column(Integer, default=SubscriptionTier.FREE.value)
    sub_expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime, nullable=True
    )

    unlocked_matrix: Mapped[bool] = mapped_column(Boolean, default=False)
    unlocked_compatibility: Mapped[bool] = mapped_column(Boolean, default=False)

    notification_time: Mapped[str] = mapped_column(String(5), default="19:00")
    notifications_enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    referred_by: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    is_normis_mode: Mapped[bool] = mapped_column(Boolean, default=False)

    lucky_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    destiny_arcanum: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    money_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    pythagoras_cached: Mapped[Optional[str]] = mapped_column(String(5000), nullable=True)
    timezone: Mapped[str] = mapped_column(String(50), default="UTC")

    birth_time: Mapped[Optional[str]] = mapped_column(String(5), nullable=True)
    birth_city: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    natal_sun: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    natal_moon: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    natal_asc: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    last_command_id: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    last_push_sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_active_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    unlocked_features: Mapped[Optional[str]] = mapped_column(String(2000), nullable=True)
    pending_feature: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    expiry_notified_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=now_utc_naive, onupdate=now_utc_naive
    )

    @property
    def has_purchased_matrix(self) -> bool:
        return self.unlocked_matrix or self.is_max_active()

    @has_purchased_matrix.setter
    def has_purchased_matrix(self, val: bool):
        self.unlocked_matrix = val

    @property
    def has_purchased_compatibility(self) -> bool:
        return self.unlocked_compatibility or self.is_max_active()

    @has_purchased_compatibility.setter
    def has_purchased_compatibility(self, val: bool):
        self.unlocked_compatibility = val

    @property
    def can_see_compatibility(self) -> bool:
        return self.is_max_active() or self.has_purchased_compatibility

    @property
    def can_see_matrix(self) -> bool:
        return self.is_max_active() or self.has_purchased_matrix or self.subscription_tier >= SubscriptionTier.MEDIUM.value

    def is_max_active(self) -> bool:
        if not self.is_max_subscriber and self.subscription_tier < TIER_MAX:
            return False
        exp = make_naive_utc(self.max_expires_at or self.sub_expires_at)
        if not exp:
            return False
        return exp > now_utc_naive()

    def is_subscription_active(self) -> bool:
        if self.is_max_active():
            return True
        if self.subscription_tier == TIER_FREE or self.sub_expires_at is None:
            return False
        now = now_utc_naive()
        exp = make_naive_utc(self.sub_expires_at)
        return exp > now if exp else False

    def effective_tier(self) -> int:
        if self.is_max_active():
            return TIER_MAX
        if self.is_subscription_active():
            return self.subscription_tier
        return TIER_FREE


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    telegram_charge_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="XTR")
    payload: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="completed")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc_naive)


class PredictionHistory(Base):
    __tablename__ = "prediction_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.user_id"), nullable=False)
    forecast_date: Mapped[date] = mapped_column(Date, nullable=False)
    content: Mapped[str] = mapped_column(String(5000), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc_naive)


class PromoCode(Base):
    __tablename__ = "promo_codes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    tier: Mapped[int] = mapped_column(Integer, default=1)  # 1: MEDIUM, 2: MAX
    duration_days: Mapped[int] = mapped_column(Integer, default=30)
    max_uses: Mapped[int] = mapped_column(Integer, default=10)
    current_uses: Mapped[int] = mapped_column(Integer, default=0)
    valid_until: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc_naive)


class PromoUsage(Base):
    __tablename__ = "promo_usages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    promo_code: Mapped[str] = mapped_column(String(50), nullable=False)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.user_id"), nullable=False)
    used_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc_naive)


class Subscription(Base):
    __tablename__ = "subscriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.user_id"), nullable=False, index=True)
    tier: Mapped[int] = mapped_column(Integer, default=TIER_FREE)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc_naive)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    is_infinite: Mapped[bool] = mapped_column(Boolean, default=False)
    notify_expiry: Mapped[bool] = mapped_column(Boolean, default=True)
    source: Mapped[str] = mapped_column(String(50), default="payment")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc_naive)


class UserProfile(Base):
    __tablename__ = "user_profiles"

    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.user_id"), primary_key=True)
    timezone: Mapped[str] = mapped_column(String(64), default=DEFAULT_TIMEZONE)
    birth_time: Mapped[Optional[str]] = mapped_column(String(5), nullable=True)
    birth_city: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    zodiac_sign: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc_naive, onupdate=now_utc_naive)


class DailySettings(Base):
    __tablename__ = "daily_settings"

    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.user_id"), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    time_local: Mapped[str] = mapped_column(String(5), default=DAILY_DEFAULT_TIME)
    tz: Mapped[str] = mapped_column(String(64), default=DEFAULT_TIMEZONE)
    filter: Mapped[str] = mapped_column(String(50), default="my_sign")
    tarot_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    tarot_until: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    tarot_time_local: Mapped[str] = mapped_column(String(5), default=DAILY_DEFAULT_TIME)
    tarot_demo_shown: Mapped[bool] = mapped_column(Boolean, default=False)
    tarot_draw_count: Mapped[int] = mapped_column(Integer, default=0)


class Promocode(Base):
    __tablename__ = "promocodes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(30), default="max")
    duration_days: Mapped[int] = mapped_column(Integer, default=2)
    max_activations: Mapped[int] = mapped_column(Integer, default=10)
    activations_used: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc_naive)


class SentNotification(Base):
    __tablename__ = "sent_notifications"
    __table_args__ = (
        UniqueConstraint("user_id", "kind", "subscription_id", name="uq_sent_notif_sub"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    subscription_id: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sent_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc_naive)


class PaymentsLog(Base):
    __tablename__ = "payments_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    invoice_payload: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    telegram_charge_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="XTR")
    status: Mapped[str] = mapped_column(String(30), default="pre_checkout")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc_naive)


engine = create_async_engine(DATABASE_URL, echo=False, pool_pre_ping=True)
async_session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def auto_migrate_db():
    """Automatically adds missing columns to existing SQLite/PostgreSQL databases on startup."""
    async with engine.begin() as conn:
        try:
            res = await conn.execute(text("PRAGMA table_info(users);"))
            user_cols = [row[1] for row in res.fetchall()]
        except Exception:
            user_cols = []

        if user_cols:
            user_migrations = [
                ("trial_forecasts_left", "INTEGER DEFAULT 3"),
                ("stars_balance", "INTEGER DEFAULT 0"),
                ("is_max_subscriber", "BOOLEAN DEFAULT 0"),
                ("max_expires_at", "DATETIME"),
                ("last_forecast_date", "DATE"),
                ("last_forecast_sign", "VARCHAR(20)"),
                ("last_dob_change", "DATETIME"),
                ("dob_change_count", "INTEGER DEFAULT 0"),
                ("is_normis_mode", "BOOLEAN DEFAULT 0"),
                ("referred_by", "BIGINT"),
                ("birth_time", "VARCHAR(5)"),
                ("birth_city", "VARCHAR(100)"),
                ("natal_sun", "VARCHAR(50)"),
                ("natal_moon", "VARCHAR(50)"),
                ("natal_asc", "VARCHAR(50)"),
                ("last_command_id", "VARCHAR(50)"),
                ("last_push_sent_at", "DATETIME"),
                ("last_active_at", "DATETIME"),
                ("unlocked_features", "VARCHAR(2000)"),
                ("pending_feature", "VARCHAR(100)"),
                ("expiry_notified_at", "DATETIME"),
            ]
            for col_name, col_type in user_migrations:
                if col_name not in user_cols:
                    try:
                        await conn.execute(text(f"ALTER TABLE users ADD COLUMN {col_name} {col_type};"))
                    except Exception:
                        pass

        try:
            res_p = await conn.execute(text("PRAGMA table_info(promo_codes);"))
            promo_cols = [row[1] for row in res_p.fetchall()]
        except Exception:
            promo_cols = []

        if promo_cols:
            promo_migrations = [
                ("valid_until", "DATETIME"),
                ("current_uses", "INTEGER DEFAULT 0"),
                ("max_uses", "INTEGER DEFAULT 10"),
                ("duration_days", "INTEGER DEFAULT 30"),
                ("tier", "INTEGER DEFAULT 1"),
            ]
            for col_name, col_type in promo_migrations:
                if col_name not in promo_cols:
                    try:
                        await conn.execute(text(f"ALTER TABLE promo_codes ADD COLUMN {col_name} {col_type};"))
                    except Exception:
                        pass


async def init_db():
    async with engine.begin() as conn:
        if "sqlite" in DATABASE_URL:
            await conn.execute(text("PRAGMA journal_mode=WAL;"))
            await conn.execute(text("PRAGMA synchronous=NORMAL;"))
        await conn.run_sync(Base.metadata.create_all)
    await auto_migrate_db()


async def close_db():
    await engine.dispose()


class UserRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get(self, user_id: int) -> Optional[User]:
        return await self.session.get(User, user_id)

    async def get_all_user_ids(self) -> List[int]:
        stmt = select(User.user_id)
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def get_recent_users(self, limit: int = 20) -> List[User]:
        stmt = select(User).order_by(desc(User.updated_at)).limit(limit)
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def get_admin_users_page(self, page: int = 0, page_size: int = 8) -> Tuple[List[User], int, int]:
        count_stmt = select(func.count(User.user_id))
        res_count = await self.session.execute(count_stmt)
        total_users = res_count.scalar() or 0

        total_pages = max(1, math_ceil_div(total_users, page_size))
        page = max(0, min(page, total_pages - 1))

        stmt = select(User).order_by(desc(User.registration_date)).offset(page * page_size).limit(page_size)
        res_users = await self.session.execute(stmt)
        users = list(res_users.scalars().all())

        return users, total_users, total_pages

    async def get_admin_user_card_details(self, target_user_id: int) -> Optional[Dict[str, Any]]:
        user = await self.get(target_user_id)
        if not user:
            return None

        tier_title = TIER_NAMES.get(user.effective_tier(), "🆓 Обычный")

        stmt_promo = select(PromoUsage.promo_code).where(PromoUsage.user_id == target_user_id).order_by(desc(PromoUsage.used_at)).limit(1)
        res_promo = await self.session.execute(stmt_promo)
        promo_code_used = res_promo.scalar_one_or_none()

        if promo_code_used:
            sub_source = f"🎟️ Промокод {promo_code_used.upper()}"
        elif user.is_max_active():
            sub_source = "💎 Оплата MAX / Начислено админом"
        elif user.effective_tier() > TIER_FREE:
            sub_source = "💳 Платная подписка"
        else:
            sub_source = f"🆓 Триал ({user.trial_forecasts_left} оставшихся расчета)"

        stmt_spent = select(func.sum(Payment.amount)).where(Payment.user_id == target_user_id)
        res_spent = await self.session.execute(stmt_spent)
        total_spent_xtr = res_spent.scalar() or 0

        stmt_ref = select(func.count(User.user_id)).where(User.referred_by == target_user_id)
        res_ref = await self.session.execute(stmt_ref)
        referrals_count = res_ref.scalar() or 0

        reg_date_str = user.registration_date.strftime("%d.%m.%Y %H:%M") if user.registration_date else "—"

        return {
            "user": user,
            "tier_title": tier_title,
            "sub_source": sub_source,
            "total_spent_xtr": total_spent_xtr,
            "referrals_count": referrals_count,
            "reg_date_str": reg_date_str,
        }

    async def get_or_create(self, user_id: int, **kwargs) -> User:
        user = await self.get(user_id)
        if user:
            return user
        try:
            now = now_utc_naive()
            kwargs.setdefault("registration_date", now)
            kwargs.setdefault("free_period_start", now)
            kwargs.setdefault("last_free_reset", now)
            kwargs.setdefault("updated_at", now)
            kwargs.setdefault("trial_forecasts_left", FREE_TRIALS_DEFAULT)
            user = User(user_id=user_id, **kwargs)
            self.session.add(user)
            await self.session.flush()
            return user
        except IntegrityError:
            await self.session.rollback()
            user = await self.get(user_id)
            if user:
                return user
            return await self.session.get(User, user_id)

    async def update(self, user_id: int, **fields) -> Optional[User]:
        user = await self.get(user_id)
        if user:
            fields["updated_at"] = now_utc_naive()
            for k, v in fields.items():
                setattr(user, k, v)
            await self.session.flush()
        return user

    async def consume_trial_or_check_sub(self, user_id: int) -> Tuple[bool, int]:
        user = await self.get(user_id)
        if not user:
            return False, 0

        if user.is_max_active():
            return True, user.trial_forecasts_left

        if user.trial_forecasts_left > 0:
            user.trial_forecasts_left -= 1
            await self.session.flush()
            return True, user.trial_forecasts_left

        return False, 0

    async def grant_max_subscription(self, user_id: int, days: int = 30) -> None:
        user = await self.get(user_id)
        if user:
            now = now_utc_naive()
            user.is_max_subscriber = True
            user.subscription_tier = TIER_MAX
            user.max_expires_at = now + timedelta(days=days)
            user.sub_expires_at = now + timedelta(days=days)
            user.unlocked_matrix = True
            user.unlocked_compatibility = True
            user.trial_forecasts_left = 999999
            await self.session.flush()

    async def can_change_dob(self, user_id: int) -> Tuple[bool, str]:
        user = await self.get(user_id)
        if not user or not user.dob:
            return True, ""

        tier = user.effective_tier()
        limit_map = {TIER_FREE: 1, TIER_MEDIUM: 4, TIER_MAX: 7}
        tier_limit = limit_map.get(tier, 1)

        count = getattr(user, "dob_change_count", 0) or 0
        last_change = make_naive_utc(getattr(user, "last_dob_change", None))
        now = now_utc_naive()

        if last_change and (now - last_change).days >= 30:
            user.dob_change_count = 0
            count = 0
            await self.session.flush()

        if count >= tier_limit:
            tier_name = TIER_NAMES.get(tier, "Обычный")
            elapsed = (now - last_change).days if last_change else 0
            remaining_days = max(1, 30 - elapsed)
            return False, (
                f"⚠️ <b>Лимит смены даты рождения исчерпан!</b>\n\n"
                f"Ваш текущий тариф <b>{tier_name}</b> позволяет менять дату рождения не более <b>{tier_limit} раз(а) в 30 дней</b>.\n"
                f"Вы уже израсходовали свой лимит смен (<b>{count}/{tier_limit}</b>).\n\n"
                f"⏳ Следующая смена будет доступна через <b>{remaining_days} дн.</b>\n"
                f"💡 Оформите подписку <b>💎 MAX</b> в разделе <b>🎟️ Промокод</b> для увеличения количества смен!"
            )

        return True, ""

    async def record_dob_change(self, user_id: int, new_dob: date) -> None:
        user = await self.get(user_id)
        if user:
            user.dob = new_dob
            user.last_dob_change = now_utc_naive()
            user.dob_change_count = (getattr(user, "dob_change_count", 0) or 0) + 1
            await self.session.flush()

    # ===== ADMIN RESET USER FUNCTION WITH CASCADE HISTORY CLEANUP =====
    async def admin_reset_user(self, target_user_id: int) -> bool:
        user = await self.get(target_user_id)
        if user:
            await self.session.execute(text(f"DELETE FROM prediction_history WHERE user_id = {target_user_id};"))
            user.first_name = None
            user.last_name = None
            user.gender = None
            user.dob = None
            user.zodiac_sign = None
            user.pythagoras_cached = None
            user.notification_time = "19:00"
            user.notifications_enabled = True
            user.last_forecast_date = None
            user.last_forecast_sign = None
            user.last_dob_change = None
            user.dob_change_count = 0
            user.updated_at = now_utc_naive()
            await self.session.flush()
            return True
        return False

    async def reset_free_uses_if_needed(self, user: User) -> User:
        now = now_utc_naive()
        free_start = make_naive_utc(user.free_period_start) or now
        if now - free_start >= timedelta(days=FREE_PERIOD_DAYS):
            user.free_uses_left = FREE_USES_PER_PERIOD
            user.free_period_start = now
            user.last_free_reset = now
            await self.session.flush()
        return user

    async def consume_free_use_smart(self, user_id: int, target_date: date, sign: str) -> Tuple[bool, int, bool]:
        user = await self.get(user_id)
        if not user:
            return False, 0, False

        await self.reset_free_uses_if_needed(user)

        if user.last_forecast_date == target_date and user.last_forecast_sign == sign:
            return True, user.free_uses_left, False

        if user.free_uses_left > 0:
            user.free_uses_left -= 1
            user.last_forecast_date = target_date
            user.last_forecast_sign = sign
            await self.session.flush()
            return True, user.free_uses_left, True

        return False, 0, False

    async def toggle_normis_mode(self, user_id: int) -> bool:
        user = await self.get(user_id)
        if user:
            user.is_normis_mode = not getattr(user, "is_normis_mode", False)
            await self.session.flush()
            return user.is_normis_mode
        return False

    async def touch_activity(self, user_id: int) -> None:
        user = await self.get(user_id)
        if user:
            user.last_active_at = now_utc_naive()
            await self.session.flush()

    async def get_active_push_users(self) -> List[User]:
        stmt = select(User).where(User.notifications_enabled == True)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def set_pending_feature(self, user_id: int, pending: Optional[str]) -> None:
        user = await self.get(user_id)
        if user:
            user.pending_feature = pending
            await self.session.flush()

    async def unlock_feature(self, user_id: int, feature_key: str, hours: Optional[int] = None) -> None:
        import json
        user = await self.get(user_id)
        if not user:
            return
        try:
            data = json.loads(user.unlocked_features) if user.unlocked_features else {}
            if not isinstance(data, dict):
                data = {}
        except Exception:
            data = {}
        if hours is not None:
            data[feature_key] = (now_utc_naive() + timedelta(hours=hours)).isoformat()
        else:
            data[feature_key] = "permanent"
        user.unlocked_features = json.dumps(data, ensure_ascii=False)
        if feature_key == "pythagoras":
            user.unlocked_matrix = True
        elif feature_key == "compatibility":
            user.unlocked_compatibility = True
        await self.session.flush()

    async def get_users_for_notification(self, time_str: str) -> List[User]:
        stmt = select(User).where(
            User.notification_time == time_str,
            User.notifications_enabled == True
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def add_prediction_history(self, user_id: int, forecast_date: date, content: str):
        record = PredictionHistory(
            user_id=user_id,
            forecast_date=forecast_date,
            content=content,
            created_at=now_utc_naive()
        )
        self.session.add(record)
        await self.session.flush()

    # ===== SORTING BY DESCENDING DATE & DESCENDING ID =====
    async def get_prediction_history(self, user_id: int, limit: Optional[int] = None) -> List[PredictionHistory]:
        stmt = select(PredictionHistory).where(
            PredictionHistory.user_id == user_id
        ).order_by(
            desc(PredictionHistory.forecast_date),
            desc(PredictionHistory.id)
        )
        if limit is not None:
            stmt = stmt.limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def award_referral_signup(self, referrer_id: int) -> bool:
        referrer = await self.get(referrer_id)
        if referrer:
            referrer.trial_forecasts_left += 1
            referrer.free_uses_left += 1
            await self.session.flush()
            return True
        return False

    async def award_referral_purchase(self, referrer_id: int) -> bool:
        referrer = await self.get(referrer_id)
        if referrer:
            referrer.trial_forecasts_left += 5
            referrer.free_uses_left += 5
            await self.session.flush()
            return True
        return False

    async def log_payment(self, user_id: int, charge_id: str, amount: int, payload: str):
        payment = Payment(
            user_id=user_id,
            telegram_charge_id=charge_id,
            amount=amount,
            payload=payload,
            created_at=now_utc_naive()
        )
        self.session.add(payment)
        await self.session.flush()

    async def apply_promo_code(self, user_id: int, raw_code: str) -> Tuple[bool, str]:
        user = await self.get(user_id)
        if not user:
            return False, "❌ Пользователь не найден."

        code_clean = raw_code.strip().replace("\\", "").strip().upper()

        if MASTER_PROMO_CODE and code_clean == MASTER_PROMO_CODE:
            master_key = MASTER_PROMO_CODE.lower() + "_master"
            usage_stmt = select(PromoUsage).where(
                PromoUsage.user_id == user_id,
                PromoUsage.promo_code == master_key
            )
            res_user = await self.session.execute(usage_stmt)
            if res_user.scalar_one_or_none():
                return False, "❌ Вы уже активировали этот Мастер-промокод ранее."

            count_stmt = select(func.count(PromoUsage.id)).where(
                PromoUsage.promo_code == master_key
            )
            res_count = await self.session.execute(count_stmt)
            total_master_uses = res_count.scalar() or 0

            if total_master_uses >= 3:
                return False, "❌ К сожалению, лимит использования Мастер-промокода (3 активации) уже исчерпан."

            now = now_utc_naive()
            user.is_max_subscriber = True
            user.subscription_tier = TIER_MAX
            user.max_expires_at = now + timedelta(days=36500)
            user.sub_expires_at = now + timedelta(days=36500)
            user.unlocked_matrix = True
            user.unlocked_compatibility = True
            user.trial_forecasts_left = 999999

            usage = PromoUsage(promo_code=master_key, user_id=user_id, used_at=now)
            self.session.add(usage)
            await self.session.flush()

            return True, (
                "🎉 <b>Мастер-промокод успешно активирован!</b>\n\n"
                "👑 Вам предоставлен <b>БЕССРОЧНЫЙ ПОЛНЫЙ VIP-ДОСТУП (TIER MAX)</b> ко всем модулям бота:\n"
                "• Безлимитные прогнозы и биоритмы\n"
                "• Квадрат Пифагора (Матрица Судьбы)\n"
                "• Совместимость пар\n"
                "• Натальные карты (kerykeion)\n"
                "• Арканы и Кармический долг\n"
                "• Древнерусская Буквица"
            )

        stmt = select(PromoCode).where(func.upper(PromoCode.code) == code_clean)
        res = await self.session.execute(stmt)
        promo = res.scalar_one_or_none()

        if not promo:
            return False, "❌ Промокод не найден или введен неверно."

        if promo.valid_until:
            now = now_utc_naive()
            v_until = make_naive_utc(promo.valid_until)
            if v_until and now > v_until:
                return False, f"❌ Срок действия промокода '{promo.code}' истёк ({v_until.strftime('%d.%m.%Y')})."

        usage_stmt = select(PromoUsage).where(
            PromoUsage.user_id == user_id,
            PromoUsage.promo_code == promo.code.lower()
        )
        res_user = await self.session.execute(usage_stmt)
        if res_user.scalar_one_or_none():
            return False, "❌ Вы уже активировали этот промокод ранее."

        if promo.current_uses >= promo.max_uses:
            return False, "❌ Лимит активаций этого промокода исчерпан."

        now = now_utc_naive()
        exp = now + timedelta(days=promo.duration_days)
        user.subscription_tier = promo.tier
        user.sub_expires_at = exp
        user.trial_forecasts_left = 999
        if promo.tier == TIER_MAX:
            user.is_max_subscriber = True
            user.max_expires_at = exp
            user.unlocked_matrix = True
            user.unlocked_compatibility = True

        promo.current_uses += 1
        usage = PromoUsage(promo_code=promo.code.lower(), user_id=user_id, used_at=now)
        self.session.add(usage)
        await self.session.flush()

        tier_title = TIER_NAMES.get(promo.tier, "Стандарт")
        return True, (
            f"🎉 <b>Промокод успешно активирован!</b>\n\n"
            f"Статус: <b>{tier_title}</b>\n"
            f"Срок действия: <b>{promo.duration_days} дней</b> (до {exp.strftime('%d.%m.%Y')})"
        )

    async def create_promo_code(self, code: str, tier: int, duration_days: int, max_uses: int, valid_until_days: int = 90) -> PromoCode:
        code_clean = code.strip().upper()
        now = now_utc_naive()
        v_until = now + timedelta(days=valid_until_days) if valid_until_days > 0 else None
        promo = PromoCode(
            code=code_clean,
            tier=tier,
            duration_days=duration_days,
            max_uses=max_uses,
            current_uses=0,
            valid_until=v_until,
            created_at=now
        )
        self.session.add(promo)
        await self.session.flush()
        return promo

    async def get_all_promo_codes(self) -> List[PromoCode]:
        stmt = select(PromoCode).order_by(desc(PromoCode.created_at))
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def get_promo_activations_stats(self, code: str) -> Tuple[int, List[Tuple[int, datetime]]]:
        code_clean = code.strip().lower()
        stmt = select(PromoUsage.user_id, PromoUsage.used_at).where(
            PromoUsage.promo_code == code_clean
        ).order_by(desc(PromoUsage.used_at))
        res = await self.session.execute(stmt)
        records = list(res.all())
        return len(records), [(r[0], r[1]) for r in records]

    async def reset_all_data(self):
        await self.session.execute(text("DELETE FROM prediction_history;"))
        await self.session.execute(text("DELETE FROM promo_usages;"))
        await self.session.execute(text("DELETE FROM promo_codes;"))
        await self.session.execute(text("DELETE FROM payments;"))
        await self.session.execute(text("DELETE FROM users;"))
        await self.session.flush()

    async def get_admin_stats(self) -> Dict[str, Any]:
        now = now_utc_naive()
        day_ago = now - timedelta(days=1)
        week_ago = now - timedelta(days=7)
        month_ago = now - timedelta(days=30)

        res_total = await self.session.execute(select(func.count(User.user_id)))
        total_users = res_total.scalar() or 0

        res_dau = await self.session.execute(
            select(func.count(User.user_id)).where(User.updated_at >= day_ago)
        )
        dau = res_dau.scalar() or 0

        res_wau = await self.session.execute(
            select(func.count(User.user_id)).where(User.updated_at >= week_ago)
        )
        wau = res_wau.scalar() or 0

        res_mau = await self.session.execute(
            select(func.count(User.user_id)).where(User.updated_at >= month_ago)
        )
        mau = res_mau.scalar() or 0

        res_rev = await self.session.execute(select(func.sum(Payment.amount)))
        rev_old = res_rev.scalar() or 0
        res_rev_log = await self.session.execute(
            select(func.sum(PaymentsLog.amount)).where(PaymentsLog.status == "completed")
        )
        rev_log = res_rev_log.scalar() or 0
        total_revenue_xtr = max(rev_old, rev_log)

        res_paying = await self.session.execute(select(func.count(func.distinct(Payment.user_id))))
        paying_users = res_paying.scalar() or 0

        conversion_rate = round((paying_users / total_users * 100), 1) if total_users > 0 else 0.0

        res_ref = await self.session.execute(select(func.count(User.user_id)).where(User.referred_by.isnot(None)))
        total_referrals = res_ref.scalar() or 0

        res_active_max = await self.session.execute(
            select(func.count(func.distinct(Subscription.user_id))).where(
                Subscription.tier >= TIER_MAX,
                (Subscription.is_infinite == True) | (Subscription.expires_at > now),
            )
        )
        active_max = res_active_max.scalar() or 0

        res_active_tarot = await self.session.execute(
            select(func.count(DailySettings.user_id)).where(
                DailySettings.tarot_enabled == True,
                DailySettings.tarot_until > now,
            )
        )
        active_tarot = res_active_tarot.scalar() or 0

        res_star = await self.session.execute(
            select(Promocode.activations_used, Promocode.max_activations).where(
                Promocode.code == PROMO_STAR_CODE
            )
        )
        star_row = res_star.first()
        star_used = star_row[0] if star_row else 0
        star_max = star_row[1] if star_row else 10

        master_key = (MASTER_PROMO_CODE.lower() + "_master") if MASTER_PROMO_CODE else "__none__"
        res_master = await self.session.execute(select(func.count(PromoUsage.id)).where(PromoUsage.promo_code == master_key))
        master_uses = res_master.scalar() or 0

        return {
            "total_users": total_users,
            "dau": dau,
            "wau": wau,
            "mau": mau,
            "active_max": active_max,
            "active_tarot": active_tarot,
            "total_revenue_xtr": total_revenue_xtr,
            "paying_users": paying_users,
            "conversion_rate": conversion_rate,
            "total_referrals": total_referrals,
            "star_used": star_used,
            "star_max": star_max,
            "master_promo_uses": master_uses,
        }


def math_ceil_div(a: int, b: int) -> int:
    return (a + b - 1) // b if b > 0 else 1
