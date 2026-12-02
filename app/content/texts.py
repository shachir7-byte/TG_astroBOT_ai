from app.config import (
    PROMO_STAR_DURATION_DAYS,
    PROMO_STAR_MAX_ACTIVATIONS,
    TAROT_DAILY_PRICE_STARS,
    TAROT_DAILY_DAYS,
    DAILY_DEFAULT_TIME,
    DEFAULT_TIMEZONE,
)

# ===== PROFILE (p.1) =====
PROFILE_PROMO_HINT = (
    f"Промокод даёт доступ на {PROMO_STAR_DURATION_DAYS} дня. "
    f"Лимит: {PROMO_STAR_MAX_ACTIVATIONS} активаций."
)

PROFILE_TEMPLATE = (
    "👤 <b>Профиль</b>\n"
    "━━━━━━━━━━━━━━\n"
    "• <b>Имя:</b> {full_name}\n"
    "• <b>Знак Солнца:</b> {sun_sign}\n"
    "• <b>Дата рождения:</b> {dob}\n"
    "• <b>Регистрация:</b> {reg_date}\n\n"
    "💳 <b>Подписка:</b> {tier_status}\n"
    "{sub_dates_block}"
    "• <b>Потрачено Stars:</b> {stars_spent} ⭐\n"
    "• <b>Активировано промокодов:</b> {promos_count}\n"
    "━━━━━━━━━━━━━━\n"
    "<i>{promo_hint}</i>"
)

PROFILE_BTN_EXTEND = "💎 Продлить"
PROFILE_BTN_BUY_MAX = "💎 Оформить MAX"
PROFILE_BTN_PROMO = "🎟 Промокод"
PROFILE_BTN_NOTIFICATIONS = "🔔 Уведомления"

# ===== EXPIRY NOTIFICATIONS (p.2) =====
EXPIRY_PUSH_TEXTS = {
    3: "⏳ Подписка MAX истекает через 3 дня",
    1: "⏳ Подписка MAX истекает завтра",
    0: "🔥 Сегодня последний день MAX",
}

EXPIRY_BTN_EXTEND = "💎 Продлить"
EXPIRY_BTN_DISABLE = "🔕 Отключить"
EXPIRY_DISABLED_CONFIRM = "🔕 Уведомления об истечении подписки отключены."

# ===== DAILY HOROSCOPE & TAROT (p.3 - p.4) =====
DAILY_HOROSCOPE_BTN_TIME = "⚙️ Время"
DAILY_HOROSCOPE_BTN_PAUSE = "🔕 Пауза"

TAROT_DAILY_BUY_BTN = f"🔮 Расклад на {TAROT_DAILY_DAYS} дней — {TAROT_DAILY_PRICE_STARS}⭐️"
TAROT_DAILY_DESC = (
    f"🔮 <b>Ежедневный расклад Таро на {TAROT_DAILY_DAYS} дней</b>\n\n"
    f"Бот пришлёт расклад каждый день в выбранное тобой время; по умолчанию {DAILY_DEFAULT_TIME} ({DEFAULT_TIMEZONE}).\n\n"
    f"Выбери удобное время получения:"
)
TAROT_DAILY_PAY_BTN = f"⭐️ Купить — {TAROT_DAILY_PRICE_STARS}⭐️"
TAROT_DAILY_CONFIRMED = "✅ Ежедневный расклад активирован! Расклады до <b>{until_date}</b>."
TAROT_DAILY_BTN_MORE = "🔁 Ещё"
TAROT_DAILY_BTN_PAUSE = "⏸️ Пауза"
TAROT_DAILY_BTN_TIME = "⚙️ Время"

# ===== PROMOCODES (p.5) =====
PROMO_ACTIVATED_TEXT = "🎉 Промокод активирован: MAX до <b>{expires_str}</b>. Осталось активаций: <b>{remaining}/{max_act}</b>"
PROMO_INFINITE_NOTE = "👑 У вас уже активна подписка <b>MAX ∞</b> — промокод засчитан, но срок бесконечной подписки не меняется."
PROMO_ERR_NOT_FOUND = "❌ Промокод не найден."
PROMO_ERR_INACTIVE = "❌ Промокод неактивен."
PROMO_ERR_EXPIRED = "❌ Срок действия промокода истёк."
PROMO_ERR_LIMIT = "❌ Лимит активаций этого промокода исчерпан."
PROMO_ERR_ALREADY_USED = "❌ Вы уже активировали этот промокод ранее."

# ===== MAIN MENU (p.7) =====
MAIN_MENU_TEMPLATE = (
    "👋 <b>С возвращением, {first_name}!</b>\n"
    "━━━━━━━━━━━━━━\n"
    "♎️ <b>Знак:</b> {zodiac} • <b>Тариф:</b> {tier_status}\n"
    "📊 <b>Остаток:</b> {limits_line}\n"
    "━━━━━━━━━━━━━━\n"
    "🔮 <b>Прогнозы</b> — прогноз дня, Таро, сны, биоритмы\n"
    "✨ <b>Мои данные</b> — Буквица, Пифагор, наталка, совместимость\n"
    "👤 <b>Профиль</b> и 🔔 <b>Уведомления</b> — статус, подписка, время рассылки"
)

# ===== CHANNEL & MENU (p.6 - p.7) =====
CHANNEL_BTN_TEXT = "🔗 Наш канал"
