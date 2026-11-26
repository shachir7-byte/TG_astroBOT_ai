"""
Математические функции: зодиак, биоритмы, Квадрат Пифагора, совместимость, натальная карта.
"""
import math
import json
import hashlib
import logging
from datetime import date, datetime
from typing import Dict, List, Tuple, Any

from app.config import ZODIAC_SIGNS, PYTHAGORAS_MEANINGS
from app.content.compatibility import (
    SIGN_ELEMENT, SIGN_MODALITY, SIGN_NAMES_RU,
    ELEMENT_COMPATIBILITY, MODALITY_COMPATIBILITY,
)
from app.content.forecasts import (
    INTRO_BLOCKS, ZODIAC_BLOCKS,
    BIORHYTHM_HIGH_PHRASES, BIORHYTHM_LOW_PHRASES, BIORHYTHM_NORMAL_PHRASES,
    DAILY_ADVICE_TEMPLATES,
)

# ===== SWISSEPH / CHIRON ERROR FILTER =====
class ChironLogFilter(logging.Filter):
    def filter(self, record):
        msg = record.getMessage()
        if "Chiron" in msg or "seas_18.se1" in msg or "geonames" in msg:
            return False
        return True

logging.getLogger().addFilter(ChironLogFilter())
logging.getLogger("kerykeion").addFilter(ChironLogFilter())
logging.getLogger("kerykeion.fetch_geonames").addFilter(ChironLogFilter())
logging.getLogger("swisseph").addFilter(ChironLogFilter())


def deterministic_choice(seed: str, options: List[str]) -> str:
    if not options:
        return ""
    h = int(hashlib.md5(seed.encode()).hexdigest(), 16)
    return options[h % len(options)]


def get_daily_seed(dob: date, target: date = None) -> str:
    if target is None:
        target = date.today()
    return f"{dob.isoformat()}:{target.isoformat()}"


def get_zodiac_sign(day: int, month: int) -> str:
    result = "capricorn"
    for m, d, name, key in ZODIAC_SIGNS:
        if (month > m) or (month == m and day >= d):
            result = key
    return result


def get_zodiac_name_ru(key: str) -> str:
    for m, d, name, k in ZODIAC_SIGNS:
        if k == key:
            return name
    return key


def calculate_biorhythms(dob: date, target: date = None) -> Dict[str, int]:
    if target is None:
        target = date.today()
    days_alive = (target - dob).days
    if days_alive < 0:
        days_alive = 0
    physical = int((math.sin(2 * math.pi * days_alive / 23) + 1) * 50)
    emotional = int((math.sin(2 * math.pi * days_alive / 28) + 1) * 50)
    intellectual = int((math.sin(2 * math.pi * days_alive / 33) + 1) * 50)
    return {"physical": physical, "emotional": emotional, "intellectual": intellectual}


def format_biorhythm_bar(value: int, width: int = 10) -> str:
    filled = max(0, min(width, int(value / 100 * width)))
    return "█" * filled + "░" * (width - filled) + f" {value}%"


def calculate_personal_day_number(dob: date, target: date = None) -> int:
    if target is None:
        target = date.today()
    dob_digits = sum(int(d) for d in dob.strftime("%d%m%Y"))
    today_digits = sum(int(d) for d in target.strftime("%d%m%Y"))
    total = dob_digits + today_digits
    while total > 9:
        total = sum(int(d) for d in str(total))
    return total


