"""Экраны бота, которые открываются из разных мест: каталог, карточка товара, корзина, оплата."""
from __future__ import annotations

import logging
from html import escape

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import FSInputFile, InputMediaPhoto, LabeledPrice, Message
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..models import CartItem, Customer, Order, Product
from ..services import cart as cart_svc
from ..services import catalog, payments, shop_settings
from ..services.receipt import receipt_for_order
from ..utils import rub
from . import ui

log = logging.getLogger("shopbot.views")


async def cart_count(session: AsyncSession, customer: Customer) -> int:
    return int(await session.scalar(
        select(func.coalesce(func.sum(CartItem.qty), 0)).where(CartItem.customer_id == customer.id)) or 0)


async def _replace_or_send(bot: Bot, chat_id: int, msg: Message | None, text: str, kb) -> Message:
    """Правит текстовое сообщение или отправляет новое (если исходное было с фото)."""
    if msg is not None and msg.text is not None:
        try:
            return await bot.edit_message_text(text=text, chat_id=chat_id, message_id=msg.message_id, reply_markup=kb)
        except TelegramBadRequest as e:
            if "not modified" in str(e):
                return msg
    return await bot.send_message(chat_id, text, reply_markup=kb)


async def show_catalog(bot: Bot, session: AsyncSession, customer: Customer, chat_id: int,
                       msg: Message | None = None) -> None:
    texts = await shop_settings.get(session, "texts")
    cats = await catalog.categories(session)
    hits = await catalog.products_for(session, "h")
    kb = ui.catalog_kb(cats, await cart_count(session, customer), with_hits=bool(hits))
    await _replace_or_send(bot, chat_id, msg, texts["catalog"], kb)


def photo_input(p: Product, name: str):
    if not settings.emulator and (p.tg_file_ids or {}).get(name):
        return p.tg_file_ids[name]
    return FSInputFile(settings.media_dir / name)


async def show_product(bot: Bot, session: AsyncSession, customer: Customer, chat_id: int, product_id: int,
                       list_key: str = "", variant_id: int = 0, photo_idx: int = 0, msg: Message | None = None,
                       state: FSMContext | None = None) -> bool:
    p = await session.get(Product, product_id)
    if not p or not p.is_active or not p.variants:
        await bot.send_message(chat_id, "Этот товар больше недоступен. Посмотрите другие в каталоге 🌷")
        return False
    extra = (await state.get_data()).get("search_ids") if state and list_key == "s" else None
    ids = [x.id for x in await catalog.products_for(session, list_key, extra)] if list_key else []
    if p.id not in ids:
        ids, list_key = [p.id], ""
    pos = ids.index(p.id)
    v = next((x for x in p.variants if x.id == variant_id), None) or \
        next((x for x in p.variants if x.free > 0), p.variants[0])
    photos = p.photos or []
    photo_idx = photo_idx % len(photos) if photos else 0
    caption = ui.product_caption(p, v)
    kb = ui.product_kb(p, v, list_key, pos, len(ids), photo_idx, await cart_count(session, customer))
    await cart_svc.track(session, customer.tg_id, "view", p.id)

    sent: Message | None = None
    if photos:
        name = photos[photo_idx]
        media = photo_input(p, name)
        if msg is not None and msg.photo:
            try:
                sent = await bot.edit_message_media(media=InputMediaPhoto(media=media, caption=caption),
                                                    chat_id=chat_id, message_id=msg.message_id, reply_markup=kb)
            except TelegramBadRequest as e:
                if "not modified" in str(e):
                    return True
                sent = None
        if sent is None or sent is True:
            if msg is not None and msg.photo:
                try:
                    await bot.delete_message(chat_id, msg.message_id)
                except TelegramBadRequest:
                    pass
            sent = await bot.send_photo(chat_id, media, caption=caption, reply_markup=kb)
        if not settings.emulator and isinstance(sent, Message) and sent.photo and not (p.tg_file_ids or {}).get(name):
            p.tg_file_ids = {**(p.tg_file_ids or {}), name: sent.photo[-1].file_id}
    else:
        target = None
        if msg is not None and msg.photo:
            try:
                await bot.delete_message(chat_id, msg.message_id)
            except TelegramBadRequest:
                pass
        elif msg is not None and _is_card(msg):
            target = msg
        await _replace_or_send(bot, chat_id, target, caption, kb)
    return True


