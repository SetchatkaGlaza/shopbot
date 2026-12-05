"""Демо-страница оплаты: выглядит как платёжная форма, показывает состав чека 54-ФЗ. Деньги не списываются."""
from __future__ import annotations

from functools import lru_cache
from html import escape
from pathlib import Path

from ..config import settings
from ..services import receipt as receipt_svc
from ..utils import rub

VAT = {1: "без НДС", 2: "НДС 0%", 3: "НДС 10%", 4: "НДС 20%", 5: "НДС 10/110", 6: "НДС 20/120",
       7: "НДС 5%", 8: "НДС 7%", 9: "НДС 5/105", 10: "НДС 7/107", 11: "НДС 22%", 12: "НДС 22/122"}
TAX = {1: "ОСН", 2: "УСН «доходы»", 3: "УСН «доходы минус расходы»", 4: "ЕНВД", 5: "ЕСХН", 6: "Патент"}
SUBJECT = {"commodity": "товар", "service": "услуга"}

FLOWER = ('<svg viewBox="0 0 24 24" width="22" height="22" fill="#fff"><circle cx="12" cy="6.5" r="3.6"/><circle cx="17.2" cy="10.3" r="3.6"/>'
          '<circle cx="15.2" cy="16.5" r="3.6"/><circle cx="8.8" cy="16.5" r="3.6"/><circle cx="6.8" cy="10.3" r="3.6"/>'
          '<circle cx="12" cy="12" r="2.6" fill="#e2337a"/></svg>')


WEB_ASSETS = Path(__file__).resolve().parent.parent / "web" / "assets"


@lru_cache(maxsize=1)
def _fonts() -> str:
    """Подключаем Manrope из собранной админки, если она есть (имена файлов с хешем)."""
    rules = []
    if WEB_ASSETS.is_dir():
        for sub, rng in (("latin", "U+0000-00FF"), ("cyrillic", "U+0400-045F,U+0490-0491")):
            for w in (400, 600, 700, 800):
                found = sorted(WEB_ASSETS.glob(f"manrope-{sub}-{w}-normal-*.woff2"))
                if found:
                    rules.append(f"@font-face{{font-family:Manrope;font-weight:{w};font-display:swap;"
                                 f"src:url(/assets/{found[0].name}) format('woff2');unicode-range:{rng}}}")
    return "".join(rules)


def _mask(phone: str) -> str:
    d = "".join(ch for ch in phone if ch.isdigit())
    return f"+7 *** ***-{d[-4:-2]}-{d[-2:]}" if len(d) >= 4 else "—"


def _receipt(order) -> str:
    r = receipt_svc.receipt_for_order(order)
    rows = []
    for it in r["items"]:
        rub_, kop = it["amount"]["value"].split(".")
        price = int(rub_) * 100 + int(kop)
        qty = int(it["quantity"].split(".")[0])
        rows.append(
            f'<div class="rc-row"><div><b>{escape(it["description"])}</b>'
            f'<small>{qty} × {rub(price)} · {VAT.get(it["vat_code"], "код " + str(it["vat_code"]))} · '
            f'{SUBJECT.get(it["payment_subject"], it["payment_subject"])}, полная оплата</small></div>'
            f'<span>{rub(price * qty)}</span></div>')
    total = receipt_svc.items_sum(r["items"])
    return (f'<div class="rc"><div class="rc-head"><span>Чек по 54-ФЗ</span><span class="chip">уйдёт покупателю</span></div>'
            f'{"".join(rows)}<div class="rc-row rc-total"><div><b>Итого по чеку</b>'
            f'<small>{TAX.get(r["tax_system_code"], "СНО " + str(r["tax_system_code"]))} · покупатель {_mask(order.phone or "")}</small></div>'
            f'<span>{rub(total)}</span></div></div>')


