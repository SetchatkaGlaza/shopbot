"""Импорт и экспорт Excel: каталог (с предпросмотром изменений) и заказы."""
from __future__ import annotations

import io
from dataclasses import dataclass, field

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import DELIVERY_TITLES, STATUS_TITLES, Category, Order, Product, Variant
from ..utils import human_date, to_kop, utc_to_local

COLUMNS = ["ID варианта", "Артикул", "Раздел", "Товар", "Описание", "Вариант", "Цена", "Старая цена",
           "Остаток", "Хит", "Новинка", "В боте"]
HEAD_FILL = PatternFill("solid", fgColor="1F1A2E")


def _style_head(ws, widths: list[int]) -> None:
    for i, w in enumerate(widths, 1):
        c = ws.cell(row=1, column=i)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = HEAD_FILL
        c.alignment = Alignment(vertical="center")
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    ws.row_dimensions[1].height = 22


def _yes(v) -> bool:
    return str(v).strip().lower() in ("1", "да", "yes", "true", "+", "x", "✓")


def _money(v) -> float | None:
    return None if v is None else round(v / 100, 2)


async def export_products(session: AsyncSession) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Товары"
    ws.append(COLUMNS)
    rows = (await session.execute(select(Product).order_by(Product.category_id, Product.sort, Product.id))).scalars()
    cats = {c.id: c.title for c in (await session.execute(select(Category))).scalars()}
    for p in rows:
        for v in p.variants:
            ws.append([v.id, p.sku, cats.get(p.category_id, ""), p.title, p.description, v.title,
                       _money(v.price), _money(v.old_price), v.stock, "да" if p.is_hit else "",
                       "да" if p.is_new else "", "да" if p.is_active else "нет"])
    _style_head(ws, [12, 12, 16, 34, 50, 14, 10, 12, 10, 7, 9, 8])
    for row in ws.iter_rows(min_row=2, min_col=7, max_col=8):
        for c in row:
            c.number_format = "# ##0.00"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@dataclass
class Change:
    row: int
    action: str  # create | update | same | error
    title: str
    variant: str = ""
    fields: dict = field(default_factory=dict)
    error: str = ""


def _read_rows(data: bytes) -> list[tuple[int, dict]]:
    wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    ws = wb.active
    it = ws.iter_rows(values_only=True)
    head = [str(h or "").strip() for h in next(it, [])]
    idx = {name: head.index(name) for name in COLUMNS if name in head}
    if "Товар" not in idx or "Цена" not in idx:
        raise ValueError("В первой строке нужны как минимум колонки «Товар» и «Цена». Выгрузите шаблон кнопкой «Экспорт».")
    out = []
    for n, row in enumerate(it, start=2):
        if not row or all(v in (None, "") for v in row):
            continue
        out.append((n, {k: (row[i] if i < len(row) else None) for k, i in idx.items()}))
    return out