def calculate_pythagoras_square(dob: date) -> Dict:
    """Classic Pythagoras Numerology Calculation for pre-2000 and post-2000 birth dates."""
    day = dob.day
    month = dob.month
    year = dob.year

    dob_digits = [int(d) for d in dob.strftime("%d%m%Y") if d != '0']

    # 1-е число: сумма всех цифр даты рождения
    first_num = sum(int(d) for d in dob.strftime("%d%m%Y"))

    # 2-е число: сумма цифр 1-го числа
    second_num = sum(int(d) for d in str(first_num))

    # 3-е число:
    # До 2000 года: 1-е число minus (2 * первая цифра дня)
    # С 2000 года: 1-е число плюс 19
    first_day_digit = int(str(day)[0])
    if year < 2000:
        third_num = first_num - (2 * first_day_digit)
    else:
        third_num = first_num + 19

    # 4-е число: сумма цифр 3-го числа
    fourth_num = sum(int(d) for d in str(abs(third_num)))

    add_num_str = f"{first_num}{second_num}{abs(third_num)}{fourth_num}"
    add_digits = [int(d) for d in add_num_str if d != '0']

    all_digits = dob_digits + add_digits

    counts = {i: 0 for i in range(1, 10)}
    for d in all_digits:
        if 1 <= d <= 9:
            counts[d] += 1

    result = {}
    for digit in range(1, 10):
        count = counts[digit]
        meanings = PYTHAGORAS_MEANINGS.get(digit, {})
        meaning_key = min(count, max(meanings.keys()) if meanings else 0)
        meaning = meanings.get(meaning_key, "—")
        result[digit] = {
            "count": count,
            "meaning": meaning,
            "visual": "●" * count if count <= 6 else "●" * 6 + f" +{count-6}",
        }

    destiny = calculate_lucky_number(dob)
    result["_meta"] = {
        "dob": dob.strftime("%d.%m.%Y"),
        "first_num": first_num,
        "second_num": second_num,
        "third_num": third_num,
        "fourth_num": fourth_num,
        "destiny_number": destiny,
        "total_digits": len(all_digits)
    }
    return result


def format_pythagoras_text(square: Dict) -> str:
    """Safely formats Pythagoras matrix without KeyError regardless of key types."""
    norm_square = {}
    for k, v in square.items():
        if str(k).isdigit():
            norm_square[int(k)] = v
        else:
            norm_square[k] = v

    meta = norm_square.get("_meta", {})
    dob_str = meta.get("dob", "—") if isinstance(meta, dict) else "—"
    destiny_num = meta.get("destiny_number", "—") if isinstance(meta, dict) else "—"
    first_num = meta.get("first_num", "—") if isinstance(meta, dict) else "—"
    second_num = meta.get("second_num", "—") if isinstance(meta, dict) else "—"
    third_num = meta.get("third_num", "—") if isinstance(meta, dict) else "—"
    fourth_num = meta.get("fourth_num", "—") if isinstance(meta, dict) else "—"

    lines = [
        "📐 <b>Квадрат Пифагора (Психоматрица)</b>",
        f"Дата рождения: <b>{dob_str}</b>",
        f"Рабочие числа: <b>{first_num}, {second_num}, {third_num}, {fourth_num}</b>",
        f"Число судьбы: <b>{destiny_num}</b>",
        "",
        "<b>Расшифровка ячеек матрицы:</b>",
    ]
    names = {
        1: "Характер/Воля", 2: "Энергия/Биоритмы", 3: "Интересы/Логика",
        4: "Здоровье/Тело", 5: "Интуиция/Мистика", 6: "Труд/Мастерство",
        7: "Удача/Судьба", 8: "Деньги/Финансы", 9: "Память/Ум",
    }
    for digit in range(1, 10):
        data = norm_square.get(digit) or norm_square.get(str(digit))
        if not data or not isinstance(data, dict):
            lines.append(f"<b>{digit} ({names[digit]})</b> — 0 шт. ○\n   <i>Нет проявления</i>")
            continue
        count = data.get("count", 0)
        meaning = data.get("meaning", "—")
        visual = data.get("visual", "○")
        if count > 0:
            lines.append(
                f"<b>{digit} ({names[digit]})</b> — {count} шт. {visual}\n"
                f"   <i>{meaning}</i>"
            )
        else:
            lines.append(f"<b>{digit} ({names[digit]})</b> — 0 шт. ○\n   <i>Слабое проявление качества</i>")

    return "\n".join(lines)


def calculate_lucky_number(dob: date) -> int:
    digits = [int(d) for d in dob.strftime("%d%m%Y")]
    total = sum(digits)
    while total > 9 and total not in (11, 22):
        total = sum(int(d) for d in str(total))
    return total


def calculate_destiny_arcanum(dob: date) -> int:
    total = dob.day + dob.month
    if total > 22:
        total -= 22
    return total


def calculate_money_number(dob: date) -> int:
    digits = [int(d) for d in dob.strftime("%d%m%Y")]
    total = sum(digits)
    while total > 9:
        total = sum(int(d) for d in str(total))
    return total


def calculate_all_core_numbers(dob: date) -> Dict:
    return {
        "lucky_number": calculate_lucky_number(dob),
        "destiny_arcanum": calculate_destiny_arcanum(dob),
        "money_number": calculate_money_number(dob),
        "pythagoras": json.dumps(calculate_pythagoras_square(dob), ensure_ascii=False),
    }


