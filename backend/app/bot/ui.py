"""Тексты и клавиатуры бота."""
from __future__ import annotations

from html import escape

from aiogram.filters.callback_data import CallbackData
from aiogram.types import (
    InlineKeyboardButton as IB, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup,
)

from ..config import settings
from ..models import DELIVERY_TITLES, STATUS_TITLES, Category, Order, Product, Variant
from ..services.cart import CartLine
from ..services.pricing import Totals
from ..utils import human_date, rub

# ---------- callback data ----------


class CatCb(CallbackData, prefix="c"):
    id: int


class ProdCb(CallbackData, prefix="p"):
    p: int          # id товара
    l: str = ""     # список: c<id> раздел, h хиты, n новинки, s поиск  # noqa: E741
    v: int = 0      # выбранный вариант
    f: int = 0      # номер фото


class AddCb(CallbackData, prefix="add"):
    v: int
    p: int
    l: str = ""  # noqa: E741


class CartCb(CallbackData, prefix="cart"):
    a: str          # show | inc | dec | clear | promo | unpromo | checkout
    i: int = 0


class DelivCb(CallbackData, prefix="dl"):
    t: str


class DateCb(CallbackData, prefix="dd"):
    d: str


class SlotCb(CallbackData, prefix="ds"):
    i: int


class OrderCb(CallbackData, prefix="o"):
    id: int
    a: str = "show"  # show | pay | cancel


class RateCb(CallbackData, prefix="rate"):
    o: int
    r: int


class StatusCb(CallbackData, prefix="st"):
    o: int
    s: str


MENU_CATALOG = "💐 Каталог"
MENU_CART = "🛒 Корзина"
MENU_ORDERS = "📦 Мои заказы"
MENU_SEARCH = "🔍 Поиск"
MENU_HELP = "💬 Связаться"
MENU_TEXTS = (MENU_CATALOG, MENU_CART, MENU_ORDERS, MENU_SEARCH, MENU_HELP)


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text=MENU_CATALOG), KeyboardButton(text=MENU_CART)],
        [KeyboardButton(text=MENU_ORDERS), KeyboardButton(text=MENU_SEARCH)],
        [KeyboardButton(text=MENU_HELP)],
    ], resize_keyboard=True, is_persistent=True, input_field_placeholder="Название букета или вопрос")


def contact_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="📱 Отправить мой номер", request_contact=True)],
                                         [KeyboardButton(text="✖ Отменить оформление")]],
                               resize_keyboard=True, one_time_keyboard=True)


def rows(buttons: list[IB], width: int) -> list[list[IB]]:
    return [buttons[i:i + width] for i in range(0, len(buttons), width)]


def catalog_kb(categories: list[Category], cart_count: int = 0, with_hits: bool = True) -> InlineKeyboardMarkup:
    kb = rows([IB(text=f"{c.emoji} {c.title}".strip(), callback_data=CatCb(id=c.id).pack()) for c in categories], 3)
    extra = []
    if with_hits:
        extra.append(IB(text="🔥 Хиты недели", callback_data=CatCb(id=0).pack()))
    extra.append(IB(text=f"🛒 Корзина{f' · {cart_count}' if cart_count else ''}", callback_data=CartCb(a="show").pack()))
    kb.append(extra)
    return InlineKeyboardMarkup(inline_keyboard=kb)


# ---------- карточка товара ----------

def stock_text(v: Variant) -> str:
    if v.stock is None:
        return "в наличии"
    if v.free <= 0:
        return "нет в наличии"
    if v.free <= 3:
        return f"осталось {v.free} шт."
    return "в наличии"


