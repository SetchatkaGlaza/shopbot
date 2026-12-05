"""Оформление заказа: способ получения, дата и интервал, адрес, получатель, телефон, открытка, подтверждение."""
from __future__ import annotations

import re
from datetime import timedelta
from html import escape

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message, ReplyKeyboardRemove
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import DELIVERY_TITLES, Customer
from ...services import cart as cart_svc
from ...services import orders as order_svc
from ...services import shop_settings
from ...utils import human_date, normalize_phone, now_local, rub
from .. import ui, views

router = Router(name="checkout")
IB = ui.IB


class Co(StatesGroup):
    address = State()
    recipient = State()
    phone = State()
    card = State()
    confirm = State()


def _slot_start(slot: str) -> int:
    m = re.match(r"\s*(\d{1,2})", slot)
    return int(m.group(1)) if m else 0


def available_dates(dset: dict) -> list[str]:
    now = now_local()
    out = []
    if any(_slot_start(s) > now.hour + 1 for s in dset.get("slots", [])):
        out.append(now.date().isoformat())
    for i in range(1, int(dset.get("days_ahead") or 3) + 1):
        out.append((now.date() + timedelta(days=i)).isoformat())
    return out


def available_slots(dset: dict, day: str) -> list[tuple[int, str]]:
    now = now_local()
    slots = list(enumerate(dset.get("slots", [])))
    if day == now.date().isoformat():
        slots = [(i, s) for i, s in slots if _slot_start(s) > now.hour + 1]
    return slots


async def _co(state: FSMContext) -> dict:
    return dict((await state.get_data()).get("co") or {})


async def _save(state: FSMContext, **kw) -> dict:
    co = await _co(state)
    co.update(kw)
    await state.update_data(co=co)
    return co


async def begin(message: Message, bot: Bot, session: AsyncSession, customer: Customer, state: FSMContext) -> None:
    lines, t = await cart_svc.totals(session, customer)
    if not lines:
        await message.answer("Корзина пустая. Добавьте букет из каталога 🌷")
        return
    dset = await shop_settings.get(session, "delivery")
    if dset.get("min_order") and t.items_total < int(dset["min_order"]):
        await message.answer(f"Минимальная сумма заказа {rub(int(dset['min_order']))}. Добавьте ещё что-нибудь 🌷")
        return
    await state.set_state(None)
    await state.update_data(co={})
    kb: list[list] = []
    if dset.get("pickup_enabled", True):
        kb.append([IB(text=f"🏠 Самовывоз · бесплатно", callback_data=ui.DelivCb(t="pickup").pack())])
    if dset.get("courier_enabled", True):
        price = int(dset.get("courier_price") or 0)
        free_from = int(dset.get("free_from") or 0)
        after = t.items_total - t.discount
        label = "бесплатно" if free_from and after >= free_from else rub(price)
        kb.append([IB(text=f"🚚 Курьер · {label}", callback_data=ui.DelivCb(t="courier").pack())])
    if dset.get("express_enabled", True) and now_local().hour < int(dset.get("express_until_hour") or 19):
        kb.append([IB(text=f"⚡ Срочно, за 2 часа · {rub(int(dset.get('express_price') or 0))}",
                      callback_data=ui.DelivCb(t="express").pack())])
    kb.append([IB(text="⬅ Назад в корзину", callback_data=ui.CartCb(a="show").pack())])
    text = "Как получить заказ?"
    if dset.get("pickup_enabled", True):
        text += f"\n\n🏠 Самовывоз: {escape(dset.get('pickup_address', ''))}, {escape(dset.get('pickup_hours', ''))}"
    if dset.get("free_from"):
        text += f"\n🚚 Доставка по городу бесплатно от {rub(int(dset['free_from']))}"
    await message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))


@router.callback_query(ui.DelivCb.filter())
async def choose_delivery(cb: CallbackQuery, callback_data: ui.DelivCb, session: AsyncSession,
                          state: FSMContext, customer: Customer) -> None:
    t = callback_data.t
    await cb.answer()
    if t == "express":
        await _save(state, delivery_type=t, delivery_date=now_local().date().isoformat(),
                    delivery_slot="в течение 2 часов")
        await cb.message.edit_text("⚡ Срочная доставка: привезём в течение 2 часов после оплаты.")
        await ask_address(cb.message, session, state)
        return
    await _save(state, delivery_type=t)
    dset = await shop_settings.get(session, "delivery")
    dates = available_dates(dset)
    kb = ui.rows([IB(text=human_date(d).capitalize(), callback_data=ui.DateCb(d=d).pack()) for d in dates], 2)
    title = "Когда подготовить заказ к самовывозу?" if t == "pickup" else "Когда доставить?"
    await cb.message.edit_text(f"{DELIVERY_TITLES[t]}. {title}", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))