def render(order, state: str, sig: str = "", error: str = "") -> str:
    """state: form | paid | just_paid | error"""
    items = "".join(
        f'<div class="it"><span>{escape(i.title)} <em>× {i.qty}</em></span><span>{rub(i.price * i.qty)}</span></div>'
        for i in order.items)
    if order.discount:
        items += f'<div class="it disc"><span>Скидка {escape(order.promo_code)}</span><span>−{rub(order.discount)}</span></div>'
    items += f'<div class="it"><span>Доставка</span><span>{rub(order.delivery_price) if order.delivery_price else "бесплатно"}</span></div>'
    bot = f"https://t.me/{escape(settings.bot_username)}"
    if state in ("paid", "just_paid"):
        right = (f'<div class="done"><svg viewBox="0 0 52 52" class="check"><circle cx="26" cy="26" r="24"/><path d="M15 27l7 7 15-16"/></svg>'
                 f'<h2>{"Оплата прошла" if state == "just_paid" else "Заказ уже оплачен"}</h2>'
                 f'<p>Чек отправлен покупателю, а владелец магазина получил заказ в Telegram.</p>'
                 f'<a class="btn" href="{bot}">Вернуться в Telegram</a></div>')
    else:
        err = f'<div class="err">{escape(error)}</div>' if error else ""
        right = f"""
<form method="post" id="pay">{err}
<input type="hidden" name="sig" value="{escape(sig)}">
<div class="tabs">
  <input type="radio" name="m" id="m1" checked><label for="m1">Карта</label>
  <input type="radio" name="m" id="m2"><label for="m2">СБП</label>
  <input type="radio" name="m" id="m3"><label for="m3">SberPay</label>
  <div class="pane p1">
    <div class="cardvis"><div class="chipc"></div><div class="num">5555 5555 5555 4477</div><div class="meta"><span>ANNA KOZLOVA</span><span>12/30</span></div></div>
    <div class="grid"><label class="f">Номер карты<input value="5555 5555 5555 4477" readonly></label>
    <label class="f">Срок<input value="12/30" readonly></label><label class="f">CVC<input value="•••" readonly></label></div>
  </div>
  <div class="pane p2"><div class="qr">{_qr()}</div><p class="hint">Отсканируйте QR в приложении банка. В демо просто нажмите кнопку ниже.</p></div>
  <div class="pane p3"><p class="hint big">Подтвердите оплату в приложении СберБанк Онлайн. В демо просто нажмите кнопку ниже.</p></div>
</div>
<button class="btn" type="submit"><span class="t">Оплатить {rub(order.total)}</span><span class="sp"></span></button>
<p class="safe">🔒 Тестовая карта, деньги не списываются</p>
</form>"""
    return (PAGE.replace("%NUMBER%", str(order.number)).replace("%ITEMS%", items).replace("%TOTAL%", rub(order.total))
            .replace("%RECEIPT%", _receipt(order)).replace("%RIGHT%", right).replace("%FLOWER%", FLOWER)
            .replace("%SHOP%", "Пион и Ко").replace("%FONTS%", _fonts()))


def _qr() -> str:
    # декоративный «QR»: детерминированный узор, не настоящая ссылка на оплату
    cells, n, s = [], 25, 6
    for y in range(n):
        for x in range(n):
            finder = any(x0 <= x < x0 + 7 and y0 <= y < y0 + 7 for x0, y0 in ((0, 0), (n - 7, 0), (0, n - 7)))
            if finder:
                fx, fy = x % (n - 7) if x >= n - 7 else x, y % (n - 7) if y >= n - 7 else y
                on = fx in (0, 6) or fy in (0, 6) or (2 <= fx <= 4 and 2 <= fy <= 4)
            else:
                on = ((x * 7 + y * 13 + x * y) % 5) < 2
            if on:
                cells.append(f'<rect x="{x * s}" y="{y * s}" width="{s}" height="{s}"/>')
    return f'<svg viewBox="0 0 {n * s} {n * s}" width="170" height="170" fill="#1b1726">{"".join(cells)}</svg>'


