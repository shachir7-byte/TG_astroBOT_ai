from datetime import date
from contextlib import suppress
from aiogram import Router, F, Bot
from aiogram.filters import Command, CommandStart, CommandObject
from aiogram.types import Message, CallbackQuery, ReplyKeyboardRemove
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramBadRequest

from app.config import (
    TIER_FREE, FREE_USES_PER_PERIOD, ADMIN_IDS, CHANNEL_INVITE_LINK
)
from app.models import UserRepo, async_session_maker
from app.services.math import get_zodiac_sign, calculate_all_core_numbers, get_zodiac_name_ru
from app.services.subscriptions import get_profile_summary, to_user_local
from app.services.daily_service import get_or_create_daily_settings, is_tarot_paid_active
from app.content.texts import MAIN_MENU_TEMPLATE
from app.keyboards import (
    get_main_keyboard, get_zodiac_keyboard, get_shop_keyboard,
    get_gender_keyboard, get_reply_skip, get_back_keyboard,
    get_main_reply_keyboard, get_back_to_menu_ikb,
    get_forecasts_keyboard, get_mydata_keyboard,
)
from app.content.common import WELCOME_MESSAGES, LEGAL_DISCLAIMER
from app.states import RegStates

router = Router()


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject | None = None, state: FSMContext | None = None, bot: Bot | None = None):
    if state:
        await state.clear()
    user_id = message.from_user.id

    referrer_id = None
    if command and command.args and command.args.startswith("ref_"):
        try:
            ref_candidate = int(command.args.replace("ref_", ""))
            if ref_candidate != user_id:
                referrer_id = ref_candidate
        except ValueError:
            pass

    async with async_session_maker() as session:
        repo = UserRepo(session)
        user = await repo.get(user_id)
        is_new = user is None

        user = await repo.get_or_create(
            user_id,
            first_name=message.from_user.first_name,
            last_name=message.from_user.last_name,
            username=message.from_user.username,
        )

        if is_new and referrer_id and not user.referred_by:
            user.referred_by = referrer_id
            awarded = await repo.award_referral_signup(referrer_id)
            if awarded and bot:
                with suppress(Exception):
                    await bot.send_message(
                        referrer_id,
                        f"🎉 <b>По вашей ссылке зарегистрировался новый пользователь!</b>\n"
                        f"Вам начислен <b>+1</b> бесплатный запрос на прогнозы. 🔮",
                        parse_mode="HTML"
                    )

        await session.commit()

    if user and user.dob:
        await show_main_menu(message, user)
        return

    first_name_str = message.from_user.first_name or "Друг"
    welcome_text = (
        f"🔮 <b>Добро пожаловать, {first_name_str}, в Astro Bot!</b>\n\n"
        f"Я твой персональный астро-нумерологический помощник.\n\n"
        f"<b>✨ Доступные возможности и модули:</b>\n"
        f"• 🔮 <b>Ежедневные прогнозы</b> — личный расклад и совет дня\n"
        f"• 🔤 <b>Код имени (Буквица)</b> — сакральный разбор имени\n"
        f"• 📊 <b>Синусоидальные биоритмы</b> — физический, эмоциональный, интеллектуальный\n"
        f"• 📐 <b>Квадрат Пифагора</b> — психоматрица личности из 9 ячеек\n"
        f"• 💞 <b>Совместимость пар</b> — нумерология и стихии\n"
        f"• 🌌 <b>Натальная карта</b> — планеты и асцендент по городу рождения\n"
        f"• 🔮 <b>Арканы Судьбы</b> & Кармический долг\n"
        f"• 🌙 <b>Разбор снов & Оракул Подсознания</b>\n\n"
        f"📢 <a href=\"{CHANNEL_INVITE_LINK}\">Присоединяйтесь к нашему Сообществу</a>\n\n"
        + LEGAL_DISCLAIMER + "\n\nСначала выбери свой пол:"
    )
    await message.answer(welcome_text, reply_markup=get_gender_keyboard(), parse_mode="HTML")
    if state:
        await state.set_state(RegStates.waiting_gender)


