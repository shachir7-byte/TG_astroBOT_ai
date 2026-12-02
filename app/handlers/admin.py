import asyncio
import sys
import time
from contextlib import suppress
from datetime import timedelta
from urllib.parse import urlparse

from aiogram import Router, F, Bot
from aiogram.filters import Command, CommandObject
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from sqlalchemy import select, text

from app.config import ADMIN_IDS, BOT_VERSION, PROXY_URL, PROMO_STAR_CODE
from app.models import (
    async_session_maker,
    UserRepo,
    Promocode,
    now_utc_naive,
)
from app.keyboards import get_back_keyboard, get_admin_keyboard, get_admin_tier_keyboard
from app.states import AdminPromoStates, AdminBroadcastStates, AdminResetUserStates
from app.services.subscriptions import get_profile_summary, grant_or_extend_subscription
from app.services.daily_service import generate_daily_horoscope_block, generate_daily_tarot_block, combine_daily_messages
from app.services.scheduler import scheduler

router = Router()


def is_admin(user_id: int) -> bool:
    return bool(ADMIN_IDS) and user_id in ADMIN_IDS


def _deny_if_not_admin(event: Message | CallbackQuery) -> bool:
    return not event.from_user or not is_admin(event.from_user.id)


async def _reject_access(event: Message | CallbackQuery) -> None:
    if isinstance(event, Message):
        await event.answer("Недостаточно прав")
    else:
        with suppress(TelegramBadRequest):
            await event.answer("Недостаточно прав", show_alert=True)