def _is_card(msg: Message) -> bool:
    try:
        return any((b.callback_data or "").startswith(("add:", "p:", "nav:")) for row in msg.reply_markup.inline_keyboard
                   for b in row)
    except AttributeError:
        return False


async def show_list(bot: Bot, session: AsyncSession, customer: Customer, chat_id: int, list_key: str,
                    msg: Message | None = None, state: FSMContext | None = None) -> None:
    extra = (await state.get_data()).get("search_ids") if state and list_key == "s" else None
    items = await catalog.products_for(session, list_key, extra)
    if not items:
        await bot.send_message(chat_id, "Здесь пока пусто. Загляните в другие разделы 🌷")
        return
    edit = msg if msg is not None and (msg.photo or _is_card(msg)) else None
    await show_product(bot, session, customer, chat_id, items[0].id, list_key, msg=edit, state=state)


async def show_cart(bot: Bot, session: AsyncSession, customer: Customer, chat_id: int, state: FSMContext,
                    msg: Message | None = None) -> None:
    data = await state.get_data()
    promo = data.get("promo", "")
    lines, t = await cart_svc.totals(session, customer, promo)
    if not lines:
        texts = await shop_settings.get(session, "texts")
        kb = ui.InlineKeyboardMarkup(inline_keyboard=[[ui.IB(text="💐 В каталог", callback_data="menu:catalog")]])
        await _replace_or_send(bot, chat_id, msg, texts["cart_empty"], kb)
        return
    await _replace_or_send(bot, chat_id, msg, ui.cart_text(lines, t), ui.cart_kb(lines, t, bool(promo)))


async def send_payment(bot: Bot, session: AsyncSession, order: Order, chat_id: int) -> None:
    """Сообщение со ссылкой на оплату и (если доступно) счёт Telegram Payments."""
    minutes = settings.payment_timeout_min
    text = (f"Заказ №{order.number} оформлен ✅\nСумма к оплате: <b>{rub(order.total)}</b>\n"
            f"Букет забронирован на {minutes} мин. Выберите удобный способ оплаты:")
    url, label = "", ""
    if settings.yookassa_enabled:
        try:
            pid, url = await payments.create_yookassa_payment(order, return_url=ui.deep_link(f"paid_{order.id}"))
            order.payment_id = pid
            label = "💳 Карта, СБП, SberPay"
        except Exception:  # noqa: BLE001
            log.exception("ЮKassa: не удалось создать платёж")
    elif not settings.payments_provider_token:
        url, label = payments.demo_url(order), "💳 Оплатить картой или СБП (демо)"
    if url:
        kb = ui.InlineKeyboardMarkup(inline_keyboard=[[ui.IB(text=label, url=url)]])
        try:
            await bot.send_message(chat_id, text, reply_markup=kb)
        except TelegramBadRequest:
            # Telegram не принимает кнопки со ссылкой на localhost: показываем ссылку текстом
            await bot.send_message(chat_id, f"{text}\n\n{escape(label)}: {escape(url)}")
    else:
        await bot.send_message(chat_id, text)
    if settings.payments_provider_token or settings.emulator:
        receipt = receipt_for_order(order)
        prices = []
        for it in receipt["items"]:
            qty = int(it["quantity"].split(".")[0])
            r, k = it["amount"]["value"].split(".")
            label_txt = it["description"] if qty == 1 else f"{it['description']} × {qty}"
            prices.append(LabeledPrice(label=label_txt[:32], amount=(int(r) * 100 + int(k)) * qty))
        shop = await shop_settings.get(session, "shop")
        await bot.send_invoice(
            chat_id=chat_id,
            title=f"Заказ №{order.number}",
            description=f"{shop['name']} · {', '.join(i.title for i in order.items)}"[:255],
            payload=payments.invoice_payload(order),
            provider_token=settings.payments_provider_token or None,
            currency="RUB",
            prices=prices,
            provider_data=payments.provider_data(order),
        )
