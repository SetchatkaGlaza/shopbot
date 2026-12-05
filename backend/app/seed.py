"""Демо-магазин «Пион и Ко» (Вологда): каталог, клиенты, история заказов за 90 дней, промокоды, рассылки.

Данные генерируются детерминированно (random с фиксированным seed), даты считаются от текущего дня,
поэтому дашборд всегда выглядит «живым».
"""
from __future__ import annotations

import random
import shutil
from datetime import datetime, timedelta

from .config import APP_DIR, settings
from .db import Base, engine, session_scope
from .models import (
    Broadcast, CartItem, Category, Customer, Event, Order, OrderEvent, OrderItem, Product, Promo, Variant, utcnow,
)
from .services import shop_settings
from .utils import now_local

R = 100  # рубли -> копейки

CATEGORIES = [("Букеты", "💐"), ("Монобукеты", "🌷"), ("Коробки", "🎁"), ("Корзины", "🧺"),
              ("Свадебные", "💍"), ("К букету", "🎀")]

# (раздел, название, описание, фото, хит, новинка, [(вариант, цена, старая цена, остаток)])
PRODUCTS = [
    (0, "Пионы «Нежность»", "Розовые пионы в крафте с атласной лентой. Соберём за 2 часа.", ["peony"], True, False,
     [("11 шт", 3290, None, 8), ("15 шт", 4490, None, 12), ("25 шт", 6990, None, 5)]),
    (0, "Белые розы с эвкалиптом", "Белые розы и эвкалипт в серой матовой плёнке. Строго и красиво.",
     ["white_roses"], True, False, [("15 шт", 3690, None, 10), ("25 шт", 5490, None, 6)]),
    (0, "Букет «Прованс»", "Лаванда, кустовые розы и эустома в крафте. Пахнет летом.", ["provence"], False, True,
     [("Стандарт", 2990, None, 7)]),
    (0, "Букет «Солнечный»", "Подсолнухи, ромашки и альстромерия. Поднимает настроение с порога.", ["sunny"],
     False, False, [("Стандарт", 2490, 2890, 9)]),
    (0, "Букет «Первое свидание»", "Нежные розовые розы с гипсофилой. Небольшой и очень милый.", ["date"],
     False, False, [("Стандарт", 1990, None, 14)]),
    (0, "Авторский букет", "Флорист соберёт букет из самых свежих цветов дня. Пришлём фото перед отправкой.",
     ["author"], False, False, [("5 000 ₽", 5000, None, None), ("7 000 ₽", 7000, None, None),
                                ("10 000 ₽", 10000, None, None)]),
    (0, "Букет «Комплимент»", "Мини-букет из сезонных цветов: маленький знак внимания.", ["compliment"],
     False, False, [("Стандарт", 1290, None, 20)]),
    (1, "Тюльпаны «Весна»", "Яркий микс тюльпанов из теплицы под Вологдой.", ["tulips"], False, True,
     [("15 шт", 2990, None, 10), ("25 шт", 4590, None, 6), ("51 шт", 8990, None, 2)]),
    (1, "Хризантемы кустовые", "Белые и салатовые хризантемы. Стоят в вазе до трёх недель.", ["chrysanthemum"],
     False, False, [("9 шт", 2190, None, 11)]),
    (1, "Гортензия голубая", "Пышные шапки голландской гортензии.", ["hydrangea"], False, False,
     [("1 шт", 990, None, 15), ("3 шт", 2790, None, 6), ("5 шт", 4490, None, 3)]),
    (1, "Красные розы", "Классика: красные розы 60 см в чёрной упаковке с лентой.", ["red51"], False, False,
     [("51 шт", 7990, None, 4), ("101 шт", 14990, None, 1)]),
    (2, "Коробка «Алые розы»", "Красные розы и гипсофила в шляпной коробке.", ["box_red"], True, False,
     [("Стандарт", 4890, None, 6), ("Большая", 6290, None, 3)]),
    (2, "Шляпная коробка «Пудра»", "Пудровые розы, кустовые розы и эвкалипт в розовой коробке.", ["hatbox"],
     False, False, [("Стандарт", 3990, 4490, 5)]),
    (2, "Коробка с макарунами", "Цветы и 6 макарун ручной работы в одной коробке.", ["macarons"], False, True,
     [("Стандарт", 4290, None, 4)]),
    (3, "Корзина «Сад»", "Розы, гортензия и эустома в плетёной корзине.", ["basket"], False, False,
     [("Стандарт", 6490, None, 3)]),
    (3, "Корзина с фруктами и цветами", "Сезонные фрукты, розы и зелень. Отличный подарок в больницу или коллегам.",
     ["fruit_basket"], False, False, [("Стандарт", 5990, None, 2)]),
    (4, "Букет невесты «Классика»", "Пионовидные розы и фрезия, ручка из шёлковой ленты. По предзаказу за 3 дня.",
     ["bride"], False, False, [("Стандарт", 6500, None, None)]),
    (4, "Бутоньерка", "В тон букету невесты.", ["boutonniere"], False, False, [("Стандарт", 900, None, None)]),
    (5, "Открытка ручной работы", "Подпишем от руки вашим текстом.", ["card"], False, False,
     [("Стандарт", 250, None, None)]),
    (5, "Воздушные шары «Сердца»", "5 фольгированных сердец на лентах.", ["balloons"], False, False,
     [("5 шт", 1290, None, 10)]),
    (5, "Конфеты «Кокос и миндаль»", "Кокосовые конфеты с миндалём внутри, коробка 150 г.", ["candy"], False, False, [("150 г", 690, None, 18)]),
    (5, "Мишка Тедди", "Мягкий мишка 30 см.", ["teddy"], False, False, [("30 см", 1490, None, 0)]),
]

