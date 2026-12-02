from contextlib import suppress
from aiogram import Router, F
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramBadRequest

from app.config import DEFAULT_TIMEZONE, DAILY_DEFAULT_TIME
from app.models import UserRepo, async_session_maker
from app.keyboards import get_back_keyboard, get_back_to_menu_ikb
from app.states import NotifyStates, TimezoneStates
from app.services.subscriptions import (
    set_notify_expiry,
    get_or_create_user_profile,
    get_latest_subscription,
    to_user_local,
)
from app.services.daily_service import (
    get_or_create_daily_settings,
    generate_daily_tarot_block,
    is_tarot_paid_active,
)
from app.models import now_utc_naive
from app.content.texts import (
    EXPIRY_DISABLED_CONFIRM,
    TAROT_DAILY_BUY_BTN,
    TAROT_DAILY_BTN_MORE,
    TAROT_DAILY_BTN_PAUSE,
    TAROT_DAILY_BTN_TIME,
)

router = Router()

POPULAR_TIMEZONES = [
    ("Москва (UTC+3)", "Europe/Moscow"),
    ("Калининград (UTC+2)", "Europe/Kaliningrad"),
    ("Екатеринбург (UTC+5)", "Asia/Yekaterinburg"),
    ("Новосибирск (UTC+7)", "Asia/Novosibirsk"),
    ("Владивосток (UTC+10)", "Asia/Vladivostok"),
    ("Алматы (UTC+5)", "Asia/Almaty"),
]


def _build_settings_keyboard(ds, is_max: bool, notify_expiry: bool) -> InlineKeyboardMarkup:
    toggle_text = "🔕 Поставить на паузу" if ds.enabled else "🔔 Включить рассылку"
    filter_text = "🔎 Знак: Только мой" if ds.filter == "my_sign" else "🔎 Знак: Все знаки"
    exp_text = "⏳ Пуши истечения: ВКЛ" if notify_expiry else "⏳ Пуши истечения: ВЫКЛ"

    rows = [
        [InlineKeyboardButton(text=toggle_text, callback_data="daily_toggle")],
        [
            InlineKeyboardButton(text="09:00", callback_data="set_notify_09:00"),
            InlineKeyboardButton(text="12:00", callback_data="set_notify_12:00"),
            InlineKeyboardButton(text="18:00", callback_data="set_notify_18:00"),
            InlineKeyboardButton(text="✏️ Своё", callback_data="daily_custom_time"),
        ],
        [InlineKeyboardButton(text=f"🌍 Часовой пояс: {ds.tz}", callback_data="tz_menu")],
    ]
    if is_max:
        rows.append([InlineKeyboardButton(text=filter_text, callback_data="daily_filter_toggle")])
    else:
        rows.append([InlineKeyboardButton(text=TAROT_DAILY_BUY_BTN, callback_data="daily_tarot_screen")])
    rows.append([InlineKeyboardButton(text=exp_text, callback_data="toggle_expiry_notify")])
    rows.append([InlineKeyboardButton(text="🏠 Главное меню", callback_data="cb_main_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def _render_settings_screen(session, user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    repo = UserRepo(session)
    user = await repo.get(user_id)
    is_max = bool(user and user.is_max_active())
    prof = await get_or_create_user_profile(session, user_id)
    ds = await get_or_create_daily_settings(session, user_id)
    ds.tz = prof.timezone or DEFAULT_TIMEZONE
    sub = await get_latest_subscription(session, user_id)
    notify_exp = bool(sub.notify_expiry) if sub else True

    status = "🔔 Включена" if ds.enabled else "⏸️ На паузе"
    tarot_paid = is_tarot_paid_active(ds)
    if is_max:
        plan_line = "👑 MAX: Ежедневный гороскоп + расклад Таро включены"
    elif tarot_paid:
        until_local = to_user_local(ds.tarot_until, ds.tz)
        u_str = until_local.strftime("%d.%m.%Y") if until_local else "—"
        plan_line = f"🃏 Ежедневный расклад активен до <b>{u_str}</b> (время: {ds.tarot_time_local})"
    else:
        plan_line = "🆓 Нет активной подписки на рассылку"

    text = (
        f"🔔 <b>Настройки уведомлений</b>\n\n"
        f"• <b>Статус:</b> {status}\n"
        f"• <b>Время доставки:</b> {ds.time_local or DAILY_DEFAULT_TIME}\n"
        f"• <b>Таймзона:</b> <code>{ds.tz}</code>\n"
        f"• <b>План:</b> {plan_line}"
    )
    return text, _build_settings_keyboard(ds, is_max, notify_exp)


@router.callback_query(F.data == "notify_settings")
async def cb_notify_settings(callback: CallbackQuery):
    async with async_session_maker() as session:
        text, kb = await _render_settings_screen(session, callback.from_user.id)
        await session.commit()
    with suppress(TelegramBadRequest):
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data == "daily_toggle")
async def cb_daily_toggle(callback: CallbackQuery):
    async with async_session_maker() as session:
        ds = await get_or_create_daily_settings(session, callback.from_user.id)
        ds.enabled = not ds.enabled
        text, kb = await _render_settings_screen(session, callback.from_user.id)
        await session.commit()
    with suppress(TelegramBadRequest):
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data == "daily_filter_toggle")
async def cb_daily_filter_toggle(callback: CallbackQuery):
    async with async_session_maker() as session:
        ds = await get_or_create_daily_settings(session, callback.from_user.id)
        ds.filter = "all" if ds.filter == "my_sign" else "my_sign"
        text, kb = await _render_settings_screen(session, callback.from_user.id)
        await session.commit()
    with suppress(TelegramBadRequest):
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data == "toggle_expiry_notify")
async def cb_toggle_expiry_notify(callback: CallbackQuery):
    async with async_session_maker() as session:
        sub = await get_latest_subscription(session, callback.from_user.id)
        if sub:
            sub.notify_expiry = not sub.notify_expiry
        text, kb = await _render_settings_screen(session, callback.from_user.id)
        await session.commit()
    with suppress(TelegramBadRequest):
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data == "disable_expiry_notify")
async def cb_disable_expiry_notify(callback: CallbackQuery):
    async with async_session_maker() as session:
        await set_notify_expiry(session, callback.from_user.id, False)
        await session.commit()
    with suppress(TelegramBadRequest):
        await callback.message.edit_text(EXPIRY_DISABLED_CONFIRM, reply_markup=get_back_keyboard(), parse_mode="HTML")
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data.startswith("set_notify_"))
async def cb_set_notify(callback: CallbackQuery):
    action = callback.data.replace("set_notify_", "")
    user_id = callback.from_user.id

    async with async_session_maker() as session:
        repo = UserRepo(session)
        ds = await get_or_create_daily_settings(session, user_id)
        if action == "off":
            ds.enabled = False
            await repo.update(user_id, notifications_enabled=False)
        elif ":" in action and len(action) == 5:
            ds.time_local = action
            ds.tarot_time_local = action
            ds.enabled = True
            await repo.update(user_id, notification_time=action, notifications_enabled=True)
        text, kb = await _render_settings_screen(session, user_id)
        await session.commit()

    with suppress(TelegramBadRequest):
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    with suppress(TelegramBadRequest):
        await callback.answer("✅ Сохранено")


