import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
env_file = BASE_DIR / ".env"
load_dotenv(dotenv_path=env_file, override=True)

DB_FILE = BASE_DIR / "bot.db"
DEFAULT_DB_URL = f"sqlite+aiosqlite:///{DB_FILE.as_posix()}"

# ===== PROXY =====
PROXY_URL = os.getenv("PROXY_URL", None)

# ===== BOT & VERSION =====
BOT_VERSION = "astro_bot_aiMOD v12.0"
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN not found in .env. Please check your .env file.")

# ===== CHANNEL & MANDATORY SUB =====
CHANNEL_INVITE_LINK = os.getenv("CHANNEL_INVITE_LINK", "")
CHANNEL_ID_RAW = os.getenv("CHANNEL_ID", "0")
try:
    CHANNEL_ID = int(CHANNEL_ID_RAW)
except ValueError:
    CHANNEL_ID = 0

# ===== ADMIN =====
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
ADMIN_IDS_RAW = os.getenv("ADMIN_IDS", "")
ADMIN_IDS = [int(x.strip()) for x in ADMIN_IDS_RAW.split(",") if x.strip().isdigit()]
if ADMIN_ID and ADMIN_ID not in ADMIN_IDS:
    ADMIN_IDS.append(ADMIN_ID)

# ===== MASTER PROMO =====
MASTER_PROMO_CODE = os.getenv("MASTER_PROMO_CODE", "").strip().upper()

# ===== DATABASE =====
DATABASE_URL = os.getenv("DATABASE_URL", DEFAULT_DB_URL)

# ===== NATAL CHART (kerykeion) =====
GEONAMES_USERNAME = os.getenv("GEONAMES_USERNAME", "demo")

# ===== TIERS =====
TIER_FREE = 0
TIER_MEDIUM = 1
TIER_MAX = 2

TIER_NAMES = {
    TIER_FREE: "🆓 Обычный",
    TIER_MEDIUM: "⭐ Стандарт",
    TIER_MAX: "💎 MAX (VIP)",
}

# ===== TELEGRAM STARS PRICES (XTR) =====
PRICE_FEATURE_UNLOCK_STARS = 50  # Разовая разблокировка расширенного блока (50 Stars)
PRICE_PYTHAGORAS_STARS = 50      # Квадрат Пифагора (50 Stars)
PRICE_COMPATIBILITY_STARS = 50   # Совместимость (50 Stars)
PRICE_NATAL_STARS = 50           # Натальная карта (50 Stars)
PRICE_ARCANUM_STARS = 50         # Арканы Таро (50 Stars)
PRICE_SUB_7_DAYS_STARS = 25      # Подписка MAX на 7 дней (25 Stars)
PRICE_MAX_SUB_STARS = 70         # Подписка MAX на 30 дней (70 Stars)
PRICE_SUB_FOREVER_STARS = 290    # Подписка MAX Навсегда (290 Stars)

# ===== BACKWARD COMPATIBILITY CONSTANTS =====
PRICE_MEDIUM_MONTH = 30
PRICE_MEDIUM_YEAR = 290
PRICE_MAX_MONTH = 70
PRICE_MAX_YEAR = 690
PRICE_PYTHAGORAS_ONCE = 20
PRICE_COMPATIBILITY_ONCE = 25
SUBSCRIPTION_DAYS = 30

# ===== PUSH SCHEDULER & TIMEZONE =====
DEFAULT_TIMEZONE = os.getenv("DEFAULT_TIMEZONE", "Europe/Moscow")
DAILY_DEFAULT_TIME = "12:00"
EXPIRY_DAILY_SHIFT_MINUTES = 15  # Shift daily message by +15 min if expiry push fires on same slot
EXPIRY_PUSH_DAYS = (3, 1, 0)     # 3 days before, 1 day before, last day
INFINITE_SUB_YEAR_THRESHOLD = 2090

PUSH_NOTIFICATION_DAYS = [0, 2, 4]  # Mon, Wed, Fri (3 times a week)
PUSH_SCHEDULE = {
    0: "20:00",  # Monday: energy of the week, career, stress relief
    2: "19:00",  # Wednesday: mid-week, relationships, intuition
    4: "20:00",  # Friday: weekend, rest, romance
}
PUSH_ANTI_SPAM_HOURS = 6

# ===== DAILY TAROT (WITHOUT MAX) =====
TAROT_DAILY_PRICE_STARS = 10
TAROT_DAILY_DAYS = 7

# ===== PROMO \STAR CONFIG =====
PROMO_STAR_CODE = "\\STAR"
PROMO_STAR_DURATION_DAYS = 2
PROMO_STAR_MAX_ACTIVATIONS = 10
PROMO_STAR_EXPIRES_AT = "2027-01-31 23:59:59"