def build_daily_forecast(dob: date, zodiac_sign: str, target: date = None) -> str:
    if target is None:
        target = date.today()
    seed = get_daily_seed(dob, target)
    pnum = calculate_personal_day_number(dob, target)
    intro_options = INTRO_BLOCKS.get(pnum, ["День приносит новые возможности."])
    intro = deterministic_choice(f"{seed}:intro", intro_options)
    zodiac_options = ZODIAC_BLOCKS.get(zodiac_sign, ["Звезды благожелают твоим начинаниям."])
    zodiac_text = deterministic_choice(f"{seed}:zodiac", zodiac_options)
    bio = calculate_biorhythms(dob, target)
    bio_parts = []
    for key in ("physical", "emotional", "intellectual"):
        val = bio[key]
        if val > 75:
            phrases = BIORHYTHM_HIGH_PHRASES.get(key, [])
            if phrases:
                bio_parts.append(deterministic_choice(f"{seed}:bio_high_{key}", phrases))
        elif val < 25:
            phrases = BIORHYTHM_LOW_PHRASES.get(key, [])
            if phrases:
                bio_parts.append(deterministic_choice(f"{seed}:bio_low_{key}", phrases))
        else:
            bio_parts.append(BIORHYTHM_NORMAL_PHRASES.get(key, ""))
    bio_text = " ".join(filter(None, bio_parts))
    advice = DAILY_ADVICE_TEMPLATES.get(pnum, "Слушай интуицию.")
    sign_name = get_zodiac_name_ru(zodiac_sign)
    lines = [
        f"{sign_name} — Ежедневный прогноз 🔮",
        f"{'─'*30}",
        "",
        f"<b>🔢 Число дня: {pnum}</b> — {intro}",
        "",
        f"<b>♈ Зодиак:</b> {zodiac_text}",
        "",
        f"<b>⚡ Биоритмы:</b> {bio_text}",
        "",
        f"<b>💡 Совет:</b> {advice}",
        "",
        f"{'─'*30}",
        f"📅 {target.strftime('%d.%m.%Y')}",
    ]
    return "\n".join(lines)


def build_daily_dynamics_text(dob: date, zodiac_sign: str, target: date = None) -> str:
    if target is None:
        target = date.today()
    bio = calculate_biorhythms(dob, target)
    pnum = calculate_personal_day_number(dob, target)
    advice = DAILY_ADVICE_TEMPLATES.get(pnum, "Слушай интуицию.")
    sign_name = get_zodiac_name_ru(zodiac_sign)
    text = (
        f"📊 <b>Ежедневная динамика</b> — {target.strftime('%d.%m.%Y')}\n"
        f"{sign_name}\n\n"
        f"<b>⚡ Биоритмы:</b>\n"
        f"Физический:     {format_biorhythm_bar(bio['physical'])}\n"
        f"Эмоциональный:  {format_biorhythm_bar(bio['emotional'])}\n"
        f"Интеллектуальный: {format_biorhythm_bar(bio['intellectual'])}\n\n"
        f"<b>🔢 Число дня: {pnum}</b>\n"
        f"<i>{advice}</i>"
    )
    return text


def format_progress_bar(score: int, width: int = 10) -> str:
    filled = max(0, min(width, int(round(score / 100 * width))))
    empty = width - filled
    if score >= 80:
        char = "🟩"
    elif score >= 65:
        char = "🟨"
    else:
        char = "🟧"
    return (char * filled) + ("⬜" * empty) + f" {score}%"


