# -*- coding: utf-8 -*-
"""
handlers/profile.py — V6.0
Натальная карта (kerykeion) + Команда /profile и Reply кнопка "👤 Мой профиль"
"""
import asyncio
from contextlib import suppress
from aiogram import Router, F, Bot
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramBadRequest

from app.config import (
    TIER_MAX, PRICE_MAX_SUB_STARS, PRICE_NATAL_STARS, ADMIN_IDS, CHANNEL_INVITE_LINK
)
from app.models import UserRepo, async_session_maker
from app.keyboards import get_back_keyboard, get_main_reply_keyboard, get_back_to_menu_ikb
from app.states.registration import NatalChartStates
from app.services.math import calculate_natal_chart, get_zodiac_name_ru
from app.services.access import check_feature_access, build_paywall_block, has_active_subscription, DIVIDER
from app.services.renderers import render_natal_dashboard
from app.content.common import LEGAL_DISCLAIMER

router = Router()


@router.message(Command("profile"))
@router.message(F.text == "👤 Мой профиль")
async def cmd_profile(message: Message, bot: Bot):
    async with async_session_maker() as session:
        repo = UserRepo(session)
        user = await repo.get(message.from_user.id)
        if not user:
            user = await repo.get_or_create(
                message.from_user.id,
                first_name=message.from_user.first_name,
                last_name=message.from_user.last_name
            )

        is_max = has_active_subscription(user)
        if is_max:
            exp = user.max_expires_at or user.sub_expires_at
            exp_str = f"до {exp.strftime('%d.%m.%Y')}" if (exp and exp.year < 2100) else "Навсегда"
            sub_status = f"👑 MAX (активна {exp_str})"
        else:
            sub_status = "🆓 Базовый"

        zodiac = get_zodiac_name_ru(user.zodiac_sign) if user.zodiac_sign else "Не указан"
        dob_str = user.dob.strftime("%d.%m.%Y") if user.dob else "Не указана"
        btime_str = user.birth_time or "Не указано"
        bcity_str = user.birth_city or "Не указан"

        first_name = user.first_name or message.from_user.first_name or "Не указано"
        last_name = f" {user.last_name}" if user.last_name else ""
        full_name = f"{first_name}{last_name}".strip()
        uname = f" (@{message.from_user.username})" if message.from_user.username else ""

        natal_line = ""
        if user.natal_sun or user.natal_moon or user.natal_asc:
            natal_line = (
                f"\n🌌 <b>Натальное ядро:</b>\n"
                f"☀️ {user.natal_sun or '—'} • 🌙 {user.natal_moon or '—'} • ⬆️ {user.natal_asc or '—'}\n"
            )

        is_admin = message.from_user.id in ADMIN_IDS
        is_normis = getattr(user, "is_normis_mode", False)

    kb_rows = []
    if not is_max:
        kb_rows.append([InlineKeyboardButton(text="👑 Оформить подписку MAX", callback_data="sub_screen:profile")])
    kb_rows.extend([
        [InlineKeyboardButton(text="📅 Редактировать дату рождения", callback_data="change_dob")],
        [InlineKeyboardButton(text="🔗 Реферальная ссылка", callback_data="referral_info")],
        [InlineKeyboardButton(text="⚙️ Авторассылка", callback_data="notify_settings")],
        [InlineKeyboardButton(text="🎟️ Ввести промокод", callback_data="enter_promo")],
    ])

    admin_status = ""
    if is_admin:
        normis_str = "ВКЛ (Панель скрыта)" if is_normis else "ВЫКЛ (Панель видима)"
        admin_status = f"\n👑 Режим Администратора: {normis_str}\n"
        if not is_normis:
            kb_rows.insert(0, [InlineKeyboardButton(text="⚙️ Админ-панель (/admin)", callback_data="admin_panel")])
        kb_rows.append([InlineKeyboardButton(text="👁️ Переключить Нормис-мод", callback_data="admin_toggle_normis")])

    kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)

    text = (
        f"👤 <b>Профиль: {full_name}{uname}</b>\n"
        f"{DIVIDER}\n"
        f"📅 <b>Дата рождения:</b> {dob_str}\n"
        f"🕒 <b>Время и город:</b> {btime_str} • {bcity_str}\n"
        f"♎ <b>Знак зодиака:</b> {zodiac}"
        f"{natal_line}\n"
        f"💳 <b>Подписка:</b> {sub_status}\n"
        f"{admin_status}"
        f"{DIVIDER}\n"
        + LEGAL_DISCLAIMER
    )
    await message.answer(text, reply_markup=kb, parse_mode="HTML")


@router.message(F.text == "💎 Подписка MAX")
async def cmd_buy_max_reply(message: Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"💎 Оформить MAX за {PRICE_MAX_SUB_STARS} ⭐️ Stars", callback_data="buy_max")],
        [InlineKeyboardButton(text="📢 Наше Сообщество", url=CHANNEL_INVITE_LINK)],
        [InlineKeyboardButton(text="🎟️ Ввести промокод", callback_data="enter_promo")]
    ])
    text = (
        f"💎 <b>Подписка MAX (VIP) на 30 дней</b>\n\n"
        f"<b>В подписку входит:</b>\n"
        f"• Полный безлимит на все ежедневные прогнозы и биоритмы\n"
        f"• Квадрат Пифагора (Психоматрица)\n"
        f"• Анализ Совместимости пар\n"
        f"• Натальная карта kerykeion с гео-координатами\n"
        f"• Арканы Таро & Кармический долг\n"
        f"• Разбор снов & Оракул подсознания\n"
        f"• Персональные Астро-пуши 3 раза в неделю (Пн, Ср, Пт)\n\n"
        f"Стоимость: <b>{PRICE_MAX_SUB_STARS} ⭐️ Telegram Stars</b> на 30 дней."
    )
    await message.answer(text, reply_markup=kb, parse_mode="HTML")


