import asyncio
from contextlib import suppress
from datetime import datetime, date
from aiogram import Router, F, Bot
from aiogram.types import (
    Message, PreCheckoutQuery, LabeledPrice, CallbackQuery,
    InlineKeyboardMarkup, InlineKeyboardButton,
)
from aiogram.exceptions import TelegramBadRequest

from app.config import (
    TIER_MAX,
    PRICE_FEATURE_UNLOCK_STARS,
    PRICE_SUB_7_DAYS_STARS,
    PRICE_MAX_SUB_STARS,
    PRICE_SUB_FOREVER_STARS,
)
from app.models import UserRepo, async_session_maker
from app.keyboards import get_main_reply_keyboard, get_back_to_menu_ikb
from app.services.access import DIVIDER, FEATURE_TITLES
from app.services.math import (
    calculate_pythagoras_square,
    calculate_compatibility,
    calculate_destiny_arcanum,
    calculate_natal_chart,
)
from app.services.renderers import (
    render_biorhythms_dashboard,
    render_pythagoras_dashboard,
    render_compatibility_dashboard,
    render_tarot_dashboard,
    render_natal_dashboard,
)

router = Router()


async def create_stars_invoice(
    bot: Bot, user_id: int, payload: str, title: str, description: str, stars_amount: int
) -> None:
    await bot.send_invoice(
        chat_id=user_id,
        title=title,
        description=description,
        payload=payload,
        currency="XTR",
        prices=[LabeledPrice(label=title, amount=stars_amount)],
        provider_token="",
    )


def build_subscription_screen() -> tuple[str, InlineKeyboardMarkup]:
    text = (
        f"👑 <b>Подписка MAX — Полный доступ ко всем модулям</b>\n"
        f"{DIVIDER}\n"
        "<b>Что входит в подписку:</b>\n"
        "• ⚡ Безлимитный доступ к расширенным биоритмам и критическим дням\n"
        "• 🌌 Полный разбор натальной карты, домов и кармических узлов\n"
        "• 💞 Детальная синастрия (совместимость) без ограничений\n"
        "• 📐 Полная расшифровка Квадрата Пифагора (все 9 ячеек и линии)\n"
        "• 🧬 Глубокие расклады Таро на 3 карты\n\n"
        "<blockquote>Выбери удобный тариф в Telegram Stars — доступ откроется мгновенно.</blockquote>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"⚡ 7 дней — {PRICE_SUB_7_DAYS_STARS} ⭐", callback_data="buy_sub:7")],
        [InlineKeyboardButton(text=f"💎 30 дней — {PRICE_MAX_SUB_STARS} ⭐ (Хит)", callback_data="buy_sub:30")],
        [InlineKeyboardButton(text=f"👑 Навсегда — {PRICE_SUB_FOREVER_STARS} ⭐", callback_data="buy_sub:36500")],
        [InlineKeyboardButton(text="🎟️ Ввести промокод", callback_data="enter_promo")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="cb_main_menu")],
    ])
    return text, kb


@router.callback_query(F.data.startswith("sub_screen:"))
@router.callback_query(F.data == "buy_max")
async def cb_subscription_screen(callback: CallbackQuery):
    if callback.data.startswith("sub_screen:"):
        ctx = callback.data.split(":", 1)[1]
        if ctx not in ("profile", "menu", ""):
            async with async_session_maker() as session:
                repo = UserRepo(session)
                await repo.set_pending_feature(callback.from_user.id, ctx)
                await session.commit()

    text, kb = build_subscription_screen()
    with suppress(TelegramBadRequest):
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data.startswith("buy_sub:"))
async def cb_buy_subscription(callback: CallbackQuery, bot: Bot):
    days = int(callback.data.split(":", 1)[1])
    price_map = {
        7: (PRICE_SUB_7_DAYS_STARS, "⚡ Подписка MAX на 7 дней"),
        30: (PRICE_MAX_SUB_STARS, "💎 Подписка MAX на 30 дней"),
        36500: (PRICE_SUB_FOREVER_STARS, "👑 Подписка MAX Навсегда"),
    }
    stars, title = price_map.get(days, (PRICE_MAX_SUB_STARS, "💎 Подписка MAX на 30 дней"))
    payload = f"sub_{days}_{callback.from_user.id}_{int(datetime.now().timestamp())}"
    await create_stars_invoice(
        bot,
        callback.from_user.id,
        payload,
        title,
        "Полный доступ: биоритмы, натальная карта, синастрия, Пифагор и глубокие расклады Таро.",
        stars,
    )
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data.startswith("unlock_feat:"))
async def cb_unlock_feature(callback: CallbackQuery, bot: Bot):
    ctx = callback.data.split(":", 1)[1]
    feature_key = ctx.split(":", 1)[0]

    async with async_session_maker() as session:
        repo = UserRepo(session)
        await repo.set_pending_feature(callback.from_user.id, ctx)
        await session.commit()

    title = FEATURE_TITLES.get(feature_key, "Расширенный анализ")
    payload = f"feat_{feature_key}_{callback.from_user.id}_{int(datetime.now().timestamp())}"
    await create_stars_invoice(
        bot,
        callback.from_user.id,
        payload,
        f"⚡ {title}",
        "Разовая разблокировка расширенного анализа выбранного раздела.",
        PRICE_FEATURE_UNLOCK_STARS,
    )
    with suppress(TelegramBadRequest):
        await callback.answer()


