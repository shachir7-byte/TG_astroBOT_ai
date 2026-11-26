import asyncio
from contextlib import suppress
from aiogram import Router, F, Bot
from aiogram.filters import Command, CommandObject
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter

from app.config import ADMIN_IDS
from app.models import async_session_maker, UserRepo
from app.keyboards import get_back_keyboard, get_admin_keyboard, get_admin_tier_keyboard
from app.states import AdminPromoStates, AdminBroadcastStates, AdminResetUserStates

router = Router()


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


@router.message(Command("admin"))
@router.message(Command("stats"))
@router.message(Command("normis"))
@router.callback_query(F.data == "admin_panel")
async def cmd_admin_stats(event: Message | CallbackQuery, state: FSMContext):
    user_id = event.from_user.id
    if not is_admin(user_id):
        if isinstance(event, Message):
            await event.answer("❌ Доступ запрещен. Панель доступна только администраторам.")
        else:
            with suppress(TelegramBadRequest):
                await event.answer("❌ Доступ запрещен", show_alert=True)
        return

    if state:
        await state.clear()

    async with async_session_maker() as session:
        repo = UserRepo(session)
        user = await repo.get(user_id)
        stats = await repo.get_admin_stats()
        is_normis = getattr(user, "is_normis_mode", False) if user else False

    normis_status = "ВКЛ (Админ-кнопки скрыты из главного меню)" if is_normis else "ВЫКЛ (Отображается обычная панель)"

    text = (
        "📊 <b>АДМИН-ПАНЕЛЬ И АНАЛИТИКА (astro_bot v5.1)</b>\n"
        "───────────────────────────────\n\n"
        f"🎭 <b>Нормис-режим (для тестов):</b> {normis_status}\n\n"
        f"👥 <b>Всего пользователей:</b> {stats['total_users']}\n"
        f"⚡ <b>DAU (24ч):</b> {stats['dau']}\n"
        f"📈 <b>WAU (7 дней):</b> {stats['wau']}\n"
        f"🗓️ <b>MAU (30 дней):</b> {stats['mau']}\n\n"
        f"🔗 <b>Приглашено по рефералке:</b> {stats['total_referrals']}\n"
        f"🎟️ <b>Активаций Мастер-кода:</b> {stats['master_promo_uses']} / 3\n"
        "───────────────────────────────"
    )

    if isinstance(event, Message):
        await event.answer(text, reply_markup=get_admin_keyboard(is_normis), parse_mode="HTML")
    else:
        with suppress(TelegramBadRequest):
            await event.message.edit_text(text, reply_markup=get_admin_keyboard(is_normis), parse_mode="HTML")
        with suppress(TelegramBadRequest):
            await event.answer()


