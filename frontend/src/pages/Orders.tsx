import { useCallback, useEffect, useMemo, useState, type DragEvent } from "react";
import { useSearchParams } from "react-router";
import { Download, LayoutGrid, List, Phone, Star, Truck } from "lucide-react";
import { api, fileUrl, type Order, type OrderStatus, type OrdersPage } from "../lib/api";
import { useMeta } from "../lib/meta";
import { dateTime, deliveryLine, PAYMENT, rub, sourceTitle, statusTitle, STATUS, timeAgo } from "../lib/format";
import { Button, cx, Drawer, Empty, PageHeader, Pill, Segmented, MiniSpinner, Spinner, Textarea, Thumb, toast, SearchInput } from "../components/ui";

const COLUMNS: OrderStatus[] = ["new", "paid", "assembling", "courier", "done"];
type Scope = "today" | "tomorrow" | "active";
type Kanban = Record<OrderStatus, Order[]>;

const NEXT: Partial<Record<OrderStatus, { status: OrderStatus; label: (o: Order) => string }[]>> = {
  new: [{ status: "paid", label: () => "Отметить оплату вручную" }],
  paid: [{ status: "assembling", label: () => "💐 Собирается" }],
  assembling: [{ status: "courier", label: (o) => (o.delivery_type === "pickup" ? "🎀 Готов к выдаче" : "🚚 Передан курьеру") }],
  courier: [{ status: "done", label: () => "✅ Выполнен" }],
};

function Tags({ o }: { o: Order }) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {o.status === "new" && <Pill className="bg-brand-soft text-brand-2">Ждёт оплаты</Pill>}
      {o.status === "paid" && o.payment_method && <Pill className="bg-emerald-50 text-emerald-700">{PAYMENT[o.payment_method] ?? o.payment_method}</Pill>}
      {o.card_text && o.status !== "done" && <Pill className="bg-amber-50 text-amber-700">Открытка</Pill>}
      {o.status === "courier" && <Pill className="bg-blue-50 text-blue-700">{o.delivery_type === "pickup" ? "Ждёт клиента" : "В пути"}</Pill>}
      {o.promo_code && o.status !== "done" && <Pill className="bg-violet/10 text-violet">{o.promo_code}</Pill>}
      {o.rating && <Pill className="bg-brand-soft text-brand-2">★ {o.rating},0</Pill>}
    </div>
  );
}

function OrderCard({ o, onOpen, onDragStart, dragging }: { o: Order; onOpen: () => void; onDragStart: (e: DragEvent) => void; dragging: boolean }) {
  const item = o.items[0];
  return (
    <div
      draggable
      onDragStart={onDragStart}
      onClick={onOpen}
      className={cx(
        "bg-white rounded-xl border border-line p-3 cursor-grab active:cursor-grabbing transition hover:shadow-card hover:border-[#dedbe8] select-none",
        dragging && "opacity-40 rotate-1",
      )}
    >
      <div className="flex justify-between font-bold text-[14px] tnum"><span>№{o.number}</span><span>{rub(o.total)}</span></div>
      <div className="flex gap-2.5 mt-2.5 items-center">
        <Thumb src={item?.photo} className="size-10 rounded-lg shrink-0" />
        <div className="text-[13px] leading-snug line-clamp-3">
          {item?.title}
          {o.items.length > 1 && <span className="text-muted"> +{o.items.length - 1}</span>}
        </div>
      </div>
      <div className="text-[12px] text-muted mt-2.5 flex gap-1.5"><Truck className="size-3.5 mt-px shrink-0" />{o.status === "done" ? `Выполнен ${timeAgo(o.updated_at)}` : deliveryLine(o)}</div>
      <div className="mt-2"><Tags o={o} /></div>
    </div>
  );
}