@router.callback_query(ui.DateCb.filter())
async def choose_date(cb: CallbackQuery, callback_data: ui.DateCb, session: AsyncSession, state: FSMContext) -> None:
    await _save(state, delivery_date=callback_data.d)
    dset = await shop_settings.get(session, "delivery")
    slots = available_slots(dset, callback_data.d)
    await cb.answer()
    if not slots:
        await cb.message.answer("На этот день свободных интервалов нет, выберите другой.")
        return
    kb = ui.rows([IB(text=s, callback_data=ui.SlotCb(i=i).pack()) for i, s in slots], 2)
    await cb.message.edit_text(f"{human_date(callback_data.d).capitalize()}. Выберите интервал:",
                               reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))


@router.callback_query(ui.SlotCb.filter())
async def choose_slot(cb: CallbackQuery, callback_data: ui.SlotCb, session: AsyncSession, state: FSMContext,
                      customer: Customer) -> None:
    dset = await shop_settings.get(session, "delivery")
    slots = dset.get("slots", [])
    slot = slots[callback_data.i] if 0 <= callback_data.i < len(slots) else ""
    co = await _save(state, delivery_slot=slot)
    await cb.answer()
    icon = "🏠" if co.get("delivery_type") == "pickup" else "🚚"
    await cb.message.edit_text(f"{icon} {DELIVERY_TITLES.get(co.get('delivery_type'), '')}, "
                               f"{human_date(co.get('delivery_date', ''))} {slot}")
    if co.get("delivery_type") == "courier":
        await ask_address(cb.message, session, state)
    else:
        await ask_recipient(cb.message, session, state, customer)


async def ask_address(message: Message, session: AsyncSession, state: FSMContext) -> None:
    texts = await shop_settings.get(session, "texts")
    await state.set_state(Co.address)
    await message.answer(texts["ask_address"])


@router.message(Co.address, F.text)
async def got_address(message: Message, session: AsyncSession, state: FSMContext, customer: Customer) -> None:
    addr = message.text.strip()
    if len(addr) < 5:
        await message.answer("Похоже, адрес неполный. Напишите улицу, дом и квартиру.")
        return
    await _save(state, address=addr[:300])
    await ask_recipient(message, session, state, customer)


async def ask_recipient(message: Message, session: AsyncSession, state: FSMContext, customer: Customer) -> None:
    texts = await shop_settings.get(session, "texts")
    await state.set_state(Co.recipient)
    kb = InlineKeyboardMarkup(inline_keyboard=[[IB(text="🙋 Я получатель", callback_data="co:me")]])
    await message.answer(texts["ask_recipient"], reply_markup=kb)


@router.callback_query(F.data == "co:me")
async def recipient_me(cb: CallbackQuery, session: AsyncSession, state: FSMContext, customer: Customer) -> None:
    await _save(state, recipient_name=customer.first_name or customer.name)
    await cb.answer()
    await cb.message.edit_text(f"🙋 Получатель: {escape(customer.first_name or customer.name)}")
    await ask_phone(cb.message, session, state, customer)


@router.message(Co.recipient, F.text)
async def got_recipient(message: Message, session: AsyncSession, state: FSMContext, customer: Customer) -> None:
    await _save(state, recipient_name=message.text.strip()[:128])
    await ask_phone(message, session, state, customer)


async def ask_phone(message: Message, session: AsyncSession, state: FSMContext, customer: Customer) -> None:
    texts = await shop_settings.get(session, "texts")
    await state.set_state(Co.phone)
    await message.answer(texts["ask_phone"], reply_markup=ui.contact_kb())
    if customer.phone:
        await message.answer("Или оставьте прежний номер:", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            IB(text=f"✅ {customer.phone}", callback_data="co:phone_keep")]]))


async def _phone_done(message: Message, session: AsyncSession, state: FSMContext, phone: str) -> None:
    await _save(state, phone=phone)
    await message.answer(f"📱 Телефон: {phone}", reply_markup=ui.main_menu())
    texts = await shop_settings.get(session, "texts")
    await state.set_state(Co.card)
    await message.answer(texts["ask_card"], reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
        IB(text="Без открытки", callback_data="co:nocard")]]))


@router.message(Co.phone, F.contact)
async def got_contact(message: Message, session: AsyncSession, state: FSMContext) -> None:
    phone = normalize_phone(message.contact.phone_number) or message.contact.phone_number
    await _phone_done(message, session, state, phone)


@router.message(Co.phone, F.text)
async def got_phone_text(message: Message, session: AsyncSession, state: FSMContext) -> None:
    phone = normalize_phone(message.text)
    if not phone:
        await message.answer("Не получилось распознать номер. Пример: +7 900 123-45-67", reply_markup=ui.contact_kb())
        return
    await _phone_done(message, session, state, phone)


