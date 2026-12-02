import asyncio
from contextlib import suppress
from datetime import datetime, date
from typing import Tuple

from aiogram import Router, F, Bot
from aiogram.types import (
    Message, PreCheckoutQuery, LabeledPrice, CallbackQuery,
    InlineKeyboardMarkup, InlineKeyboardButton,
)
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramBadRequest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import (
    TIER_MAX,
    PRICE_FEATURE_UNLOCK_STARS,
    PRICE_SUB_7_DAYS_STARS,
    PRICE_MAX_SUB_STARS,
    PRICE_SUB_FOREVER_STARS,
    TAROT_DAILY_PRICE_STARS,
    TAROT_DAILY_DAYS,
    DAILY_DEFAULT_TIME,
)
from app.models import UserRepo, PaymentsLog, now_utc_naive, async_session_maker
from app.keyboards import get_main_reply_keyboard, get_back_to_menu_ikb
from app.states import TarotTimeStates
from app.services.access import DIVIDER, FEATURE_TITLES
from app.services.subscriptions import grant_or_extend_subscription, to_user_local, get_or_create_user_profile
from app.services.daily_service import (
    get_or_create_daily_settings,
    generate_tarot_demo_block,
    activate_daily_tarot,
)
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
from app.content.texts import (
    TAROT_DAILY_DESC,
    TAROT_DAILY_PAY_BTN,
    TAROT_DAILY_CONFIRMED,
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
        "• 🧬 Ежедневный гороскоп и расклады Таро\n\n"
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


def _build_tarot_buy_keyboard(selected_time: str) -> InlineKeyboardMarkup:
    times = ["09:00", "12:00", "18:00"]
    time_row = [
        InlineKeyboardButton(
            text=(f"✅ {t}" if t == selected_time else t),
            callback_data=f"tarot_set_time:{t}",
        )
        for t in times
    ]
    time_row.append(InlineKeyboardButton(text="✏️ Другое", callback_data="tarot_custom_time"))
    return InlineKeyboardMarkup(inline_keyboard=[
        time_row,
        [InlineKeyboardButton(text=TAROT_DAILY_PAY_BTN, callback_data=f"buy_tarot7:{selected_time}")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="cb_main_menu")],
    ])


