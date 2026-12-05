import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router";
import { Bot, Flower2, LayoutGrid, LogOut, Megaphone, Menu, Percent, Settings, ShoppingBag, Users, X } from "lucide-react";
import { MetaProvider, useMeta } from "../lib/meta";
import { num, plural } from "../lib/format";
import { LogoMark } from "./Logo";
import { cx } from "./ui";

const NAV = [
  { to: "/", label: "Дашборд", icon: LayoutGrid, end: true },
  { to: "/orders", label: "Заказы", icon: ShoppingBag, badge: true },
  { to: "/products", label: "Товары", icon: Flower2 },
  { to: "/clients", label: "Клиенты", icon: Users },
  { to: "/broadcasts", label: "Рассылки", icon: Megaphone },
  { to: "/promos", label: "Промокоды", icon: Percent },
  { to: "/bot", label: "Бот", icon: Bot },
  { to: "/settings", label: "Настройки", icon: Settings },
];

function Sidebar({ onLogout, onNavigate }: { onLogout: () => void; onNavigate?: () => void }) {
  const { meta } = useMeta();
  const bot = meta?.bot;
  const ok = bot?.running && !bot.error;
  return (
    <div className="flex h-full flex-col bg-ink text-white px-3 py-5">
      <div className="flex items-center gap-3 px-2 mb-7">
        <LogoMark />
        <div className="min-w-0">
          <div className="font-bold text-[17px] leading-tight">ShopBot</div>
          <div className="text-[12px] text-white/55 truncate">{meta ? `${meta.shop.name} · ${meta.shop.city}` : "…"}</div>
        </div>
      </div>
      <nav className="flex flex-col gap-1">
        {NAV.map(({ to, label, icon: Icon, end, badge }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={onNavigate}
            className={({ isActive }) =>
              cx("flex items-center gap-3 rounded-xl px-3.5 h-11 text-[15px] transition", isActive ? "bg-white/[.09] text-white font-semibold" : "text-white/70 hover:text-white hover:bg-white/[.05]")
            }
          >
            <Icon className="size-[18px] opacity-80" />
            <span className="flex-1">{label}</span>
            {badge && meta && meta.badges.orders > 0 && (
              <span className="min-w-5 h-5 px-1.5 rounded-full bg-brand text-[11px] font-bold grid place-items-center">{meta.badges.orders}</span>
            )}
          </NavLink>
        ))}
      </nav>
      <div className="mt-auto">
        <NavLink to="/bot" onClick={onNavigate} className="block rounded-2xl border border-white/10 bg-white/[.04] px-4 py-3.5 hover:bg-white/[.07] transition">
          <div className="flex items-center gap-2 font-semibold text-[14px]">
            <span className={cx("size-2.5 rounded-full", ok ? "bg-emerald-400 shadow-[0_0_0_4px_rgba(52,211,153,.18)]" : "bg-amber-400")} />
            {ok ? (bot?.mode === "emulator" ? "Бот работает (эмулятор)" : "Бот работает") : bot?.error ? "Бот: ошибка" : "Бот запускается"}
          </div>
          <div className="text-[12px] text-white/55 mt-1 pl-[18px] leading-snug">
            @{bot?.username ?? "…"}
            {meta && <> · {num(meta.subscribers)} {plural(meta.subscribers, "подписчик", "подписчика", "подписчиков")}</>}
          </div>
        </NavLink>
        <button onClick={onLogout} className="mt-3 flex items-center gap-2 px-3 h-10 text-[14px] text-white/55 hover:text-white">
          <LogOut className="size-4" /> Выйти
        </button>
      </div>
    </div>
  );
}

export default function Layout({ onLogout }: { onLogout: () => void }) {
  const [open, setOpen] = useState(false);
  const loc = useLocation();
  useEffect(() => setOpen(false), [loc.pathname]);
  return (
    <MetaProvider>
      <div className="min-h-full lg:pl-[256px]">
        <aside className="hidden lg:block fixed inset-y-0 left-0 w-[256px] z-30">
          <Sidebar onLogout={onLogout} />
        </aside>
        <header className="lg:hidden sticky top-0 z-30 flex items-center gap-3 bg-ink text-white px-4 h-14">
          <button onClick={() => setOpen(true)} className="size-9 grid place-items-center rounded-lg hover:bg-white/10" aria-label="Меню"><Menu className="size-5" /></button>
          <LogoMark className="size-8" />
          <span className="font-bold">ShopBot</span>
        </header>
        {open && (
          <div className="lg:hidden fixed inset-0 z-40 bg-ink/50" onClick={() => setOpen(false)}>
            <div className="slide-in h-full w-[272px] relative" onClick={(e) => e.stopPropagation()}>
              <button onClick={() => setOpen(false)} className="absolute right-3 top-5 z-10 size-9 grid place-items-center text-white/70" aria-label="Закрыть"><X className="size-5" /></button>
              <Sidebar onLogout={onLogout} onNavigate={() => setOpen(false)} />
            </div>
          </div>
        )}
        <main className="px-4 py-6 sm:px-8 sm:py-8 max-w-[1400px] mx-auto">
          <div key={loc.pathname} className="page-in"><Outlet /></div>
        </main>
      </div>
    </MetaProvider>
  );
}
