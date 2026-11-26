import asyncio
import hashlib
import html
import random
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

from app.services.math import calculate_natal_chart, get_zodiac_name_ru


@dataclass(frozen=True)
class PushScenario:
    id: str
    command: str
    push_text: str
    button_text: str
    weekend_priority: bool = False


PUSH_SCENARIOS: List[PushScenario] = [
    PushScenario(
        id="tomorrow_day",
        command="/tomorrow_day",
        push_text="🌅 Звезды уже сложили картину на завтра. Узнай, где тебя ждет удача, а где лучше не рисковать.",
        button_text="Узнать, каким будет завтрашний день",
    ),
    PushScenario(
        id="tomorrow_evening",
        command="/tomorrow_evening",
        push_text="🌆 Завтрашний вечер готовит интересный поворот. Посмотрим, с кем или чем он будет связан?",
        button_text="Каким будет завтрашний вечер",
    ),
    PushScenario(
        id="horoscope_secret",
        command="/horoscope_secret",
        push_text="🌌 В твоей натальной карте есть аспект, который прямо сейчас влияет на твое настроение. Проверим?",
        button_text="Узнать секрет своего гороскопа",
    ),
    PushScenario(
        id="card_of_day",
        command="/card_of_day",
        push_text="🃏 Карта дня уже вытянута для тебя. Она подскажет, как действовать в ближайшие 24 часа.",
        button_text="Открыть карту дня",
    ),
    PushScenario(
        id="love_vibe",
        command="/love_vibe",
        push_text="💞 Венера меняет положение — это напрямую цепляет сферу чувств. Посмотрим, что ждет тебя в личной жизни?",
        button_text="Проверить любовный прогноз",
    ),
    PushScenario(
        id="energy_check",
        command="/energy_check",
        push_text="⚡ Чувствуешь усталость или, наоборот, прилив сил? Давай сверим твой внутренний ресурс со звездами.",
        button_text="Узнать уровень энергии",
    ),
    PushScenario(
        id="money_chance",
        command="/money_chance",
        push_text="💰 В ближайшие пару дней открывается окно для финансовых или рабочих решений. Посмотрим, где твоя выгода?",
        button_text="Проверить денежный аспект",
    ),
    PushScenario(
        id="yes_no_oracle",
        command="/yes_no_oracle",
        push_text="🔮 Есть вопрос, который крутится в голове весь день? Задай его сейчас — Вселенная даст четкий ответ.",
        button_text="Задать вопрос (Да / Нет)",
    ),
    PushScenario(
        id="weekend_vibe",
        command="/weekend_vibe",
        push_text="🌿 Выходные на пороге. Звезды подсказывают, как провести эти два дня, чтобы перезагрузиться на 100%.",
        button_text="План на выходные от звезд",
        weekend_priority=True,
    ),
]

SCENARIOS_BY_ID: Dict[str, PushScenario] = {s.id: s for s in PUSH_SCENARIOS}

TAROT_CARDS = [
    ("0 — Шут", "Чистый лист и спонтанность", "Не бойся шагнуть в новое, даже если план не идеален."),
    ("I — Маг", "Личная сила и инициатива", "У тебя уже есть все инструменты — пора действовать первым."),
    ("II — Верховная Жрица", "Интуиция и скрытые знаки", "Прислушайся к первому ощущению и не спеши раскрывать карты."),
    ("III — Императрица", "Изобилие и созидание", "Вложи время в комфорт, красоту и проекты, которые растут органично."),
    ("IV — Император", "Структура и контроль", "Наведи порядок в делах и обозначь чёткие границы."),
    ("VI — Влюблённые", "Выбор сердца и притяжение", "Прими решение честно по отношению к себе, без компромиссов со страхом."),
    ("VII — Колесница", "Прорыв и движение", "Собери фокус в одну точку — сегодня получится сдвинуть застоявшееся дело."),
    ("VIII — Сила", "Мягкая уверенность", "Спокойствие и выдержка сегодня сильнее любого давления."),
    ("X — Колесо Фортуны", "Неожиданный поворот", "Лови совпадения и не сопротивляйся переменам — цикл меняется в твою пользу."),
    ("XVII — Звезда", "Надежда и вдохновение", "Доверься долгосрочному курсу, даже если результат виден не сразу."),
    ("XIX — Солнце", "Ясность, успех и тепло", "Отличный момент для открытого общения, презентации идей и радости."),
    ("Туз Пентаклей", "Шанс на материальный рост", "Обрати внимание на практическое предложение или новую идею дохода."),
    ("Туз Кубков", "Эмоциональное обновление", "Разреши себе искренний жест, тёплый разговор или творческий порыв."),
    ("Рыцарь Жезлов", "Драйв и смелость", "Действуй быстро, пока горит интерес — рутина подождёт."),
]