@router.message(Command("admin"))
@router.message(Command("stats"))
@router.message(Command("normis"))
@router.callback_query(F.data == "admin_panel")
async def cmd_admin_stats(event: Message | CallbackQuery, state: FSMContext):
    if _deny_if_not_admin(event):
        await _reject_access(event)
        return
    user_id = event.from_user.id

    if state:
        await state.clear()

    async with async_session_maker() as session:
        repo = UserRepo(session)
        user = await repo.get(user_id)
        stats = await repo.get_admin_stats()
        is_normis = getattr(user, "is_normis_mode", False) if user else False

    normis_status = "ВКЛ (меню как у юзера)" if is_normis else "ВЫКЛ"
    text = (
        f"⚙️ <b>АДМИН-ПАНЕЛЬ</b> • <code>{BOT_VERSION}</code>\n"
        "━━━━━━━━━━━━━━\n"
        f"👥 <b>Пользователи:</b> {stats['total_users']} "
        f"(DAU: {stats['dau']} | WAU: {stats['wau']} | MAU: {stats['mau']})\n"
        f"👑 <b>Активных MAX:</b> {stats['active_max']} | 🃏 <b>Расклад 7д:</b> {stats['active_tarot']}\n"
        f"⭐ <b>Выручка:</b> {stats['total_revenue_xtr']} Stars "
        f"(платящих: {stats['paying_users']}, CR: {stats['conversion_rate']}%)\n"
        f"🔗 <b>Рефералов:</b> {stats['total_referrals']}\n"
        f"🎟 <b>Промокод {PROMO_STAR_CODE}:</b> {stats['star_used']} / {stats['star_max']}\n"
        f"🎭 <b>Нормис-мод:</b> {normis_status}\n"
        "━━━━━━━━━━━━━━"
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
    if _deny_if_not_admin(callback):
        await _reject_access(callback)
        return

    async with async_session_maker() as session:
        repo = UserRepo(session)
        new_status = await repo.toggle_normis_mode(callback.from_user.id)
        await session.commit()

    status_str = "ВКЛ" if new_status else "ВЫКЛ"
    with suppress(TelegramBadRequest):
        await callback.answer(f"Нормис-мод: {status_str}", show_alert=True)
    with suppress(TelegramBadRequest):
        await callback.message.edit_reply_markup(reply_markup=get_admin_keyboard(new_status))


# ===== DIAGNOSTICS & SELF-TESTS =====
@router.callback_query(F.data == "admin_diagnostics")
async def cb_admin_diagnostics(callback: CallbackQuery, bot: Bot):
    if _deny_if_not_admin(callback):
        await _reject_access(callback)
        return

    t0 = time.monotonic()
    db_ok = False
    missing_tables = []
    required_tables = (
        "users", "subscriptions", "user_profiles", "daily_settings",
        "promocodes", "sent_notifications", "payments_log",
    )
    try:
        async with async_session_maker() as session:
            await session.execute(text("SELECT 1"))
            res = await session.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))
            existing = {r[0] for r in res.fetchall()}
            missing_tables = [t for t in required_tables if t not in existing]
            db_ok = True
    except Exception:
        db_ok = False
    db_ms = int((time.monotonic() - t0) * 1000)

    t1 = time.monotonic()
    api_ok = False
    bot_uname = "—"
    try:
        me = await bot.get_me()
        bot_uname = f"@{me.username}"
        api_ok = True
    except Exception:
        api_ok = False
    api_ms = int((time.monotonic() - t1) * 1000)

    if PROXY_URL:
        parsed = urlparse(PROXY_URL)
        proxy_info = f"🟢 {parsed.scheme}://{parsed.hostname}:{parsed.port}"
    else:
        proxy_info = "⚪ Direct (без прокси)"

    sched_state = "🟢 Running" if scheduler.running else "🔴 Stopped"
    jobs_lines = []
    for job in scheduler.get_jobs():
        nxt = job.next_run_time.strftime("%H:%M:%S") if job.next_run_time else "—"
        jobs_lines.append(f"  • <code>{job.id}</code> → след: {nxt}")
    jobs_block = "\n".join(jobs_lines) if jobs_lines else "  • нет активных задач"

    mem_mb = "—"
    try:
        with open("/proc/self/status", encoding="utf-8") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    kb_val = int(line.split()[1])
                    mem_mb = f"{kb_val // 1024} MB"
                    break
    except Exception:
        pass

    tables_status = "🟢 Все 7 таблиц на месте" if (db_ok and not missing_tables) else f"⚠️ Отсутствуют: {', '.join(missing_tables)}"
    text = (
        "🧪 <b>Диагностика и тесты системы</b>\n"
        "━━━━━━━━━━━━━━\n"
        f"🗄 <b>БД SQLite:</b> {'🟢 OK' if db_ok else '🔴 Ошибка'} ({db_ms} ms)\n"
        f"📋 <b>Схема БД:</b> {tables_status}\n"
        f"🤖 <b>Telegram API:</b> {'🟢 OK' if api_ok else '🔴 Ошибка'} ({bot_uname}, {api_ms} ms)\n"
        f"🌐 <b>Сеть / Прокси:</b> {proxy_info}\n"
        f"⏱ <b>APScheduler:</b> {sched_state}\n"
        f"{jobs_block}\n"
        f"🐍 <b>Python:</b> {sys.version.split()[0]} | <b>RAM:</b> {mem_mb}"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🧪 Тест пуша мне", callback_data="admin_test_push_self")],
        [InlineKeyboardButton(text="🔄 Обновить", callback_data="admin_diagnostics")],
        [InlineKeyboardButton(text="« Назад в Админку", callback_data="admin_panel")],
    ])
    with suppress(TelegramBadRequest):
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data == "admin_test_push_self")
async def cb_admin_test_push_self(callback: CallbackQuery):
    if _deny_if_not_admin(callback):
        await _reject_access(callback)
        return

    user_id = callback.from_user.id
    async with async_session_maker() as session:
        repo = UserRepo(session)
        user = await repo.get_or_create(user_id, first_name=callback.from_user.first_name)
        summary = await get_profile_summary(session, user_id)
        local_date = now_utc_naive().date()
        h = generate_daily_horoscope_block(user, local_date, "my_sign")
        t = generate_daily_tarot_block(user_id, local_date, 0)
        preview = combine_daily_messages(h, t)
        await session.commit()

    await callback.message.answer(
        f"🧪 <b>Тестовая доставка (TZ: {summary['timezone']})</b>\n\n{preview}",
        parse_mode="HTML",
    )
    with suppress(TelegramBadRequest):
        await callback.answer("✅ Тест отправлен")


