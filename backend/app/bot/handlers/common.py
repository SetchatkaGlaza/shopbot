"""/start, главное меню, контакты, ошибки."""
from __future__ import annotations

import logging
import traceback

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, ErrorEvent, Message
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Customer
from ...services import cart as cart_svc
from ...services import pricing, shop_settings
from ...services.shop_settings import fmt
from .. import notify, ui, views

router = Router(name="common")
log = logging.getLogger("shopbot.bot")


async def reset_flow(state: FSMContext) -> None:
    """Выходим из пошаговых сценариев, но сохраняем промокод и результаты поиска."""
    data = await state.get_data()
    await state.set_state(None)
    data.pop("co", None)
    await state.set_data(data)


@router.message(CommandStart())
async def start(message: Message, command: CommandObject, bot: Bot, session: AsyncSession, customer: Customer,
                state: FSMContext, is_new_customer: bool) -> None:
    await reset_flow(state)
    payload = (command.args or "").strip()
    await cart_svc.track(session, customer.tg_id, "start", payload[:64])
    if payload and not payload.startswith(("p_", "paid_")) and (is_new_customer or not customer.source):
        customer.source = payload[:64]
    texts = await shop_settings.get(session, "texts")
    if payload.startswith("paid_"):
        await message.answer("Спасибо! Как только платёж подтвердится, мы пришлём сообщение 🌸",
                             reply_markup=ui.main_menu())
        return
    await message.answer(fmt(texts["welcome"], name=message.from_user.first_name or ""), reply_markup=ui.main_menu())
    if payload.startswith("promo_"):
        code = payload[6:].upper()
        promo, err = await pricing.check_promo(session, code, customer, 10**9)
        if promo and not err:
            await state.update_data(promo=promo.code)
            await message.answer(f"🎟 Промокод <b>{promo.code}</b> сохранён и применится в корзине."
                                 + (f"\n{promo.description}" if promo.description else ""))
        else:
            await message.answer(f"🎟 Промокод {code} не подошёл: {err.lower() if err else 'не найден'}.")
    if payload.startswith("p_") and payload[2:].isdigit():
        await views.show_product(bot, session, customer, message.chat.id, int(payload[2:]))
        return
    await views.show_catalog(bot, session, customer, message.chat.id)


@router.message(Command("catalog"))
@router.message(F.text == ui.MENU_CATALOG)
async def catalog_cmd(message: Message, bot: Bot, session: AsyncSession, customer: Customer,
                      state: FSMContext) -> None:
    await reset_flow(state)
    await views.show_catalog(bot, session, customer, message.chat.id)


@router.message(Command("cart"))
@router.message(F.text == ui.MENU_CART)
async def cart_cmd(message: Message, bot: Bot, session: AsyncSession, customer: Customer, state: FSMContext) -> None:
    await reset_flow(state)
    await views.show_cart(bot, session, customer, message.chat.id, state)


@router.message(Command("help"))
@router.message(F.text == ui.MENU_HELP)
async def help_cmd(message: Message, session: AsyncSession, state: FSMContext) -> None:
    await reset_flow(state)
    shop = await shop_settings.get(session, "shop")
    dset = await shop_settings.get(session, "delivery")
    texts = await shop_settings.get(session, "texts")
    await message.answer(fmt(texts["contacts"], **shop, pickup_address=dset.get("pickup_address", "")),
                         reply_markup=ui.main_menu())


@router.message(F.text == "✖ Отменить оформление")
async def cancel_flow(message: Message, state: FSMContext) -> None:
    await reset_flow(state)
    await message.answer("Оформление отменено. Товары остались в корзине.", reply_markup=ui.main_menu())


@router.callback_query(F.data == "menu:catalog")
async def cb_catalog(cb: CallbackQuery, bot: Bot, session: AsyncSession, customer: Customer,
                     state: FSMContext) -> None:
    await reset_flow(state)
    await views.show_catalog(bot, session, customer, cb.message.chat.id,
                             cb.message if cb.message and cb.message.text is not None else None)
    await cb.answer()


@router.callback_query(F.data == "noop")
async def cb_noop(cb: CallbackQuery) -> None:
    await cb.answer()


@router.errors()
async def on_error(event: ErrorEvent) -> bool:
    log.exception("Ошибка в обработчике", exc_info=event.exception)
    await notify.error_to_owner("".join(traceback.format_exception_only(type(event.exception), event.exception)))
    upd = event.update
    try:
        if upd.callback_query:
            await upd.callback_query.answer("Что-то пошло не так, попробуйте ещё раз", show_alert=True)
        elif upd.message:
            await upd.message.answer("Что-то пошло не так 😔 Попробуйте ещё раз или напишите нам: /help")
    except Exception:  # noqa: BLE001
        pass
    return True