def _seed_int(user_id: int, salt: str) -> int:
    raw = f"{user_id}:{date.today().isoformat()}:{salt}".encode("utf-8")
    return int(hashlib.sha256(raw).hexdigest()[:8], 16)


def _moon_phase_ru(target_date: date) -> str:
    known_new_moon = date(2024, 1, 11)
    days = (target_date - known_new_moon).days % 29.53
    if days < 2 or days >= 28:
        return "🌑 Новолуние (время тишины и намерений)"
    if days < 7.4:
        return "🌒 Растущая Луна (набор энергии и старт дел)"
    if days < 13.8:
        return "🌔 Первая четверть (активное движение вперёд)"
    if days < 16.5:
        return "🌕 Полнолуние (пик эмоций и ясности)"
    if days < 22.1:
        return "🌖 Убывающая Луна (завершение и очищение)"
    return "🌘 Последняя четверть (перезагрузка и отдых)"


def pick_scenario_for_user(last_command_id: Optional[str], weekday: int) -> PushScenario:
    """Selects a scenario avoiding immediate repeat; prioritizes weekend_vibe on Fridays."""
    pool = [s for s in PUSH_SCENARIOS if s.id != last_command_id] or PUSH_SCENARIOS
    if weekday == 4:  # Friday
        weekend = SCENARIOS_BY_ID["weekend_vibe"]
        if weekend in pool and random.random() < 0.6:
            return weekend
    return random.choice(pool)