# ===== ADMIN USER LIST WITH PAGINATION & SAFE ACTIONS =====
@router.callback_query(F.data.startswith("admin_user_list_p"))
async def cb_admin_user_list(callback: CallbackQuery):
    if _deny_if_not_admin(callback):
        await _reject_access(callback)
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
        lines = [f"👥 <b>Пользователи (Стр. {page + 1}/{total_pages} | Всего: {total_users}):</b>\n"]
        rows = []
        for u in users:
            tier_label = "MAX" if u.is_max_active() else "FREE"
            name = u.first_name or f"User {u.user_id}"
            username_str = f" (@{u.username})" if u.username else ""
            lines.append(f"• <b>{name}</b>{username_str} [<code>{u.user_id}</code>] — {tier_label}")
            rows.append([InlineKeyboardButton(text=f"👤 {name} ({tier_label})", callback_data=f"admin_card_{u.user_id}")])

        nav_row = []
        if page > 0:
            nav_row.append(InlineKeyboardButton(text="« Пред.", callback_data=f"admin_user_list_p{page - 1}"))
        nav_row.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="ignore"))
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
    if _deny_if_not_admin(callback):
        await _reject_access(callback)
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
        summary = await get_profile_summary(session, target_id)

    u = details["user"]
    username_str = f"@{u.username}" if u.username else "—"
    exp_info = summary["expires_at"] or "—"

    card_text = (
        f"👤 <b>Карточка пользователя</b>\n"
        "━━━━━━━━━━━━━━\n"
        f"• <b>Имя:</b> {summary['full_name']}\n"
        f"• <b>Username:</b> {username_str}\n"
        f"• <b>ID:</b> <code>{u.user_id}</code>\n"
        f"• <b>Тариф:</b> <b>{summary['tier_status']}</b> (до: {exp_info})\n"
        f"• <b>Таймзона:</b> <code>{summary['timezone']}</code>\n"
        f"• <b>Потрачено Stars:</b> {summary['stars_spent']} ⭐\n"
        f"• <b>Промокодов:</b> {summary['promos_count']} | <b>Рефералов:</b> {details['referrals_count']}\n"
        f"• <b>Регистрация:</b> {summary['reg_date']}\n"
        "━━━━━━━━━━━━━━"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎁 Выдать MAX +7 дней", callback_data=f"admin_grant_max7_{u.user_id}")],
        [InlineKeyboardButton(text="🧹 Сбросить анкету (/start)", callback_data=f"admin_confirm_reset_{u.user_id}")],
        [InlineKeyboardButton(text="« Назад к списку юзеров", callback_data="admin_user_list_p0")],
    ])

    with suppress(TelegramBadRequest):
        await callback.message.edit_text(card_text, reply_markup=kb, parse_mode="HTML")
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data.startswith("admin_grant_max7_"))
async def cb_admin_grant_max7(callback: CallbackQuery):
    if _deny_if_not_admin(callback):
        await _reject_access(callback)
        return
    target_id = int(callback.data.replace("admin_grant_max7_", ""))
    async with async_session_maker() as session:
        await grant_or_extend_subscription(session, target_id, days=7, source="admin")
        await session.commit()
    with suppress(TelegramBadRequest):
        await callback.answer("✅ Выдано +7 дней MAX", show_alert=True)
    callback.data = f"admin_card_{target_id}"
    await cb_admin_user_card(callback)