# Backward compatibility handlers for legacy buttons
@router.callback_query(F.data == "buy_pythagoras")
async def cb_buy_pythagoras(callback: CallbackQuery, bot: Bot):
    callback.data = "unlock_feat:pythagoras"
    await cb_unlock_feature(callback, bot)


@router.callback_query(F.data == "buy_compatibility")
async def cb_buy_compatibility(callback: CallbackQuery, bot: Bot):
    callback.data = "unlock_feat:compatibility"
    await cb_unlock_feature(callback, bot)


@router.callback_query(F.data == "buy_natal")
async def cb_buy_natal(callback: CallbackQuery, bot: Bot):
    callback.data = "unlock_feat:natal"
    await cb_unlock_feature(callback, bot)


@router.callback_query(F.data == "buy_arcanum")
async def cb_buy_arcanum(callback: CallbackQuery, bot: Bot):
    callback.data = "unlock_feat:tarot"
    await cb_unlock_feature(callback, bot)


@router.pre_checkout_query()
async def pre_checkout_handler(pre_checkout: PreCheckoutQuery):
    await pre_checkout.answer(ok=True)


async def _deliver_pending_feature(message: Message, user) -> None:
    pending = getattr(user, "pending_feature", None)
    if not pending or not user.dob:
        return

    parts = pending.split(":", 1)
    fkey = parts[0]
    extra = parts[1] if len(parts) > 1 else ""
    text = None

    if fkey == "biorhythms":
        text = render_biorhythms_dashboard(user.dob, user.zodiac_sign or "aries", extended=True)
    elif fkey == "pythagoras":
        square = calculate_pythagoras_square(user.dob)
        text = render_pythagoras_dashboard(square, extended=True)
    elif fkey == "tarot":
        arcanum = user.destiny_arcanum or calculate_destiny_arcanum(user.dob)
        text = render_tarot_dashboard(user.user_id, arcanum, user.dob, extended=True)
    elif fkey == "compatibility" and extra:
        try:
            partner_dob = date.fromisoformat(extra)
            comp = calculate_compatibility(user.dob, partner_dob)
            text = render_compatibility_dashboard(comp, extended=True)
        except Exception:
            text = None
    elif fkey == "natal" and user.birth_time and user.birth_city:
        try:
            natal = await asyncio.to_thread(calculate_natal_chart, user.dob, user.birth_time, user.birth_city)
            text = render_natal_dashboard(natal, extended=True)
        except Exception:
            text = None

    if text:
        if len(text) > 4000:
            text = text[:3990] + "\n…"
        await message.answer(text, reply_markup=get_back_to_menu_ikb(), parse_mode="HTML")


@router.message(F.successful_payment)
async def successful_payment_handler(message: Message, bot: Bot):
    payment = message.successful_payment
    user_id = message.from_user.id
    payload = payment.invoice_payload
    parts = payload.split("_")

    async with async_session_maker() as session:
        repo = UserRepo(session)
        user = await repo.get(user_id)
        if not user:
            await message.answer("❌ Пользователь не найден")
            return

        referrer_id = user.referred_by

        if parts[0] == "sub":
            days = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 30
            await repo.grant_max_subscription(user_id, days=days)
            user.expiry_notified_at = None
            await repo.log_payment(user_id, payment.telegram_payment_charge_id, payment.total_amount, payload)

            if referrer_id:
                await repo.award_referral_purchase(referrer_id)
                with suppress(Exception):
                    await bot.send_message(
                        referrer_id,
                        "🎉 <b>Ваш реферал оформил подписку 👑 MAX!</b>\n"
                        "Вам начислено <b>+5</b> бонусных расчетов! 🌟",
                        parse_mode="HTML",
                    )

            await session.commit()
            user = await repo.get(user_id)
            exp_str = "Навсегда" if days >= 36500 else (
                user.max_expires_at.strftime("%d.%m.%Y") if user.max_expires_at else f"{days} дн."
            )
            await message.answer(
                f"✅ <b>Подписка 👑 MAX успешно активирована!</b>\n\n"
                f"📅 Действует: <b>{exp_str}</b>\n"
                f"⭐ Списано: <b>{payment.total_amount} Stars</b>\n\n"
                f"Вам открыт полный доступ ко всем расширенным модулям бота!",
                reply_markup=get_main_reply_keyboard(TIER_MAX, user_id),
                parse_mode="HTML",
            )
            await _deliver_pending_feature(message, user)
            await repo.set_pending_feature(user_id, None)
            await session.commit()

        elif parts[0] == "feat":
            feature_key = parts[1] if len(parts) > 1 else "biorhythms"
            hours = 24 if feature_key in ("biorhythms", "compatibility") else None
            await repo.unlock_feature(user_id, feature_key, hours=hours)
            await repo.log_payment(user_id, payment.telegram_payment_charge_id, payment.total_amount, payload)
            await session.commit()

            user = await repo.get(user_id)
            title = FEATURE_TITLES.get(feature_key, "Расширенный блок")
            duration_note = "на 24 часа" if hours else "навсегда"
            await message.answer(
                f"✅ <b>{title} открыт ({duration_note})!</b>\n"
                f"⭐ Списано: <b>{payment.total_amount} Stars</b>",
                reply_markup=get_main_reply_keyboard(user.effective_tier(), user_id),
                parse_mode="HTML",
            )
            await _deliver_pending_feature(message, user)
            await repo.set_pending_feature(user_id, None)
            await session.commit()