def calculate_compatibility(dob_user: date, dob_partner: date) -> Dict[str, Any]:
    sign_user = get_zodiac_sign(dob_user.day, dob_user.month)
    sign_partner = get_zodiac_sign(dob_partner.day, dob_partner.month)
    el_user = SIGN_ELEMENT[sign_user]
    el_partner = SIGN_ELEMENT[sign_partner]
    element_data = ELEMENT_COMPATIBILITY.get(
        (el_user, el_partner),
        {
            "score": 60,
            "text": "Нейтральное взаимодействие стихий.",
            "strength": "Спокойный обмен опытом и ресурсами.",
            "growth": "Ищите больше общих интересов для сближения."
        }
    )
    mod_user = SIGN_MODALITY[sign_user]
    mod_partner = SIGN_MODALITY[sign_partner]
    modality_data = MODALITY_COMPATIBILITY.get(
        (mod_user, mod_partner),
        {"score": 70, "text": "Умеренная динамика взаимодействия."}
    )
    lp_user = calculate_lucky_number(dob_user)
    lp_partner = calculate_lucky_number(dob_partner)
    numerology_diff = abs(lp_user - lp_partner)
    numerology_score = max(55, 100 - numerology_diff * 5)
    numerology_text = _get_numerology_compatibility_text(lp_user, lp_partner)

    total_score = int(round(
        element_data["score"] * 0.4 +
        modality_data["score"] * 0.3 +
        numerology_score * 0.3
    ))
    total_score = max(50, min(98, total_score))

    return {
        "total_score": total_score,
        "sign_user": sign_user,
        "sign_partner": sign_partner,
        "sign_user_ru": SIGN_NAMES_RU[sign_user],
        "sign_partner_ru": SIGN_NAMES_RU[sign_partner],
        "element_user": el_user,
        "element_partner": el_partner,
        "element_score": element_data["score"],
        "element_text": element_data["text"],
        "strength": element_data.get("strength", "Гармоничное взаимопонимание."),
        "growth": element_data.get("growth", "Развитие гибкости и умения слушать."),
        "modality_user": mod_user,
        "modality_partner": mod_partner,
        "modality_score": modality_data["score"],
        "modality_text": modality_data["text"],
        "lp_user": lp_user,
        "lp_partner": lp_partner,
        "numerology_score": numerology_score,
        "numerology_text": numerology_text,
    }


def _get_numerology_compatibility_text(lp1: int, lp2: int) -> str:
    diff = abs(lp1 - lp2)
    if diff == 0:
        return f"Единое число жизненного пути ({lp1}). Общие идеалы и сродство душ."
    elif diff <= 2:
        return f"Близкие числа жизни ({lp1} и {lp2}). Лёгкое нахождение компромиссов."
    elif diff <= 4:
        return f"Различающиеся числа ({lp1} и {lp2}). Разность взглядов как источник развития."
    else:
        return f"Контрастные числа ({lp1} и {lp2}). Возможность дополнять сильные стороны друг друга."


def format_compatibility_report(comp: Dict[str, Any]) -> str:
    from app.content.compatibility import COMPATIBILITY_INTRO, COMPATIBILITY_OUTRO, ELEMENT_NAMES_RU, MODALITY_NAMES_RU
    score = comp["total_score"]
    progress_bar = format_progress_bar(score)

    if score >= 82:
        verdict = "💚 <b>Вердикт: Высочайший потенциал гармонии!</b>"
    elif score >= 70:
        verdict = "💛 <b>Вердикт: Отличная совместимость и взаимопонимание.</b>"
    elif score >= 58:
        verdict = "🧡 <b>Вердикт: Перспективный союз с точками роста.</b>"
    else:
        verdict = "❤️ <b>Вердикт: Яркая пара, требующая гибкости и работы.</b>"

    lines = [
        COMPATIBILITY_INTRO,
        f"{verdict}",
        f"Шкала: {progress_bar}\n",
        f"👤 Ты: {comp['sign_user_ru']} (число жизни: {comp['lp_user']})",
        f"👥 Партнёр: {comp['sign_partner_ru']} (число жизни: {comp['lp_partner']})",
        "",
        f"<b>🌿 Стихии ({comp['element_score']}%):</b> {ELEMENT_NAMES_RU[comp['element_user']]} + {ELEMENT_NAMES_RU[comp['element_partner']]}",
        f"<i>{comp['element_text']}</i>",
        "",
        f"<b>⚙️ Крестности ({comp['modality_score']}%):</b> {MODALITY_NAMES_RU[comp['modality_user']]} + {MODALITY_NAMES_RU[comp['modality_partner']]}",
        f"<i>{comp['modality_text']}</i>",
        "",
        f"<b>🔢 Нумерология ({comp['numerology_score']}%):</b>",
        f"<i>{comp['numerology_text']}</i>",
        "",
        f"<b>💪 Сила союза:</b>\n{comp['strength']}",
        "",
        f"<b>🌱 Точки роста:</b>\n{comp['growth']}",
        "",
        COMPATIBILITY_OUTRO,
    ]
    return "\n".join(lines)


# ============================================================
# NATAL CHART — V3.1 (kerykeion)
# ============================================================

