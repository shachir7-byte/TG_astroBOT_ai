import json
from datetime import datetime
from typing import Optional, Tuple

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from app.config import PRICE_FEATURE_UNLOCK_STARS
from app.models import User, now_utc_naive

DIVIDER = "━━━━━━━━━━━━━━"

FEATURE_TITLES = {
    "biorhythms": "Расширенный анализ биоритмов",
    "natal": "Глубокий разбор натальной карты",
    "compatibility": "Детальная синастрия пары",
    "tarot": "Глубокий расклад Таро",
    "pythagoras": "Полная расшифровка Квадрата Пифагора",
}

FEATURE_PAYWALL_DESCRIPTIONS = {
    "biorhythms": (
        "Узнай свой <b>Интуитивный цикл (38 дн.)</b>, критические дни (пересечение нуля) "
        "на ближайшую неделю, общий индекс дня и персональный план действий по сферам."
    ),
    "natal": (
        "Открой глубокий разбор <b>домов, личных и социальных планет, ключевых аспектов</b> "
        "и кармических узлов на основе точных координат рождения."
    ),
    "compatibility": (
        "Открой разбор <b>конфликтных точек, синастрии планет</b> (Эмоции, Страсть, Интеллект) "
        "и персональные советы по гармонизации вашей пары."
    ),
    "tarot": (
        "Открой <b>глубокий расклад на 3 карты</b> (Прошлое — Настоящее — Будущее) "
        "с детальным анализом отношений, финансов и скрытых факторов."
    ),
    "pythagoras": (
        "Открой полную расшифровку <b>всех 9 ячеек психоматрицы</b>, а также анализ строк, "
        "столбцов и диагоналей (самооценка, быт, талант, целеустремлённость, духовность)."
    ),
}


def has_active_subscription(user: Optional[User]) -> bool:
    return bool(user and user.is_max_active())


def check_feature_access(user: Optional[User], feature_key: str) -> bool:
    """Checks if user has access to an extended feature via subscription or one-time unlock."""
    if not user:
        return False
    if has_active_subscription(user):
        return True
    if feature_key == "pythagoras" and getattr(user, "unlocked_matrix", False):
        return True
    if feature_key == "compatibility" and getattr(user, "unlocked_compatibility", False):
        return True

    raw = getattr(user, "unlocked_features", None)
    if not raw:
        return False
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            return False
        val = data.get(feature_key)
        if not val:
            return False
        if val == "permanent":
            return True
        exp = datetime.fromisoformat(val)
        return exp > now_utc_naive()
    except Exception:
        return False


def build_paywall_block(feature_key: str, pending_ctx: Optional[str] = None) -> Tuple[str, InlineKeyboardMarkup]:
    """Returns formatted Paywall HTML block and inline keyboard with 50 Stars + Subscription buttons."""
    title = FEATURE_TITLES.get(feature_key, "Расширенный анализ")
    desc = FEATURE_PAYWALL_DESCRIPTIONS.get(
        feature_key,
        "Открой полный доступ к глубокому анализу и персональным рекомендациям."
    )
    ctx = pending_ctx or feature_key

    block = (
        f"\n{DIVIDER}\n"
        f"🔒 <b>{title}</b>\n"
        f"<blockquote>{desc}\n"
        f"Доступно по подписке или разово за {PRICE_FEATURE_UNLOCK_STARS} ⭐.</blockquote>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"⚡ Открыть расширенный за {PRICE_FEATURE_UNLOCK_STARS} ⭐", callback_data=f"unlock_feat:{ctx}")],
        [InlineKeyboardButton(text="👑 Подписка (всё включено)", callback_data=f"sub_screen:{ctx}")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="cb_main_menu")],
    ])
    return block, kb


def render_bar_10(percent: int) -> str:
    """Renders 10-segment progress bar with ▓/░."""
    p = max(0, min(100, int(round(percent))))
    filled = max(0, min(10, int(round(p / 10))))
    return "▓" * filled + "░" * (10 - filled) + f" {p}%"
