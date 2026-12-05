"""Каталог для бота: разделы, списки товаров, поиск."""
from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Category, Product

WORD = re.compile(r"[\wё]+", re.I)


async def categories(session: AsyncSession) -> list[Category]:
    cats = list((await session.execute(
        select(Category).where(Category.is_active.is_(True)).order_by(Category.sort, Category.id))).scalars())
    # показываем только разделы, в которых есть товары
    ids = set((await session.execute(
        select(Product.category_id).where(Product.is_active.is_(True)).distinct())).scalars())
    return [c for c in cats if c.id in ids]


async def products_for(session: AsyncSession, list_key: str, extra_ids: list[int] | None = None) -> list[Product]:
    q = select(Product).where(Product.is_active.is_(True))
    if list_key.startswith("c") and list_key[1:].isdigit():
        q = q.where(Product.category_id == int(list_key[1:]))
    elif list_key == "h":
        q = q.where(Product.is_hit.is_(True))
    elif list_key == "n":
        q = q.where(Product.is_new.is_(True))
    elif list_key == "s":
        ids = extra_ids or []
        if not ids:
            return []
        items = {p.id: p for p in (await session.execute(q.where(Product.id.in_(ids)))).scalars()}
        return [items[i] for i in ids if i in items]
    else:
        return []
    items = list((await session.execute(q.order_by(Product.sort, Product.id))).scalars())
    # товары в наличии показываем первыми
    return sorted(items, key=lambda p: (p.available == 0,))


def _stem(w: str) -> str:
    w = w.lower().replace("ё", "е")
    return w if len(w) <= 4 else w[: max(4, len(w) - 2)]


def _tokens(text: str) -> list[str]:
    return [t.lower().replace("ё", "е") for t in WORD.findall(text or "")]


async def search(session: AsyncSession, query: str, limit: int = 10) -> list[Product]:
    words = [_stem(w) for w in WORD.findall(query or "") if len(w) >= 2]
    if not words:
        return []
    prods = list((await session.execute(select(Product).where(Product.is_active.is_(True)))).scalars())
    scored = []
    for p in prods:
        title = _tokens(p.title)
        rest = _tokens(p.description) + _tokens(p.category.title if p.category else "") + \
            _tokens(" ".join(v.title for v in p.variants))
        score = 0
        for w in words:
            if any(t.startswith(w) for t in title):
                score += 3
            elif any(t.startswith(w) for t in rest):
                score += 1
            else:
                score -= 2
        if score > 0:
            scored.append((score, p.is_hit, -p.id, p))
    scored.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
    return [x[3] for x in scored[:limit]]