PAGE = """<!doctype html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Оплата заказа №%NUMBER%</title>
<meta name="robots" content="noindex">
<style>%FONTS%
*{box-sizing:border-box}body{margin:0;font-family:Manrope,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:#1b1726;
display:flex;flex-direction:column;justify-content:center;background:radial-gradient(1200px 500px at 85% -10%,rgba(226,51,122,.16),transparent 60%),radial-gradient(900px 500px at -10% 110%,rgba(124,58,237,.12),transparent 60%),#f6f5fa;min-height:100vh}
.top{display:flex;align-items:center;gap:12px;max-width:940px;width:100%;margin:0 auto;padding:22px 18px}
.logo{width:40px;height:40px;border-radius:12px;display:grid;place-items:center;background:linear-gradient(135deg,#f0569a,#e2337a 55%,#b61e60);box-shadow:0 8px 20px -8px rgba(226,51,122,.7)}
.top b{font-size:17px}.top small{display:block;color:#6f6a80;font-size:12px}.badge{margin-left:auto;font-size:12px;font-weight:700;background:#fff3d6;color:#8a5a00;border-radius:999px;padding:6px 12px}
.wrap{max-width:940px;width:100%;margin:0 auto;padding:0 18px 40px;display:grid;grid-template-columns:1.05fr 1fr;gap:20px;animation:up .45s cubic-bezier(.2,.7,.2,1)}
@keyframes up{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:none}}
.card{background:#fff;border-radius:22px;padding:26px;box-shadow:0 1px 0 rgba(20,10,40,.04),0 20px 50px -24px rgba(30,20,60,.25);border:1px solid #eeecf3}
h1{font-size:22px;margin:0}.muted{color:#6f6a80;font-size:14px;margin-top:4px}
.it{display:flex;justify-content:space-between;gap:12px;padding:11px 0;border-bottom:1px dashed #eceaf2;font-size:14px}.it em{color:#8d88a0;font-style:normal}.disc span:last-child{color:#0a8a55;font-weight:700}
.total{display:flex;justify-content:space-between;align-items:baseline;margin:16px 0 18px}.total span{font-size:15px;color:#6f6a80}.total b{font-size:30px;letter-spacing:-.02em}
.rc{background:#faf9fc;border:1px solid #eeecf3;border-radius:16px;padding:14px 16px}
.rc-head{display:flex;justify-content:space-between;align-items:center;font-weight:800;font-size:13px;text-transform:uppercase;letter-spacing:.06em;color:#6f6a80;margin-bottom:6px}
.chip{background:#e9f8f0;color:#0a8a55;text-transform:none;letter-spacing:0;font-size:12px;border-radius:999px;padding:4px 10px}
.rc-row{display:flex;justify-content:space-between;gap:12px;padding:9px 0;border-top:1px solid #efedf4;font-size:13px}.rc-row:first-of-type{border-top:0}
.rc-row b{font-weight:600}.rc-row small{display:block;color:#8d88a0;font-size:12px;margin-top:2px}.rc-total b{font-weight:800}.rc-total span{font-weight:800}
.tabs{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;background:#f3f1f7;border-radius:14px;padding:5px}
.tabs>input{display:none}.tabs>label{text-align:center;padding:10px 6px;border-radius:10px;font-weight:700;font-size:14px;cursor:pointer;color:#6f6a80;transition:.2s}
#m1:checked+label,#m2:checked+label,#m3:checked+label{background:#fff;color:#1b1726;box-shadow:0 2px 8px rgba(30,20,60,.08)}
.pane{display:none;grid-column:1/-1;background:#fff;border-radius:12px;margin:5px -5px -5px;padding:18px 16px 6px;animation:up .3s}
#m1:checked~.p1,#m2:checked~.p2,#m3:checked~.p3{display:block}
.cardvis{height:150px;border-radius:16px;padding:18px;color:#fff;background:linear-gradient(135deg,#2b2340,#16131f 60%),#16131f;position:relative;overflow:hidden;box-shadow:0 18px 30px -18px rgba(22,19,31,.8)}
.cardvis:after{content:"";position:absolute;right:-40px;top:-60px;width:200px;height:200px;border-radius:50%;background:linear-gradient(135deg,#f0569a,#e2337a);opacity:.55;filter:blur(6px)}
.chipc{width:38px;height:28px;border-radius:7px;background:linear-gradient(135deg,#f5d58a,#c9a24e)}.num{font-size:19px;letter-spacing:.12em;margin-top:22px;font-weight:600;position:relative;z-index:1}
.meta{display:flex;justify-content:space-between;font-size:12px;opacity:.75;margin-top:12px;letter-spacing:.08em;position:relative;z-index:1}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:14px}.grid .f:first-child{grid-column:1/-1}.f{font-size:12px;font-weight:700;color:#6f6a80}
.f input{display:block;width:100%;margin-top:6px;height:44px;border-radius:12px;border:1px solid #e6e3ee;padding:0 12px;font:inherit;font-size:14px;color:#1b1726;background:#faf9fc}
.qr{display:grid;place-items:center;padding:6px}.qr svg{border-radius:10px;background:#fff;padding:8px;border:1px solid #eeecf3}.hint{color:#6f6a80;font-size:13px;text-align:center;line-height:1.5}.hint.big{font-size:14px;padding:26px 6px}
.btn{display:flex;align-items:center;justify-content:center;gap:10px;width:100%;margin-top:18px;border:0;border-radius:14px;height:54px;font:inherit;font-size:16px;font-weight:800;color:#fff;cursor:pointer;text-decoration:none;
background:linear-gradient(135deg,#f0569a,#e2337a 55%,#c92468);box-shadow:0 14px 26px -12px rgba(226,51,122,.8);transition:transform .15s,box-shadow .15s}
.btn:hover{transform:translateY(-1px);box-shadow:0 18px 30px -12px rgba(226,51,122,.9)}.btn .sp{display:none;width:18px;height:18px;border-radius:50%;border:2.5px solid rgba(255,255,255,.4);border-top-color:#fff;animation:spin .7s linear infinite}
.busy .btn .sp{display:block}.busy .btn{pointer-events:none;opacity:.9}@keyframes spin{to{transform:rotate(360deg)}}
.safe{text-align:center;color:#8d88a0;font-size:12px;margin:12px 0 0}.err{background:#fdecef;color:#b4233b;border-radius:12px;padding:12px 14px;font-size:14px;margin-bottom:12px}
.done{text-align:center;padding:26px 6px}.done h2{margin:14px 0 6px;font-size:22px}.done p{color:#6f6a80;font-size:14px;line-height:1.5;margin:0 auto;max-width:300px}
.check{width:84px;height:84px}.check circle{fill:#e9f8f0;stroke:#0a8a55;stroke-width:2.5;stroke-dasharray:160;stroke-dashoffset:160;animation:draw .6s ease-out forwards}
.check path{fill:none;stroke:#0a8a55;stroke-width:4;stroke-linecap:round;stroke-linejoin:round;stroke-dasharray:40;stroke-dashoffset:40;animation:draw .4s .45s ease-out forwards}@keyframes draw{to{stroke-dashoffset:0}}
.foot{max-width:940px;width:100%;margin:0 auto;padding:0 18px 30px;color:#8d88a0;font-size:12px;line-height:1.6}
@media(max-width:780px){body{display:block}.wrap{grid-template-columns:1fr}.card{padding:20px}.badge{font-size:11px;padding:5px 10px}}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}.check circle,.check path{stroke-dashoffset:0}}
</style></head><body>
<div class="top"><div class="logo">%FLOWER%</div><div><b>%SHOP%</b><small>Оплата заказа №%NUMBER%</small></div><span class="badge">Демо-режим</span></div>
<div class="wrap">
  <div class="card"><h1>Заказ №%NUMBER%</h1><div class="muted">Состав заказа и чек</div>
    <div style="margin-top:10px">%ITEMS%</div><div class="total"><span>К оплате</span><b>%TOTAL%</b></div>%RECEIPT%</div>
  <div class="card">%RIGHT%</div>
</div>
<div class="foot">Это демо-страница ShopBot: деньги не списываются. В боевом режиме покупатель попадает на страницу ЮKassa (карта, СБП, SberPay),
а чек с теми же позициями формирует ЮKassa. Подключение описано в README.</div>
<script>var f=document.getElementById("pay");if(f)f.addEventListener("submit",function(){f.classList.add("busy")});</script>
</body></html>"""
