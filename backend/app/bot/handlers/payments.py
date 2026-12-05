"""Telegram Payments: проверка перед списанием и подтверждение оплаты."""
from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, Message, PreCheckoutQuery
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Customer, Order, Variant
from ...services import orders as order_svc
from .. import notify, ui, views

router = Router(name="payments")


def _order_id(payload: str) -> int | None:
    if payload.startswith("order:") and payload[6:].isdigit():
        return int(payload[6:])
    return None


async def can_pay(session: AsyncSession, order: Order | None, amount: int) -> str:
    """Пустая строка = можно списывать деньги, иначе текст ошибки для покупателя."""
    if order is None:
        return "Заказ не найден"
    if order.paid_at is not None:
        return "Этот заказ уже оплачен"
    if order.total != amount:
        return "Сумма заказа изменилась, оформите его заново"
    if order.status == "cancelled":
        # бронь снята: разрешаем оплату, только если товар всё ещё есть
        for it in order.items:
            v = await session.get(Variant, it.variant_id) if it.variant_id else None
            if v is None or (v.stock is not None and v.free < it.qty):
                return "Бронь истекла, и этот букет уже закончился. Оформите заказ заново"
    elif order.status != "new":
        return "Заказ нельзя оплатить"
    return ""


@router.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery, session: AsyncSession) -> None:
    oid = _order_id(q.invoice_payload)
    order = await session.get(Order, oid) if oid else None
    if order and order.customer and order.customer.tg_id != q.from_user.id:
        order = None
    err = await can_pay(session, order, q.total_amount)
    await q.answer(ok=not err, error_message=err or None)


@router.message(F.successful_payment)
async def paid(message: Message, session: AsyncSession) -> None:
    sp = message.successful_payment
    oid = _order_id(sp.invoice_payload)
    order = await session.get(Order, oid) if oid else None
    if order is None:
        return
    if await order_svc.mark_paid(session, order, "telegram", sp.telegram_payment_charge_id):
        await notify.order_paid(session, order)


@router.callback_query(ui.OrderCb.filter(F.a == "pay"))
async def pay_again(cb: CallbackQuery, callback_data: ui.OrderCb, bot: Bot, session: AsyncSession,
                    customer: Customer) -> None:
    order = await session.get(Order, callback_data.id)
    if not order or order.customer_id != customer.id:
        await cb.answer("Заказ не найден", show_alert=True)
        return
    if order.paid_at is not None:
        await cb.answer("Заказ уже оплачен ✅", show_alert=True)
        return
    if order.status != "new":
        await cb.answer("Бронь снята. Оформите заказ заново из корзины", show_alert=True)
        return
    await cb.answer()
    await views.send_payment(bot, session, order, cb.message.chat.id)