@router.callback_query(F.data.in_({"admin_toggle_normis", "toggle_normis_mode"}))
async def cb_admin_toggle_normis(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        with suppress(TelegramBadRequest):
            await callback.answer("❌ Нет доступа", show_alert=True)
        return

    async with async_session_maker() as session:
        repo = UserRepo(session)
        new_status = await repo.toggle_normis_mode(callback.from_user.id)
        await session.commit()

    status_str = "ВКЛ (Админ-панель скрыта)" if new_status else "ВЫКЛ (Панель видима)"
    with suppress(TelegramBadRequest):
        await callback.answer(f"Нормис-мод: {status_str}", show_alert=True)

    with suppress(TelegramBadRequest):
        await callback.message.edit_reply_markup(reply_markup=get_admin_keyboard(new_status))


# ===== ADMIN USER LIST WITH PAGINATION & CARDS (Task 4) =====
@router.callback_query(F.data.startswith("admin_user_list_p"))
async def cb_admin_user_list(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        with suppress(TelegramBadRequest):
            await callback.answer("❌ Нет доступа", show_alert=True)
        return

    page_str = callback.data.replace("admin_user_list_p", "")
    page = int(page_str) if page_str.isdigit() else 0

    async with async_session_maker() as session:
        repo = UserRepo(session)
        users, total_users, total_pages = await repo.get_admin_users_page(page=page, page_size=6)

    if not users:
        text = "👥 <b>Список пользователей пуст.</b>"
        kb = get_back_keyboard("admin_panel")
    else:
        lines = [f"👥 <b>База пользователей (Стр. {page + 1}/{total_pages} | Всего: {total_users}):</b>\n"]
        rows = []
        for u in users:
            tier_label = ["Free", "Medium", "Max"][u.effective_tier()]
            name = u.first_name or f"User {u.user_id}"
            username_str = f" (@{u.username})" if u.username else ""
            lines.append(f"• <b>{name}</b>{username_str} [<code>{u.user_id}</code>] — {tier_label}")
            rows.append([InlineKeyboardButton(text=f"👤 {name} ({tier_label})", callback_data=f"admin_card_{u.user_id}")])

        # Pagination controls
        nav_row = []
        if page > 0:
            nav_row.append(InlineKeyboardButton(text="« Пред.", callback_data=f"admin_user_list_p{page - 1}"))
        nav_row.append(InlineKeyboardButton(text=f"Стр. {page + 1}/{total_pages}", callback_data="ignore"))
        if page < total_pages - 1:
            nav_row.append(InlineKeyboardButton(text="След. »", callback_data=f"admin_user_list_p{page + 1}"))

        rows.append(nav_row)
        rows.append([InlineKeyboardButton(text="« Назад в Админку", callback_data="admin_panel")])
        kb = InlineKeyboardMarkup(inline_keyboard=rows)
        text = "\n".join(lines)

    with suppress(TelegramBadRequest):
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data.startswith("admin_card_"))
async def cb_admin_user_card(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        with suppress(TelegramBadRequest):
            await callback.answer("❌ Нет доступа", show_alert=True)
        return

    target_id_str = callback.data.replace("admin_card_", "")
    target_id = int(target_id_str) if target_id_str.isdigit() else 0

    async with async_session_maker() as session:
        repo = UserRepo(session)
        details = await repo.get_admin_user_card_details(target_id)

    if not details:
        with suppress(TelegramBadRequest):
            await callback.answer("❌ Пользователь не найден", show_alert=True)
        return

    u = details["user"]
    first_name = u.first_name or "Не указано"
    last_name = f" {u.last_name}" if u.last_name else ""
    username_str = f"@{u.username}" if u.username else "Отсутствует"

    card_text = (
        f"👤 <b>Детальная карточка пользователя</b>\n"
        f"───────────────────────────────\n"
        f" Имя и Фамилия: <b>{first_name}{last_name}</b>\n"
        f"🆔 Telegram ID: <code>{u.user_id}</code>\n"
        f"🌐 Username: <b>{username_str}</b>\n"
        f"💳 Тариф: <b>{details['tier_title']}</b>\n"
        f"🎟️ Источник подписки: <b>{details['sub_source']}</b>\n"
        f"💰 Покупок на сумму: <b>{details['total_spent_xtr']} ⭐ Stars</b>\n"
        f"🔗 Приглашено рефералов: <b>{details['referrals_count']}</b>\n"
        f"📅 Дата регистрации: <b>{details['reg_date_str']}</b>\n"
        f"───────────────────────────────"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🧹 Сбросить профиль пользователя", callback_data=f"admin_do_reset_{u.user_id}")],
        [InlineKeyboardButton(text="« Назад к списку юзеров", callback_data="admin_user_list_p0")]
    ])

    with suppress(TelegramBadRequest):
        await callback.message.edit_text(card_text, reply_markup=kb, parse_mode="HTML")
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data.startswith("admin_do_reset_"))
async def cb_admin_do_reset(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return

    target_id = int(callback.data.replace("admin_do_reset_", ""))
    async with async_session_maker() as session:
        repo = UserRepo(session)
        ok = await repo.admin_reset_user(target_id)
        if ok:
            await session.commit()
            with suppress(TelegramBadRequest):
                await callback.message.edit_text(
                    f"✅ <b>Профиль пользователя {target_id} сброшен!</b>\n\n"
                    f"Подписка сохранена. Анкета очищена.",
                    reply_markup=get_back_keyboard("admin_user_list_p0"),
                    parse_mode="HTML"
                )
        else:
            with suppress(TelegramBadRequest):
                await callback.answer("Ошибка сброса", show_alert=True)
    with suppress(TelegramBadRequest):
        await callback.answer()


# ===== ADMIN USER RESET FUNCTION =====
@router.message(Command("reset_user"))
async def cmd_reset_user_direct(message: Message, command: CommandObject):
    if not is_admin(message.from_user.id):
        return

    if not command.args or not command.args.isdigit():
        await message.answer("❌ Формат команды: <code>/reset_user <telegram_id></code>", parse_mode="HTML")
        return

    target_id = int(command.args)
    async with async_session_maker() as session:
        repo = UserRepo(session)
        ok = await repo.admin_reset_user(target_id)
        if ok:
            await session.commit()
            await message.answer(
                f"✅ <b>Профиль пользователя {target_id} успешно сброшен!</b>\n\n"
                f"Анкетные данные очищены. Подписка и история покупок сохранены.",
                parse_mode="HTML"
            )
        else:
            await message.answer(f"❌ Пользователь с ID {target_id} не найден.")


@router.callback_query(F.data == "admin_reset_user")
async def cb_admin_reset_user(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        with suppress(TelegramBadRequest):
            await callback.answer("❌ Нет доступа", show_alert=True)
        return

    with suppress(TelegramBadRequest):
        await callback.message.edit_text(
            "👤 <b>Сброс анкеты пользователя (Анкетирование /start заново)</b>\n\n"
            "Введите Telegram ID пользователя (например, <code>720293880</code>):\n\n"
            "<i>Примечание: история подписок и покупок за пользователем сохранится, "
            "но сохраненное имя, пол, дата рождения и Квадрат Пифагора очистятся.</i>",
            reply_markup=get_back_keyboard("admin_panel"),
            parse_mode="HTML"
        )
    await state.set_state(AdminResetUserStates.waiting_target_user_id)
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.message(AdminResetUserStates.waiting_target_user_id)
async def process_admin_reset_user_id(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    if not message.text:
        await message.answer("❌ Введите текстовый числовой Telegram ID:")
        return

    text_input = message.text.strip()
    if not text_input.isdigit():
        await message.answer("❌ Введите корректный числовой Telegram ID:")
        return

    target_id = int(text_input)
    async with async_session_maker() as session:
        repo = UserRepo(session)
        ok = await repo.admin_reset_user(target_id)
        if ok:
            await session.commit()
            await message.answer(
                f"✅ <b>Профиль пользователя {target_id} успешно очищен!</b>\n\n"
                f"Пользователь может пройти повторный онбординг через /start.",
                reply_markup=get_admin_keyboard(),
                parse_mode="HTML"
            )
        else:
            await message.answer(f"❌ Пользователь с ID {target_id} не найден в БД.", reply_markup=get_admin_keyboard())

    await state.clear()


# ===== ADMIN BROADCAST SYSTEM =====
@router.callback_query(F.data == "admin_create_broadcast")
async def cb_admin_create_broadcast(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        with suppress(TelegramBadRequest):
            await callback.answer("❌ Нет доступа", show_alert=True)
        return

    with suppress(TelegramBadRequest):
        await callback.message.edit_text(
            "📢 <b>Рассылка сообщений от Администратора</b>\n\n"
            "Отправьте сообщение (текст с форматированием или медиа с подписью), которое увидят ВСЕ зарегистрированные пользователи бота:",
            reply_markup=get_back_keyboard("admin_panel"),
            parse_mode="HTML"
        )
    await state.set_state(AdminBroadcastStates.waiting_broadcast_message)
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.message(AdminBroadcastStates.waiting_broadcast_message)
async def process_admin_broadcast_message(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return

    async with async_session_maker() as session:
        repo = UserRepo(session)
        user_ids = await repo.get_all_user_ids()

    await state.update_data(broadcast_msg_id=message.message_id, user_ids=user_ids)

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"✅ Подтвердить и отправить ({len(user_ids)} юзерам)", callback_data="admin_execute_broadcast")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="admin_panel")]
    ])

    await message.answer(
        f"📢 <b>Предпросмотр рассылки готов!</b>\n\n"
        f"Получателей в базе: <b>{len(user_ids)}</b>\n"
        f"Нажмите подтверждение ниже для старта отправки:",
        reply_markup=kb,
        parse_mode="HTML"
    )
    await state.set_state(AdminBroadcastStates.waiting_broadcast_confirm)