NATAL_CITY_DB = {
    "moscow": (55.7558, 37.6173, "Europe/Moscow"),
    "saint petersburg": (59.9343, 30.3351, "Europe/Moscow"),
    "spb": (59.9343, 30.3351, "Europe/Moscow"),
    "peterburg": (59.9343, 30.3351, "Europe/Moscow"),
    "noyabrsk": (63.1953, 75.4542, "Asia/Yekaterinburg"),
    "ноябрьск": (63.1953, 75.4542, "Asia/Yekaterinburg"),
    "ноябырьск": (63.1953, 75.4542, "Asia/Yekaterinburg"),
    "ekaterinburg": (56.8389, 60.6057, "Asia/Yekaterinburg"),
    "екатеринбург": (56.8389, 60.6057, "Asia/Yekaterinburg"),
    "novosibirsk": (55.0084, 82.9357, "Asia/Novosibirsk"),
    "новосибирск": (55.0084, 82.9357, "Asia/Novosibirsk"),
    "kiev": (50.4501, 30.5234, "Europe/Kiev"),
    "kyiv": (50.4501, 30.5234, "Europe/Kiev"),
    "minsk": (53.9006, 27.5590, "Europe/Minsk"),
    "almaty": (43.2220, 76.8512, "Asia/Almaty"),
    "astana": (51.1694, 71.4491, "Asia/Almaty"),
    "tashkent": (41.2995, 69.2401, "Asia/Tashkent"),
    "istanbul": (41.0082, 28.9784, "Europe/Istanbul"),
    "berlin": (52.5200, 13.4050, "Europe/Berlin"),
    "paris": (48.8566, 2.3522, "Europe/Paris"),
    "london": (51.5074, -0.1278, "Europe/London"),
    "rome": (41.9028, 12.4964, "Europe/Rome"),
    "madrid": (40.4168, -3.7038, "Europe/Madrid"),
    "new york": (40.7128, -74.0060, "America/New_York"),
    "los angeles": (34.0522, -118.2437, "America/Los_Angeles"),
    "tokyo": (35.6762, 139.6503, "Asia/Tokyo"),
    "dubai": (25.2048, 55.2708, "Asia/Dubai"),
    "tel aviv": (32.0853, 34.7818, "Asia/Jerusalem"),
}

KERYKEION_SIGN_MAP = {
    "Ari": "aries", "Tau": "taurus", "Gem": "gemini", "Can": "cancer",
    "Leo": "leo", "Vir": "virgo", "Lib": "libra", "Sco": "scorpio",
    "Sag": "sagittarius", "Cap": "capricorn", "Aqu": "aquarius", "Pis": "pisces",
    "Aries": "aries", "Taurus": "taurus", "Gemini": "gemini", "Cancer": "cancer",
    "Leo": "leo", "Virgo": "virgo", "Libra": "libra", "Scorpio": "scorpio",
    "Sagittarius": "sagittarius", "Capricorn": "capricorn",
    "Aquarius": "aquarius", "Pisces": "pisces",
}


def _resolve_city(city_name: str) -> tuple[float, float, str] | None:
    key = city_name.strip().lower().split(",")[0].strip()
    if key in NATAL_CITY_DB:
        return NATAL_CITY_DB[key]
    try:
        from geopy.geocoders import Nominatim
        from timezonefinder import TimezoneFinder
        geolocator = Nominatim(user_agent="astro_bot_natal_v51")
        location = geolocator.geocode(key, timeout=5)
        if location:
            tf = TimezoneFinder()
            tz = tf.timezone_at(lat=location.latitude, lng=location.longitude) or "UTC"
            return (location.latitude, location.longitude, tz)
    except Exception:
        pass
    return None