@router.callback_query(F.data.startswith("admin_confirm_reset_"))
async def cb_admin_confirm_reset(callback: CallbackQuery):
    if _deny_if_not_admin(callback):
        await _reject_access(callback)
        return
    target_id = int(callback.data.replace("admin_confirm_reset_", ""))
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Да, сбросить анкету", callback_data=f"admin_do_reset_{target_id}")],
        [InlineKeyboardButton(text="« Отмена", callback_data=f"admin_card_{target_id}")],
    ])
    with suppress(TelegramBadRequest):
        await callback.message.edit_text(
            f"⚠️ <b>Подтверждение сброса анкеты</b>\n\n"
            f"Для пользователя <code>{target_id}</code> будут очищены имя, дата рождения и кэш Пифагора.\n"
            f"Подписка и история платежей <b>сохранятся</b>.",
            reply_markup=kb,
            parse_mode="HTML",
        )
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data.startswith("admin_do_reset_"))
async def cb_admin_do_reset(callback: CallbackQuery):
    if _deny_if_not_admin(callback):
        await _reject_access(callback)
        return

    target_id = int(callback.data.replace("admin_do_reset_", ""))
    async with async_session_maker() as session:
        repo = UserRepo(session)
        ok = await repo.admin_reset_user(target_id)
        if ok:
            await session.commit()
            with suppress(TelegramBadRequest):
                await callback.message.edit_text(
                    f"✅ <b>Анкета пользователя {target_id} сброшена!</b>\n\n"
                    f"Подписка и платежи сохранены.",
                    reply_markup=get_back_keyboard("admin_user_list_p0"),
                    parse_mode="HTML",
                )
        else:
            with suppress(TelegramBadRequest):
                await callback.answer("Ошибка сброса", show_alert=True)
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.message(Command("reset_user"))
async def cmd_reset_user_direct(message: Message, command: CommandObject):
    if _deny_if_not_admin(message):
        await _reject_access(message)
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
                f"✅ <b>Анкета пользователя {target_id} сброшена!</b>\n"
                f"Подписка и история покупок сохранены.",
                parse_mode="HTML",
            )
        else:
            await message.answer(f"❌ Пользователь с ID {target_id} не найден.")


@router.callback_query(F.data == "admin_reset_user")
async def cb_admin_reset_user(callback: CallbackQuery, state: FSMContext):
    if _deny_if_not_admin(callback):
        await _reject_access(callback)
        return

    with suppress(TelegramBadRequest):
        await callback.message.edit_text(
            "👤 <b>Сброс анкеты пользователя (/start заново)</b>\n\n"
            "Введите Telegram ID пользователя:\n\n"
            "<i>Подписка и история платежей сохранятся; очистятся только анкетные данные.</i>",
            reply_markup=get_back_keyboard("admin_panel"),
            parse_mode="HTML",
        )
    await state.set_state(AdminResetUserStates.waiting_target_user_id)
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.message(AdminResetUserStates.waiting_target_user_id)
async def process_admin_reset_user_id(message: Message, state: FSMContext):
    if _deny_if_not_admin(message):
        await _reject_access(message)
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
                f"✅ <b>Анкета пользователя {target_id} успешно очищена!</b>",
                reply_markup=get_admin_keyboard(),
                parse_mode="HTML",
            )
        else:
            await message.answer(f"❌ Пользователь с ID {target_id} не найден в БД.", reply_markup=get_admin_keyboard())

    await state.clear()


# ===== ADMIN BROADCAST SYSTEM =====
@router.callback_query(F.data == "admin_create_broadcast")
async def cb_admin_create_broadcast(callback: CallbackQuery, state: FSMContext):
    if _deny_if_not_admin(callback):
        await _reject_access(callback)
        return

    with suppress(TelegramBadRequest):
        await callback.message.edit_text(
            "📢 <b>Рассылка сообщений от Администратора</b>\n\n"
            "Отправьте сообщение (текст или медиа с подписью) для всех пользователей бота:",
            reply_markup=get_back_keyboard("admin_panel"),
            parse_mode="HTML",
        )
    await state.set_state(AdminBroadcastStates.waiting_broadcast_message)
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.message(AdminBroadcastStates.waiting_broadcast_message)
async def process_admin_broadcast_message(message: Message, state: FSMContext):
    if _deny_if_not_admin(message):
        await _reject_access(message)
        return

    async with async_session_maker() as session:
        repo = UserRepo(session)
        user_ids = await repo.get_all_user_ids()

    await state.update_data(broadcast_msg_id=message.message_id, user_ids=user_ids)

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"✅ Подтвердить и отправить ({len(user_ids)} юзерам)", callback_data="admin_execute_broadcast")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="admin_panel")],
    ])

    await message.answer(
        f"📢 <b>Предпросмотр рассылки готов!</b>\n\n"
        f"Получателей в базе: <b>{len(user_ids)}</b>\n"
        f"Нажмите подтверждение ниже для старта отправки:",
        reply_markup=kb,
        parse_mode="HTML",
    )
    await state.set_state(AdminBroadcastStates.waiting_broadcast_confirm)