# ===== NATAL CHART =====
@router.message(F.text == "🌌 Натальная карта")
@router.callback_query(F.data == "natal_chart")
async def cb_natal_chart_start(event: Message | CallbackQuery, state: FSMContext, bot: Bot):
    user_id = event.from_user.id
    async with async_session_maker() as session:
        repo = UserRepo(session)
        user = await repo.get(user_id)
        if not user or not user.dob:
            msg = "⚠️ Укажите дату рождения в профиле через /start!"
            if isinstance(event, Message):
                await event.answer(msg)
            else:
                with suppress(TelegramBadRequest):
                    await event.answer(msg, show_alert=True)
            return

    prompt_text = (
        "🌌 <b>Натальная карта (kerykeion)</b>\n\n"
        "Для точного расчёта положения планет мне нужны:\n"
        "1️⃣ Время рождения (в формате ЧЧ:ММ)\n"
        "2️⃣ Город рождения (на английском: Moscow, Berlin, Paris)\n\n"
        "Введи <b>время рождения</b> (например, <code>14:30</code> или 12:00 если не знаешь):"
    )

    if isinstance(event, Message):
        await event.answer(prompt_text, parse_mode="HTML")
    else:
        with suppress(TelegramBadRequest):
            await event.message.edit_text(prompt_text, reply_markup=get_back_keyboard(), parse_mode="HTML")
        with suppress(TelegramBadRequest):
            await event.answer()

    await state.set_state(NatalChartStates.waiting_birth_time)


@router.message(NatalChartStates.waiting_birth_time)
async def natal_process_time(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("❌ Введите время текстом в формате <b>ЧЧ:ММ</b>:", parse_mode="HTML")
        return
    text = message.text.strip()
    try:
        h, m = map(int, text.split(":"))
        if not (0 <= h <= 23 and 0 <= m <= 59):
            raise ValueError
        birth_time = f"{h:02d}:{m:02d}"
    except Exception:
        await message.answer(
            "❌ Неверный формат. Введи время как <b>ЧЧ:ММ</b>\nНапример: <code>08:15</code> или <code>23:45</code>",
            parse_mode="HTML"
        )
        return

    await state.update_data(birth_time=birth_time)
    await message.answer(
        "✅ Время сохранено: <b>{}</b>\n\n"
        "Теперь введи <b>город рождения</b> на английском:\n"
        "<code>Moscow</code>, <code>Berlin</code>, <code>Paris</code>, <code>New York</code> и т.д.".format(birth_time),
        parse_mode="HTML",
        reply_markup=get_back_keyboard()
    )
    await state.set_state(NatalChartStates.waiting_birth_city)


@router.message(NatalChartStates.waiting_birth_city)
async def natal_process_city(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("❌ Введите название города текстом (например, <code>Moscow</code>):", parse_mode="HTML")
        return
    city = message.text.strip()
    if len(city) < 2:
        await message.answer("❌ Слишком короткое название. Введи город на английском, например: <code>Moscow</code>", parse_mode="HTML")
        return

    data = await state.get_data()
    birth_time = data.get("birth_time", "12:00")

    async with async_session_maker() as session:
        repo = UserRepo(session)
        user = await repo.get(message.from_user.id)
        if not user or not user.dob:
            await message.answer("❌ Не найдена дата рождения. Пройди /start")
            await state.clear()
            return
        dob = user.dob

    wait_msg = await message.answer("🌌 Строю натальную карту через <code>kerykeion</code>…\n⏳ ~2-3 сек", parse_mode="HTML")

    try:
        natal = await asyncio.to_thread(calculate_natal_chart, dob, birth_time, city)
        async with async_session_maker() as session:
            repo = UserRepo(session)
            user = await repo.update(
                message.from_user.id,
                birth_time=birth_time,
                birth_city=city,
                natal_sun=natal["sun"]["name_ru"],
                natal_moon=natal["moon"]["name_ru"],
                natal_asc=natal["ascendant"]["name_ru"],
            )
            await session.commit()
        extended = check_feature_access(user, "natal")
        text = render_natal_dashboard(natal, extended=extended)
        with suppress(Exception):
            await wait_msg.delete()
        if not extended:
            pw_text, pw_kb = build_paywall_block("natal")
            text += pw_text
            if len(text) > 4000:
                text = text[:3990] + "\n…"
            await message.answer(text, parse_mode="HTML", reply_markup=pw_kb)
        else:
            if len(text) > 4000:
                text = text[:3990] + "\n…"
            await message.answer(text, parse_mode="HTML", reply_markup=get_back_to_menu_ikb())
    except Exception as e:
        with suppress(Exception):
            await wait_msg.delete()
        await message.answer(
            f"❌ <b>Ошибка расчёта</b>\n<code>{e}</code>\n\n"
            "Попробуй ввести город на английском (Moscow, Berlin)",
            parse_mode="HTML",
            reply_markup=get_back_keyboard()
        )
        return

    await state.clear()
