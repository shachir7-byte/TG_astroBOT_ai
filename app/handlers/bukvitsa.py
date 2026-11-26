from contextlib import suppress
from aiogram import Router, F, Bot
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramBadRequest

from app.config import PRICE_MAX_SUB_STARS
from app.models import UserRepo, async_session_maker
from app.keyboards import get_back_to_menu_ikb, get_mandatory_sub_keyboard, get_main_reply_keyboard
from app.states import BukvitsaStates
from app.services.bukvitsa import BukvitsaCalculator
from app.handlers.horoscope import check_channel_subscription

router = Router()


@router.message(Command("bukvitsa"))
@router.message(F.text == "🔤 Код имени (Буквица)")
@router.message(F.text == "🔤 Буквица (Код имени)")
@router.callback_query(F.data.in_({"cb_bukvitsa", "bukvitsa_reading"}))
async def show_bukvitsa_prompt(event: Message | CallbackQuery, state: FSMContext, bot: Bot):
    user_id = event.from_user.id

    if not await check_channel_subscription(bot, user_id):
        sub_text = "🔒 <b>Для доступа к модулю «Буквица» подпишитесь на наш официальный канал!</b>"
        if isinstance(event, Message):
            await event.answer(sub_text, reply_markup=get_mandatory_sub_keyboard(), parse_mode="HTML")
        else:
            with suppress(TelegramBadRequest):
                await event.message.edit_text(sub_text, reply_markup=get_mandatory_sub_keyboard(), parse_mode="HTML")
            with suppress(TelegramBadRequest):
                await event.answer()
        return

    prompt_text = (
        "🔤 <b>Древнеславянская Буквица: Сакральный Код Имени</b>\n\n"
        "Этот древний разбор раскроет образы каждой буквы вашего имени и векторов развития духа.\n\n"
        "Введи свое имя на русском языке (например, <code>Алёна</code>, <code>Тимофей</code> или <code>Александр</code>):"
    )

    if isinstance(event, CallbackQuery):
        with suppress(TelegramBadRequest):
            await event.message.edit_text(prompt_text, reply_markup=get_back_to_menu_ikb(), parse_mode="HTML")
        with suppress(TelegramBadRequest):
            await event.answer()
    else:
        await event.answer(prompt_text, reply_markup=get_back_to_menu_ikb(), parse_mode="HTML")

    await state.set_state(BukvitsaStates.waiting_name)


@router.message(BukvitsaStates.waiting_name)
async def process_bukvitsa_name(message: Message, state: FSMContext, bot: Bot):
    if not message.text:
        await message.answer("⚠️ Пожалуйста, введите имя текстом:", reply_markup=get_back_to_menu_ikb())
        return
    input_name = message.text.strip()
    user_id = message.from_user.id

    report_html = BukvitsaCalculator.format_bukvitsa_response(input_name)

    if report_html.startswith("⚠️"):
        await message.answer(report_html, parse_mode="HTML", reply_markup=get_back_to_menu_ikb())
        return

    await state.clear()

    async with async_session_maker() as session:
        repo = UserRepo(session)
        user = await repo.get(user_id)

        has_access, trials_left = await repo.consume_trial_or_check_sub(user_id)
        await session.commit()

        if not has_access:
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text=f"💎 Подписка MAX ({PRICE_MAX_SUB_STARS} ⭐️)", callback_data="buy_max")],
                [InlineKeyboardButton(text="🎟️ Ввести промокод", callback_data="enter_promo")],
                [InlineKeyboardButton(text="🔙 Главное меню", callback_data="cb_main_menu")]
            ])
            await message.answer(
                "🚫 <b>Бесплатные триал-расчеты исчерпаны.</b>\n\nОформите подписку 💎 MAX для безлимитного доступа ко всем модулям!",
                reply_markup=kb,
                parse_mode="HTML"
            )
            return

    tier = user.effective_tier() if user else 0

    await message.answer(
        report_html,
        reply_markup=get_back_to_menu_ikb(),
        parse_mode="HTML"
    )
