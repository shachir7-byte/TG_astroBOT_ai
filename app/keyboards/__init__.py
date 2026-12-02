from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from app.config import (
    TIER_FREE, TIER_MEDIUM, TIER_MAX,
    PRICE_PYTHAGORAS_STARS, PRICE_COMPATIBILITY_STARS, PRICE_NATAL_STARS, PRICE_ARCANUM_STARS, PRICE_MAX_SUB_STARS,
    ZODIAC_SIGNS, ADMIN_IDS, CHANNEL_INVITE_LINK
)
from app.content.texts import CHANNEL_BTN_TEXT, TAROT_DAILY_BUY_BTN


def get_main_reply_keyboard(tier: int = 0, user_id: int = 0, is_normis: bool = False) -> ReplyKeyboardMarkup:
    """Reply Keyboard layout aligned with p.7."""
    keyboard = [
        [KeyboardButton(text="🔮 Прогноз на сегодня"), KeyboardButton(text="💫 Биоритмы")],
        [KeyboardButton(text="👤 Профиль"), KeyboardButton(text="💎 Подписка MAX")],
    ]
    return ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True)


def get_main_keyboard(tier: int, user_id: int = 0, is_normis: bool = False) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(text="🔮 Прогнозы", callback_data="menu_forecasts"),
            InlineKeyboardButton(text="✨ Мои данные", callback_data="menu_mydata"),
        ],
        [
            InlineKeyboardButton(text="👤 Профиль", callback_data="profile_view"),
            InlineKeyboardButton(text="🔔 Уведомления", callback_data="notify_settings"),
        ],
        [
            InlineKeyboardButton(text="💎 Подписка MAX", callback_data="buy_max"),
            InlineKeyboardButton(text="🎟 Промокод", callback_data="enter_promo"),
        ],
        [
            InlineKeyboardButton(text=CHANNEL_BTN_TEXT, url=CHANNEL_INVITE_LINK),
            InlineKeyboardButton(text="ℹ️ О боте", callback_data="about"),
        ],
    ]
    if user_id in ADMIN_IDS and not is_normis:
        rows.append([InlineKeyboardButton(text="⚙️ Админ-панель", callback_data="admin_panel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_forecasts_keyboard(is_max: bool = False) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text="🔮 Прогноз на сегодня", callback_data="forecast_today")],
        [
            InlineKeyboardButton(text="🧬 Арканы Таро", callback_data="arcanum_reading"),
            InlineKeyboardButton(text="💤 Оракул Снов", callback_data="dream_oracle"),
        ],
        [InlineKeyboardButton(text="💫 Биоритмы", callback_data="daily_dynamics")],
    ]
    if not is_max:
        rows.append([InlineKeyboardButton(text=TAROT_DAILY_BUY_BTN, callback_data="daily_tarot_screen")])
    rows.append([InlineKeyboardButton(text="🏠 Главное меню", callback_data="cb_main_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_mydata_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔤 Код имени (Буквица)", callback_data="cb_bukvitsa")],
        [
            InlineKeyboardButton(text="📊 Квадрат Пифагора", callback_data="pythagoras_full"),
            InlineKeyboardButton(text="🌌 Натальная карта", callback_data="natal_chart"),
        ],
        [
            InlineKeyboardButton(text="💞 Совместимость", callback_data="compatibility_full"),
            InlineKeyboardButton(text="📅 Сменить дату рождения", callback_data="change_dob"),
        ],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="cb_main_menu")],
    ])


def get_back_to_menu_ikb(target: str = "cb_main_menu") -> InlineKeyboardMarkup:
    """Returns standard back to main menu inline keyboard [🏠 Главное меню]."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data=target)]
    ])


def get_back_keyboard(target: str = "cb_main_menu") -> InlineKeyboardMarkup:
    """Alias for get_back_to_menu_ikb."""
    return get_back_to_menu_ikb(target)


def get_mandatory_sub_keyboard() -> InlineKeyboardMarkup:
    """v11.0 Mandatory Channel Subscription Keyboard."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📢 Подписаться на Канал", url=CHANNEL_INVITE_LINK)],
        [InlineKeyboardButton(text="✅ Я подписался", callback_data="check_sub_again")]
    ])


