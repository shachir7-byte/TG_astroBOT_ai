from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramBadRequest

from app.models import async_session_maker, UserRepo
from app.keyboards import get_back_keyboard, get_main_keyboard
from app.states import PromoStates

router = Router()


@router.callback_query(F.data == "enter_promo")
async def cb_enter_promo(callback: CallbackQuery, state: FSMContext):
    try:
        await callback.message.edit_text(
            "🎟️ <b>Активация промокода</b>\n\n"
            "Отправь промокод ответным сообщением (например, <code>\\ПРОМО123</code> или ваш ваучер):",
            reply_markup=get_back_keyboard(),
            parse_mode="HTML"
        )
    except TelegramBadRequest:
        pass
    await state.set_state(PromoStates.waiting_promo_code)
    await callback.answer()


@router.message(PromoStates.waiting_promo_code)
async def process_promo_code(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("⚠️ Введите промокод текстом:")
        return
    promo_text = message.text.strip()
    user_id = message.from_user.id

    async with async_session_maker() as session:
        repo = UserRepo(session)
        success, response_msg = await repo.apply_promo_code(user_id, promo_text)

        if success:
            await session.commit()
            user = await repo.get(user_id)
            tier = user.effective_tier() if user else 0
            is_normis = user.is_normis_mode if user else False
            await state.clear()
            await message.answer(
                response_msg,
                reply_markup=get_main_keyboard(tier, user_id, is_normis=is_normis),
                parse_mode="HTML"
            )
        else:
            await message.answer(
                response_msg + "\n\nПопробуйте ввести другой промокод или нажмите «Назад»:",
                reply_markup=get_back_keyboard(),
                parse_mode="HTML"
            )