async def _build_main_menu_payload(user_id: int, fallback_first_name: str, fallback_last_name: str | None = None, fallback_username: str | None = None):
    async with async_session_maker() as session:
        repo = UserRepo(session)
        user = await repo.get_or_create(
            user_id,
            first_name=fallback_first_name,
            last_name=fallback_last_name,
            username=fallback_username,
        )
        summary = await get_profile_summary(session, user_id)
        ds = await get_or_create_daily_settings(session, user_id)
        await session.commit()

    tier = user.effective_tier()
    is_normis = getattr(user, "is_normis_mode", False)
    first_name = summary["full_name"] if summary["full_name"] != "Пользователь" else (fallback_first_name or "Друг")
    zodiac = summary["sun_sign"]

    if summary["is_infinite"]:
        limits_line = "♾️ Безлимит (бессрочно)"
    elif summary["is_max"]:
        days_left = summary["days_left"]
        warn = " ⚠️" if (days_left is not None and days_left <= 3) else ""
        limits_line = f"⏳ Осталось <b>{days_left} дн.</b> (до {summary['expires_at']}){warn}"
    else:
        trials = user.trial_forecasts_left
        if is_tarot_paid_active(ds):
            t_local = to_user_local(ds.tarot_until, summary["timezone"])
            t_str = t_local.strftime("%d.%m.%Y") if t_local else "—"
            limits_line = f"🎁 Триал: {trials} шт. | 🃏 Расклад до {t_str}"
        else:
            limits_line = f"🎁 Триал-расчётов: <b>{trials} шт.</b>"

    text = MAIN_MENU_TEMPLATE.format(
        first_name=first_name,
        zodiac=zodiac,
        tier_status=summary["tier_status"],
        limits_line=limits_line,
    )
    return text, tier, is_normis


async def show_main_menu(message: Message, user=None):
    text, tier, is_normis = await _build_main_menu_payload(
        message.from_user.id,
        message.from_user.first_name or "Друг",
        message.from_user.last_name,
        message.from_user.username,
    )
    await message.answer(
        text,
        reply_markup=get_main_keyboard(tier, message.from_user.id, is_normis=is_normis),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "menu_forecasts")