async def import_products(session: AsyncSession, data: bytes, apply: bool = False) -> dict:
    rows = _read_rows(data)
    cats = {c.title.strip().lower(): c for c in (await session.execute(select(Category))).scalars()}
    changes: list[Change] = []
    touched_products: set[int] = set()
    new_products: dict[str, Product] = {}
    for n, r in rows:
        title = str(r.get("Товар") or "").strip()
        vtitle = str(r.get("Вариант") or "").strip()
        if not title:
            changes.append(Change(n, "error", "", vtitle, error="Пустое название товара"))
            continue
        try:
            price = to_kop(r.get("Цена"))
            old = to_kop(r.get("Старая цена")) or None if r.get("Старая цена") not in (None, "") else None
            stock_raw = r.get("Остаток")
            stock = None if stock_raw in (None, "") else int(float(stock_raw))
        except (TypeError, ValueError):
            changes.append(Change(n, "error", title, vtitle, error="Цена или остаток не число"))
            continue
        if price <= 0:
            changes.append(Change(n, "error", title, vtitle, error="Цена должна быть больше нуля"))
            continue
        cat_name = str(r.get("Раздел") or "").strip()
        vid = r.get("ID варианта")
        variant = await session.get(Variant, int(vid)) if vid not in (None, "") and str(vid).isdigit() else None
        product = variant.product if variant else None
        sku = str(r.get("Артикул") or "").strip()
        if product is None:
            q = select(Product).where(Product.sku == sku) if sku else select(Product).where(Product.title == title)
            product = (await session.execute(q)).scalars().first() or new_products.get(sku or title)
        pfields = {
            "title": title,
            "description": str(r.get("Описание") or "").strip() if "Описание" in r else None,
            "is_hit": _yes(r.get("Хит")) if "Хит" in r else None,
            "is_new": _yes(r.get("Новинка")) if "Новинка" in r else None,
            "is_active": (str(r.get("В боте") or "да").strip().lower() != "нет") if "В боте" in r else None,
        }
        pfields = {k: v for k, v in pfields.items() if v is not None}
        vfields = {"title": vtitle, "price": price, "old_price": old, "stock": stock}
        diff: dict = {}
        if product is None:
            ch = Change(n, "create", title, vtitle, fields={"price": [None, price]})
            if apply:
                cat = cats.get(cat_name.lower()) if cat_name else None
                if cat_name and cat is None:
                    cat = Category(title=cat_name, sort=len(cats) + 1)
                    session.add(cat)
                    await session.flush()
                    cats[cat_name.lower()] = cat
                product = Product(sku=sku, category_id=cat.id if cat else None, photos=[], tg_file_ids={},
                                  **{k: v for k, v in pfields.items()})
                session.add(product)
                await session.flush()
                new_products[sku or title] = product
                session.add(Variant(product_id=product.id, sort=0, **vfields))
            else:
                new_products[sku or title] = Product(title=title)
            changes.append(ch)
            continue
        if product.id and product.id not in touched_products:
            for k, v in pfields.items():
                if getattr(product, k) != v:
                    diff[k] = [getattr(product, k), v]
            if cat_name and (product.category is None or product.category.title.lower() != cat_name.lower()):
                diff["category"] = [product.category.title if product.category else "", cat_name]
        if variant is None and product.id:
            variant = next((v for v in product.variants if v.title == vtitle), None)
        if variant is None:
            ch = Change(n, "create", title, vtitle, fields={"price": [None, price]})
            if apply and product.id:
                session.add(Variant(product_id=product.id, sort=len(product.variants), **vfields))
            changes.append(ch)
            continue
        for k, v in vfields.items():
            if getattr(variant, k) != v:
                diff[f"variant.{k}"] = [getattr(variant, k), v]
        ch = Change(n, "update" if diff else "same", title, vtitle, fields=diff)
        changes.append(ch)
        if apply and diff:
            if product.id not in touched_products:
                for k, v in pfields.items():
                    setattr(product, k, v)
                if "category" in diff:
                    cat = cats.get(cat_name.lower())
                    if cat is None:
                        cat = Category(title=cat_name, sort=len(cats) + 1)
                        session.add(cat)
                        await session.flush()
                        cats[cat_name.lower()] = cat
                    product.category_id = cat.id
            for k, v in vfields.items():
                setattr(variant, k, v)
        if product.id:
            touched_products.add(product.id)
    if apply:
        await session.flush()
    stat = {a: sum(1 for c in changes if c.action == a) for a in ("create", "update", "same", "error")}
    return {"applied": apply, "stat": stat, "changes": [c.__dict__ for c in changes]}


async def export_orders(session: AsyncSession, orders: list[Order]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Заказы"
    ws.append(["№", "Создан", "Статус", "Клиент", "Телефон", "Получение", "Дата", "Интервал", "Адрес",
               "Получатель", "Состав", "Товары, ₽", "Скидка, ₽", "Доставка, ₽", "Итого, ₽", "Промокод",
               "Оплата", "Оценка", "Заметка"])
    for o in orders:
        ws.append([
            o.number, utc_to_local(o.created_at).strftime("%d.%m.%Y %H:%M"), STATUS_TITLES.get(o.status, o.status),
            o.customer.name if o.customer else "", o.phone, DELIVERY_TITLES.get(o.delivery_type, o.delivery_type),
            human_date(o.delivery_date) if o.delivery_date else "", o.delivery_slot, o.address, o.recipient_name,
            "; ".join(f"{i.title} × {i.qty}" for i in o.items), o.items_total / 100, o.discount / 100,
            o.delivery_price / 100, o.total / 100, o.promo_code, o.payment_method, o.rating, o.manager_note,
        ])
    _style_head(ws, [8, 16, 14, 20, 17, 16, 14, 13, 30, 16, 48, 11, 10, 11, 11, 11, 10, 8, 24])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
