import { useState, type FormEvent } from "react";
import { api, auth } from "../lib/api";
import { LogoMark } from "../components/Logo";
import { Button, Field, Input } from "../components/ui";
import peony from "../assets/peony.webp";
import boxRed from "../assets/box_red.webp";
import provence from "../assets/provence.webp";

/** Живая сцена слева: карточки товаров, уведомление о заказе и мини-график. */
function HeroScene() {
  const bars = [38, 52, 44, 66, 58, 80, 72, 95, 84, 100];
  return (
    <div className="relative h-[340px] xl:h-[380px] w-full max-w-[520px] select-none" aria-hidden="true">
      <div className="float-a absolute left-0 top-10 w-[180px] rounded-2xl bg-white p-2 shadow-2xl rotate-[-6deg]">
        <img src={peony} alt="" className="rounded-xl aspect-square object-cover w-full" />
        <div className="px-1.5 pt-2 pb-1 text-ink"><div className="text-[13px] font-bold">Пионы «Нежность»</div><div className="text-[12px] text-muted">от 3 290 ₽ · 🔥 Хит</div></div>
      </div>
      <div className="float-b absolute left-[150px] top-0 w-[190px] rounded-2xl bg-white p-2 shadow-2xl rotate-[4deg] z-10">
        <img src={boxRed} alt="" className="rounded-xl aspect-square object-cover w-full" />
        <div className="px-1.5 pt-2 pb-1 text-ink"><div className="text-[13px] font-bold">Коробка «Алые розы»</div><div className="text-[12px] text-muted">4 890 ₽ · осталось 3</div></div>
      </div>
      <div className="float-c absolute left-[320px] top-16 w-[160px] rounded-2xl bg-white p-2 shadow-2xl rotate-[8deg] hidden xl:block">
        <img src={provence} alt="" className="rounded-xl aspect-square object-cover w-full" />
        <div className="px-1.5 pt-2 pb-1 text-ink"><div className="text-[13px] font-bold">Букет «Прованс»</div><div className="text-[12px] text-muted">2 990 ₽</div></div>
      </div>
      <div className="notif absolute left-[40px] bottom-6 z-20 w-[300px] rounded-2xl bg-white/95 backdrop-blur px-4 py-3 shadow-2xl text-ink">
        <div className="flex items-center gap-2 text-[12px] text-muted"><span className="size-2 rounded-full bg-emerald-500 pulse-dot" />Telegram · сейчас</div>
        <div className="mt-1 text-[14px] font-bold">🆕 Заказ №1503 · 3 590 ₽</div>
        <div className="text-[13px] text-muted">Оплачен · курьер завтра 12:00–14:00</div>
      </div>
      <div className="float-b absolute right-0 bottom-0 z-10 w-[170px] rounded-2xl bg-white/10 border border-white/15 backdrop-blur-md p-3 hidden xl:block">
        <div className="text-[11px] uppercase tracking-wider text-white/60 font-bold">Выручка</div>
        <div className="text-[20px] font-extrabold">754 717 ₽</div>
        <div className="mt-2 flex items-end gap-1 h-12">
          {bars.map((h, i) => <div key={i} className="bar-grow flex-1 rounded-sm brand-grad" style={{ height: `${h}%`, animationDelay: `${i * 60}ms` }} />)}
        </div>
      </div>
    </div>
  );
}


export default function Login({ onLogin }: { onLogin: () => void }) {
  const [login, setLogin] = useState("admin");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const r = await api.post<{ token: string }>("/api/auth/login", { login, password });
      auth.set(r.token);
      onLogin();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-full grid lg:grid-cols-[1fr_1.1fr]">
      <div className="hidden lg:flex flex-col justify-between gap-8 bg-ink text-white p-10 xl:p-12 relative overflow-hidden min-h-screen">
        <div className="absolute -right-24 -top-24 size-[420px] rounded-full brand-grad opacity-25 blur-3xl" />
        <div className="absolute -left-32 bottom-0 size-[360px] rounded-full bg-violet-500 opacity-15 blur-3xl" />
        <div className="flex items-center gap-3 relative">
          <LogoMark />
          <div>
            <div className="font-bold text-[18px]">ShopBot</div>
            <div className="text-[13px] text-white/55">Магазин в Telegram</div>
          </div>
        </div>
        <HeroScene />
        <div className="relative">
          <h1 className="text-[34px] xl:text-[40px] font-extrabold leading-[1.1] tracking-tight max-w-md">Заказы, клиенты и продажи бота в одном окне</h1>
          <ul className="mt-6 space-y-2.5 text-white/70 text-[15px]">
            <li>• Канбан заказов: покупатель сразу узнаёт о новом статусе</li>
            <li>• Каталог с вариантами, остатками и выгрузкой в Excel</li>
            <li>• Рассылки по сегментам и промокоды со ссылкой на бота</li>
          </ul>
        </div>
        <div className="text-[12px] text-white/40 relative">aiogram 3 · FastAPI · React</div>
      </div>
      <div className="flex items-center justify-center p-6 min-h-screen lg:min-h-0">
        <form onSubmit={submit} className="w-full max-w-sm">
          <div className="lg:hidden flex items-center gap-3 mb-6"><LogoMark /><span className="font-bold text-[18px]">ShopBot</span></div>
          <div className="lg:hidden relative mb-8 h-[150px]" aria-hidden="true">
            {[[peony, "-rotate-6 left-0 top-3", "float-a"], [boxRed, "rotate-3 left-1/2 -translate-x-1/2 top-0 z-10", "float-b"], [provence, "rotate-[8deg] right-0 top-4", "float-c"]].map(([src, pos, fl], i) => (
              <div key={i} className={`absolute ${pos}`}><img src={src} alt="" className={`${fl} size-[118px] rounded-2xl object-cover border-4 border-white shadow-xl`} /></div>
            ))}
            <div className="notif absolute left-1/2 -translate-x-1/2 -bottom-3 z-20 whitespace-nowrap rounded-full bg-ink text-white text-[12px] font-semibold px-3.5 py-1.5 shadow-lg">🆕 Заказ №1503 · оплачен</div>
          </div>
          <h2 className="text-[26px] font-bold tracking-tight">Вход в админку</h2>
          <p className="text-muted text-[14px] mt-1.5 mb-7">Демо-доступ: admin / admin123</p>
          <div className="space-y-4">
            <Field label="Логин"><Input value={login} onChange={(e) => setLogin(e.target.value)} autoComplete="username" /></Field>
            <Field label="Пароль"><Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" autoFocus /></Field>
          </div>
          {error && <div className="mt-4 rounded-xl bg-rose-50 text-rose-700 text-[13px] px-3.5 py-2.5">{error}</div>}
          <Button variant="primary" className="w-full mt-6" loading={loading} type="submit">Войти</Button>
        </form>
      </div>
    </div>
  );
}
