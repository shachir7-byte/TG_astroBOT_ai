from datetime import date
from contextlib import suppress
from aiogram import Router, F, Bot
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramBadRequest

from app.config import (
    TIER_FREE, TIER_MEDIUM, TIER_MAX,
    FREE_TRIALS_DEFAULT, CHANNEL_ID, CHANNEL_INVITE_LINK,
    PRICE_PYTHAGORAS_STARS, PRICE_COMPATIBILITY_STARS, PRICE_NATAL_STARS, PRICE_ARCANUM_STARS, PRICE_MAX_SUB_STARS
)
from app.models import UserRepo, async_session_maker
from app.services.math import (
    build_daily_forecast,
    calculate_pythagoras_square,
    calculate_compatibility,
    calculate_destiny_arcanum
)
from app.services.access import check_feature_access, build_paywall_block
from app.services.renderers import (
    render_biorhythms_dashboard,
    render_pythagoras_dashboard,
    render_compatibility_dashboard,
    render_tarot_dashboard,
)
from app.keyboards import (
    get_main_keyboard, get_back_keyboard, get_shop_keyboard,
    get_mandatory_sub_keyboard, get_main_reply_keyboard, get_back_to_menu_ikb
)
from app.states import CompatibilityStates, DreamStates

router = Router()


async def check_channel_subscription(bot: Bot, user_id: int) -> bool:
    """Checks if user is subscribed to MANDATORY CHANNEL_ID."""
    try:
        member = await bot.get_chat_member(chat_id=CHANNEL_ID, user_id=user_id)
        return member.status in ["member", "administrator", "creator"]
    except Exception:
        return True


@router.callback_query(F.data == "check_sub_again")
async def cb_check_sub_again(callback: CallbackQuery, bot: Bot):
    is_sub = await check_channel_subscription(bot, callback.from_user.id)
    if is_sub:
        with suppress(TelegramBadRequest):
            await callback.message.edit_text(
                "✅ <b>Подписка на канал подтверждена!</b>\n\nТеперь вы можете пользоваться всеми функциями бота.",
                reply_markup=get_back_to_menu_ikb(),
                parse_mode="HTML"
            )
    else:
        with suppress(TelegramBadRequest):
            await callback.answer("❌ Вы ещё не подписались на канал! Пожалуйста, подпишитесь.", show_alert=True)


# ===== FORECAST TODAY =====
@router.message(F.text == "🔮 Прогноз на сегодня")
@router.callback_query(F.data == "forecast_today")
async def handle_forecast_today(event: Message | CallbackQuery, bot: Bot):
    user_id = event.from_user.id

    if not await check_channel_subscription(bot, user_id):
        sub_text = "🔒 <b>Для доступа к функциям бота необходимо подписаться на наш официальный канал!</b>"
        if isinstance(event, Message):
            await event.answer(sub_text, reply_markup=get_mandatory_sub_keyboard(), parse_mode="HTML")
        else:
            with suppress(TelegramBadRequest):
                await event.message.edit_text(sub_text, reply_markup=get_mandatory_sub_keyboard(), parse_mode="HTML")
            with suppress(TelegramBadRequest):
                await event.answer()
        return

    async with async_session_maker() as session:
        repo = UserRepo(session)
        user = await repo.get(user_id)
        if not user or not user.dob:
            text_need_dob = "⚠️ Пожалуйста, укажите дату рождения через кнопку «📅 Сменить дату рождения» или /start!"
            if isinstance(event, Message):
                await event.answer(text_need_dob)
            else:
                with suppress(TelegramBadRequest):
                    await event.answer(text_need_dob, show_alert=True)
            return

        today = date.today()
        sign = user.zodiac_sign or "aries"

        # Check trial or MAX subscription
        has_access, trials_left = await repo.consume_trial_or_check_sub(user_id)
        await session.commit()

        if not has_access:
            no_trials_text = (
                f"🚫 <b>Бесплатные триал-расчеты исчерпаны!</b>\n\n"
                f"Оформите подписку 💎 <b>MAX</b> для полного безлимита на все модули или приобретите разовые Stars!"
            )
            if isinstance(event, Message):
                await event.answer(no_trials_text, reply_markup=get_shop_keyboard(), parse_mode="HTML")
            else:
                with suppress(TelegramBadRequest):
                    await event.message.edit_text(no_trials_text, reply_markup=get_shop_keyboard(), parse_mode="HTML")
                with suppress(TelegramBadRequest):
                    await event.answer()
            return

        text = build_daily_forecast(user.dob, sign, today)

        if isinstance(event, Message):
            await event.answer(text, reply_markup=get_main_reply_keyboard(user.effective_tier(), user_id), parse_mode="HTML")
        else:
            with suppress(TelegramBadRequest):
                await event.message.edit_text(text, reply_markup=get_back_to_menu_ikb(), parse_mode="HTML")
            with suppress(TelegramBadRequest):
                await event.answer()


