from contextlib import suppress
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramBadRequest

from app.models import async_session_maker, UserRepo
from app.keyboards import get_back_to_menu_ikb
from app.states import OracleStates
from app.services.push_scenarios import (
    SCENARIOS_BY_ID,
    build_scenario_response,
    build_yes_no_oracle_answer,
)

router = Router()

SCENARIO_COMMANDS = tuple(s.id for s in SCENARIOS_BY_ID.values())


async def _run_scenario(event: Message | CallbackQuery, scenario_id: str, state: FSMContext):
    user_id = event.from_user.id

    if scenario_id == "yes_no_oracle":
        prompt = (
            "🔮 <b>Оракул Да / Нет</b>\n\n"
            "Сформулируй свой вопрос одним сообщением — и Вселенная даст чёткий ответ:"
        )
        if isinstance(event, CallbackQuery):
            with suppress(TelegramBadRequest):
                await event.message.edit_text(prompt, reply_markup=get_back_to_menu_ikb(), parse_mode="HTML")
            with suppress(TelegramBadRequest):
                await event.answer()
        else:
            await event.answer(prompt, reply_markup=get_back_to_menu_ikb(), parse_mode="HTML")
        await state.set_state(OracleStates.waiting_for_question)
        return

    async with async_session_maker() as session:
        repo = UserRepo(session)
        user = await repo.get_or_create(
            user_id,
            first_name=event.from_user.first_name,
            last_name=event.from_user.last_name,
            username=event.from_user.username,
        )
        await session.commit()

    text = await build_scenario_response(scenario_id, user)
    if isinstance(event, CallbackQuery):
        with suppress(TelegramBadRequest):
            await event.message.edit_text(text, reply_markup=get_back_to_menu_ikb(), parse_mode="HTML")
        with suppress(TelegramBadRequest):
            await event.answer()
    else:
        await event.answer(text, reply_markup=get_back_to_menu_ikb(), parse_mode="HTML")


@router.message(Command(*SCENARIO_COMMANDS))
async def handle_scenario_command(message: Message, state: FSMContext):
    cmd = (message.text or "").split()[0].lstrip("/").split("@")[0]
    if cmd in SCENARIOS_BY_ID:
        await _run_scenario(message, cmd, state)


@router.callback_query(F.data.startswith("push_cmd:"))
async def handle_push_callback(callback: CallbackQuery, state: FSMContext):
    scenario_id = callback.data.split(":", 1)[1]
    if scenario_id in SCENARIOS_BY_ID:
        await _run_scenario(callback, scenario_id, state)


@router.message(OracleStates.waiting_for_question)
async def process_yes_no_question(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("⚠️ Пожалуйста, задай свой вопрос текстом:", reply_markup=get_back_to_menu_ikb())
        return
    question = message.text.strip()
    if len(question) < 3:
        await message.answer("⚠️ Вопрос слишком короткий. Напиши чуть подробнее:", reply_markup=get_back_to_menu_ikb())
        return

    await state.clear()
    answer = build_yes_no_oracle_answer(message.from_user.id, question)
    await message.answer(answer, reply_markup=get_back_to_menu_ikb(), parse_mode="HTML")
