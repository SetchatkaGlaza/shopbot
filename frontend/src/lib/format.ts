import type { DeliveryType, Order, OrderStatus } from "./api";

const nf = new Intl.NumberFormat("ru-RU");

/** Копейки -> «4 490 ₽» (копейки показываем, только если они есть). */
export function rub(kop: number | null | undefined): string {
  const v = (kop ?? 0) / 100;
  const s = Number.isInteger(v) ? nf.format(v) : new Intl.NumberFormat("ru-RU", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(v);
  return `${s} ₽`;
}
/** Округлённо до рубля: для средних значений и показателей. */
export const rubR = (kop: number | null | undefined) => `${nf.format(Math.round((kop ?? 0) / 100))} ₽`;
export const num = (n: number | null | undefined) => nf.format(n ?? 0);
export const toKop = (rubles: string | number): number => Math.round(Number(String(rubles).replace(",", ".").replace(/\s/g, "")) * 100) || 0;
export const fromKop = (kop: number | null | undefined): string => (kop == null ? "" : String(kop / 100));

export function plural(n: number, one: string, few: string, many: string): string {
  const a = Math.abs(n) % 100;
  if (a >= 11 && a <= 19) return many;
  const b = a % 10;
  if (b === 1) return one;
  if (b >= 2 && b <= 4) return few;
  return many;
}

const MONTHS = ["янв.", "февр.", "марта", "апр.", "мая", "июня", "июля", "авг.", "сент.", "окт.", "нояб.", "дек."];
const MONTHS_FULL = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"];

const pad = (n: number) => String(n).padStart(2, "0");
export const dayKey = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

/** «2026-12-06» -> «сегодня» / «завтра» / «6 декабря». */
export function humanDate(iso: string): string {
  if (!iso) return "";
  const today = new Date();
  const tomorrow = new Date(Date.now() + 86400000);
  if (iso === dayKey(today)) return "сегодня";
  if (iso === dayKey(tomorrow)) return "завтра";
  const [, m, d] = iso.split("-").map(Number);
  return `${d} ${MONTHS_FULL[m - 1]}`;
}

export function shortDate(iso: string): string {
  const [, m, d] = iso.slice(0, 10).split("-").map(Number);
  return `${d} ${MONTHS[m - 1]}`;
}

/** ISO-время -> «сегодня 14:05» / «3 дек. 14:05». */
export function dateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  const t = `${pad(d.getHours())}:${pad(d.getMinutes())}`;
  const k = dayKey(d);
  if (k === dayKey(new Date())) return `сегодня ${t}`;
  if (k === dayKey(new Date(Date.now() - 86400000))) return `вчера ${t}`;
  return `${d.getDate()} ${MONTHS[d.getMonth()]}${d.getFullYear() !== new Date().getFullYear() ? " " + d.getFullYear() : ""} ${t}`;
}

export function dateOnly(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}`;
}

export function timeAgo(iso: string | null | undefined): string {
  if (!iso) return "—";
  const min = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (min < 1) return "только что";
  if (min < 60) return `${min} мин назад`;
  const h = Math.round(min / 60);
  if (h < 24) return `${h} ${plural(h, "час", "часа", "часов")} назад`;
  const d = Math.round(h / 24);
  return `${d} ${plural(d, "день", "дня", "дней")} назад`;
}

export const STATUS: Record<OrderStatus, { title: string; column: string; dot: string; pill: string }> = {
  new: { title: "Ждёт оплаты", column: "Новые", dot: "bg-brand", pill: "bg-brand-soft text-brand-2" },
  paid: { title: "Оплачен", column: "Оплачены", dot: "bg-emerald-500", pill: "bg-emerald-50 text-emerald-700" },
  assembling: { title: "Собирается", column: "Собираются", dot: "bg-amber-500", pill: "bg-amber-50 text-amber-700" },
  courier: { title: "У курьера", column: "У курьера", dot: "bg-blue-500", pill: "bg-blue-50 text-blue-700" },
  done: { title: "Выполнен", column: "Выполнены", dot: "bg-slate-500", pill: "bg-slate-100 text-slate-600" },
  cancelled: { title: "Отменён", column: "Отменены", dot: "bg-slate-300", pill: "bg-slate-100 text-slate-400" },
};

export function statusTitle(o: Pick<Order, "status" | "delivery_type">): string {
  if (o.status === "courier" && o.delivery_type === "pickup") return "Готов к выдаче";
  return STATUS[o.status].title;
}

export const DELIVERY: Record<DeliveryType, string> = { pickup: "Самовывоз", courier: "Курьер", express: "Срочно" };

export function deliveryLine(o: Pick<Order, "delivery_type" | "delivery_date" | "delivery_slot">): string {
  if (o.delivery_type === "express") return `Срочно, ${humanDate(o.delivery_date)} ${o.delivery_slot}`.trim();
  return `${DELIVERY[o.delivery_type]}, ${humanDate(o.delivery_date)} ${o.delivery_slot}`.trim();
}

export const PAYMENT: Record<string, string> = {
  telegram: "Telegram", yookassa: "ЮKassa", demo: "Демо", manual: "Вручную", sbp: "СБП",
};

export const SOURCE_TITLES: Record<string, string> = {
  vk_promo: "Реклама ВК", inst: "Instagram", avito: "Авито", flyer_mira: "Листовки, ул. Мира", site: "Сайт",
};
export const sourceTitle = (s: string) => (s ? SOURCE_TITLES[s] ?? s : "Напрямую");

/** Телеграм-разметка (HTML parse_mode) -> безопасный HTML для предпросмотра. */
export function tgHtml(text: string): string {
  const esc = text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  return esc
    .replace(/&lt;(\/?)(b|strong|i|em|u|s|code)&gt;/g, "<$1$2>")
    .replace(/&lt;a href="([^"]+)"&gt;(.*?)&lt;\/a&gt;/g, '<a href="$1" target="_blank" rel="noreferrer" class="text-sky-600 underline">$2</a>')
    .replace(/\n/g, "<br>");
}