# ===== PYTHAGORAS SQUARE =====
@router.message(F.text == "📊 Квадрат Пифагора")
@router.callback_query(F.data.in_({"buy_pythagoras", "pythagoras_full"}))
async def handle_pythagoras(event: Message | CallbackQuery, bot: Bot):
    user_id = event.from_user.id

    if not await check_channel_subscription(bot, user_id):
        sub_text = "🔒 <b>Для доступа к Квадрату Пифагора подпишитесь на наш канал!</b>"
        if isinstance(event, Message):
            await event.answer(sub_text, reply_markup=get_mandatory_sub_keyboard(), parse_mode="HTML")
        else:
            with suppress(TelegramBadRequest):
                await event.message.edit_text(sub_text, reply_markup=get_mandatory_sub_keyboard(), parse_mode="HTML")
            with suppress(TelegramBadRequest):
                await event.answer()
        return

    async with async_session_maker() as session:
        repo = UserRepo(session)
        user = await repo.get(user_id)
        if not user or not user.dob:
            msg = "⚠️ Пожалуйста, укажите дату рождения в профиле!"
            if isinstance(event, Message):
                await event.answer(msg)
            else:
                with suppress(TelegramBadRequest):
                    await event.answer(msg, show_alert=True)
            return

        extended = check_feature_access(user, "pythagoras")
        square = calculate_pythagoras_square(user.dob)
        text = render_pythagoras_dashboard(square, extended=extended)

        if not extended:
            pw_text, pw_kb = build_paywall_block("pythagoras")
            text += pw_text
            if isinstance(event, Message):
                await event.answer(text, reply_markup=pw_kb, parse_mode="HTML")
            else:
                with suppress(TelegramBadRequest):
                    await event.message.edit_text(text, reply_markup=pw_kb, parse_mode="HTML")
                with suppress(TelegramBadRequest):
                    await event.answer()
        else:
            if isinstance(event, Message):
                await event.answer(text, reply_markup=get_back_to_menu_ikb(), parse_mode="HTML")
            else:
                with suppress(TelegramBadRequest):
                    await event.message.edit_text(text, reply_markup=get_back_to_menu_ikb(), parse_mode="HTML")
                with suppress(TelegramBadRequest):
                    await event.answer()


# ===== COMPATIBILITY =====
@router.message(F.text == "💞 Совместимость")
@router.message(F.text == "💞 Совместимость пар")
@router.callback_query(F.data.in_({"buy_compatibility", "compatibility_full"}))
async def handle_compatibility(event: Message | CallbackQuery, state: FSMContext, bot: Bot):
    user_id = event.from_user.id

    if not await check_channel_subscription(bot, user_id):
        sub_text = "🔒 <b>Для доступа к разделу Совместимости подпишитесь на канал!</b>"
        if isinstance(event, Message):
            await event.answer(sub_text, reply_markup=get_mandatory_sub_keyboard(), parse_mode="HTML")
        else:
            with suppress(TelegramBadRequest):
                await event.message.edit_text(sub_text, reply_markup=get_mandatory_sub_keyboard(), parse_mode="HTML")
            with suppress(TelegramBadRequest):
                await event.answer()
        return

    async with async_session_maker() as session:
        repo = UserRepo(session)
        user = await repo.get(user_id)
        if not user or not user.dob:
            msg = "⚠️ Укажите вашу дату рождения в профиле!"
            if isinstance(event, Message):
                await event.answer(msg)
            else:
                with suppress(TelegramBadRequest):
                    await event.answer(msg, show_alert=True)
            return

        prompt_text = "💞 <b>Совместимость с партнёром</b>\n\nВведи дату рождения партнёра в формате <b>ДД.ММ.ГГГГ</b> (например, 14.02.1995):"
        if isinstance(event, Message):
            await event.answer(prompt_text, parse_mode="HTML")
        else:
            with suppress(TelegramBadRequest):
                await event.message.edit_text(prompt_text, reply_markup=get_back_to_menu_ikb(), parse_mode="HTML")
            with suppress(TelegramBadRequest):
                await event.answer()

        await state.set_state(CompatibilityStates.waiting_partner_dob)