@router.callback_query(F.data.in_({"daily_custom_time", "daily_time", "tarot_time"}))
async def cb_daily_custom_time(callback: CallbackQuery, state: FSMContext):
    with suppress(TelegramBadRequest):
        await callback.message.edit_text(
            "🕒 Введи удобное время рассылки в формате <b>ЧЧ:ММ</b> (например, <code>09:30</code>):",
            reply_markup=get_back_to_menu_ikb("notify_settings"),
            parse_mode="HTML",
        )
    await state.set_state(NotifyStates.waiting_custom_time)
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.message(NotifyStates.waiting_custom_time)
async def process_custom_time(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("❌ Введите время текстом в формате <b>ЧЧ:ММ</b>:", parse_mode="HTML")
        return
    time_text = message.text.strip()
    try:
        hour, minute = map(int, time_text.split(":"))
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError
        time_str = f"{hour:02d}:{minute:02d}"
    except Exception:
        await message.answer(
            "❌ Неверный формат. Введи как <b>ЧЧ:ММ</b> (например, <code>09:30</code>):",
            parse_mode="HTML",
            reply_markup=get_back_keyboard("notify_settings"),
        )
        return

    async with async_session_maker() as session:
        repo = UserRepo(session)
        ds = await get_or_create_daily_settings(session, message.from_user.id)
        ds.time_local = time_str
        ds.tarot_time_local = time_str
        ds.enabled = True
        await repo.update(message.from_user.id, notification_time=time_str, notifications_enabled=True)
        text, kb = await _render_settings_screen(session, message.from_user.id)
        await session.commit()

    await state.clear()
    await message.answer(f"✅ Время рассылки обновлено: <b>{time_str}</b>\n\n{text}", reply_markup=kb, parse_mode="HTML")


@router.callback_query(F.data == "tz_menu")
async def cb_tz_menu(callback: CallbackQuery):
    rows = [[InlineKeyboardButton(text=label, callback_data=f"set_tz:{tz}")] for label, tz in POPULAR_TIMEZONES]
    rows.append([InlineKeyboardButton(text="✏️ Ввести IANA вручную", callback_data="tz_custom")])
    rows.append([InlineKeyboardButton(text="« Назад", callback_data="notify_settings")])
    with suppress(TelegramBadRequest):
        await callback.message.edit_text(
            "🌍 <b>Выбор часового пояса (IANA)</b>\n\nВыбери город или введи IANA-зону (например, <code>Europe/Moscow</code>):",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
            parse_mode="HTML",
        )
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data.startswith("set_tz:"))
async def cb_set_tz(callback: CallbackQuery):
    tz_val = callback.data.split(":", 1)[1]
    async with async_session_maker() as session:
        prof = await get_or_create_user_profile(session, callback.from_user.id)
        prof.timezone = tz_val
        ds = await get_or_create_daily_settings(session, callback.from_user.id)
        ds.tz = tz_val
        text, kb = await _render_settings_screen(session, callback.from_user.id)
        await session.commit()
    with suppress(TelegramBadRequest):
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    with suppress(TelegramBadRequest):
        await callback.answer(f"🌍 Таймзона: {tz_val}")