FIRST = ["Анна", "Мария", "Елена", "Ольга", "Наталья", "Татьяна", "Ирина", "Светлана", "Юлия", "Екатерина",
         "Дарья", "Ксения", "Алина", "Виктория", "Полина", "Софья", "Александр", "Дмитрий", "Сергей", "Андрей",
         "Алексей", "Максим", "Игорь", "Евгений", "Никита", "Иван", "Михаил", "Павел", "Артём", "Роман",
         "Владимир", "Кирилл", "Денис", "Олег", "Илья"]
LAST_INITIALS = "АБВГДЕЖЗИКЛМНОПРСТУФХЧШЯ"
STREETS = ["ул. Мира", "ул. Ленина", "Советский пр-т", "ул. Пушкинская", "ул. Чернышевского", "ул. Козлёнская",
           "Пошехонское ш.", "ул. Ярославская", "ул. Горького", "ул. Предтеченская", "ул. Зосимовская",
           "Окружное ш.", "ул. Ленинградская", "ул. Конева", "ул. Петина"]
CARDS = ["С днём рождения, мама!", "Люблю тебя ❤️", "С годовщиной!", "Спасибо за всё", "Поздравляю!",
         "Для самой красивой", "С 8 Марта!", "Выздоравливай скорее", "", "", "", "", ""]
SOURCES = ["", "", "", "vk_promo", "vk_promo", "inst", "avito", "flyer_mira", "site"]
SLOTS = shop_settings.DEFAULTS["delivery"]["slots"]


def _copy_media() -> None:
    settings.media_dir.mkdir(parents=True, exist_ok=True)
    for f in (APP_DIR / "seed_media").glob("*.jpg"):
        dst = settings.media_dir / f"demo_{f.name}"
        if not dst.exists():
            shutil.copyfile(f, dst)


def _photos(names: list[str]) -> list[str]:
    return [f"demo_{n}.jpg" for n in names if (APP_DIR / "seed_media" / f"{n}.jpg").exists()]


async def reset_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    shop_settings.clear_cache()