# ===== LIMITS & TRIALS =====
FREE_TRIALS_DEFAULT = 3
FREE_USES_PER_PERIOD = 3
FREE_PERIOD_DAYS = 20
DOB_CHANGE_COOLDOWN_DAYS = 30
MAX_DOB_CHANGES_TOTAL = 2

# ===== ZODIAC =====
ZODIAC_SIGNS = [
    (1, 20, "♒ Водолей", "aquarius"),
    (2, 19, "♓ Рыбы", "pisces"),
    (3, 21, "♈ Овен", "aries"),
    (4, 20, "♉ Телец", "taurus"),
    (5, 21, "♊ Близнецы", "gemini"),
    (6, 21, "♋ Рак", "cancer"),
    (7, 23, "♌ Лев", "leo"),
    (8, 23, "♍ Дева", "virgo"),
    (9, 23, "♎ Весы", "libra"),
    (10, 23, "♏ Скорпион", "scorpio"),
    (11, 22, "♐ Стрелец", "sagittarius"),
    (12, 22, "♑ Козерог", "capricorn"),
]

# ===== PYTHAGORAS SQUARE MEANINGS =====
PYTHAGORAS_MEANINGS = {
    1: {  # Характер, воля
        0: "Характер слабый, нет воли, идёт по пути наименьшего сопротивления",
        1: "Эгоист, трудно договориться, свои интересы выше всего",
        2: "Золотая середина, есть воля, но не упрямство",
        3: "Сильная воля, упрямство, лидерские качества",
        4: "Деспотические задатки, требовательность к другим",
        5: "Тиран, подавление личности других",
        6: "Фанатизм, крайности в суждениях",
    },
    2: {  # Энергия, биоритмы
        0: "Низкая энергия, быстрая утомляемость",
        1: "Энергии мало, нуждается в отдыхе",
        2: "Нормальный уровень энергии",
        3: "Высокая энергия, выносливость",
        4: "Избыток энергии, риск выгорания",
        5: "Гиперактивность, хаос",
        6: "Экстремальные перепады",
    },
    3: {  # Интересы, наука, логика
        0: "Нет интереса к обучению, сложности с логикой",
        1: "Трудно учиться, нужен практичный подход",
        2: "Обычные способности, стабильность",
        3: "Талант к наукам, аналитический ум",
        4: "Гениальные задатки, научный интерес",
        5: "Одержимость знаниями, перфекционизм",
        6: "Интеллектуальная перегруженность",
    },
    4: {  # Здоровье, тело
        0: "Слабое здоровье, частые болезни",
        1: "Здоровье требует внимания",
        2: "Нормальное здоровье",
        3: "Хорошее здоровье, сила",
        4: "Отличное здоровье, спортсменский склад",
        5: "Переоценка возможностей тела, травмы",
        6: "Фанатизм по здоровью/спорту",
    },
    5: {  # Интуиция, мистика
        0: "Нет интуиции, рационализм",
        1: "Слабая интуиция, вера только фактам",
        2: "Умеренная интуиция",
        3: "Сильная интуиция, предчувствия",
        4: "Пророческий дар, мистический склад",
        5: "Магическое мышление, эзотерика",
        6: "Психическая нестабильность",
    },
    6: {  # Труд, мастерство
        0: "Лень, избегание работы",
        1: "Работает через силу",
        2: "Нормальная работоспособность",
        3: "Умение работать, мастерство",
        4: "Воркоголизм, перфекционизм",
        5: "Работа как смысл жизни",
        6: "Работохолизм до разрушения",
    },
    7: {  # Удача, судьба
        0: "Удача не на стороне, всё через труд",
        1: "Редкая удача",
        2: "Удача 50/50",
        3: "Частая удача, благоприятные обстоятельства",
        4: "Постоянная удача, всё идёт легко",
        5: "Счастливчик, всё достаётся само",
        6: "Испытание удачей, риск потери",
    },
    8: {  # Деньги, финансы
        0: "Денежные проблемы, нет навыка зарабатывать",
        1: "Сложно зарабатывать, тратит больше",
        2: "Стабильный доход, умеет копить",
        3: "Хорошие деньги, финансовая интуиция",
        4: "Большие деньги, предпринимательство",
        5: "Деньги приходят легко, риск потерь",
        6: "Деньги как культ, жадность",
    },
    9: {  # Память, ум, духовность
        0: "Слабая память, поверхностное мышление",
        1: "Плохая память, нужны записки",
        2: "Нормальная память",
        3: "Хорошая память, ум",
        4: "Феноменальная память, мудрость",
        5: "Гуру, духовный учитель",
        6: "Пропагандист, навязывание истин",
    },
}