export function OrderDrawer({ id, onClose, onChanged }: { id: number | null; onClose: () => void; onChanged: () => void }) {
  const [o, setO] = useState<Order | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState("");

  useEffect(() => {
    if (!id) return;
    setO(null);
    api.get<Order>(`/api/orders/${id}`).then((x) => { setO(x); setNote(x.manager_note); }).catch((e) => toast.error(e.message));
  }, [id]);

  async function setStatus(status: OrderStatus) {
    if (!o) return;
    if (status === "cancelled" && !confirm(`Отменить заказ №${o.number}? Покупатель получит сообщение.`)) return;
    setBusy(status);
    try {
      const x = await api.post<Order>(`/api/orders/${o.id}/status`, { status });
      setO(x);
      toast.ok(`Заказ №${x.number}: ${statusTitle(x).toLowerCase()}. Покупатель получил сообщение`);
      onChanged();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy("");
    }
  }

  async function saveNote() {
    if (!o) return;
    const x = await api.patch<Order>(`/api/orders/${o.id}`, { manager_note: note });
    setO(x);
    toast.ok("Заметка сохранена");
  }

  return (
    <Drawer
      open={id !== null}
      onClose={onClose}
      title={o ? <span className="flex items-center gap-3">Заказ №{o.number} <Pill className={STATUS[o.status].pill}>{statusTitle(o)}</Pill></span> : "Заказ"}
      footer={o && (
        <>
          {(NEXT[o.status] ?? []).map((n) => (
            <Button key={n.status} variant="primary" loading={busy === n.status} onClick={() => setStatus(n.status)}>{n.label(o)}</Button>
          ))}
          {!["done", "cancelled"].includes(o.status) && <Button variant="danger" loading={busy === "cancelled"} onClick={() => setStatus("cancelled")}>Отменить</Button>}
        </>
      )}
    >
      {!o ? <MiniSpinner /> : (
        <div className="space-y-6 text-[14px]">
          <section>
            {o.items.map((i) => (
              <div key={i.id} className="flex items-center gap-3 py-2.5">
                <Thumb src={i.photo} className="size-14 rounded-xl" />
                <div className="flex-1">
                  <div className="font-semibold">{i.title}</div>
                  <div className="text-muted text-[13px] tnum">{rub(i.price)} × {i.qty}</div>
                </div>
                <div className="font-bold tnum">{rub(i.price * i.qty)}</div>
              </div>
            ))}
            <div className="mt-3 rounded-xl bg-canvas p-4 space-y-1.5 tnum">
              <Row k="Товары" v={rub(o.items_total)} />
              {o.discount > 0 && <Row k={`Промокод ${o.promo_code}`} v={`−${rub(o.discount)}`} />}
              <Row k="Доставка" v={o.delivery_price ? rub(o.delivery_price) : "бесплатно"} />
              <div className="flex justify-between font-bold text-[16px] pt-1.5"><span>Итого</span><span>{rub(o.total)}</span></div>
              <div className="text-[12px] text-muted">{o.paid_at ? `Оплачен ${dateTime(o.paid_at)} · ${PAYMENT[o.payment_method] ?? o.payment_method}` : o.reserved_until && o.status === "new" ? `Ждёт оплаты, бронь до ${dateTime(o.reserved_until)}` : "Не оплачен"}</div>
            </div>
          </section>

          <section className="space-y-2.5">
            <h4 className="font-bold">Получение</h4>
            <Row k="Способ" v={deliveryLine(o)} />
            {o.address && <Row k="Адрес" v={o.address} />}
            <Row k="Получатель" v={o.recipient_name || "—"} />
            {o.card_text && <div className="rounded-xl bg-amber-50 text-amber-900 px-3.5 py-2.5">💌 «{o.card_text}»</div>}
          </section>

          <section className="space-y-2.5">
            <h4 className="font-bold">Покупатель</h4>
            <Row k="Имя" v={o.customer.name} />
            <Row k="Телефон" v={<a className="text-brand font-semibold inline-flex items-center gap-1" href={`tel:${o.phone.replace(/[^\d+]/g, "")}`}><Phone className="size-3.5" />{o.phone}</a>} />
            {o.customer.username && <Row k="Telegram" v={<a className="text-brand font-semibold" href={`https://t.me/${o.customer.username}`} target="_blank" rel="noreferrer">@{o.customer.username}</a>} />}
            <Row k="Источник" v={sourceTitle(o.source)} />
            {o.rating && <Row k="Оценка" v={<span className="inline-flex gap-0.5 text-brand">{Array.from({ length: o.rating }, (_, i) => <Star key={i} className="size-4 fill-current" />)}</span>} />}
          </section>

          <section>
            <h4 className="font-bold mb-2">Заметка менеджера</h4>
            <Textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Видна только в админке" />
            {note !== o.manager_note && <Button size="sm" className="mt-2" onClick={saveNote}>Сохранить заметку</Button>}
          </section>

          <section>
            <h4 className="font-bold mb-3">История</h4>
            <ol className="relative border-l-2 border-line ml-1.5 space-y-3.5">
              {o.events?.map((e, n) => (
                <li key={n} className="pl-4 relative">
                  <span className={cx("absolute -left-[7px] top-1.5 size-3 rounded-full ring-4 ring-white", STATUS[e.status]?.dot ?? "bg-slate-300")} />
                  <div className="font-semibold">{STATUS[e.status]?.title ?? e.status}</div>
                  <div className="text-[12px] text-muted">{dateTime(e.at)} · {({ bot: "бот", payment: "платёж", owner: "владелец в Telegram", admin: "админка", system: "автоматически" } as Record<string, string>)[e.by] ?? e.by}{e.note ? ` · ${e.note}` : ""}</div>
                </li>
              ))}
            </ol>
          </section>
        </div>
      )}
    </Drawer>
  );
}

