"""Каталог: разделы, карточки с листанием, варианты, добавление в корзину."""
from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Customer
from ...services import cart as cart_svc
from ...services import catalog
from .. import ui, views

router = Router(name="catalog")


@router.callback_query(ui.CatCb.filter())
async def open_category(cb: CallbackQuery, callback_data: ui.CatCb, bot: Bot, session: AsyncSession,
                        customer: Customer, state: FSMContext) -> None:
    key = "h" if callback_data.id == 0 else f"c{callback_data.id}"
    await cb.answer()
    await views.show_list(bot, session, customer, cb.message.chat.id, key, msg=cb.message, state=state)


@router.callback_query(ui.ProdCb.filter())
async def open_product(cb: CallbackQuery, callback_data: ui.ProdCb, bot: Bot, session: AsyncSession,
                       customer: Customer, state: FSMContext) -> None:
    await cb.answer()
    d = callback_data
    await views.show_product(bot, session, customer, cb.message.chat.id, d.p, d.l, d.v, d.f, msg=cb.message,
                             state=state)


@router.callback_query(F.data.startswith("nav:"))
async def navigate(cb: CallbackQuery, bot: Bot, session: AsyncSession, customer: Customer,
                   state: FSMContext) -> None:
    _, key, pos = cb.data.split(":", 2)
    extra = (await state.get_data()).get("search_ids") if key == "s" else None
    items = await catalog.products_for(session, key, extra)
    await cb.answer()
    if not items:
        return
    p = items[int(pos) % len(items)]
    await views.show_product(bot, session, customer, cb.message.chat.id, p.id, key, msg=cb.message, state=state)


@router.callback_query(ui.AddCb.filter())
async def add_to_cart(cb: CallbackQuery, callback_data: ui.AddCb, bot: Bot, session: AsyncSession,
                      customer: Customer, state: FSMContext) -> None:
    ok, text = await cart_svc.add(session, customer, callback_data.v)
    if ok:
        n = await views.cart_count(session, customer)
        text = f"Добавили в корзину ✅ Всего товаров: {n}"
    await cb.answer(text, show_alert=not ok)
    # обновляем карточку: счётчик корзины и остаток
    await views.show_product(bot, session, customer, cb.message.chat.id, callback_data.p, callback_data.l,
                             callback_data.v, _photo_idx(cb), msg=cb.message, state=state)


def _photo_idx(cb: CallbackQuery) -> int:
    try:
        for row in cb.message.reply_markup.inline_keyboard:
            for b in row:
                if b.text.startswith("📷 "):
                    return int(b.text[2:].split("/")[0].strip()) - 1
    except (AttributeError, ValueError):
        pass
    return 0