def calculate_natal_chart(dob: date, birth_time: str, city: str) -> Dict[str, Any]:
    try:
        from kerykeion import AstrologicalSubject
    except ImportError:
        from kerykeion import AstrologicalSubjectFactory as AstrologicalSubject

    hour, minute = map(int, birth_time.split(":"))
    coords = _resolve_city(city)

    if coords:
        lat, lng, tz_str = coords
        try:
            from kerykeion import AstrologicalSubjectFactory
            subject = AstrologicalSubjectFactory.from_birth_data(
                name="User",
                year=dob.year, month=dob.month, day=dob.day,
                hour=hour, minute=minute,
                lat=lat, lng=lng, tz_str=tz_str,
                city=city, online=False
            )
        except Exception:
            subject = AstrologicalSubject(
                "User", dob.year, dob.month, dob.day, hour, minute,
                city, "", lng, lat, tz_str, online=False
            )
    else:
        from app.config import GEONAMES_USERNAME
        try:
            from kerykeion import AstrologicalSubjectFactory
            subject = AstrologicalSubjectFactory.from_birth_data(
                name="User",
                year=dob.year, month=dob.month, day=dob.day,
                hour=hour, minute=minute,
                city=city.split(",")[0].strip(),
                nation="",
                online=True,
                geonames_username=GEONAMES_USERNAME
            )
        except Exception:
            from kerykeion import AstrologicalSubjectFactory
            subject = AstrologicalSubjectFactory.from_birth_data(
                name="User",
                year=dob.year, month=dob.month, day=dob.day,
                hour=hour, minute=minute,
                lat=55.7558, lng=37.6173, tz_str="Europe/Moscow",
                city=city, online=False
            )

    def _norm_sign(s):
        if not s:
            return "aries"
        try:
            sign_raw = getattr(s, "sign", s)
            if hasattr(sign_raw, "name"):
                sign_raw = sign_raw.name
            sign_str = str(sign_raw)
            return KERYKEION_SIGN_MAP.get(sign_str, KERYKEION_SIGN_MAP.get(sign_str[:3], "aries"))
        except Exception:
            return "aries"

    def _get_pos(p):
        try:
            return round(float(getattr(p, "position", 0)), 1)
        except Exception:
            return 0.0

    sun_sign = _norm_sign(getattr(subject, "sun", None))
    moon_sign = _norm_sign(getattr(subject, "moon", None))
    mercury_sign = _norm_sign(getattr(subject, "mercury", None))
    venus_sign = _norm_sign(getattr(subject, "venus", None))
    mars_sign = _norm_sign(getattr(subject, "mars", None))
    try:
        asc_obj = subject.first_house
    except AttributeError:
        asc_obj = getattr(subject, "ascendant", None)
    asc_sign = _norm_sign(asc_obj)

    return {
        "sun": {"sign": sun_sign, "pos": _get_pos(getattr(subject, "sun", None)), "name_ru": get_zodiac_name_ru(sun_sign)},
        "moon": {"sign": moon_sign, "pos": _get_pos(getattr(subject, "moon", None)), "name_ru": get_zodiac_name_ru(moon_sign)},
        "mercury": {"sign": mercury_sign, "pos": _get_pos(getattr(subject, "mercury", None)), "name_ru": get_zodiac_name_ru(mercury_sign)},
        "venus": {"sign": venus_sign, "pos": _get_pos(getattr(subject, "venus", None)), "name_ru": get_zodiac_name_ru(venus_sign)},
        "mars": {"sign": mars_sign, "pos": _get_pos(getattr(subject, "mars", None)), "name_ru": get_zodiac_name_ru(mars_sign)},
        "ascendant": {"sign": asc_sign, "pos": _get_pos(asc_obj) if asc_obj else 0, "name_ru": get_zodiac_name_ru(asc_sign)},
        "meta": {
            "city": city,
            "time": birth_time,
            "dob": dob.isoformat(),
        }
    }


def format_natal_chart_text(natal: Dict[str, Any]) -> str:
    from app.content.forecasts import (
        NATAL_PLANET_MEANINGS, NATAL_SIGN_DESCRIPTIONS,
        NATAL_CHART_INTRO, NATAL_CHART_OUTRO
    )
    lines = [NATAL_CHART_INTRO]
    lines.append(f"📍 {natal['meta']['city']} • {natal['meta']['dob']} {natal['meta']['time']}\n")
    order = ["sun", "moon", "mercury", "venus", "mars", "ascendant"]
    for planet in order:
        data = natal.get(planet)
        if not data:
            continue
        sign = data["sign"]
        pos = data["pos"]
        name_ru = data["name_ru"]
        lines.append(NATAL_PLANET_MEANINGS.get(planet, planet))
        lines.append(f"<b>{name_ru} {pos}°</b>")
        desc = NATAL_SIGN_DESCRIPTIONS.get(planet, {}).get(sign)
        if desc:
            lines.append(f"<i>{desc}</i>")
        lines.append("")
    lines.append(NATAL_CHART_OUTRO)
    return "\n".join(lines)