function Row({ k, v }: { k: string; v: React.ReactNode }) {
  return <div className="flex justify-between gap-4"><span className="text-muted">{k}</span><span className="text-right">{v}</span></div>;
}

export default function Orders() {
  const [params, setParams] = useSearchParams();
  const [view, setView] = useState<"kanban" | "list">(() => (localStorage.getItem("orders_view") as "kanban" | "list") || "kanban");
  const [scope, setScope] = useState<Scope>("active");
  const [q, setQ] = useState("");
  const [qDebounced, setQDebounced] = useState("");
  const [board, setBoard] = useState<Kanban | null>(null);
  const [list, setList] = useState<OrdersPage | null>(null);
  const [counts, setCounts] = useState<OrdersPage["counts"] | null>(null);
  const [dragId, setDragId] = useState<number | null>(null);
  const [over, setOver] = useState<OrderStatus | null>(null);
  const [flash, setFlash] = useState<number | null>(null);
  const openId = params.get("open") ? Number(params.get("open")) : null;
  const { refresh: refreshMeta } = useMeta();

  useEffect(() => { localStorage.setItem("orders_view", view); }, [view]);
  useEffect(() => { const t = setTimeout(() => setQDebounced(q), 300); return () => clearTimeout(t); }, [q]);

  const load = useCallback(async () => {
    const qs = `scope=${scope}&q=${encodeURIComponent(qDebounced)}`;
    try {
      if (view === "kanban") {
        const [k, c] = await Promise.all([
          api.get<{ columns: Kanban }>(`/api/orders/kanban?${qs}`),
          api.get<OrdersPage>(`/api/orders?scope=active&per_page=1`),
        ]);
        setBoard(k.columns);
        setCounts(c.counts);
      } else {
        const listScope = scope === "active" ? "all" : scope;
        const l = await api.get<OrdersPage>(`/api/orders?scope=${listScope}&q=${encodeURIComponent(qDebounced)}&per_page=100`);
        setList(l);
        setCounts(l.counts);
      }
    } catch (e) {
      toast.error((e as Error).message);
    }
  }, [scope, qDebounced, view]);

  useEffect(() => {
    load();
    const t = setInterval(load, 8000);
    return () => clearInterval(t);
  }, [load]);

  async function drop(status: OrderStatus) {
    setOver(null);
    if (!board || dragId === null) return;
    const from = COLUMNS.find((c) => board[c].some((o) => o.id === dragId));
    setDragId(null);
    if (!from || from === status) return;
    const order = board[from].find((o) => o.id === dragId)!;
    // оптимистично двигаем карточку, при ошибке вернём как было
    const prev = board;
    setBoard({ ...board, [from]: board[from].filter((o) => o.id !== order.id), [status]: [{ ...order, status }, ...board[status]] });
    try {
      const x = await api.post<Order>(`/api/orders/${order.id}/status`, { status });
      toast.ok(`№${x.number}: ${statusTitle(x).toLowerCase()}. Покупатель получил сообщение`);
      setFlash(order.id);
      setTimeout(() => setFlash(null), 2500);
      load();
      refreshMeta();
    } catch (e) {
      setBoard(prev);
      toast.error((e as Error).message);
    }
  }

  const scopeOptions = useMemo(() => [
    { value: "today" as Scope, label: `Сегодня${counts ? ` · ${counts.today}` : ""}` },
    { value: "tomorrow" as Scope, label: `Завтра${counts ? ` · ${counts.tomorrow}` : ""}` },
    { value: "active" as Scope, label: view === "kanban" ? "Все активные" : "Все заказы" },
  ], [counts, view]);

  const open = (id: number) => setParams({ open: String(id) });

  return (
    <>
      <PageHeader
        title="Заказы"
        subtitle="Перетащите карточку, и покупатель сразу получит сообщение о новом статусе"
        actions={
          <>
            <div className="inline-flex rounded-xl border border-line bg-white p-1 shadow-card" role="tablist" aria-label="Вид">
              {([["kanban", "Канбан", LayoutGrid], ["list", "Список", List]] as const).map(([v, label, Icon]) => (
                <button key={v} role="tab" aria-selected={view === v} onClick={() => setView(v)}
                  className={cx("h-9 px-3.5 rounded-lg text-[13px] font-semibold inline-flex items-center gap-2 transition", view === v ? "bg-ink text-white" : "text-muted hover:text-ink")}>
                  <Icon className="size-4" />{label}
                </button>
              ))}
            </div>
          </>
        }
      />
      <div className="flex flex-col md:flex-row md:items-center gap-3 mb-5">
        <Segmented value={scope} onChange={setScope} options={scopeOptions} />
        <div className="md:ml-auto flex gap-2.5">
          <SearchInput value={q} onChange={setQ} placeholder="Номер, имя или телефон" className="flex-1 md:w-[280px]" />
          {view === "list" && <Button icon={<Download className="size-4" />} onClick={() => window.open(fileUrl(`/api/orders/export?scope=${scope === "active" ? "all" : scope}&q=${encodeURIComponent(q)}`), "_blank")}>Excel</Button>}
        </div>
      </div>

      {view === "kanban" ? (
        !board ? <Spinner /> : (
          <div className="flex gap-4 overflow-x-auto scroll-thin pb-4 -mx-4 px-4 sm:mx-0 sm:px-0">
            {COLUMNS.map((c) => (
              <div
                key={c}
                onDragOver={(e) => { e.preventDefault(); setOver(c); }}
                onDragLeave={() => setOver((x) => (x === c ? null : x))}
                onDrop={() => drop(c)}
                className={cx("w-[248px] shrink-0 xl:flex-1 xl:w-auto rounded-2xl p-3 min-h-[520px] transition", over === c ? "bg-brand-soft ring-2 ring-brand/30" : "bg-[#efedf5]")}
              >
                <div className="flex items-center gap-2 px-1.5 pb-3 font-bold text-[14px]">
                  <span className={cx("size-2.5 rounded-full", STATUS[c].dot)} />
                  {STATUS[c].column}
                  <span className="ml-auto text-muted font-semibold tnum">{board[c].length}</span>
                </div>
                <div className="space-y-3">
                  {board[c].map((o) => (
                    <div key={o.id} className={cx("rounded-xl", flash === o.id && "flash")}>
                      <OrderCard o={o} dragging={dragId === o.id} onOpen={() => open(o.id)} onDragStart={(e) => { e.dataTransfer.effectAllowed = "move"; setDragId(o.id); }} />
                    </div>
                  ))}
                  {board[c].length === 0 && <div className="text-center text-[13px] text-muted py-8">Пусто</div>}
                </div>
              </div>
            ))}
          </div>
        )
      ) : !list ? <Spinner /> : list.items.length === 0 ? (
        <Empty title="Заказов не найдено" text="Попробуйте изменить поиск или фильтр" />
      ) : (
        <div className="bg-white rounded-2xl border border-line shadow-card overflow-x-auto">
          <table className="w-full text-[14px] min-w-[860px]">
            <thead>
              <tr className="text-left text-[12px] uppercase tracking-wider text-muted border-b border-line">
                <th className="px-5 py-3.5 font-bold">Заказ</th><th className="px-3 font-bold">Покупатель</th><th className="px-3 font-bold">Состав</th>
                <th className="px-3 font-bold">Получение</th><th className="px-3 font-bold text-right">Сумма</th><th className="px-5 font-bold">Статус</th>
              </tr>
            </thead>
            <tbody>
              {list.items.map((o) => (
                <tr key={o.id} onClick={() => open(o.id)} className="border-b border-line last:border-0 hover:bg-canvas/70 cursor-pointer">
                  <td className="px-5 py-3"><div className="font-bold">№{o.number}</div><div className="text-[12px] text-muted">{dateTime(o.created_at)}</div></td>
                  <td className="px-3"><div className="font-semibold">{o.customer.name}</div><div className="text-[12px] text-muted">{o.phone}</div></td>
                  <td className="px-3 max-w-[240px]"><div className="truncate">{o.items.map((i) => i.title).join(", ")}</div></td>
                  <td className="px-3 text-[13px]">{deliveryLine(o)}</td>
                  <td className="px-3 text-right font-bold tnum">{rub(o.total)}</td>
                  <td className="px-5"><Pill className={STATUS[o.status].pill}>{statusTitle(o)}</Pill></td>
                </tr>
              ))}
            </tbody>
          </table>
          {list.total > list.items.length && <div className="px-5 py-3 text-[13px] text-muted border-t border-line">Показаны последние {list.items.length} из {list.total}. Уточните поиск или выгрузите всё в Excel.</div>}
        </div>
      )}

      <OrderDrawer id={openId} onClose={() => setParams({})} onChanged={() => { load(); refreshMeta(); }} />
    </>
  );
}