@router.callback_query(F.data == "co:phone_keep")
async def phone_keep(cb: CallbackQuery, session: AsyncSession, state: FSMContext, customer: Customer) -> None:
    await cb.answer()
    await _phone_done(cb.message, session, state, customer.phone)


@router.callback_query(F.data == "co:nocard")
async def no_card(cb: CallbackQuery, bot: Bot, session: AsyncSession, state: FSMContext, customer: Customer) -> None:
    await _save(state, card_text="")
    await cb.answer()
    await cb.message.edit_text("💌 Без открытки")
    await show_confirm(cb.message, session, state, customer)


@router.message(Co.card, F.text)
async def got_card(message: Message, session: AsyncSession, state: FSMContext, customer: Customer) -> None:
    text = message.text.strip()
    if len(text) > 300:
        await message.answer("Текст длинноват для открытки: уложитесь, пожалуйста, в 300 символов.")
        return
    await _save(state, card_text=text)
    await show_confirm(message, session, state, customer)


async def show_confirm(message: Message, session: AsyncSession, state: FSMContext, customer: Customer) -> None:
    data = await state.get_data()
    co = data.get("co") or {}
    lines, t = await cart_svc.totals(session, customer, data.get("promo", ""), co.get("delivery_type"))
    if not lines:
        await state.set_state(None)
        await message.answer("Корзина пустая, оформлять нечего 🌷", reply_markup=ui.main_menu())
        return
    dset = await shop_settings.get(session, "delivery")
    await state.set_state(Co.confirm)
    icon = {"pickup": "🏠", "courier": "🚚", "express": "⚡"}.get(co.get("delivery_type"), "🚚")
    when = co.get("delivery_slot") if co.get("delivery_type") == "express" else \
        f"{human_date(co.get('delivery_date', ''))} {co.get('delivery_slot', '')}"
    out = ["<b>Проверьте заказ</b>", ""]
    out += [f"• {escape(ln.title)} × {ln.item.qty} — {rub(ln.sum)}" for ln in lines]
    out.append("")
    out.append(f"{icon} {DELIVERY_TITLES.get(co.get('delivery_type'), '')}, {when}")
    if co.get("delivery_type") == "pickup":
        out.append(f"📍 {escape(dset.get('pickup_address', ''))}")
    elif co.get("address"):
        out.append(f"📍 {escape(co['address'])}")
    out.append(f"🙋 {escape(co.get('recipient_name', ''))} · {escape(co.get('phone', ''))}")
    if co.get("card_text"):
        out.append(f"💌 «{escape(co['card_text'])}»")
    out.append("")
    out.append(f"Товары: {rub(t.items_total)}")
    if t.discount:
        out.append(f"🎟 Скидка {escape(t.promo_code)}: −{rub(t.discount)}")
    if t.promo_error:
        out.append(f"🎟 {escape(t.promo_error)}")
    out.append(f"Доставка: {rub(t.delivery_price) if t.delivery_price else 'бесплатно'}")
    out.append(f"<b>Итого: {rub(t.total)}</b>")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IB(text=f"✅ Подтвердить · {rub(t.total)}", callback_data="co:confirm")],
        [IB(text="✏️ Изменить", callback_data=ui.CartCb(a="checkout").pack()),
         IB(text="✖ Отменить", callback_data="co:cancel")],
    ])
    await message.answer("\n".join(out), reply_markup=kb)


@router.callback_query(F.data == "co:cancel")
async def cancel(cb: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    data.pop("co", None)
    await state.set_state(None)
    await state.set_data(data)
    await cb.answer("Оформление отменено")
    await cb.message.edit_text("Оформление отменено. Товары остались в корзине 🛒")


@router.callback_query(F.data == "co:confirm")
async def confirm(cb: CallbackQuery, bot: Bot, session: AsyncSession, state: FSMContext, customer: Customer) -> None:
    data = await state.get_data()
    co = data.get("co") or {}
    if not co.get("delivery_type") or not co.get("phone"):
        await cb.answer("Данные заказа устарели, начните оформление заново", show_alert=True)
        return
    try:
        order = await order_svc.create_from_cart(session, customer, {**co, "promo_code": data.get("promo", "")})
    except order_svc.OrderError as e:
        await cb.answer(str(e), show_alert=True)
        return
    data.pop("co", None)
    data["promo"] = ""
    await state.set_state(None)
    await state.set_data(data)
    await cb.answer()
    await cb.message.edit_reply_markup(reply_markup=None)
    await views.send_payment(bot, session, order, cb.message.chat.id)


_ = ReplyKeyboardRemove
