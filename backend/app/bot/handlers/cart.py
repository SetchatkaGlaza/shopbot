"""Корзина и промокоды."""
from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Customer
from ...services import cart as cart_svc
from ...services import pricing
from .. import ui, views
from . import checkout

router = Router(name="cart")


class PromoState(StatesGroup):
    code = State()


@router.callback_query(ui.CartCb.filter())
async def cart_action(cb: CallbackQuery, callback_data: ui.CartCb, bot: Bot, session: AsyncSession,
                      customer: Customer, state: FSMContext) -> None:
    a = callback_data.a
    chat_id = cb.message.chat.id
    msg = cb.message if cb.message.text is not None else None
    if a == "show":
        await cb.answer()
        await views.show_cart(bot, session, customer, chat_id, state, msg)
    elif a in ("inc", "dec"):
        note = await cart_svc.change(session, customer, callback_data.i, 1 if a == "inc" else -1)
        await cb.answer(note)
        await views.show_cart(bot, session, customer, chat_id, state, msg)
    elif a == "clear":
        await cart_svc.clear(session, customer)
        await cb.answer("Корзина очищена")
        await views.show_cart(bot, session, customer, chat_id, state, msg)
    elif a == "promo":
        await state.set_state(PromoState.code)
        await cb.answer()
        await cb.message.answer("🎟 Напишите промокод одним словом, например <code>PION10</code>.")
    elif a == "unpromo":
        await state.update_data(promo="")
        await cb.answer("Промокод убран")
        await views.show_cart(bot, session, customer, chat_id, state, msg)
    elif a == "checkout":
        await cb.answer()
        await checkout.begin(cb.message, bot, session, customer, state)


@router.message(PromoState.code, F.text)
async def promo_entered(message: Message, bot: Bot, session: AsyncSession, customer: Customer,
                        state: FSMContext) -> None:
    code = message.text.strip().upper()
    lines, t = await cart_svc.totals(session, customer)
    promo, err = await pricing.check_promo(session, code, customer, t.items_total)
    await state.set_state(None)
    if promo is None:
        await message.answer(f"😔 {err or 'Промокод не найден'}. Проверьте написание или продолжите без него.")
    else:
        await state.update_data(promo=promo.code)
        await message.answer(f"✅ Промокод <b>{promo.code}</b> применён." if not err else
                             f"🎟 Промокод <b>{promo.code}</b> сохранён. {err}.")
    await views.show_cart(bot, session, customer, message.chat.id, state)
