from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.fsm.context import FSMContext

from app.models import UserRepo, async_session_maker
from app.keyboards import get_notify_keyboard, get_back_keyboard
from app.states import NotifyStates

router = Router()


@router.callback_query(F.data == "notify_settings")
async def cb_notify_settings(callback: CallbackQuery):
    async with async_session_maker() as session:
        repo = UserRepo(session)
        user = await repo.get(callback.from_user.id)
        if not user:
            await callback.answer("Регистрация не найдена", show_alert=True)
            return

        current_time = user.notification_time or "19:00"
        enabled = user.notifications_enabled

        status_str = "🔔 Включены (Пн 20:00, Ср 19:00, Пт 20:00)" if enabled else "🔕 Отключены"

        await callback.message.edit_text(
            "⚙️ <b>Настройки рассылки астро-пушей</b>\n\n"
            f"Текущий статус: <b>{status_str}</b>\n\n"
            "Бот присылает 3 персональных прогноза в неделю (с анти-спамом, если ты уже заходил за последние 6 часов).",
            reply_markup=get_notify_keyboard(current_time, enabled),
            parse_mode="HTML"
        )
        await callback.answer()


@router.callback_query(F.data.startswith("set_notify_"))
async def cb_set_notify(callback: CallbackQuery, state: FSMContext):
    action = callback.data.replace("set_notify_", "")
    user_id = callback.from_user.id

    if action == "off":
        async with async_session_maker() as session:
            repo = UserRepo(session)
            await repo.update(user_id, notifications_enabled=False)
            await session.commit()
        await callback.message.edit_text("🔕 Ежедневные уведомления отключены", reply_markup=get_back_keyboard())
        await callback.answer()
        return

    if ":" in action and len(action) == 5:
        async with async_session_maker() as session:
            repo = UserRepo(session)
            await repo.update(user_id, notification_time=action, notifications_enabled=True)
            await session.commit()
        await callback.message.edit_text(f"✅ Время рассылки установлено: <b>{action}</b>", reply_markup=get_back_keyboard(), parse_mode="HTML")
        await callback.answer()
        return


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
        await message.answer("❌ Неверный формат. Введи как <b>ЧЧ:ММ</b> (например, 09:30):", parse_mode="HTML", reply_markup=get_back_keyboard("notify_settings"))
        return

    async with async_session_maker() as session:
        repo = UserRepo(session)
        await repo.update(message.from_user.id, notification_time=time_str, notifications_enabled=True)
        await session.commit()

    await state.clear()
    await message.answer(f"✅ Время рассылки установлено: <b>{time_str}</b>", reply_markup=get_back_keyboard(), parse_mode="HTML")