@router.callback_query(F.data == "daily_tarot_screen")
async def cb_daily_tarot_screen(callback: CallbackQuery):
    user_id = callback.from_user.id
    async with async_session_maker() as session:
        ds = await get_or_create_daily_settings(session, user_id)
        show_demo = not ds.tarot_demo_shown
        if show_demo:
            ds.tarot_demo_shown = True
        selected_time = ds.tarot_time_local or DAILY_DEFAULT_TIME
        await session.commit()

    if show_demo:
        await callback.message.answer(generate_tarot_demo_block(), parse_mode="HTML")

    text = f"{TAROT_DAILY_DESC}\n\n🕒 Выбрано время: <b>{selected_time}</b>"
    kb = _build_tarot_buy_keyboard(selected_time)
    with suppress(TelegramBadRequest):
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data.startswith("tarot_set_time:"))
async def cb_tarot_set_time(callback: CallbackQuery):
    t = callback.data.split(":", 1)[1]
    async with async_session_maker() as session:
        ds = await get_or_create_daily_settings(session, callback.from_user.id)
        ds.tarot_time_local = t
        await session.commit()

    text = f"{TAROT_DAILY_DESC}\n\n🕒 Выбрано время: <b>{t}</b>"
    with suppress(TelegramBadRequest):
        await callback.message.edit_text(text, reply_markup=_build_tarot_buy_keyboard(t), parse_mode="HTML")
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data == "tarot_custom_time")
async def cb_tarot_custom_time(callback: CallbackQuery, state: FSMContext):
    with suppress(TelegramBadRequest):
        await callback.message.edit_text(
            "🕒 Введи время для ежедневного расклада в формате <b>ЧЧ:ММ</b> (например, <code>08:30</code>):",
            reply_markup=get_back_to_menu_ikb("daily_tarot_screen"),
            parse_mode="HTML",
        )
    await state.set_state(TarotTimeStates.waiting_custom_time)
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.message(TarotTimeStates.waiting_custom_time)
async def process_tarot_custom_time(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("❌ Введи время текстом в формате <b>ЧЧ:ММ</b>:", parse_mode="HTML")
        return
    try:
        h, m = map(int, message.text.strip().split(":"))
        if not (0 <= h <= 23 and 0 <= m <= 59):
            raise ValueError
        t = f"{h:02d}:{m:02d}"
    except Exception:
        await message.answer("❌ Неверный формат. Введи время как <b>ЧЧ:ММ</b> (например, <code>10:15</code>):", parse_mode="HTML")
        return

    async with async_session_maker() as session:
        ds = await get_or_create_daily_settings(session, message.from_user.id)
        ds.tarot_time_local = t
        await session.commit()

    await state.clear()
    text = f"{TAROT_DAILY_DESC}\n\n🕒 Выбрано время: <b>{t}</b>"
    await message.answer(text, reply_markup=_build_tarot_buy_keyboard(t), parse_mode="HTML")


@router.callback_query(F.data.startswith("buy_tarot7:"))
async def cb_buy_tarot7(callback: CallbackQuery, bot: Bot):
    selected_time = callback.data.split(":", 1)[1]
    time_code = selected_time.replace(":", "")
    payload = f"tarot7_{time_code}_{callback.from_user.id}_{int(datetime.now().timestamp())}"
    await create_stars_invoice(
        bot,
        callback.from_user.id,
        payload,
        f"🔮 Ежедневный расклад на {TAROT_DAILY_DAYS} дней",
        f"Ежедневный персональный расклад Таро в {selected_time} на {TAROT_DAILY_DAYS} дней.",
        TAROT_DAILY_PRICE_STARS,
    )
    with suppress(TelegramBadRequest):
        await callback.answer()


@router.callback_query(F.data.startswith("sub_screen:"))
@router.callback_query(F.data == "buy_max")
async def cb_subscription_screen(callback: CallbackQuery):
    if callback.data.startswith("sub_screen:"):
        ctx = callback.data.split(":", 1)[1]
        if ctx not in ("profile", "menu", "expiry", ""):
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
        "Полный доступ: биоритмы, натальная карта, синастрия, Пифагор, гороскоп и расклады Таро.",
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


async def verify_pre_checkout_idempotent(
    session: AsyncSession,
    user_id: int,
    invoice_payload: str,
    amount: int,
    currency: str = "XTR",
) -> Tuple[bool, str]:
    """Idempotent pre_checkout_query check by invoice_payload to prevent double charge on retries."""
    res = await session.execute(
        select(PaymentsLog).where(PaymentsLog.invoice_payload == invoice_payload)
    )
    existing = res.scalar_one_or_none()
    if existing:
        if existing.status == "completed":
            return False, "Этот платёж уже был успешно обработан."
        return True, ""

    log_entry = PaymentsLog(
        user_id=user_id,
        invoice_payload=invoice_payload,
        amount=amount,
        currency=currency,
        status="pre_checkout",
        created_at=now_utc_naive(),
    )
    session.add(log_entry)
    await session.flush()
    return True, ""


@router.pre_checkout_query()
async def pre_checkout_handler(pre_checkout: PreCheckoutQuery):
    async with async_session_maker() as session:
        ok, err_msg = await verify_pre_checkout_idempotent(
            session,
            pre_checkout.from_user.id,
            pre_checkout.invoice_payload,
            pre_checkout.total_amount,
            pre_checkout.currency or "XTR",
        )
        await session.commit()
    if ok:
        await pre_checkout.answer(ok=True)
    else:
        await pre_checkout.answer(ok=False, error_message=err_msg)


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

    reply_text = None
    reply_markup = None
    deliver_pending = False
    pending_user = None
    referrer_to_notify = None

    async with async_session_maker() as session:
        res_plog = await session.execute(
            select(PaymentsLog).where(PaymentsLog.invoice_payload == payload)
        )
        plog = res_plog.scalar_one_or_none()
        if plog and plog.status == "completed":
            return

        repo = UserRepo(session)
        user = await repo.get(user_id)
        if not user:
            await message.answer("❌ Пользователь не найден")
            return

        if not plog:
            plog = PaymentsLog(
                user_id=user_id,
                invoice_payload=payload,
                telegram_charge_id=payment.telegram_payment_charge_id,
                amount=payment.total_amount,
                currency=payment.currency or "XTR",
                status="completed",
                created_at=now_utc_naive(),
            )
            session.add(plog)
        else:
            plog.status = "completed"
            plog.telegram_charge_id = payment.telegram_payment_charge_id

        await repo.log_payment(user_id, payment.telegram_payment_charge_id, payment.total_amount, payload)
        referrer_id = user.referred_by

        if parts[0] == "sub":
            days = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 30
            sub = await grant_or_extend_subscription(session, user_id, days=days, source="payment")
            if referrer_id:
                await repo.award_referral_purchase(referrer_id)
                referrer_to_notify = referrer_id

            prof = await get_or_create_user_profile(session, user_id)
            local_exp = to_user_local(sub.expires_at, prof.timezone) if sub.expires_at else None
            exp_str = "Навсегда" if days >= 36500 else (
                local_exp.strftime("%d.%m.%Y") if local_exp else f"{days} дн."
            )
            reply_text = (
                f"✅ <b>Подписка 👑 MAX успешно активирована!</b>\n\n"
                f"📅 Действует до: <b>{exp_str}</b>\n"
                f"⭐ Списано: <b>{payment.total_amount} Stars</b>\n\n"
                f"Вам открыт полный доступ ко всем расширенным модулям бота!"
            )
            reply_markup = get_main_reply_keyboard(TIER_MAX, user_id)
            deliver_pending = True
            pending_user = user

        elif parts[0] == "tarot7":
            tcode = parts[1] if len(parts) > 1 and len(parts[1]) == 4 else "1200"
            t_local = f"{tcode[:2]}:{tcode[2:]}"
            _, until_str = await activate_daily_tarot(session, user_id, time_local=t_local, days=TAROT_DAILY_DAYS)
            reply_text = (
                f"{TAROT_DAILY_CONFIRMED.format(until_date=until_str)}\n"
                f"🕒 Время рассылки: <b>{t_local}</b>\n"
                f"⭐ Списано: <b>{payment.total_amount} Stars</b>"
            )
            reply_markup = get_main_reply_keyboard(user.effective_tier(), user_id)

        elif parts[0] == "feat":
            feature_key = parts[1] if len(parts) > 1 else "biorhythms"
            hours = 24 if feature_key in ("biorhythms", "compatibility") else None
            await repo.unlock_feature(user_id, feature_key, hours=hours)
            title = FEATURE_TITLES.get(feature_key, "Расширенный блок")
            duration_note = "на 24 часа" if hours else "навсегда"
            reply_text = (
                f"✅ <b>{title} открыт ({duration_note})!</b>\n"
                f"⭐ Списано: <b>{payment.total_amount} Stars</b>"
            )
            reply_markup = get_main_reply_keyboard(user.effective_tier(), user_id)
            deliver_pending = True
            pending_user = user

        if deliver_pending:
            pending_val = user.pending_feature
            user.pending_feature = None
        else:
            pending_val = None

        await session.commit()

    if referrer_to_notify:
        with suppress(Exception):
            await bot.send_message(
                referrer_to_notify,
                "🎉 <b>Ваш реферал оформил подписку 👑 MAX!</b>\n"
                "Вам начислено <b>+5</b> бонусных расчетов! 🌟",
                parse_mode="HTML",
            )

    if reply_text:
        await message.answer(reply_text, reply_markup=reply_markup, parse_mode="HTML")

    if deliver_pending and pending_user and pending_val:
        pending_user.pending_feature = pending_val
        await _deliver_pending_feature(message, pending_user)
