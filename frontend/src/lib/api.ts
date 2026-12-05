// Тонкая обёртка над fetch: токен админки, ошибки FastAPI на русском, типы ответов.

const TOKEN_KEY = "shopbot_token";

export const auth = {
  get token(): string {
    return localStorage.getItem(TOKEN_KEY) ?? "";
  },
  set(token: string) {
    localStorage.setItem(TOKEN_KEY, token);
  },
  clear() {
    localStorage.removeItem(TOKEN_KEY);
  },
};

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

type Detail = string | { msg?: string; loc?: (string | number)[] }[] | undefined;

function detailText(detail: Detail, fallback: string): string {
  if (!detail) return fallback;
  if (typeof detail === "string") return detail;
  return detail
    .map((d) => {
      const field = d.loc?.filter((x) => x !== "body").join(".");
      return field ? `${field}: ${d.msg}` : d.msg ?? "";
    })
    .join("; ");
}

export async function request<T>(method: string, url: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  if (auth.token) headers.Authorization = `Bearer ${auth.token}`;
  let payload: BodyInit | undefined;
  if (body instanceof FormData) payload = body;
  else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  const res = await fetch(url, { method, headers, body: payload });
  if (res.status === 401 && !url.endsWith("/auth/login")) {
    auth.clear();
    window.dispatchEvent(new Event("shopbot:logout"));
  }
  if (!res.ok) {
    let msg = `Ошибка ${res.status}`;
    try {
      const j = await res.json();
      msg = detailText(j.detail, msg);
    } catch {
      /* не JSON */
    }
    throw new ApiError(res.status, msg);
  }
  const ct = res.headers.get("content-type") ?? "";
  return (ct.includes("json") ? res.json() : res.text()) as Promise<T>;
}

export const api = {
  get: <T>(url: string) => request<T>("GET", url),
  post: <T>(url: string, body?: unknown) => request<T>("POST", url, body ?? {}),
  put: <T>(url: string, body: unknown) => request<T>("PUT", url, body),
  patch: <T>(url: string, body: unknown) => request<T>("PATCH", url, body),
  del: <T>(url: string) => request<T>("DELETE", url),
};

/** Ссылка на файл (Excel), который открывается в новой вкладке: токен передаём параметром. */
export function fileUrl(path: string): string {
  const sep = path.includes("?") ? "&" : "?";
  return `${path}${sep}token=${encodeURIComponent(auth.token)}`;
}

// ---------- типы ----------

export type OrderStatus = "new" | "paid" | "assembling" | "courier" | "done" | "cancelled";
export type DeliveryType = "pickup" | "courier" | "express";

export interface Meta {
  shop: { name: string; city: string; phone: string; manager_username: string; work_hours: string };
  bot: { mode: "" | "emulator" | "webhook" | "polling"; running: boolean; error: string; username: string };
  emulator: boolean;
  payments: { telegram: boolean; yookassa: boolean; demo: boolean };
  badges: { orders: number };
  subscribers: number;
  last_order_id: number;
  default_password: boolean;
}

export interface Stats {
  days: number;
  revenue: number;
  revenue_change_pct: number | null;
  orders_created: number;
  orders_paid: number;
  avg_check: number;
  avg_check_change: number;
  repeat_pct: number;
  promo_orders: number;
  promo_avg_check: number;
  subscribers: number;
  new_subscribers: number;
  by_day: { date: string; revenue: number; orders: number }[];
  funnel: { key: string; title: string; count: number; pct: number }[];
  top_products: { product_id: number; title: string; photo: string; price: number; qty: number; revenue: number }[];
  delivery: { type: DeliveryType; count: number }[];
}

export interface Category {
  id: number;
  title: string;
  emoji: string;
  sort: number;
  is_active: boolean;
  products_count: number;
}

export interface Variant {
  id?: number;
  title: string;
  price: number;
  old_price: number | null;
  stock: number | null;
  reserved?: number;
  sort?: number;
}