@router.callback_query(F.data == "tz_custom")
async def cb_tz_custom(callback: CallbackQuery, state: FSMContext):
    with suppress(TelegramBadRequest):
        await callback.message.edit_text(
            "🌍 Введи IANA часовой пояс (например: <code>Europe/Moscow</code>, <code>Asia/Yekaterinburg</code>):",
            reply_markup=get_back_to_menu_ikb("notify_settings"),
            parse_mode="HTML",
        )
    await state.set_state(TimezoneStates.waiting_custom_tz)
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.message(TimezoneStates.waiting_custom_tz)
async def process_custom_tz(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("❌ Введи название таймзоны текстом:")
        return
    tz_input = message.text.strip()
    valid = False
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo(tz_input)
        valid = True
    except Exception:
        try:
            import pytz
            pytz.timezone(tz_input)
            valid = True
        except Exception:
            valid = False

    if not valid:
        await message.answer("❌ Неизвестный IANA-пояс. Пример: <code>Europe/Moscow</code>", parse_mode="HTML")
        return

    async with async_session_maker() as session:
        prof = await get_or_create_user_profile(session, message.from_user.id)
        prof.timezone = tz_input
        ds = await get_or_create_daily_settings(session, message.from_user.id)
        ds.tz = tz_input
        text, kb = await _render_settings_screen(session, message.from_user.id)
        await session.commit()

    await state.clear()
    await message.answer(f"✅ Таймзона установлена: <code>{tz_input}</code>\n\n{text}", reply_markup=kb, parse_mode="HTML")


# ===== BUTTONS INSIDE DAILY MESSAGES =====
@router.callback_query(F.data == "daily_pause")
async def cb_daily_pause(callback: CallbackQuery):
    async with async_session_maker() as session:
        ds = await get_or_create_daily_settings(session, callback.from_user.id)
        ds.enabled = False
        await session.commit()
    with suppress(TelegramBadRequest):
        await callback.answer("🔕 Ежедневная рассылка поставлена на паузу", show_alert=True)


@router.callback_query(F.data == "tarot_pause")
async def cb_tarot_pause(callback: CallbackQuery):
    async with async_session_maker() as session:
        ds = await get_or_create_daily_settings(session, callback.from_user.id)
        ds.tarot_enabled = False
        await session.commit()
    with suppress(TelegramBadRequest):
        await callback.answer("⏸️ Ежедневный расклад поставлен на паузу", show_alert=True)


@router.callback_query(F.data == "tarot_more")
async def cb_tarot_more(callback: CallbackQuery):
    user_id = callback.from_user.id
    async with async_session_maker() as session:
        prof = await get_or_create_user_profile(session, user_id)
        ds = await get_or_create_daily_settings(session, user_id)
        ds.tarot_draw_count = (ds.tarot_draw_count or 0) + 1
        local_date = to_user_local(now_utc_naive(), prof.timezone).date()
        text = generate_daily_tarot_block(user_id, local_date, ds.tarot_draw_count)
        await session.commit()

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=TAROT_DAILY_BTN_MORE, callback_data="tarot_more"),
            InlineKeyboardButton(text=TAROT_DAILY_BTN_PAUSE, callback_data="tarot_pause"),
            InlineKeyboardButton(text=TAROT_DAILY_BTN_TIME, callback_data="tarot_time"),
        ]
    ])
    await callback.message.answer(text, reply_markup=kb, parse_mode="HTML")
    with suppress(TelegramBadRequest):
        await callback.answer()