@router.callback_query(AdminBroadcastStates.waiting_broadcast_confirm, F.data == "admin_execute_broadcast")
async def cb_admin_execute_broadcast(callback: CallbackQuery, state: FSMContext, bot: Bot):
    if _deny_if_not_admin(callback):
        await _reject_access(callback)
        return

    data = await state.get_data()
    msg_id = data.get("broadcast_msg_id")
    user_ids = data.get("user_ids", [])
    await state.clear()

    with suppress(TelegramBadRequest):
        await callback.message.edit_text("⏳ <b>Идет отправка рассылки...</b>", parse_mode="HTML")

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
        parse_mode="HTML",
    )
    with suppress(TelegramBadRequest):
        await callback.answer()


# ===== ADMIN PROMO CODES (LIST / CREATE / LIMITS) =====
@router.callback_query(F.data == "admin_create_promo")
async def cb_admin_create_promo(callback: CallbackQuery, state: FSMContext):
    if _deny_if_not_admin(callback):
        await _reject_access(callback)
        return

    with suppress(TelegramBadRequest):
        await callback.message.edit_text(
            "🎟️ <b>Конструктор Промокодов (Шаг 1/4)</b>\n\n"
            "Введи название промокода (например, <code>SUMMER2026</code> или <code>\\VIP7</code>):",
            reply_markup=get_back_keyboard("admin_panel"),
            parse_mode="HTML",
        )
    await state.set_state(AdminPromoStates.waiting_code)
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.message(AdminPromoStates.waiting_code)
async def process_admin_promo_code(message: Message, state: FSMContext):
    if _deny_if_not_admin(message):
        await _reject_access(message)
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
        parse_mode="HTML",
    )
    await state.set_state(AdminPromoStates.waiting_tier)


@router.callback_query(AdminPromoStates.waiting_tier, F.data.startswith("admin_tier_"))
async def process_admin_promo_tier(callback: CallbackQuery, state: FSMContext):
    if _deny_if_not_admin(callback):
        await _reject_access(callback)
        return
    tier = int(callback.data.replace("admin_tier_", ""))
    await state.update_data(tier=tier)
    tier_name = "⭐ Стандарт (MEDIUM)" if tier == 1 else "👑 Макс (MAX)"

    with suppress(TelegramBadRequest):
        await callback.message.edit_text(
            f"🎟️ Уровень: <b>{tier_name}</b>\n\n"
            "<b>Шаг 3/4: Введи число дней действия подписки (например, 2, 7, 30):</b>",
            parse_mode="HTML",
        )
    await state.set_state(AdminPromoStates.waiting_days)
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.message(AdminPromoStates.waiting_days)
async def process_admin_promo_days(message: Message, state: FSMContext):
    if _deny_if_not_admin(message):
        await _reject_access(message)
        return
    if not message.text:
        await message.answer("❌ Введите число дней целым числом:")
        return
    try:
        days = int(message.text.strip())
        if days <= 0:
            raise ValueError
    except Exception:
        await message.answer("❌ Неверный ввод. Введи число дней целым числом (например, 7):")
        return

    await state.update_data(days=days)
    await message.answer(
        f"📅 Срок действия: <b>{days} дней</b>\n\n"
        "<b>Шаг 4/4: Введи лимит активаций (например, 10, 100):</b>",
        parse_mode="HTML",
    )
    await state.set_state(AdminPromoStates.waiting_max_uses)


@router.message(AdminPromoStates.waiting_max_uses)
async def process_admin_promo_max_uses(message: Message, state: FSMContext):
    if _deny_if_not_admin(message):
        await _reject_access(message)
        return
    if not message.text:
        await message.answer("❌ Введите количество активаций целым числом:")
        return
    try:
        max_uses = int(message.text.strip())
        if max_uses <= 0:
            raise ValueError
    except Exception:
        await message.answer("❌ Неверный ввод. Введи лимит активаций целым числом (например, 10):")
        return

    data = await state.get_data()
    code = data["code"]
    tier = data["tier"]
    days = data["days"]

    async with async_session_maker() as session:
        repo = UserRepo(session)
        try:
            now = now_utc_naive()
            exp_at = now + timedelta(days=90)
            if tier >= 2:
                promo_v2 = Promocode(
                    code=code,
                    kind="max",
                    duration_days=days,
                    max_activations=max_uses,
                    activations_used=0,
                    expires_at=exp_at,
                    active=True,
                    created_at=now,
                )
                session.add(promo_v2)
            else:
                await repo.create_promo_code(code, tier, days, max_uses, valid_until_days=90)

            await session.commit()
            tier_str = "⭐ Стандарт" if tier == 1 else "👑 Макс (MAX)"
            await message.answer(
                f"✅ <b>Промокод успешно создан!</b>\n\n"
                f"🎟️ Код: <code>{code}</code>\n"
                f"Уровень: <b>{tier_str}</b>\n"
                f"Длительность: <b>{days} дн.</b>\n"
                f"Лимит активаций: <b>{max_uses}</b>\n"
                f"Действует до: <b>{exp_at.strftime('%d.%m.%Y')}</b>",
                reply_markup=get_admin_keyboard(),
                parse_mode="HTML",
            )
        except Exception as e:
            await message.answer(f"❌ Ошибка создания: {e}", reply_markup=get_admin_keyboard())

    await state.clear()


