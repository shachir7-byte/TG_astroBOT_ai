from contextlib import suppress
from aiogram import Router, F
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramBadRequest

from app.models import async_session_maker, UserRepo
from app.keyboards import get_back_keyboard, get_main_keyboard
from app.states import PromoStates
from app.services.subscriptions import apply_promocode_v2
from app.content.texts import PROMO_ERR_NOT_FOUND

router = Router()


async def _handle_promo_apply(message: Message, promo_text: str, state: FSMContext | None = None):
    user_id = message.from_user.id
    async with async_session_maker() as session:
        repo = UserRepo(session)
        await repo.get_or_create(
            user_id,
            first_name=message.from_user.first_name,
            last_name=message.from_user.last_name,
            username=message.from_user.username,
        )
        success, response_msg = await apply_promocode_v2(session, user_id, promo_text)
        if not success and response_msg == PROMO_ERR_NOT_FOUND:
            success, response_msg = await repo.apply_promo_code(user_id, promo_text)

        if success:
            await session.commit()
            user = await repo.get(user_id)
            tier = user.effective_tier() if user else 0
            is_normis = user.is_normis_mode if user else False
            if state:
                await state.clear()
            await message.answer(
                response_msg,
                reply_markup=get_main_keyboard(tier, user_id, is_normis=is_normis),
                parse_mode="HTML",
            )
            return

    await message.answer(
        response_msg + "\n\nПопробуйте ввести другой промокод или нажмите «Назад»:",
        reply_markup=get_back_keyboard(),
        parse_mode="HTML",
    )


@router.message(Command("promo"))
async def cmd_promo(message: Message, command: CommandObject, state: FSMContext):
    if command.args and command.args.strip():
        await _handle_promo_apply(message, command.args.strip(), state)
        return
    await message.answer(
        "🎟️ <b>Активация промокода</b>\n\n"
        "Отправь промокод ответным сообщением (например, <code>\\STAR</code>):",
        reply_markup=get_back_keyboard(),
        parse_mode="HTML",
    )
    await state.set_state(PromoStates.waiting_promo_code)


@router.message(F.text == "🎟 Промокод")
@router.callback_query(F.data == "enter_promo")
async def cb_enter_promo(event: Message | CallbackQuery, state: FSMContext):
    prompt = (
        "🎟️ <b>Активация промокода</b>\n\n"
        "Отправь промокод ответным сообщением (например, <code>\\STAR</code>):"
    )
    if isinstance(event, CallbackQuery):
        with suppress(TelegramBadRequest):
            await event.message.edit_text(prompt, reply_markup=get_back_keyboard(), parse_mode="HTML")
        with suppress(TelegramBadRequest):
            await event.answer()
    else:
        await event.answer(prompt, reply_markup=get_back_keyboard(), parse_mode="HTML")
    await state.set_state(PromoStates.waiting_promo_code)


@router.message(PromoStates.waiting_promo_code)
async def process_promo_code(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("⚠️ Введите промокод текстом:")
        return
    await _handle_promo_apply(message, message.text.strip(), state)