@router.message(CompatibilityStates.waiting_partner_dob)
async def process_partner_dob(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("❌ Введите дату текстом в формате <b>ДД.ММ.ГГГГ</b>:", parse_mode="HTML")
        return
    try:
        parts = message.text.strip().split(".")
        day, month, year = map(int, parts)
        partner_dob = date(year, month, day)
        if partner_dob > date.today() or partner_dob.year < 1900:
            raise ValueError
    except Exception:
        await message.answer("❌ Неверный формат. Введи как <b>ДД.ММ.ГГГГ</b>:", parse_mode="HTML")
        return

    async with async_session_maker() as session:
        repo = UserRepo(session)
        user = await repo.get(message.from_user.id)
        if not user or not user.dob:
            await message.answer("Ошибка: не найдена твоя дата рождения")
            await state.clear()
            return

        extended = check_feature_access(user, "compatibility")
        comp = calculate_compatibility(user.dob, partner_dob)
        text = render_compatibility_dashboard(comp, extended=extended)
        if not extended:
            pw_text, pw_kb = build_paywall_block("compatibility", pending_ctx=f"compatibility:{partner_dob.isoformat()}")
            text += pw_text
            await message.answer(text, reply_markup=pw_kb, parse_mode="HTML")
        else:
            await message.answer(text, reply_markup=get_back_to_menu_ikb(), parse_mode="HTML")

    await state.clear()


# ===== ARCANUM TAROT =====
@router.message(F.text == "🧬 Арканы Таро")
@router.callback_query(F.data == "arcanum_reading")
async def handle_arcanum(event: Message | CallbackQuery, bot: Bot):
    user_id = event.from_user.id

    if not await check_channel_subscription(bot, user_id):
        sub_text = "🔒 <b>Для доступа к Арканам подпишитесь на наш канал!</b>"
        if isinstance(event, Message):
            await event.answer(sub_text, reply_markup=get_mandatory_sub_keyboard(), parse_mode="HTML")
        else:
            with suppress(TelegramBadRequest):
                await event.message.edit_text(sub_text, reply_markup=get_mandatory_sub_keyboard(), parse_mode="HTML")
            with suppress(TelegramBadRequest):
                await event.answer()
        return

    async with async_session_maker() as session:
        repo = UserRepo(session)
        user = await repo.get(user_id)
        if not user or not user.dob:
            msg = "⚠️ Пожалуйста, укажите дату рождения в профиле!"
            if isinstance(event, Message):
                await event.answer(msg)
            else:
                with suppress(TelegramBadRequest):
                    await event.answer(msg, show_alert=True)
            return

        extended = check_feature_access(user, "tarot")
        arcanum = user.destiny_arcanum or calculate_destiny_arcanum(user.dob)
        text = render_tarot_dashboard(user_id, arcanum, user.dob, extended=extended)
        if not extended:
            pw_text, pw_kb = build_paywall_block("tarot")
            text += pw_text
            if isinstance(event, Message):
                await event.answer(text, reply_markup=pw_kb, parse_mode="HTML")
            else:
                with suppress(TelegramBadRequest):
                    await event.message.edit_text(text, reply_markup=pw_kb, parse_mode="HTML")
                with suppress(TelegramBadRequest):
                    await event.answer()
        else:
            if isinstance(event, Message):
                await event.answer(text, reply_markup=get_back_to_menu_ikb(), parse_mode="HTML")
            else:
                with suppress(TelegramBadRequest):
                    await event.message.edit_text(text, reply_markup=get_back_to_menu_ikb(), parse_mode="HTML")
                with suppress(TelegramBadRequest):
                    await event.answer()


# ===== DREAM ORACLE =====
@router.message(F.text == "💤 Оракул Снов")
@router.callback_query(F.data == "dream_oracle")
async def handle_dream_oracle(event: Message | CallbackQuery, state: FSMContext, bot: Bot):
    user_id = event.from_user.id

    if not await check_channel_subscription(bot, user_id):
        sub_text = "🔒 <b>Для доступа к Оракулу снов подпишитесь на наш канал!</b>"
        if isinstance(event, Message):
            await event.answer(sub_text, reply_markup=get_mandatory_sub_keyboard(), parse_mode="HTML")
        else:
            with suppress(TelegramBadRequest):
                await event.message.edit_text(sub_text, reply_markup=get_mandatory_sub_keyboard(), parse_mode="HTML")
            with suppress(TelegramBadRequest):
                await event.answer()
        return

    prompt_text = (
        "🌙 <b>Разбор снов & Оракул Подсознания</b>\n\n"
        "Опиши свой сон или волнующий вас вопрос простыми словами в ответном сообщении.\n"
        "Оракул проанализирует символы сновидения и выдаст подсознательную расшифровку!"
    )
    if isinstance(event, Message):
        await event.answer(prompt_text, parse_mode="HTML", reply_markup=get_back_to_menu_ikb())
    else:
        with suppress(TelegramBadRequest):
            await event.message.edit_text(prompt_text, reply_markup=get_back_to_menu_ikb(), parse_mode="HTML")
        with suppress(TelegramBadRequest):
            await event.answer()

    await state.set_state(DreamStates.waiting_dream_text)


@router.message(DreamStates.waiting_dream_text)
async def process_dream_text(message: Message, state: FSMContext, bot: Bot):
    if not message.text:
        await message.answer("⚠️ Пожалуйста, опишите ваш сон текстом:", reply_markup=get_back_to_menu_ikb())
        return
    dream_text = message.text.strip()
    await state.clear()
    user_id = message.from_user.id

    async with async_session_maker() as session:
        repo = UserRepo(session)
        user = await repo.get(user_id)

        has_access, trials_left = await repo.consume_trial_or_check_sub(user_id)
        await session.commit()

        if not has_access:
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text=f"💎 Подписка MAX ({PRICE_MAX_SUB_STARS} ⭐️)", callback_data="buy_max")],
                [InlineKeyboardButton(text="« Назад в меню", callback_data="back_main")]
            ])
            await message.answer(
                "🚫 <b>Бесплатные триал-расчеты исчерпаны.</b>\n\nОформите подписку 💎 MAX для безлимитного анализа снов!",
                reply_markup=kb,
                parse_mode="HTML"
            )
            return

    first_name = user.first_name if (user and user.first_name) else message.from_user.first_name or "Друг"
    snippet = dream_text[:40] + "..." if len(dream_text) > 40 else dream_text

    import hashlib
    seed_str = f"{dream_text.lower().strip()}_{date.today().isoformat()}"
    seed = int(hashlib.md5(seed_str.encode()).hexdigest(), 16)

    symbols = ["Вода/Океан", "Полет/Высота", "Дверь/Ключ", "Огонь/Свет", "Зеркало/Двойник", "Дорога/Мост", "Птица/Вестник"]
    meanings = [
        "Символизирует эмоциональное очищение и готовность к новому жизненному этапу.",
        "Указывает на стремление освободиться от старых рамок и обрести духовную свободу.",
        "Знаменует открытие скрытых возможностей и верное решение давней задачи.",
        "Означает мощный приток внутренней энергии и трансформацию ваших планов.",
        "Подсказывает необходимость честного взгляда на свои истинные желания.",
        "Свидетельствует о преодолении сомнений и выходе на правильный путь.",
        "Предвещает важное известие или интуитивное озарение в ближайшие дни."
    ]
    sym = symbols[seed % len(symbols)]
    mean = meanings[seed % len(meanings)]

    reply = (
        f"🌙 <b>Толкование сновидения для {first_name}</b>\n\n"
        f"✨ <i>{first_name}, твой сон о «{snippet}» несёт в себе глубокий знак подсознания...</i>\n\n"
        f"<b>Ключевой символ:</b> {sym}\n\n"
        f"<b>Значение сновидения:</b>\n<i>{mean}</i>\n\n"
        f"<b>💡 Совет Оракула:</b>\n"
        f"Зафиксируйте свои мысли сегодня вечером — подсказка подсознания уже работает."
    )
    await message.answer(reply, reply_markup=get_back_to_menu_ikb(), parse_mode="HTML")