@router.callback_query(AdminBroadcastStates.waiting_broadcast_confirm, F.data == "admin_execute_broadcast")
async def cb_admin_execute_broadcast(callback: CallbackQuery, state: FSMContext, bot: Bot):
    if not is_admin(callback.from_user.id):
        return

    data = await state.get_data()
    msg_id = data.get("broadcast_msg_id")
    user_ids = data.get("user_ids", [])
    await state.clear()

    with suppress(TelegramBadRequest):
        await callback.message.edit_text("⏳ <b>Идет отправка рассылки... Пожалуйста, подождите.</b>", parse_mode="HTML")

    success_count = 0
    fail_count = 0

    for uid in user_ids:
        try:
            await bot.copy_message(chat_id=uid, from_chat_id=callback.from_user.id, message_id=msg_id)
            success_count += 1
            await asyncio.sleep(0.045)
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after)
            try:
                await bot.copy_message(chat_id=uid, from_chat_id=callback.from_user.id, message_id=msg_id)
                success_count += 1
            except Exception:
                fail_count += 1
        except Exception:
            fail_count += 1

    await callback.message.answer(
        f"✅ <b>Рассылка завершена!</b>\n\n"
        f"Успешно отправлено: <b>{success_count}</b>\n"
        f"Не доставлено / Заблокировано: <b>{fail_count}</b>",
        reply_markup=get_admin_keyboard(),
        parse_mode="HTML"
    )
    with suppress(TelegramBadRequest):
        await callback.answer()