@router.callback_query(F.data == "admin_list_promos")
async def cb_admin_list_promos(callback: CallbackQuery):
    if _deny_if_not_admin(callback):
        await _reject_access(callback)
        return

    async with async_session_maker() as session:
        res_v2 = await session.execute(select(Promocode).order_by(Promocode.id))
        promos_v2 = list(res_v2.scalars().all())
        repo = UserRepo(session)
        promos_legacy = await repo.get_all_promo_codes()
        legacy_lines = []
        for p in promos_legacy:
            tier_str = "⭐ Стандарт" if p.tier == 1 else "👑 Макс"
            valid_until_str = p.valid_until.strftime("%d.%m.%Y") if p.valid_until else "Бессрочно"
            count_used, _ = await repo.get_promo_activations_stats(p.code)
            legacy_lines.append(
                f"• <code>{p.code}</code> — {tier_str} ({p.duration_days} дн.) | "
                f"<b>{count_used}/{p.max_uses}</b> | до {valid_until_str}"
            )

    lines = ["📋 <b>Промокоды и лимиты</b>\n━━━━━━━━━━━━━━"]
    rows = []

    if promos_v2:
        lines.append("<b>Основные промокоды (MAX):</b>")
        for p in promos_v2:
            status_icon = "✅" if p.active else "⛔"
            exp_str = p.expires_at.strftime("%d.%m.%Y") if p.expires_at else "Бессрочно"
            rem = max(0, p.max_activations - p.activations_used)
            lines.append(
                f"{status_icon} <code>{p.code}</code> — +{p.duration_days} дн. | "
                f"Использовано: <b>{p.activations_used}/{p.max_activations}</b> (ост. {rem}) | до {exp_str}"
            )
            rows.append([
                InlineKeyboardButton(
                    text=f"{status_icon} {p.code} ({p.activations_used}/{p.max_activations})",
                    callback_data=f"admin_promo_toggle_{p.id}",
                )
            ])

    if legacy_lines:
        lines.append("\n<b>Кастомные промокоды:</b>")
        lines.extend(legacy_lines)

    if not promos_v2 and not legacy_lines:
        lines.append("Список промокодов пуст.")

    rows.append([InlineKeyboardButton(text="➕ Создать промокод", callback_data="admin_create_promo")])
    rows.append([InlineKeyboardButton(text="« Назад в Админку", callback_data="admin_panel")])
    kb = InlineKeyboardMarkup(inline_keyboard=rows)

    with suppress(TelegramBadRequest):
        await callback.message.edit_text("\n".join(lines), reply_markup=kb, parse_mode="HTML")
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data.startswith("admin_promo_toggle_"))
async def cb_admin_promo_toggle(callback: CallbackQuery):
    if _deny_if_not_admin(callback):
        await _reject_access(callback)
        return
    promo_id = int(callback.data.replace("admin_promo_toggle_", ""))
    async with async_session_maker() as session:
        promo = await session.get(Promocode, promo_id)
        if promo:
            promo.active = not promo.active
            await session.commit()
            state_txt = "активирован ✅" if promo.active else "отключён ⛔"
            with suppress(TelegramBadRequest):
                await callback.answer(f"Промокод {promo.code}: {state_txt}", show_alert=True)
    await cb_admin_list_promos(callback)