# ===== BIORHYTHMS =====
@router.message(F.text == "💫 Биоритмы")
@router.callback_query(F.data == "daily_dynamics")
async def handle_daily_dynamics(event: Message | CallbackQuery, bot: Bot):
    user_id = event.from_user.id

    if not await check_channel_subscription(bot, user_id):
        sub_text = "🔒 <b>Для доступа к Биоритмам подпишитесь на наш канал!</b>"
        if isinstance(event, Message):
            await event.answer(sub_text, reply_markup=get_mandatory_sub_keyboard(), parse_mode="HTML")
        else:
            with suppress(TelegramBadRequest):
                await event.message.edit_text(sub_text, reply_markup=get_mandatory_sub_keyboard(), parse_mode="HTML")
            with suppress(TelegramBadRequest):
                await event.answer()
        return

    async with async_session_maker() as session:
        repo = UserRepo(session)
        user = await repo.get(user_id)
        if not user or not user.dob:
            msg = "⚠️ Пожалуйста, укажите дату рождения в профиле!"
            if isinstance(event, Message):
                await event.answer(msg)
            else:
                with suppress(TelegramBadRequest):
                    await event.answer(msg, show_alert=True)
            return

        extended = check_feature_access(user, "biorhythms")
        text = render_biorhythms_dashboard(user.dob, user.zodiac_sign or "aries", extended=extended)
        if not extended:
            pw_text, pw_kb = build_paywall_block("biorhythms")
            text += pw_text
            if isinstance(event, Message):
                await event.answer(text, reply_markup=pw_kb, parse_mode="HTML")
            else:
                with suppress(TelegramBadRequest):
                    await event.message.edit_text(text, reply_markup=pw_kb, parse_mode="HTML")
                with suppress(TelegramBadRequest):
                    await event.answer()
        else:
            if isinstance(event, Message):
                await event.answer(text, reply_markup=get_back_to_menu_ikb(), parse_mode="HTML")
            else:
                with suppress(TelegramBadRequest):
                    await event.message.edit_text(text, reply_markup=get_back_to_menu_ikb(), parse_mode="HTML")
                with suppress(TelegramBadRequest):
                    await event.answer()


def _get_simple_horoscope(sign: str) -> str:
    templates = {
        "aries": "День приносит энергию для новых начал. Не бойся рисковать — Марс на твоей стороне.",
        "taurus": "Финансовые вопросы на первом месте. Стабильность принесёт уверенность.",
        "gemini": "Коммуникации принесут удачу. Новые знакомства могут стать важными.",
        "cancer": "Интуиция обострена. Доверяй внутреннему голосу.",
        "leo": "Творческий пик. Прояви себя — сегодня все смотрят на тебя.",
        "virgo": "Детали решают всё. Порядок в делах принесёт спокойствие.",
        "sagittarius": "Жажда знаний. Обучение принесёт вдохновение.",
        "capricorn": "Карьерные вопросы. Настойчивость приведёт к результату.",
        "aquarius": "Нестандартные идеи. Инновации принесут успех.",
        "pisces": "Эмоциональная чувствительность. Творчество исцеляет.",
    }
    return templates.get(sign, "День приносит новые возможности. Будь открыт к перемене.")