def product_caption(p: Product, v: Variant) -> str:
    badges = []
    if p.is_hit:
        badges.append("🔥 Хит")
    if p.is_new:
        badges.append("✨ Новинка")
    if v.old_price and v.old_price > v.price:
        badges.append(f"−{round((v.old_price - v.price) * 100 / v.old_price)}%")
    head = f"<b>{escape(p.title)}</b>"
    if badges:
        head += "  " + " · ".join(badges)
    price = f"<b>{rub(v.price)}</b>"
    if v.old_price and v.old_price > v.price:
        price += f" <s>{rub(v.old_price)}</s>"
    lines = [head]
    if p.description:
        lines.append(escape(p.description))
    lines.append(f"{price} · {stock_text(v)}")
    return "\n".join(lines)


def product_kb(p: Product, v: Variant, list_key: str, pos: int, total: int, photo_idx: int,
               cart_count: int) -> InlineKeyboardMarkup:
    kb: list[list[IB]] = []
    if len(p.variants) > 1:
        kb += rows([IB(text=("✓ " if x.id == v.id else "") + (x.title or "Стандарт"),
                       callback_data=ProdCb(p=p.id, l=list_key, v=x.id, f=photo_idx).pack()) for x in p.variants], 3)
    if v.free > 0:
        kb.append([IB(text=f"🛒 В корзину · {rub(v.price)}", callback_data=AddCb(v=v.id, p=p.id, l=list_key).pack())])
    else:
        kb.append([IB(text="Нет в наличии", callback_data="noop")])
    nav: list[IB] = []
    photos = len(p.photos or [])
    if photos > 1:
        nav.append(IB(text=f"📷 {photo_idx + 1}/{photos}",
                      callback_data=ProdCb(p=p.id, l=list_key, v=v.id, f=(photo_idx + 1) % photos).pack()))
    if total > 1:
        nav.append(IB(text="◀", callback_data=f"nav:{list_key}:{pos - 1}"))
        nav.append(IB(text=f"{pos + 1} / {total}", callback_data="noop"))
        nav.append(IB(text="▶", callback_data=f"nav:{list_key}:{pos + 1}"))
    if nav:
        kb.append(nav)
    kb.append([IB(text="⬅ Разделы", callback_data="menu:catalog"),
               IB(text=f"🛒 Корзина{f' · {cart_count}' if cart_count else ''}", callback_data=CartCb(a="show").pack())])
    return InlineKeyboardMarkup(inline_keyboard=kb)


# ---------- корзина ----------

def short(s: str, n: int = 26) -> str:
    return s if len(s) <= n else s[: n - 1] + "…"


def cart_text(lines: list[CartLine], t: Totals) -> str:
    out = ["🛒 <b>Корзина</b>", ""]
    for n, ln in enumerate(lines, 1):
        out.append(f"{n}. {escape(ln.title)}\n     {rub(ln.variant.price)} × {ln.item.qty} = <b>{rub(ln.sum)}</b>")
    out.append("")
    out.append(f"Товары: {rub(t.items_total)}")
    if t.discount:
        out.append(f"🎟 Промокод {escape(t.promo_code)}: −{rub(t.discount)}")
    if t.promo_error:
        out.append(f"🎟 {escape(t.promo_error)}")
    out.append(f"<b>Итого: {rub(t.items_total - t.discount)}</b> + доставка")
    for note in t.notes:
        out.append(f"🚚 {note}")
    return "\n".join(out)


def cart_kb(lines: list[CartLine], t: Totals, has_promo: bool) -> InlineKeyboardMarkup:
    kb: list[list[IB]] = []
    for ln in lines:
        kb.append([IB(text="➖", callback_data=CartCb(a="dec", i=ln.item.id).pack()),
                   IB(text=f"{short(ln.title)} · {ln.item.qty}", callback_data="noop"),
                   IB(text="➕", callback_data=CartCb(a="inc", i=ln.item.id).pack())])
    kb.append([IB(text="✖ Убрать промокод" if has_promo else "🎟 Ввести промокод",
                  callback_data=CartCb(a="unpromo" if has_promo else "promo").pack()),
               IB(text="🧹 Очистить", callback_data=CartCb(a="clear").pack())])
    kb.append([IB(text=f"✅ Оформить заказ · {rub(t.items_total - t.discount)}",
                  callback_data=CartCb(a="checkout").pack())])
    kb.append([IB(text="⬅ Продолжить покупки", callback_data="menu:catalog")])
    return InlineKeyboardMarkup(inline_keyboard=kb)