async def build_scenario_response(scenario_id: str, user) -> str:
    """Builds personalized response text for one of the 9 push/command scenarios."""
    user_id = user.user_id if user else 0
    dob = getattr(user, "dob", None)
    sign_ru = get_zodiac_name_ru(user.zodiac_sign) if (user and user.zodiac_sign) else "Твой знак"
    birth_time = getattr(user, "birth_time", None)
    birth_city = getattr(user, "birth_city", None)
    tomorrow = date.today() + timedelta(days=1)

    if scenario_id == "tomorrow_day":
        focuses = [
            "закрытие давних задач и наведение порядка в приоритетах",
            "переговоры, переписки и быстрые договорённости",
            "смелый шаг в деле, которое ты откладывал",
            "сохранение спокойного темпа без лишней суеты",
        ]
        warnings = [
            "не ввязывайся в споры на эмоциях до обеда",
            "перепроверяй цифры, адреса и мелкие детали",
            "не бери на себя чужие срочные обещания",
            "избегай импульсивных трат во второй половине дня",
        ]
        lucky_hours = ["10:00–12:30", "13:30–15:30", "16:00–18:00", "11:00–13:00"]
        idx = _seed_int(user_id, "tomorrow_day")
        return (
            f"🌅 <b>Прогноз на завтра ({tomorrow.strftime('%d.%m')})</b> • {sign_ru}\n\n"
            f"🎯 <b>Главный фокус дня:</b> {focuses[idx % len(focuses)]}.\n"
            f"⚠️ <b>Предостережение:</b> {warnings[(idx // 3) % len(warnings)]}.\n"
            f"🕒 <b>Удачное время:</b> <b>{lucky_hours[(idx // 7) % len(lucky_hours)]}</b>."
        )

    if scenario_id == "tomorrow_evening":
        turns = [
            "неожиданное сообщение или предложение от человека из прошлого круга",
            "тёплый разговор по душам, который снимет накопившееся напряжение",
            "спонтанная смена планов, которая окажется лучше изначального сценария",
            "тихий вечер с ощущением ясности и правильной паузы",
        ]
        advices = [
            "после 18:00 отложи рабочие чаты и выбери живое общение",
            "соглашайся на лёгкую прогулку или встречу — там будет важная деталь",
            "вечер идеален для романтики, музыки и восстановления сил",
        ]
        idx = _seed_int(user_id, "tomorrow_evening")
        return (
            f"🌆 <b>Завтрашний вечер ({tomorrow.strftime('%d.%m')}, после 18:00)</b>\n\n"
            f"✨ <b>Поворот вечера:</b> тебя ждёт {turns[idx % len(turns)]}.\n"
            f"💡 <b>Совет:</b> {advices[(idx // 5) % len(advices)]}."
        )

    if scenario_id == "horoscope_secret":
        if dob and birth_time and birth_city:
            try:
                natal = await asyncio.to_thread(calculate_natal_chart, dob, birth_time, birth_city)
                sun = natal["sun"]
                moon = natal["moon"]
                asc = natal["ascendant"]
                return (
                    f"🌌 <b>Секрет твоей натальной карты</b>\n\n"
                    f"☀️ Солнце в <b>{sun['name_ru']}</b> ({sun['pos']}°) задаёт твой базовый вектор.\n"
                    f"🌙 Луна в <b>{moon['name_ru']}</b> ({moon['pos']}°) прямо сейчас усиливает внутреннюю чуткость — "
                    f"не игнорируй сигналы усталости и интуитивные догадки.\n"
                    f"⬆️ Асцендент в <b>{asc['name_ru']}</b> помогает производить сильное первое впечатление в диалогах."
                )
            except Exception:
                pass
        hint = ""
        if not dob:
            hint = "\n\n💡 <i>Укажи дату рождения через /start и построй натальную карту — расчёт станет ещё точнее.</i>"
        elif not (birth_time and birth_city):
            hint = "\n\n💡 <i>Заполни время и город в разделе «🌌 Натальная карта», чтобы я учитывал точные дома и аспекты.</i>"
        aspects = [
            "Луна активирует твой эмоциональный радар: ты быстрее считываешь истинные мотивы людей.",
            "Меркурий даёт ясность в словах — самое время сформулировать то, что давно держал в себе.",
            "Транзит Солнца подсвечивает личные амбиции: маленькое решение сегодня даст заметный результат через неделю.",
        ]
        idx = _seed_int(user_id, "horoscope_secret")
        return (
            f"🌌 <b>Секрет твоего гороскопа</b> • {sign_ru}\n\n"
            f"{aspects[idx % len(aspects)]}{hint}"
        )

    if scenario_id == "card_of_day":
        idx = _seed_int(user_id, "card_of_day")
        name, theme, advice = TAROT_CARDS[idx % len(TAROT_CARDS)]
        return (
            f"🃏 <b>Карта дня: {name}</b>\n\n"
            f"<b>Ключевая тема:</b> {theme}.\n"
            f"💡 <b>Совет на ближайшие 24 часа:</b> {advice}"
        )

    if scenario_id == "love_vibe":
        vibes = [
            ("Проявить инициативу", "Венера поддерживает лёгкость — короткое тёплое сообщение или приглашение сработают отлично."),
            ("Сделать паузу и наблюдать", "Сейчас лучше не давить на события. Дай человеку проявить себя первым."),
            ("Искренний разговор", "Луна в мягком аспекте с Венерой: хорошее время прояснить недосказанность без упрёков."),
        ]
        idx = _seed_int(user_id, "love_vibe")
        action, desc = vibes[idx % len(vibes)]
        return (
            f"💞 <b>Любовный прогноз (Венера & Луна)</b> • {sign_ru}\n\n"
            f"🧭 <b>Стратегия:</b> <b>{action}</b>.\n"
            f"{desc}"
        )

    if scenario_id == "energy_check":
        levels = [82, 64, 91, 55, 76, 88]
        idx = _seed_int(user_id, "energy_check")
        lvl = levels[idx % len(levels)]
        if lvl >= 80:
            rec = "Ресурс на максимуме — бери сложные задачи, спорт и важные звонки."
            avoid = "Не распыляйся на пустые переписки."
        elif lvl >= 65:
            rec = "Ровный рабочий ресурс — отлично идут рутина, планирование и спокойные встречи."
            avoid = "Не бери ночных переработок."
        else:
            rec = "Батарейка просит бережного режима — закрой только главное и дай себе ранний отдых."
            avoid = "Откажись от лишнего стресса и чужих срочных дел."
        return (
            f"⚡ <b>Уровень энергии (Марс & Солнце на 2 дня)</b>\n\n"
            f"🔋 Твой ресурс сейчас: <b>{lvl}%</b>\n"
            f"✅ <b>На что пустить силы:</b> {rec}\n"
            f"🛑 <b>От чего отказаться:</b> {avoid}"
        )

    if scenario_id == "money_chance":
        windows = [
            ("Благоприятно для переговоров и анализа", "Юпитер и Меркурий поддерживают расчёт: сравни предложения, но крупные покупки перепроверяй дважды."),
            ("Зелёный свет для сделок и вложений в навыки", "Хорошее окно для обсуждения условий оплаты, новых заказов и практичных покупок."),
            ("Режим финансовой осторожности", "Лучше закрыть старые счета и не подписывать документы в спешке — выгодный вариант проявится чуть позже."),
        ]
        idx = _seed_int(user_id, "money_chance")
        title, desc = windows[idx % len(windows)]
        return (
            f"💰 <b>Денежный аспект (Юпитер & Меркурий)</b>\n\n"
            f"📊 <b>Вердикт:</b> <b>{title}</b>.\n"
            f"{desc}"
        )

    if scenario_id == "weekend_vibe":
        phase = _moon_phase_ru(date.today())
        rest_ideas = ["прогулка у воды или в парке без телефона", "спонтанная поездка или новое уютное место", "домашний детокс с хорошим фильмом и вкусным ужином"]
        social_ideas = ["встреча с тем, с кем давно не виделись", "лёгкий флирт и непринуждённое общение", "минимум лишних контактов — только близкие"]
        colors = ["изумрудный и тёплый беж", "глубокий синий и серебро", "терракотовый и молочный", "золотистый и оливковый"]
        idx = _seed_int(user_id, "weekend_vibe")
        return (
            f"🌿 <b>План на выходные от звезд</b>\n"
            f"<i>{phase}</i>\n\n"
            f"1️⃣ <b>Формат отдыха:</b> {rest_ideas[idx % len(rest_ideas)]}.\n"
            f"2️⃣ <b>Общение:</b> {social_ideas[(idx // 3) % len(social_ideas)]}.\n"
            f"3️⃣ <b>Цвет и фокус:</b> {colors[(idx // 5) % len(colors)]}."
        )

    return "🔮 Звёзды на связи! Выбери действие в главном меню."