# ===== ADMIN PROMO CODE CONSTRUCTOR =====
@router.callback_query(F.data == "admin_create_promo")
async def cb_admin_create_promo(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        with suppress(TelegramBadRequest):
            await callback.answer("❌ Нет доступа", show_alert=True)
        return

    with suppress(TelegramBadRequest):
        await callback.message.edit_text(
            "🎟️ <b>Конструктор Промокодов (Шаг 1/4)</b>\n\n"
            "Введи название промокода (например, <code>SUMMER2026</code> или <code>VIP7DAYS</code>):",
            reply_markup=get_back_keyboard("admin_panel"),
            parse_mode="HTML"
        )
    await state.set_state(AdminPromoStates.waiting_code)
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.message(AdminPromoStates.waiting_code)
async def process_admin_promo_code(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    if not message.text:
        await message.answer("❌ Отправьте название промокода текстом:")
        return
    code = message.text.strip().upper()
    if len(code) < 2:
        await message.answer("❌ Слишком короткий код. Введи название промокода:")
        return

    await state.update_data(code=code)
    await message.answer(
        f"🎟️ Промокод: <b>{code}</b>\n\n<b>Шаг 2/4: Выбери уровень доступа:</b>",
        reply_markup=get_admin_tier_keyboard(),
        parse_mode="HTML"
    )
    await state.set_state(AdminPromoStates.waiting_tier)


@router.callback_query(AdminPromoStates.waiting_tier, F.data.startswith("admin_tier_"))
async def process_admin_promo_tier(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    tier = int(callback.data.replace("admin_tier_", ""))
    await state.update_data(tier=tier)
    tier_name = "⭐ Стандарт (MEDIUM)" if tier == 1 else "👑 Макс (MAX)"

    with suppress(TelegramBadRequest):
        await callback.message.edit_text(
            f"🎟️ Уровень: <b>{tier_name}</b>\n\n"
            "<b>Шаг 3/4: Введи число дней действия подписки (например, 7, 30, 365):</b>",
            parse_mode="HTML"
        )
    await state.set_state(AdminPromoStates.waiting_days)
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.message(AdminPromoStates.waiting_days)
async def process_admin_promo_days(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    if not message.text:
        await message.answer("❌ Введите число дней целым числом:")
        return
    try:
        days = int(message.text.strip())
        if days <= 0:
            raise ValueError
    except Exception:
        await message.answer("❌ Неверный ввод. Введи число дней целым числом (например, 30):")
        return

    await state.update_data(days=days)
    await message.answer(
        f"📅 Срок действия: <b>{days} дней</b>\n\n"
        "<b>Шаг 4/4: Введи максимальное число активаций (например, 10, 100, 1000):</b>",
        parse_mode="HTML"
    )
    await state.set_state(AdminPromoStates.waiting_max_uses)


@router.message(AdminPromoStates.waiting_max_uses)
async def process_admin_promo_max_uses(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    if not message.text:
        await message.answer("❌ Введите количество активаций целым числом:")
        return
    try:
        max_uses = int(message.text.strip())
        if max_uses <= 0:
            raise ValueError
    except Exception:
        await message.answer("❌ Неверный ввод. Введи количество активаций целым числом (например, 10):")
        return

    data = await state.get_data()
    code = data["code"]
    tier = data["tier"]
    days = data["days"]

    async with async_session_maker() as session:
        repo = UserRepo(session)
        try:
            promo = await repo.create_promo_code(code, tier, days, max_uses, valid_until_days=90)
            await session.commit()
            tier_str = "⭐ Стандарт" if tier == 1 else "👑 Макс"
            valid_until_str = promo.valid_until.strftime("%d.%m.%Y") if promo.valid_until else "Бессрочно"
            await message.answer(
                f"✅ <b>Промокод успешно создан!</b>\n\n"
                f"🎟️ Код: <code>{promo.code}</code>\n"
                f"Уровень: <b>{tier_str}</b>\n"
                f"Длительность: <b>{days} дней</b>\n"
                f"Лимит активаций: <b>{max_uses}</b>\n"
                f"Действителен до: <b>{valid_until_str}</b>",
                reply_markup=get_admin_keyboard(),
                parse_mode="HTML"
            )
        except Exception as e:
            await message.answer(f"❌ Ошибка создания: {e}", reply_markup=get_admin_keyboard())

    await state.clear()


@router.callback_query(F.data == "admin_list_promos")
async def cb_admin_list_promos(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return

    async with async_session_maker() as session:
        repo = UserRepo(session)
        promos = await repo.get_all_promo_codes()

    if not promos:
        text = "📋 <b>Список кастомных промокодов пуст.</b>"
    else:
        lines = ["📋 <b>Активные и созданные промокоды:</b>\n"]
        for p in promos:
            tier_str = "⭐ Стандарт" if p.tier == 1 else "👑 Макс"
            valid_until_str = p.valid_until.strftime("%d.%m.%Y") if p.valid_until else "Бессрочно"
            count_used, activations = await repo.get_promo_activations_stats(p.code)

            lines.append(
                f"• <code>{p.code}</code> — {tier_str} ({p.duration_days} дн.) | "
                f"Использовано: <b>{count_used}/{p.max_uses}</b> | До: {valid_until_str}"
            )
        text = "\n".join(lines)

    with suppress(TelegramBadRequest):
        await callback.message.edit_text(text, reply_markup=get_back_keyboard("admin_panel"), parse_mode="HTML")
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data == "admin_reset_confirm")
async def cb_admin_reset_confirm(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⚠️ ДА, СБРОСИТЬ ВСЮ БАЗУ", callback_data="admin_reset_execute")],
        [InlineKeyboardButton(text="« Отмена", callback_data="admin_panel")]
    ])

    with suppress(TelegramBadRequest):
        await callback.message.edit_text(
            "⚠️ <b>ВНИМАНИЕ! СБРОС ТЕСТОВЫХ ДАННЫХ</b>\n\n"
            "Это действие очистит ВСЕХ пользователей, историю прогнозов, транзакции и промокоды из БД.\n"
            "Вы уверены?",
            reply_markup=kb,
            parse_mode="HTML"
        )
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data == "admin_reset_execute")
async def cb_admin_reset_execute(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return

    async with async_session_maker() as session:
        repo = UserRepo(session)
        await repo.reset_all_data()
        await session.commit()

    with suppress(TelegramBadRequest):
        await callback.message.edit_text(
            "🧹 <b>База данных успешно очищена и сброшена!</b>\n\n"
            "Теперь вы можете заново пройти онбординг /start с чистого листа.",
            reply_markup=get_back_keyboard(),
            parse_mode="HTML"
        )
    with suppress(TelegramBadRequest):
        await callback.answer()