export interface Product {
  id: number;
  sku: string;
  title: string;
  description: string;
  category_id: number | null;
  category: string;
  photos: { name: string; url: string }[];
  is_hit: boolean;
  is_new: boolean;
  is_active: boolean;
  sort: number;
  variants: Variant[];
  min_price: number;
  available: number | null;
  created_at: string;
}

export interface OrderItem {
  id: number;
  product_id: number | null;
  variant_id: number | null;
  title: string;
  photo: string;
  price: number;
  qty: number;
}

export interface Order {
  id: number;
  number: number;
  status: OrderStatus;
  delivery_type: DeliveryType;
  delivery_date: string;
  delivery_slot: string;
  address: string;
  recipient_name: string;
  phone: string;
  card_text: string;
  items_total: number;
  discount: number;
  delivery_price: number;
  total: number;
  promo_code: string;
  payment_method: string;
  paid_at: string | null;
  reserved_until: string | null;
  rating: number | null;
  manager_note: string;
  source: string;
  created_at: string;
  updated_at: string;
  customer: { id: number; tg_id: number; name: string; username: string; phone: string };
  items: OrderItem[];
  events?: { status: OrderStatus; by: string; note: string; at: string }[];
}

export interface OrdersPage {
  items: Order[];
  total: number;
  counts: { today: number; tomorrow: number; active: number };
}

export interface Client {
  id: number;
  tg_id: number;
  name: string;
  username: string;
  phone: string;
  first_name: string;
  last_name: string;
  source: string;
  blocked: boolean;
  orders_count: number;
  total_spent: number;
  avg_check: number;
  last_order_at: string | null;
  created_at: string;
  last_seen: string | null;
  note: string;
  tags: string[];
}

export interface ClientCard extends Client {
  orders: Order[];
  cart: { title: string; qty: number; price: number }[];
}

export interface Segment {
  key: string;
  title: string;
}

export interface Promo {
  id: number;
  code: string;
  kind: "percent" | "fixed";
  value: number;
  min_total: number;
  first_order_only: boolean;
  max_uses: number | null;
  used_count: number;
  valid_until: string | null;
  is_active: boolean;
  description: string;
  created_at: string;
  link: string;
  revenue?: number;
}

export interface Broadcast {
  id: number;
  title: string;
  text: string;
  photo: string;
  photo_url: string;
  button_text: string;
  button_url: string;
  segment: string;
  status: "draft" | "sending" | "done" | "failed";
  total: number;
  sent: number;
  failed: number;
  blocked: number;
  orders_after: number;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface SettingsData {
  shop: Meta["shop"];
  texts: Record<string, string>;
  delivery: {
    pickup_enabled: boolean;
    pickup_address: string;
    pickup_hours: string;
    courier_enabled: boolean;
    courier_price: number;
    free_from: number;
    express_enabled: boolean;
    express_price: number;
    express_until_hour: number;
    slots: string[];
    days_ahead: number;
    min_order: number;
  };
  text_titles: Record<string, string>;
  defaults: { texts: Record<string, string> };
}

// эмулятор
export interface EmuButton {
  text: string;
  data: string | null;
  url: string | null;
  inline: string | null;
  pay: boolean;
}
export interface EmuMessage {
  id: number;
  side: "bot" | "user";
  text?: string | null;
  photo?: string | null;
  keyboard?: EmuButton[][] | null;
  invoice?: { title: string; description: string; total: number; currency: string; payload: string; paid?: boolean; prices?: { label: string; amount: number }[]; photo?: string | null };
  date: number;
  edited?: boolean;
  via_bot?: string;
  contact?: boolean;
}
export interface EmuChat {
  user: { id: number; first_name: string; last_name: string; username: string };
  messages: EmuMessage[];
  reply_keyboard: { text: string; contact: boolean }[][] | null;
  toast: { text: string; alert: boolean; at: number } | null;
}
export interface EmuState {
  enabled: boolean;
  version: number;
  changed?: boolean;
  chats?: { buyer: EmuChat; owner: EmuChat };
  bot_username?: string;
  other_sent?: number;
}
export interface InlineResult {
  id: string;
  title: string;
  description?: string;
  thumb?: string | null;
  text?: string;
  keyboard?: EmuButton[][] | null;
}