def build_yes_no_oracle_answer(user_id: int, question: str) -> str:
    """Deterministic Tarot/Astro Yes/No response for a user's question."""
    verdicts = [
        ("✅ Да", "Энергия открыта. Действуй спокойно и не сомневайся в первом шаге."),
        ("🟢 Скорее да", "Шансы на твоей стороне, но важна твоя инициатива и чёткий срок."),
        ("⚖️ Пока 50/50", "Ситуация ещё формируется — не форсируй события в ближайшие 24 часа."),
        ("🟡 Скорее нет (пауза)", "Сейчас слишком много скрытых факторов. Пережди пару дней и проверь снова."),
        ("🛑 Нет", "Этот путь сейчас заберёт больше сил, чем даст результата. Поищи обходной вариант."),
    ]
    raw = f"{user_id}:{date.today().isoformat()}:{question.strip().lower()}".encode("utf-8")
    idx = int(hashlib.sha256(raw).hexdigest()[:8], 16)
    verdict, note = verdicts[idx % len(verdicts)]
    card_name, _, card_advice = TAROT_CARDS[(idx // 7) % len(TAROT_CARDS)]
    return (
        f"🔮 <b>Оракул Да / Нет</b>\n\n"
        f"❓ <i>Вопрос:</i> {html.escape(question)}\n\n"
        f"Ответ Вселенной: <b>{verdict}</b>\n"
        f"{note}\n\n"
        f"🃏 <b>Подсказка Таро ({card_name}):</b> {card_advice}"
    )