async def seed(rnd_seed: int = 42) -> dict:
    rnd = random.Random(rnd_seed)
    _copy_media()
    now = utcnow()
    today_local = now_local().date()

    async with session_scope() as s:
        cats = [Category(title=t, emoji=e, sort=i) for i, (t, e) in enumerate(CATEGORIES)]
        s.add_all(cats)
        await s.flush()
        products: list[Product] = []
        for n, (ci, title, desc, ph, hit, new, variants) in enumerate(PRODUCTS):
            p = Product(category_id=cats[ci].id, sku=f"PK-{100 + n}", title=title, description=desc,
                        photos=_photos(ph), tg_file_ids={}, is_hit=hit, is_new=new, sort=n,
                        created_at=now - timedelta(days=120 - n))
            for vi, (vt, price, old, stock) in enumerate(variants):
                p.variants.append(Variant(title=vt, price=price * R, old_price=old * R if old else None,
                                          stock=stock, sort=vi))
            s.add(p)
            products.append(p)
        await s.flush()

        promos = [
            Promo(code="PION10", kind="percent", value=10, description="Скидка 10% на весь заказ",
                  created_at=now - timedelta(days=80)),
            Promo(code="VESNA300", kind="fixed", value=300 * R, min_total=3000 * R,
                  description="−300 ₽ при заказе от 3 000 ₽", created_at=now - timedelta(days=40)),
            Promo(code="FIRST15", kind="percent", value=15, first_order_only=True,
                  description="−15% на первый заказ", created_at=now - timedelta(days=60)),
            Promo(code="PEONY15", kind="percent", value=15, max_uses=60, is_active=False,
                  valid_until=now - timedelta(days=14), description="Акция «−15% на пионы»",
                  created_at=now - timedelta(days=20)),
        ]
        s.add_all(promos)

        # --- клиенты ---
        customers: list[Customer] = []
        used_ids: set[int] = set()
        for i in range(420):
            tg = rnd.randint(100_000_000, 7_999_999_999)
            while tg in used_ids:
                tg = rnd.randint(100_000_000, 7_999_999_999)
            used_ids.add(tg)
            created = now - timedelta(days=rnd.uniform(0.2, 120), minutes=rnd.randint(0, 600))
            fn = rnd.choice(FIRST)
            c = Customer(tg_id=tg, first_name=fn, last_name=f"{rnd.choice(LAST_INITIALS)}.",
                         username=f"user{tg % 100000}" if rnd.random() < 0.6 else "",
                         phone=f"+7 9{rnd.randint(0, 99):02d} {rnd.randint(100, 999)}-{rnd.randint(10, 99)}-"
                               f"{rnd.randint(10, 99)}",
                         source=rnd.choice(SOURCES), created_at=created, last_seen=created)
            customers.append(c)
        s.add_all(customers)
        await s.flush()

        # --- заказы за 90 дней ---
        buyers = rnd.sample(customers, 330)
        loyal = buyers[:60]
        promo_day = 16  # дней назад: акция «−15% на пионы»
        flower_items = [p for p in products if p.category_id != cats[5].id]
        extras = [p for p in products if p.category_id == cats[5].id]
        weights = [9 if p.is_hit else (1 if p.min_price > 6000 * R else 4) for p in flower_items]
        orders: list[Order] = []
        events: list[Event] = []

        def make_order(c: Customer, created: datetime, status: str, delivery_date=None, slot=None) -> Order:
            p = rnd.choices(flower_items, weights)[0]
            v = rnd.choices(p.variants, [6, 3, 1][: len(p.variants)])[0]
            if (now - created).days == promo_day and rnd.random() < 0.6:
                p, v = products[0], rnd.choice(products[0].variants)
            items = [(p, v, 1)]
            if rnd.random() < 0.15:
                e = rnd.choice(extras)
                items.append((e, e.variants[0], 1))
            items_total = sum(v.price * q for _, v, q in items)
            promo = ""
            discount = 0
            if (now - created).days in range(promo_day - 2, promo_day + 1) and p.id == products[0].id:
                promo, discount = "PEONY15", items_total * 15 // 100 // 100 * 100
            elif rnd.random() < 0.12:
                promo, discount = "PION10", items_total * 10 // 100 // 100 * 100
            elif rnd.random() < 0.06 and items_total >= 3000 * R:
                promo, discount = "VESNA300", 300 * R
            dt = rnd.choices(["courier", "pickup", "express"], [62, 28, 10])[0]
            after = items_total - discount
            delivery = 0 if dt == "pickup" else (600 * R if dt == "express" else (0 if after >= 5000 * R else 300 * R))
            local_created = created + timedelta(hours=3)
            ddate = delivery_date or (local_created.date() + timedelta(days=rnd.choice([0, 0, 1, 1, 2]))).isoformat()
            o = Order(customer_id=c.id, status=status, delivery_type=dt, delivery_date=ddate,
                      delivery_slot="в течение 2 часов" if dt == "express" else (slot or rnd.choice(SLOTS)),
                      address="" if dt == "pickup" else f"{rnd.choice(STREETS)}, {rnd.randint(1, 120)}"
                                                        f"{', кв. ' + str(rnd.randint(1, 160)) if rnd.random() < .8 else ''}",
                      recipient_name=c.first_name if rnd.random() < 0.5 else rnd.choice(FIRST),
                      phone=c.phone, card_text=rnd.choice(CARDS), items_total=items_total, discount=discount,
                      delivery_price=delivery, total=after + delivery, promo_code=promo, source=c.source,
                      created_at=created, updated_at=created)
            for prod, var, q in items:
                o.items.append(OrderItem(product_id=prod.id, variant_id=var.id,
                                         title=f"{prod.title}, {var.title}" if var.title != "Стандарт" else prod.title,
                                         photo=(prod.photos or [""])[0], price=var.price, qty=q))
            o.events.append(OrderEvent(status="new", by="bot", note="Заказ оформлен в боте", at=created))
            if status != "new" and not (status == "cancelled" and rnd.random() < 0.5):
                paid_at = created + timedelta(minutes=rnd.randint(1, 12))
                o.paid_at = paid_at
                o.payment_method = rnd.choices(["yookassa", "telegram"], [65, 35])[0]
                o.events.append(OrderEvent(status="paid", by="payment",
                                           note="ЮKassa" if o.payment_method == "yookassa" else "Оплата в Telegram",
                                           at=paid_at))
                t = paid_at
                for st in ("assembling", "courier", "done"):
                    if ["paid", "assembling", "courier", "done"].index(status if status != "cancelled" else "paid") < \
                            ["paid", "assembling", "courier", "done"].index(st):
                        break
                    t = t + timedelta(minutes=rnd.randint(20, 150))
                    o.events.append(OrderEvent(status=st, by=rnd.choice(["owner", "admin"]), at=min(t, now)))
                o.updated_at = min(t, now)
                if status == "done" and rnd.random() < 0.55:
                    o.rating = rnd.choices([5, 4, 3], [82, 14, 4])[0]
            if status == "cancelled":
                o.events.append(OrderEvent(status="cancelled", by="system" if not o.paid_at else "admin",
                                           note="Бронь снята: оплата не пришла" if not o.paid_at else "Отмена по просьбе клиента",
                                           at=created + timedelta(minutes=30)))
            return o

        day_weights = []
        for d in range(90, 0, -1):
            day = (now - timedelta(days=d))
            w = 1.0 + (0.6 if (day + timedelta(hours=3)).weekday() >= 4 else 0)
            if d == promo_day:
                w = 3.4
            if d in (promo_day - 1, promo_day + 1):
                w = 1.8
            day_weights.append((d, w))
        total_w = sum(w for _, w in day_weights)
        for d, w in day_weights:
            n = round(w / total_w * 520)
            for _ in range(n):
                created = now - timedelta(days=d) + timedelta(minutes=rnd.randint(-600, 600))
                for _try in range(30):
                    c = rnd.choice(loyal) if rnd.random() < 0.25 else rnd.choice(buyers)
                    if c.created_at < created:
                        break
                else:
                    continue
                if created > now - timedelta(hours=3):
                    created = now - timedelta(hours=3, minutes=rnd.randint(0, 60))
                status = "cancelled" if rnd.random() < 0.05 else "done"
                orders.append(make_order(c, created, status))

        # текущие заказы для канбана (сегодня и завтра)
        today_s, tomorrow_s = today_local.isoformat(), (today_local + timedelta(days=1)).isoformat()
        current = [("new", today_s, "18:00–20:00"), ("paid", today_s, "16:00–18:00"),
                   ("paid", today_s, "18:00–20:00"), ("paid", tomorrow_s, "10:00–12:00"),
                   ("assembling", today_s, "14:00–16:00"), ("assembling", today_s, "16:00–18:00"),
                   ("courier", today_s, "12:00–14:00"), ("done", today_s, "10:00–12:00"),
                   ("done", today_s, "12:00–14:00"), ("paid", tomorrow_s, "12:00–14:00"),
                   ("paid", tomorrow_s, "16:00–18:00"), ("new", tomorrow_s, "14:00–16:00")]
        for k, (st, dd, slot) in enumerate(current):
            c = rnd.choice(buyers)
            created = now - timedelta(minutes=8 + k * 35 if st != "new" else 6 + k)
            o = make_order(c, created, st, dd, slot)
            if st == "new":
                o.reserved_until = now + timedelta(minutes=settings.payment_timeout_min - 6 - k)
                o.reminder_sent = False
            if st == "courier" and o.delivery_type == "express":
                o.delivery_slot = "в течение 2 часов"
            orders.append(o)
        s.add_all(orders)
        await s.flush()

        # статистика клиентов, промокодов и резервы
        by_c: dict[int, list[Order]] = {}
        for o in orders:
            if o.paid_at and o.status != "cancelled":
                by_c.setdefault(o.customer_id, []).append(o)
        for c in customers:
            lst = by_c.get(c.id, [])
            c.orders_count = len(lst)
            c.total_spent = sum(o.total for o in lst)
            c.last_order_at = max((o.paid_at for o in lst), default=None)
            c.last_seen = max([c.created_at] + [o.created_at for o in lst])
        for p in promos:
            p.used_count = sum(1 for o in orders if o.promo_code == p.code and o.paid_at)
        var_by_id = {v.id: v for p in products for v in p.variants}
        for o in orders:
            if o.status == "new":
                for it in o.items:
                    v = var_by_id.get(it.variant_id)
                    if v and v.stock is not None:
                        v.reserved += it.qty

        # события воронки
        for c in customers:
            events.append(Event(tg_id=c.tg_id, kind="start", ref=c.source, at=c.created_at))
            if rnd.random() < 0.78:
                events.append(Event(tg_id=c.tg_id, kind="view", at=c.created_at + timedelta(minutes=1)))
                if rnd.random() < 0.45:
                    events.append(Event(tg_id=c.tg_id, kind="cart", at=c.created_at + timedelta(minutes=3)))
        for _ in range(900):  # повторные визиты без покупки
            c = rnd.choice(customers)
            at = max(c.created_at, now - timedelta(days=rnd.uniform(0, 90)))
            events.append(Event(tg_id=c.tg_id, kind="start", at=at))
            if rnd.random() < 0.72:
                events.append(Event(tg_id=c.tg_id, kind="view", at=at + timedelta(minutes=1)))
                if rnd.random() < 0.3:
                    events.append(Event(tg_id=c.tg_id, kind="cart", at=at + timedelta(minutes=2)))
        tg_by_id = {c.id: c.tg_id for c in customers}
        for o in orders:
            tg = tg_by_id[o.customer_id]
            base = o.created_at - timedelta(minutes=rnd.randint(4, 30))
            events += [Event(tg_id=tg, kind="start", at=base), Event(tg_id=tg, kind="view", at=base),
                       Event(tg_id=tg, kind="cart", at=base + timedelta(minutes=2)),
                       Event(tg_id=tg, kind="checkout", at=o.created_at)]
            if o.paid_at:
                events.append(Event(tg_id=tg, kind="paid", ref=str(o.id), at=o.paid_at))
        for c in rnd.sample(customers, 40):  # оформили, но не оплатили
            events.append(Event(tg_id=c.tg_id, kind="checkout", at=now - timedelta(days=rnd.uniform(0, 29))))
        s.add_all(events)

        # брошенные корзины
        non_buyers = [c for c in customers if c.id not in by_c]
        for c in rnd.sample(non_buyers, 24) + rnd.sample(list(loyal), 6):
            p = rnd.choice(flower_items)
            s.add(CartItem(customer_id=c.id, variant_id=p.variants[0].id, qty=1))
            c.cart_updated_at = now - timedelta(hours=rnd.randint(3, 120))

        # заблокировали бота (те же id, что «блокирует» эмулятор)
        for c in customers:
            if c.tg_id % 29 == 0:
                c.blocked = True

        s.add_all([
            Broadcast(title="Акция «−15% на пионы»", segment="all",
                      text="🌸 Только 3 дня: −15% на все букеты из пионов по промокоду PEONY15.\n"
                           "Соберём за 2 часа и привезём по Вологде.",
                      photo="demo_peony.jpg", button_text="Выбрать пионы",
                      button_url=f"https://t.me/{settings.bot_username}?start=promo_PEONY15",
                      status="done", total=402, sent=389, failed=1, blocked=12, orders_after=37,
                      created_at=now - timedelta(days=promo_day, hours=2),
                      started_at=now - timedelta(days=promo_day, hours=1),
                      finished_at=now - timedelta(days=promo_day, hours=1) + timedelta(seconds=17)),
            Broadcast(title="Новинка: тюльпаны «Весна»", segment="regular",
                      text="🌷 Первые тюльпаны из теплицы под Вологдой уже у нас! Постоянным клиентам −10% "
                           "по промокоду PION10.",
                      photo="demo_tulips.jpg", button_text="Посмотреть",
                      button_url=f"https://t.me/{settings.bot_username}?start=p_8",
                      status="done", total=118, sent=115, failed=0, blocked=3, orders_after=14,
                      created_at=now - timedelta(days=5, hours=3), started_at=now - timedelta(days=5, hours=2),
                      finished_at=now - timedelta(days=5, hours=2) + timedelta(seconds=6)),
            Broadcast(title="Черновик: доставка к Новому году", segment="vip",
                      text="🎄 Принимаем предзаказы на 31 декабря. Закрепим за вами удобный интервал доставки.",
                      status="draft", created_at=now - timedelta(hours=5)),
        ])
    return {"products": len(PRODUCTS), "customers": 420, "orders": len(orders)}


if __name__ == "__main__":  # python -m app.seed --reset
    import asyncio
    import sys

    async def _main():
        if "--reset" in sys.argv:
            await reset_db()
        print(await seed())

    asyncio.run(_main())

