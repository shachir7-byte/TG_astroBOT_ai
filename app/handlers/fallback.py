from aiogram import Router
from aiogram.types import Message
from aiogram.filters import Command

router = Router()


@router.message(Command("help"))
async def cmd_help_fallback(message: Message):
    await message.answer(
        "ℹ️ <b>Справка и навигация по боту:</b>\n\n"
        "• /start — Перейти в Главное меню\n"
        "• /profile — Открыть Мой профиль\n\n"
        "Используйте удобные кнопки меню внизу экрана для навигации.",
        parse_mode="HTML"
    )


@router.message()
async def fallback_unknown_handler(message: Message):
    await message.answer(
        "❌ <b>Такой команды не существует.</b>\n\n"
        "Нажмите /start или /help для просмотра всех доступных функций.",
        parse_mode="HTML"
    )