async def cb_menu_forecasts(callback: CallbackQuery):
    async with async_session_maker() as session:
        repo = UserRepo(session)
        user = await repo.get(callback.from_user.id)
        is_max = bool(user and user.is_max_active())
    with suppress(TelegramBadRequest):
        await callback.message.edit_text(
            "🔮 <b>Раздел «Прогнозы»</b>\n\nВыбери нужный инструмент:",
            reply_markup=get_forecasts_keyboard(is_max=is_max),
            parse_mode="HTML",
        )
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data == "menu_mydata")
async def cb_menu_mydata(callback: CallbackQuery):
    with suppress(TelegramBadRequest):
        await callback.message.edit_text(
            "✨ <b>Раздел «Мои данные»</b>\n\nВыбери нужный инструмент:",
            reply_markup=get_mydata_keyboard(),
            parse_mode="HTML",
        )
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(RegStates.waiting_gender, F.data.startswith("gender_"))
async def reg_gender(callback: CallbackQuery, state: FSMContext):
    gender_map = {"gender_male": "male", "gender_female": "female", "gender_skip": "other"}
    await state.update_data(gender=gender_map[callback.data])
    with suppress(TelegramBadRequest):
        await callback.message.edit_text("✍️ Введи имя (или «Пропустить»):", reply_markup=None)

    await callback.message.answer("✍️ Введи имя:", reply_markup=get_reply_skip())
    await state.set_state(RegStates.waiting_first_name)
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.message(RegStates.waiting_first_name)
async def reg_first_name(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("⚠️ Пожалуйста, введите имя текстом:")
        return
    if message.text == "⏭ Пропустить":
        name = message.from_user.first_name or "Друг"
    else:
        name = message.text.strip()
        if name.isdigit() or len(name) < 2 or not any(c.isalpha() for c in name):
            await message.answer("⚠️ Пожалуйста, введи корректное имя буквами (например, Вадим или Алёна):")
            return

    await state.update_data(first_name=name.capitalize())
    await message.answer("✍️ Введи фамилию (или «Пропустить»):", reply_markup=get_reply_skip())
    await state.set_state(RegStates.waiting_last_name)


@router.message(RegStates.waiting_last_name)
async def reg_last_name(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("⚠️ Пожалуйста, введите фамилию текстом (или нажмите «Пропустить»):", reply_markup=get_reply_skip())
        return
    if message.text == "⏭ Пропустить":
        last = message.from_user.last_name or ""
    else:
        last = message.text.strip()
        if last.isdigit() or not any(c.isalpha() for c in last):
            await message.answer("⚠️ Пожалуйста, введи корректную фамилию буквами (или нажми «Пропустить»):", reply_markup=get_reply_skip())
            return

    await state.update_data(last_name=last.capitalize())
    await message.answer(
        "📅 Введи дату рождения в формате <b>ДД.ММ.ГГГГ</b> (например, 25.10.1990):",
        reply_markup=get_reply_skip(),
        parse_mode="HTML"
    )
    await state.set_state(RegStates.waiting_dob)


@router.message(RegStates.waiting_dob)
async def reg_dob(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("❌ Введите дату рождения текстом в формате <b>ДД.ММ.ГГГГ</b>:", parse_mode="HTML")
        return
    if message.text == "⏭ Пропустить":
        data = await state.get_data()
        await save_user_data(message.from_user.id, data, None)
        await state.clear()
        await message.answer("✅ Профиль сохранён. Вы можете добавить дату рождения позже.", reply_markup=ReplyKeyboardRemove())
        async with async_session_maker() as session:
            repo = UserRepo(session)
            user = await repo.get(message.from_user.id)
            await session.commit()
            await show_main_menu(message, user)
        return

    try:
        parts = message.text.strip().split(".")
        if len(parts) != 3:
            raise ValueError
        day, month, year = map(int, parts)
        dob = date(year, month, day)
        if dob > date.today() or dob.year < 1900:
            raise ValueError
    except Exception:
        await message.answer(
            "❌ Неверный формат. Введи дату рождения в формате <b>ДД.ММ.ГГГГ</b> (например, 25.10.1990):",
            parse_mode="HTML"
        )
        return

    data = await state.get_data()
    first_name = data.get("first_name") or message.from_user.first_name
    last_name = data.get("last_name") or message.from_user.last_name
    gender = data.get("gender") or "other"

    async with async_session_maker() as session:
        repo = UserRepo(session)
        user = await repo.get(message.from_user.id)
        if not user:
            user = await repo.get_or_create(
                message.from_user.id,
                first_name=first_name,
                last_name=last_name,
                gender=gender
            )

        update_data = {
            "first_name": first_name,
            "last_name": last_name,
            "gender": gender,
            "dob": dob,
            "zodiac_sign": get_zodiac_sign(dob.day, dob.month),
        }
        core = calculate_all_core_numbers(dob)
        update_data.update({
            "lucky_number": core["lucky_number"],
            "destiny_arcanum": core["destiny_arcanum"],
            "money_number": core["money_number"],
            "pythagoras_cached": core["pythagoras"],
        })
        await repo.update(message.from_user.id, **update_data)
        await session.commit()

        user = await repo.get(message.from_user.id)

    await state.clear()
    await message.answer(
        f"✅ Готово, <b>{user.first_name}</b>! Твой знак: <b>{get_zodiac_name_ru(user.zodiac_sign)}</b>\n"
        f"Число жизни: <b>{user.lucky_number}</b>",
        reply_markup=ReplyKeyboardRemove(),
        parse_mode="HTML"
    )
    await show_main_menu(message, user)


async def save_user_data(user_id: int, data: dict, dob: date | None):
    async with async_session_maker() as session:
        repo = UserRepo(session)
        update_data = {
            "gender": data.get("gender"),
            "first_name": data.get("first_name"),
            "last_name": data.get("last_name"),
        }
        if dob:
            update_data["dob"] = dob
            update_data["zodiac_sign"] = get_zodiac_sign(dob.day, dob.month)
            core = calculate_all_core_numbers(dob)
            update_data.update({
                "lucky_number": core["lucky_number"],
                "destiny_arcanum": core["destiny_arcanum"],
                "money_number": core["money_number"],
                "pythagoras_cached": core["pythagoras"],
            })
        await repo.update(user_id, **update_data)
        if dob:
            await repo.record_dob_change(user_id, dob)
        await session.commit()


@router.callback_query(F.data == "change_dob")
async def cb_change_dob(callback: CallbackQuery, state: FSMContext):
    """Schedules a DOB change with Anti-Sharing cooldown checks."""
    async with async_session_maker() as session:
        repo = UserRepo(session)
        can_change, warn_msg = await repo.can_change_dob(callback.from_user.id)
        if not can_change:
            with suppress(TelegramBadRequest):
                await callback.message.edit_text(warn_msg, reply_markup=get_back_to_menu_ikb(), parse_mode="HTML")
            with suppress(TelegramBadRequest):
                await callback.answer()
            return

    with suppress(TelegramBadRequest):
        await callback.message.edit_text(
            "📅 <b>Смена даты рождения</b>\n\n"
            "Введи новую дату рождения в формате <b>ДД.ММ.ГГГГ</b> (например, 15.05.1995):\n\n"
            "<i>Примечание: изменение даты рождения пересчитает зодиак, Квадрат Пифагора и биоритмы.</i>",
            reply_markup=get_back_to_menu_ikb(),
            parse_mode="HTML"
        )
    await state.set_state(RegStates.waiting_dob)
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data.in_({"cb_main_menu", "main_menu", "back_to_main", "back_main"}))
async def cb_back_main(callback: CallbackQuery, state: FSMContext):
    if state:
        await state.clear()
    text, tier, is_normis = await _build_main_menu_payload(
        callback.from_user.id,
        callback.from_user.first_name or "Друг",
        callback.from_user.last_name,
        callback.from_user.username,
    )
    with suppress(TelegramBadRequest):
        await callback.message.edit_text(
            text,
            reply_markup=get_main_keyboard(tier, callback.from_user.id, is_normis=is_normis),
            parse_mode="HTML",
        )
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data == "referral_info")
async def cb_referral_info(callback: CallbackQuery, bot: Bot):
    bot_info = await bot.get_me()
    ref_link = f"https://t.me/{bot_info.username}?start=ref_{callback.from_user.id}"
    async with async_session_maker() as session:
        repo = UserRepo(session)
        user = await repo.get(callback.from_user.id)
        uses = user.trial_forecasts_left if user else 0

    text = (
        "👥 <b>Реферальная программа</b>\n\n"
        "Делись своей индивидуальной ссылкой и получай бонусные запросы!\n\n"
        "🎁 <b>Награды:</b>\n"
        "• <b>+1 триал-расчет</b> — за каждого друга, зарегистрировавшегося в боте.\n"
        "• <b>+5 триал-расчетов</b> — когда друг активирует промокод или подписку MAX.\n\n"
        f"🔗 <b>Твоя реферальная ссылка:</b>\n<code>{ref_link}</code>\n\n"
        f"🔮 Доступный баланс триал-расчетов: <b>{uses}</b>"
    )
    with suppress(TelegramBadRequest):
        await callback.message.edit_text(text, reply_markup=get_back_to_menu_ikb(), parse_mode="HTML")
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data == "show_shop")
async def cb_show_shop(callback: CallbackQuery):
    text = (
        "⭐ <b>Тарифные возможности и подписки</b>\n\n"
        "🆓 <b>Базовый тариф:</b>\n"
        "• Базовый прогноз дня, биоритмы, матрица 3x3 и одиночная карта Таро\n"
        "• Реферальная система с бонусами\n\n"
        "💎 <b>Подписка MAX (VIP):</b>\n"
        "• Полный БЕЗЛИМИТ на все ежедневные прогнозы и биоритмы\n"
        "• Квадрат Пифагора (Психоматрица) без списания попыток\n"
        "• Анализ Совместимости пар\n"
        "• Натальная карта (kerykeion) с гео-координатами\n"
        "• Арканы Таро & Кармический долг\n"
        "• Разбор снов & Оракул подсознания\n"
        "• Персональная авто-рассылка 4 раза в неделю\n\n"
        f"📢 <a href=\"{CHANNEL_INVITE_LINK}\">Присоединяйтесь к нашему Сообществу</a>\n\n"
        "Для активации доступа введите ваучер в разделе <b>🎟️ Промокод</b>."
    )
    with suppress(TelegramBadRequest):
        await callback.message.edit_text(text, reply_markup=get_shop_keyboard(), parse_mode="HTML")
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data == "change_zodiac")
async def cb_change_zodiac(callback: CallbackQuery):
    with suppress(TelegramBadRequest):
        await callback.message.edit_text("Выбери новый знак зодиака:", reply_markup=get_zodiac_keyboard())
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data.startswith("set_zodiac_"))
async def cb_set_zodiac(callback: CallbackQuery):
    sign = callback.data.replace("set_zodiac_", "")
    async with async_session_maker() as session:
        repo = UserRepo(session)
        await repo.update(callback.from_user.id, zodiac_sign=sign)
        await session.commit()
    with suppress(TelegramBadRequest):
        await callback.message.edit_text(
            f"✅ Знак изменён на <b>{get_zodiac_name_ru(sign)}</b>",
            reply_markup=get_back_to_menu_ikb(),
            parse_mode="HTML"
        )
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data == "about")
async def cb_about(callback: CallbackQuery):
    async with async_session_maker() as session:
        repo = UserRepo(session)
        user = await repo.get(callback.from_user.id)
        is_max = user.is_max_active() if user else False
        tier_name = "💎 MAX (VIP)" if is_max else "🆓 Обычный"
        zodiac = get_zodiac_name_ru(user.zodiac_sign) if (user and user.zodiac_sign) else "Не указан"
        dob_str = user.dob.strftime("%d.%m.%Y") if (user and user.dob) else "Не указана"
        is_admin = callback.from_user.id in ADMIN_IDS
        is_normis = getattr(user, "is_normis_mode", False) if user else False
        first_name = user.first_name if (user and user.first_name) else callback.from_user.first_name or "Не указано"
        last_name = f" {user.last_name}" if (user and user.last_name) else ""
        full_name = f"{first_name}{last_name}".strip()

    admin_status = ""
    if is_admin:
        normis_str = "ВКЛ (Админ-панель скрыта)" if is_normis else "ВЫКЛ (Панель видима)"
        admin_status = f"\n👑 Режим Администратора: {normis_str}\n"

    with suppress(TelegramBadRequest):
        await callback.message.edit_text(
            f"ℹ️ <b>О боте</b>\n\n"
            f"👤 Пользователь: <b>{full_name}</b>\n"
            f"🆔 Ваш ID: <code>{callback.from_user.id}</code>\n"
            f"💳 Тариф: <b>{tier_name}</b>\n"
            f"♎ Знак зодиака: <b>{zodiac}</b>\n"
            f"📅 Дата рождения: <b>{dob_str}</b>\n\n"
            f"🔗 <a href=\"{CHANNEL_INVITE_LINK}\">Наш канал</a>\n\n"
            + LEGAL_DISCLAIMER,
            reply_markup=get_back_to_menu_ikb(),
            parse_mode="HTML"
        )
    with suppress(TelegramBadRequest):
        await callback.answer()