# ---------- заказ ----------

def when_text(o: Order) -> str:
    if o.delivery_type == "express":
        return "в течение 2 часов"
    d = human_date(o.delivery_date) if o.delivery_date else ""
    return f"{d} {o.delivery_slot}".strip()


def delivery_line(o: Order) -> str:
    icon = {"pickup": "🏠", "courier": "🚚", "express": "⚡"}.get(o.delivery_type, "🚚")
    return f"{icon} {DELIVERY_TITLES.get(o.delivery_type, '')}, {when_text(o)}".rstrip(", ")


def order_text(o: Order, for_owner: bool = False, pickup_address: str = "") -> str:
    head = f"<b>Заказ №{o.number}</b> · {rub(o.total)}"
    if for_owner:
        pm = {"telegram": "оплата в Telegram", "yookassa": "ЮKassa", "demo": "демо-оплата", "manual": "отмечен вручную"}
        head = ("🆕 " if o.status == "paid" else "") + head
        if o.paid_at:
            head += f" · {pm.get(o.payment_method, o.payment_method)}"
    lines = [head, f"Статус: <b>{STATUS_TITLES.get(o.status, o.status)}</b>", ""]
    if for_owner and o.customer:
        u = f" (@{escape(o.customer.username)})" if o.customer.username else ""
        lines.append(f"👤 {escape(o.customer.name)}{u} · {escape(o.phone)}")
    lines.append(delivery_line(o))
    if o.delivery_type == "pickup" and pickup_address:
        lines.append(f"📍 {escape(pickup_address)}")
    elif o.address:
        lines.append(f"📍 {escape(o.address)}")
    if o.recipient_name:
        lines.append(f"🙋 Получатель: {escape(o.recipient_name)}")
    if o.card_text:
        lines.append(f"💌 Открытка: «{escape(o.card_text)}»")
    lines.append("")
    for it in o.items:
        lines.append(f"• {escape(it.title)} × {it.qty} — {rub(it.price * it.qty)}")
    if o.discount:
        lines.append(f"🎟 Скидка {escape(o.promo_code)}: −{rub(o.discount)}")
    lines.append(f"Доставка: {rub(o.delivery_price) if o.delivery_price else 'бесплатно'}")
    lines.append(f"<b>Итого: {rub(o.total)}</b>")
    if for_owner and o.manager_note:
        lines.append(f"\n📝 {escape(o.manager_note)}")
    return "\n".join(lines)


OWNER_FLOW = {
    "paid": [("assembling", "💐 Собирается")],
    "assembling": [("courier", "🚚 Передан курьеру")],
    "courier": [("done", "✅ Выполнен")],
}


def owner_kb(o: Order) -> InlineKeyboardMarkup | None:
    nxt = OWNER_FLOW.get(o.status, [])
    if o.delivery_type == "pickup" and o.status == "assembling":
        nxt = [("courier", "🎀 Готов к выдаче")]
    if not nxt:
        return None
    kb = [[IB(text=title, callback_data=StatusCb(o=o.id, s=s).pack()) for s, title in nxt]]
    kb.append([IB(text="✖ Отменить заказ", callback_data=StatusCb(o=o.id, s="cancel?").pack())])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def rating_kb(order_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        IB(text=f"{r}{' ⭐' if r == 5 else ''}", callback_data=RateCb(o=order_id, r=r).pack()) for r in range(1, 6)
    ]])


def deep_link(payload: str) -> str:
    return f"https://t.me/{settings.bot_username}?start={payload}"
