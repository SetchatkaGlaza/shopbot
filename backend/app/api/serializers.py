"""Преобразование моделей в JSON для админки."""
from __future__ import annotations

from ..models import Broadcast, Category, Customer, Order, Product, Promo, Variant
from ..services import segments
from ..utils import iso


def media(name: str) -> str:
    return f"/media/{name}" if name else ""


def category(c: Category, count: int | None = None) -> dict:
    d = {"id": c.id, "title": c.title, "emoji": c.emoji, "sort": c.sort, "is_active": c.is_active}
    if count is not None:
        d["products_count"] = count
    return d


def variant(v: Variant) -> dict:
    return {"id": v.id, "title": v.title, "price": v.price, "old_price": v.old_price, "stock": v.stock,
            "reserved": v.reserved, "sort": v.sort}


def product(p: Product) -> dict:
    return {
        "id": p.id, "sku": p.sku, "title": p.title, "description": p.description,
        "category_id": p.category_id, "category": p.category.title if p.category else "",
        "photos": [{"name": n, "url": media(n)} for n in (p.photos or [])],
        "is_hit": p.is_hit, "is_new": p.is_new, "is_active": p.is_active, "sort": p.sort,
        "variants": [variant(v) for v in p.variants],
        "min_price": p.min_price, "available": p.available, "created_at": iso(p.created_at),
    }


def customer_short(c: Customer | None) -> dict | None:
    if c is None:
        return None
    return {"id": c.id, "tg_id": c.tg_id, "name": c.name, "username": c.username, "phone": c.phone}


def customer(c: Customer) -> dict:
    return {
        **customer_short(c), "first_name": c.first_name, "last_name": c.last_name, "source": c.source,
        "blocked": c.blocked, "orders_count": c.orders_count, "total_spent": c.total_spent,
        "avg_check": c.total_spent // c.orders_count if c.orders_count else 0,
        "last_order_at": iso(c.last_order_at), "created_at": iso(c.created_at), "last_seen": iso(c.last_seen),
        "note": c.note, "tags": segments.tags(c),
    }


def order(o: Order, full: bool = False) -> dict:
    d = {
        "id": o.id, "number": o.number, "status": o.status, "delivery_type": o.delivery_type,
        "delivery_date": o.delivery_date, "delivery_slot": o.delivery_slot, "address": o.address,
        "recipient_name": o.recipient_name, "phone": o.phone, "card_text": o.card_text,
        "items_total": o.items_total, "discount": o.discount, "delivery_price": o.delivery_price,
        "total": o.total, "promo_code": o.promo_code, "payment_method": o.payment_method,
        "paid_at": iso(o.paid_at), "reserved_until": iso(o.reserved_until), "rating": o.rating,
        "manager_note": o.manager_note, "source": o.source,
        "created_at": iso(o.created_at), "updated_at": iso(o.updated_at),
        "customer": customer_short(o.customer),
        "items": [{"id": i.id, "product_id": i.product_id, "variant_id": i.variant_id, "title": i.title,
                   "photo": media(i.photo), "price": i.price, "qty": i.qty} for i in o.items],
    }
    if full:
        d["events"] = [{"status": e.status, "by": e.by, "note": e.note, "at": iso(e.at)} for e in o.events]
    return d


def promo(p: Promo) -> dict:
    return {"id": p.id, "code": p.code, "kind": p.kind, "value": p.value, "min_total": p.min_total,
            "first_order_only": p.first_order_only, "max_uses": p.max_uses, "used_count": p.used_count,
            "valid_until": iso(p.valid_until), "is_active": p.is_active, "description": p.description,
            "created_at": iso(p.created_at)}


def broadcast(b: Broadcast) -> dict:
    return {"id": b.id, "title": b.title, "text": b.text, "photo": b.photo, "photo_url": media(b.photo),
            "button_text": b.button_text, "button_url": b.button_url, "segment": b.segment, "status": b.status,
            "total": b.total, "sent": b.sent, "failed": b.failed, "blocked": b.blocked,
            "orders_after": b.orders_after, "created_at": iso(b.created_at), "started_at": iso(b.started_at),
            "finished_at": iso(b.finished_at)}
