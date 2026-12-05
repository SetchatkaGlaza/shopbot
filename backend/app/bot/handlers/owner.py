"""Команды и кнопки владельца: смена статуса заказа, /stats, /active, /stock."""
from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.filters import Command, Filter
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message, TelegramObject
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import ACTIVE_STATUSES, STATUS_TITLES, Order, Product, Variant
from ...services import orders as order_svc
from ...services import stats
from ...utils import rub, plural
from .. import notify, ui

router = Router(name="owner")
IB = ui.IB


class IsOwner(Filter):
    async def __call__(self, event: TelegramObject, is_owner: bool = False) -> bool:
        return is_owner


router.message.filter(IsOwner())
router.callback_query.filter(IsOwner())


@router.callback_query(ui.StatusCb.filter())
async def change_status(cb: CallbackQuery, callback_data: ui.StatusCb, session: AsyncSession) -> None:
    order = await session.get(Order, callback_data.o)
    if not order:
        await cb.answer("Заказ не найден", show_alert=True)
        return
    s = callback_data.s
    if s == "cancel?":
        await cb.answer()
        await cb.message.edit_reply_markup(reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            IB(text="Да, отменить", callback_data=ui.StatusCb(o=order.id, s="cancelled").pack()),
            IB(text="Нет", callback_data=ui.StatusCb(o=order.id, s="back").pack()),
        ]]))
        return
    if s == "back":
        await cb.answer()
        await cb.message.edit_reply_markup(reply_markup=ui.owner_kb(order))
        return
    try:
        changed = await order_svc.set_status(session, order, s, by="owner")
    except order_svc.OrderError as e:
        await cb.answer(str(e), show_alert=True)
        return
    await cb.answer(f"Статус: {STATUS_TITLES.get(order.status)}" if changed else "Статус уже такой")
    if changed:
        await notify.status_changed(session, order)


@router.message(Command("stats"))
async def cmd_stats(message: Message, session: AsyncSession) -> None:
    b = await stats.today_brief(session)
    active = await order_svc.active_count(session)
    await message.answer(
        "📊 <b>Продажи</b>\n\n"
        f"Сегодня: {b['today_orders']} {plural(b['today_orders'], 'заказ', 'заказа', 'заказов')} на {rub(b['today_revenue'])}\n"
        f"За 7 дней: {b['week_orders']} {plural(b['week_orders'], 'заказ', 'заказа', 'заказов')} на {rub(b['week_revenue'])}\n"
        f"Активных сейчас: {active}\n\nПодробная аналитика в веб-админке.")


@router.message(Command("active"))
async def cmd_active(message: Message, session: AsyncSession) -> None:
    orders = list((await session.execute(
        select(Order).where(Order.status.in_(ACTIVE_STATUSES[1:])).order_by(Order.delivery_date, Order.delivery_slot)
    )).scalars())
    if not orders:
        await message.answer("Активных заказов нет 🎉")
        return
    lines = ["📋 <b>Активные заказы</b>", ""]
    for o in orders[:30]:
        lines.append(f"№{o.number} · {STATUS_TITLES[o.status]} · {rub(o.total)}\n   {escape(ui.delivery_line(o))}")
    await message.answer("\n".join(lines))


@router.message(Command("stock"))
async def cmd_stock(message: Message, session: AsyncSession) -> None:
    rows = (await session.execute(
        select(Variant, Product).join(Product).where(Variant.stock.is_not(None), Product.is_active.is_(True))
        .order_by(Variant.stock))).all()
    low = [(v, p) for v, p in rows if v.free <= 3]
    if not low:
        await message.answer("Остатков достаточно 👍")
        return
    lines = ["📦 <b>Заканчивается</b>", ""]
    for v, p in low[:40]:
        name = f"{p.title}, {v.title}" if v.title else p.title
        lines.append(f"{'🔴' if v.free == 0 else '🟡'} {escape(name)}: {v.free} шт.")
    await message.answer("\n".join(lines))


_ = F
