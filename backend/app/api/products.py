"""Каталог в админке: разделы, товары с вариантами и фото, импорт и экспорт Excel."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..models import CartItem, Category, OrderItem, Product, Variant
from ..services import excel
from ..services.media import MediaError, save_image
from . import serializers as S
from .deps import Admin

router = APIRouter(prefix="/api", dependencies=[Admin])

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


# ---------- разделы ----------

class CategoryIn(BaseModel):
    title: str = Field(min_length=1, max_length=64)
    emoji: str = Field("", max_length=8)
    is_active: bool = True


@router.get("/categories")
async def list_categories(session: AsyncSession = Depends(get_session)) -> list[dict]:
    counts = dict((await session.execute(
        select(Product.category_id, func.count(Product.id)).group_by(Product.category_id))).all())
    cats = (await session.execute(select(Category).order_by(Category.sort, Category.id))).scalars()
    return [S.category(c, counts.get(c.id, 0)) for c in cats]


@router.post("/categories")
async def create_category(body: CategoryIn, session: AsyncSession = Depends(get_session)) -> dict:
    sort = (await session.scalar(select(func.max(Category.sort)))) or 0
    c = Category(title=body.title.strip(), emoji=body.emoji.strip(), is_active=body.is_active, sort=sort + 1)
    session.add(c)
    await session.flush()
    return S.category(c, 0)


@router.put("/categories/{cid}")
async def update_category(cid: int, body: CategoryIn, session: AsyncSession = Depends(get_session)) -> dict:
    c = await session.get(Category, cid)
    if not c:
        raise HTTPException(404, "Раздел не найден")
    c.title, c.emoji, c.is_active = body.title.strip(), body.emoji.strip(), body.is_active
    return S.category(c)


@router.post("/categories/reorder")
async def reorder_categories(ids: list[int], session: AsyncSession = Depends(get_session)) -> dict:
    for n, cid in enumerate(ids):
        c = await session.get(Category, cid)
        if c:
            c.sort = n
    return {"ok": True}


@router.delete("/categories/{cid}")
async def delete_category(cid: int, session: AsyncSession = Depends(get_session)) -> dict:
    c = await session.get(Category, cid)
    if not c:
        raise HTTPException(404, "Раздел не найден")
    n = await session.scalar(select(func.count(Product.id)).where(Product.category_id == cid))
    if n:
        raise HTTPException(400, f"В разделе {n} товаров. Перенесите их в другой раздел или удалите.")
    await session.delete(c)
    return {"ok": True}


# ---------- товары ----------

class VariantIn(BaseModel):
    id: int | None = None
    title: str = Field("", max_length=64)
    price: int = Field(gt=0)
    old_price: int | None = None
    stock: int | None = Field(None, ge=0)


class ProductIn(BaseModel):
    title: str = Field(min_length=1, max_length=128)
    sku: str = Field("", max_length=32)
    description: str = Field("", max_length=1000)
    category_id: int | None = None
    photos: list[str] = []
    is_hit: bool = False
    is_new: bool = False
    is_active: bool = True
    variants: list[VariantIn] = Field(min_length=1)


@router.get("/products")
async def list_products(q: str = "", category_id: int | None = None, status: str = "",
                        session: AsyncSession = Depends(get_session)) -> list[dict]:
    query = select(Product).order_by(Product.category_id, Product.sort, Product.id)
    if category_id:
        query = query.where(Product.category_id == category_id)
    items = list((await session.execute(query)).scalars())
    if q:
        ql = q.lower().strip()
        items = [p for p in items if ql in p.title.lower() or ql in (p.sku or "").lower()]
    if status == "hidden":
        items = [p for p in items if not p.is_active]
    elif status == "low":
        items = [p for p in items if p.available is not None and p.available <= 3]
    return [S.product(p) for p in items]


@router.get("/products/{pid}")
async def get_product(pid: int, session: AsyncSession = Depends(get_session)) -> dict:
    p = await session.get(Product, pid)
    if not p:
        raise HTTPException(404, "Товар не найден")
    return S.product(p)


def _apply(p: Product, body: ProductIn) -> None:
    p.title, p.sku, p.description = body.title.strip(), body.sku.strip(), body.description.strip()
    p.category_id, p.is_hit, p.is_new, p.is_active = body.category_id, body.is_hit, body.is_new, body.is_active
    if p.photos != body.photos:
        p.photos = list(body.photos)
        p.tg_file_ids = {k: v for k, v in (p.tg_file_ids or {}).items() if k in body.photos}
    existing = {v.id: v for v in p.variants}
    keep = []
    for n, vin in enumerate(body.variants):
        v = existing.get(vin.id) if vin.id else None
        if v is None:
            v = Variant(price=vin.price)
            p.variants.append(v)
        v.title, v.price, v.stock, v.sort = vin.title.strip(), vin.price, vin.stock, n
        v.old_price = vin.old_price if vin.old_price and vin.old_price > vin.price else None
        keep.append(v)
    for v in list(p.variants):
        if v not in keep:
            p.variants.remove(v)


@router.post("/products")
async def create_product(body: ProductIn, session: AsyncSession = Depends(get_session)) -> dict:
    sort = (await session.scalar(select(func.max(Product.sort)))) or 0
    p = Product(photos=[], tg_file_ids={}, sort=sort + 1, title=body.title)
    session.add(p)
    _apply(p, body)
    await session.flush()
    await session.refresh(p)
    return S.product(p)


@router.put("/products/{pid}")
async def update_product(pid: int, body: ProductIn, session: AsyncSession = Depends(get_session)) -> dict:
    p = await session.get(Product, pid)
    if not p:
        raise HTTPException(404, "Товар не найден")
    _apply(p, body)
    await session.flush()
    await session.refresh(p)
    return S.product(p)


class ProductPatch(BaseModel):
    is_active: bool | None = None
    is_hit: bool | None = None
    is_new: bool | None = None


@router.patch("/products/{pid}")
async def patch_product(pid: int, body: ProductPatch, session: AsyncSession = Depends(get_session)) -> dict:
    p = await session.get(Product, pid)
    if not p:
        raise HTTPException(404, "Товар не найден")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(p, k, v)
    return S.product(p)


@router.delete("/products/{pid}")
async def delete_product(pid: int, session: AsyncSession = Depends(get_session)) -> dict:
    p = await session.get(Product, pid)
    if not p:
        raise HTTPException(404, "Товар не найден")
    vids = [v.id for v in p.variants]
    sold = await session.scalar(select(func.count(OrderItem.id)).where(OrderItem.product_id == pid))
    if sold:
        # товар есть в заказах: скрываем, чтобы не потерять историю продаж
        p.is_active = False
        return {"ok": True, "hidden": True}
    if vids:
        for ci in (await session.execute(select(CartItem).where(CartItem.variant_id.in_(vids)))).scalars():
            await session.delete(ci)
    await session.delete(p)
    return {"ok": True, "hidden": False}


@router.post("/media")
async def upload_media(file: UploadFile = File(...)) -> dict:
    data = await file.read()
    try:
        name = save_image(data, "p")
    except MediaError as e:
        raise HTTPException(400, str(e)) from None
    return {"name": name, "url": S.media(name)}


# ---------- Excel ----------

@router.get("/products-export")
async def export_products(session: AsyncSession = Depends(get_session)) -> Response:
    data = await excel.export_products(session)
    return Response(data, media_type=XLSX, headers={"Content-Disposition": 'attachment; filename="products.xlsx"'})


@router.post("/products-import")
async def import_products(file: UploadFile = File(...), apply: bool = Query(False),
                          session: AsyncSession = Depends(get_session)) -> dict:
    data = await file.read()
    try:
        return await excel.import_products(session, data, apply=apply)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    except Exception:  # noqa: BLE001
        raise HTTPException(400, "Не удалось прочитать файл. Нужен .xlsx, выгруженный кнопкой «Экспорт».") from None
