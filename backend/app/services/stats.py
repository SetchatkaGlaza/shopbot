"""Аналитика для дашборда и команды /stats."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Customer, Event, Order, OrderItem, Product, utcnow
from ..utils import utc_to_local

FUNNEL = [("start", "Запустили бота"), ("view", "Смотрели товары"), ("cart", "Добавили в корзину"),
          ("checkout", "Оформили заказ"), ("paid", "Оплатили")]


async def _paid_orders(session: AsyncSession, since, until) -> list[Order]:
    return list((await session.execute(
        select(Order).where(Order.paid_at.is_not(None), Order.paid_at >= since, Order.paid_at < until,
                            Order.status != "cancelled")
    )).scalars())


async def summary(session: AsyncSession, days: int = 30) -> dict:
    now = utcnow()
    since = now - timedelta(days=days)
    prev_since = since - timedelta(days=days)
    cur = await _paid_orders(session, since, now)
    prev = await _paid_orders(session, prev_since, since)
    revenue = sum(o.total for o in cur)
    prev_revenue = sum(o.total for o in prev)
    created = int(await session.scalar(
        select(func.count(Order.id)).where(Order.created_at >= since)) or 0)
    paid_cnt = len(cur)
    avg = revenue // paid_cnt if paid_cnt else 0
    prev_avg = prev_revenue // len(prev) if prev else 0

    # повторные: покупатель уже платил раньше этого заказа
    first_paid = dict((await session.execute(
        select(Order.customer_id, func.min(Order.paid_at)).where(Order.paid_at.is_not(None))
        .group_by(Order.customer_id))).all())
    repeat = sum(1 for o in cur if first_paid.get(o.customer_id) and first_paid[o.customer_id] < o.paid_at)
    with_promo = [o for o in cur if o.promo_code]

    subscribers = int(await session.scalar(select(func.count(Customer.id)).where(Customer.blocked.is_(False))) or 0)
    new_subs = int(await session.scalar(select(func.count(Customer.id)).where(Customer.created_at >= since)) or 0)

    # выручка по дням (в часовом поясе магазина)
    by_day: dict[str, int] = defaultdict(int)
    cnt_day: dict[str, int] = defaultdict(int)
    for o in cur:
        d = utc_to_local(o.paid_at).date().isoformat()
        by_day[d] += o.total
        cnt_day[d] += 1
    start_local = utc_to_local(since).date()
    days_list = []
    for i in range(1, days + 1):
        d = (start_local + timedelta(days=i)).isoformat()
        days_list.append({"date": d, "revenue": by_day.get(d, 0), "orders": cnt_day.get(d, 0)})

    # воронка: уникальные пользователи на каждом шаге
    funnel = []
    for kind, title in FUNNEL:
        n = int(await session.scalar(
            select(func.count(func.distinct(Event.tg_id))).where(Event.kind == kind, Event.at >= since)) or 0)
        funnel.append({"key": kind, "title": title, "count": n})
    top = funnel[0]["count"] or 1
    for f in funnel:
        f["pct"] = round(f["count"] * 100 / top)

    # хиты продаж
    ids = [o.id for o in cur]
    top_products = []
    if ids:
        rows = (await session.execute(
            select(OrderItem.product_id, func.sum(OrderItem.qty), func.sum(OrderItem.qty * OrderItem.price))
            .where(OrderItem.order_id.in_(ids)).group_by(OrderItem.product_id)
            .order_by(func.sum(OrderItem.qty).desc()).limit(5))).all()
        for pid, qty, total in rows:
            p = await session.get(Product, pid) if pid else None
            top_products.append({
                "product_id": pid, "title": p.title if p else "Удалённый товар",
                "photo": (p.photos or [""])[0] if p else "", "price": p.min_price if p else 0,
                "qty": int(qty or 0), "revenue": int(total or 0),
            })

    delivery = Counter(o.delivery_type for o in cur)
    return {
        "days": days,
        "revenue": revenue,
        "revenue_change_pct": round((revenue - prev_revenue) * 100 / prev_revenue) if prev_revenue else None,
        "orders_created": created,
        "orders_paid": paid_cnt,
        "avg_check": avg,
        "avg_check_change": avg - prev_avg if prev_avg else None,
        "repeat_pct": round(repeat * 100 / paid_cnt) if paid_cnt else 0,
        "promo_orders": len(with_promo),
        "promo_avg_check": sum(o.total for o in with_promo) // len(with_promo) if with_promo else 0,
        "subscribers": subscribers,
        "new_subscribers": new_subs,
        "by_day": days_list,
        "funnel": funnel,
        "top_products": top_products,
        "delivery": [{"type": k, "count": v} for k, v in delivery.most_common()],
    }


async def today_brief(session: AsyncSession) -> dict:
    from ..utils import local_to_utc_naive, now_local

    start = local_to_utc_naive(now_local().replace(hour=0, minute=0, second=0, microsecond=0))
    orders = await _paid_orders(session, start, utcnow() + timedelta(seconds=1))
    week = await _paid_orders(session, utcnow() - timedelta(days=7), utcnow() + timedelta(seconds=1))
    return {
        "today_orders": len(orders), "today_revenue": sum(o.total for o in orders),
        "week_orders": len(week), "week_revenue": sum(o.total for o in week),
    }