def get_shop_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"💎 Подписка MAX — {PRICE_MAX_SUB_STARS} ⭐️/30 дн", callback_data="buy_max")],
        [InlineKeyboardButton(text=f"📊 Квадрат Пифагора — {PRICE_PYTHAGORAS_STARS} ⭐️ (разово)", callback_data="buy_pythagoras")],
        [InlineKeyboardButton(text=f"💞 Совместимость — {PRICE_COMPATIBILITY_STARS} ⭐️ (разово)", callback_data="buy_compatibility")],
        [InlineKeyboardButton(text=f"🌌 Натальная карта — {PRICE_NATAL_STARS} ⭐️ (разово)", callback_data="buy_natal")],
        [InlineKeyboardButton(text=f"🧬 Арканы Таро — {PRICE_ARCANUM_STARS} ⭐️ (разово)", callback_data="buy_arcanum")],
        [InlineKeyboardButton(text="📢 Наше Сообщество", url=CHANNEL_INVITE_LINK)],
        [InlineKeyboardButton(text="🎟️ Ввести промокод", callback_data="enter_promo")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="cb_main_menu")],
    ])


def get_zodiac_keyboard() -> InlineKeyboardMarkup:
    rows = []
    row = []
    for m, d, name, key in ZODIAC_SIGNS:
        row.append(InlineKeyboardButton(text=name, callback_data=f"set_zodiac_{key}"))
        if len(row) == 3:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_notify_keyboard(current: str = None, enabled: bool = True) -> InlineKeyboardMarkup:
    times = ["06:00", "07:00", "08:00", "09:00", "10:00", "11:00", "12:00",
             "13:00", "14:00", "15:00", "16:00", "17:00", "18:00", "19:00", "20:00", "21:00", "22:00"]
    rows = []
    row = []
    for t in times:
        text = f"✅ {t}" if (enabled and current == t) else t
        row.append(InlineKeyboardButton(text=text, callback_data=f"set_notify_{t}"))
        if len(row) == 4:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    if enabled:
        rows.append([InlineKeyboardButton(text="🔕 Отключить уведомления", callback_data="set_notify_off")])
    else:
        rows.append([InlineKeyboardButton(text="🔔 Включить (19:00)", callback_data="set_notify_19:00")])
    rows.append([InlineKeyboardButton(text="🏠 Главное меню", callback_data="cb_main_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_admin_keyboard(is_normis: bool = False) -> InlineKeyboardMarkup:
    normis_text = "🎭 Нормис-мод: ВКЛ" if is_normis else "🎭 Нормис-мод: ВЫКЛ"
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="👥 Пользователи", callback_data="admin_user_list_p0"),
            InlineKeyboardButton(text="🧪 Диагностика", callback_data="admin_diagnostics"),
        ],
        [
            InlineKeyboardButton(text="🎟 Создать промокод", callback_data="admin_create_promo"),
            InlineKeyboardButton(text="📋 Промокоды и лимиты", callback_data="admin_list_promos"),
        ],
        [
            InlineKeyboardButton(text="📢 Рассылка", callback_data="admin_create_broadcast"),
            InlineKeyboardButton(text="👤 Сброс анкеты", callback_data="admin_reset_user"),
        ],
        [InlineKeyboardButton(text=normis_text, callback_data="admin_toggle_normis")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="cb_main_menu")],
    ])


def get_admin_tier_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⭐ Стандарт (MEDIUM)", callback_data="admin_tier_1")],
        [InlineKeyboardButton(text="👑 Макс (MAX)", callback_data="admin_tier_2")],
        [InlineKeyboardButton(text="« Отмена", callback_data="admin_panel")],
    ])


def get_gender_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👨 Мужчина", callback_data="gender_male"),
         InlineKeyboardButton(text="👩 Женщина", callback_data="gender_female")],
        [InlineKeyboardButton(text="⏭ Пропустить", callback_data="gender_skip")],
    ])


def get_reply_skip() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="⏭ Пропустить")]],
        resize_keyboard=True, one_time_keyboard=True
    )
