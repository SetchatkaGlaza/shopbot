"""Мои заказы и оценка после доставки."""
from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import STATUS_TITLES, Customer, Order, OrderEvent
from ...services import shop_settings
from ...utils import rub
from .. import ui
from .common import reset_flow

router = Router(name="orders")
IB = ui.IB


async def _orders_kb(session: AsyncSession, customer: Customer) -> tuple[str, InlineKeyboardMarkup | None]:
    orders = list((await session.execute(
        select(Order).where(Order.customer_id == customer.id).order_by(Order.id.desc()).limit(6))).scalars())
    if not orders:
        return "У вас пока нет заказов. Самое время выбрать букет 🌷", InlineKeyboardMarkup(
            inline_keyboard=[[IB(text="💐 В каталог", callback_data="menu:catalog")]])
    kb = [[IB(text=f"№{o.number} · {rub(o.total)} · {STATUS_TITLES.get(o.status, o.status)}",
              callback_data=ui.OrderCb(id=o.id).pack())] for o in orders]
    return "📦 <b>Ваши заказы</b>\nНажмите на заказ, чтобы посмотреть подробности:", InlineKeyboardMarkup(
        inline_keyboard=kb)


@router.message(Command("orders"))
@router.message(F.text == ui.MENU_ORDERS)
async def my_orders(message: Message, session: AsyncSession, customer: Customer, state: FSMContext) -> None:
    await reset_flow(state)
    text, kb = await _orders_kb(session, customer)
    await message.answer(text, reply_markup=kb)


@router.callback_query(F.data == "orders")
async def my_orders_cb(cb: CallbackQuery, session: AsyncSession, customer: Customer) -> None:
    text, kb = await _orders_kb(session, customer)
    await cb.answer()
    await cb.message.edit_text(text, reply_markup=kb)


@router.callback_query(ui.OrderCb.filter(F.a == "show"))
async def show_order(cb: CallbackQuery, callback_data: ui.OrderCb, session: AsyncSession,
                     customer: Customer) -> None:
    o = await session.get(Order, callback_data.id)
    if not o or o.customer_id != customer.id:
        await cb.answer("Заказ не найден", show_alert=True)
        return
    dset = await shop_settings.get(session, "delivery")
    kb: list[list] = []
    if o.status == "new":
        kb.append([IB(text=f"💳 Оплатить {rub(o.total)}", callback_data=ui.OrderCb(id=o.id, a="pay").pack())])
    if o.status == "done" and o.rating is None:
        kb.append(ui.rating_kb(o.id).inline_keyboard[0])
    kb.append([IB(text="⬅ Все заказы", callback_data="orders")])
    await cb.answer()
    await cb.message.edit_text(ui.order_text(o, pickup_address=dset.get("pickup_address", "")),
                               reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))


@router.callback_query(ui.RateCb.filter())
async def rate(cb: CallbackQuery, callback_data: ui.RateCb, session: AsyncSession, customer: Customer) -> None:
    o = await session.get(Order, callback_data.o)
    if not o or o.customer_id != customer.id or o.status != "done":
        await cb.answer()
        return
    first = o.rating is None
    o.rating = max(1, min(5, callback_data.r))
    if first:
        o.events.append(OrderEvent(status=o.status, by="bot", note=f"Оценка покупателя: {o.rating} из 5"))
    texts = await shop_settings.get(session, "texts")
    await cb.answer("Спасибо!")
    stars = "⭐" * o.rating
    await cb.message.edit_text(f"{cb.message.text or ''}\n\nВаша оценка: {stars}\n{texts['thanks_rating']}")
