import { useEffect, useState } from "react";
import { useNavigate } from "react-router";
import { Ban, ChevronLeft, ChevronRight, Megaphone, MessageCircle, ShoppingCart } from "lucide-react";
import { api, type Client, type ClientCard, type Segment } from "../lib/api";
import { dateOnly, dateTime, num, plural, rub, rubR, sourceTitle, statusTitle, STATUS, timeAgo } from "../lib/format";
import { Button, cx, Drawer, Empty, PageHeader, MiniSpinner, Pill, Select, Spinner, Textarea, toast, SearchInput } from "../components/ui";

type ClientsPage = { items: Client[]; total: number; segments: Segment[]; counts: Record<string, number> };

const TAGS: Record<string, { title: string; cls: string }> = {
  vip: { title: "VIP", cls: "bg-brand-soft text-brand-2" },
  regular: { title: "Постоянный", cls: "bg-violet/10 text-violet" },
  sleeping: { title: "Уснул", cls: "bg-amber-50 text-amber-700" },
  abandoned: { title: "Корзина", cls: "bg-orange-50 text-orange-700" },
  new: { title: "Новый", cls: "bg-emerald-50 text-emerald-700" },
  no_orders: { title: "Без покупок", cls: "bg-slate-100 text-slate-500" },
};
const SEG_SHORT: Record<string, string> = { all: "Все", vip: "VIP", regular: "Постоянные", sleeping: "Уснувшие", abandoned: "Брошенная корзина", no_orders: "Без покупок", new: "Новые" };

function initials(name: string) {
  return name.split(/\s+/).map((x) => x[0]).join("").slice(0, 2).toUpperCase();
}
const AV = ["bg-pink-100 text-pink-700", "bg-violet-100 text-violet-700", "bg-amber-100 text-amber-700", "bg-emerald-100 text-emerald-700", "bg-sky-100 text-sky-700"];

function ClientDrawer({ id, onClose, onSaved }: { id: number | null; onClose: () => void; onSaved: () => void }) {
  const [c, setC] = useState<ClientCard | null>(null);
  const [note, setNote] = useState("");
  const nav = useNavigate();
  useEffect(() => {
    if (!id) return;
    setC(null);
    api.get<ClientCard>(`/api/clients/${id}`).then((x) => { setC(x); setNote(x.note); });
  }, [id]);
  async function save() {
    if (!c) return;
    await api.patch(`/api/clients/${c.id}`, { note });
    setC({ ...c, note });
    toast.ok("Заметка сохранена");
    onSaved();
  }
  return (
    <Drawer open={id !== null} onClose={onClose} title={c?.name ?? "Клиент"}
      footer={c?.username ? <a href={`https://t.me/${c.username}`} target="_blank" rel="noreferrer"><Button variant="primary" icon={<MessageCircle className="size-4" />}>Написать в Telegram</Button></a> : undefined}>
      {!c ? <MiniSpinner /> : (
        <div className="space-y-6 text-[14px]">
          <div className="flex flex-wrap gap-1.5">
            {c.blocked && <Pill className="bg-ink text-white"><Ban className="size-3" /> Заблокировал бота</Pill>}
            {c.tags.map((t) => TAGS[t] && <Pill key={t} className={TAGS[t].cls}>{TAGS[t].title}</Pill>)}
          </div>
          <div className="grid grid-cols-3 gap-3">
            {[["Покупки", rub(c.total_spent)], ["Заказов", num(c.orders_count)], ["Средний чек", rubR(c.avg_check)]].map(([k, v]) => (
              <div key={k} className="rounded-xl bg-canvas p-3"><div className="text-[12px] text-muted">{k}</div><div className="font-bold mt-0.5 tnum">{v}</div></div>
            ))}
          </div>
          <div className="space-y-2">
            <Row k="Телефон" v={c.phone || "—"} />
            <Row k="Telegram" v={c.username ? `@${c.username}` : `id ${c.tg_id}`} />
            <Row k="Откуда пришёл" v={sourceTitle(c.source)} />
            <Row k="Подписался" v={dateOnly(c.created_at)} />
            <Row k="Был в боте" v={timeAgo(c.last_seen)} />
          </div>
          {c.cart.length > 0 && (
            <div className="rounded-xl bg-orange-50 p-4">
              <div className="font-bold flex items-center gap-2 text-orange-800"><ShoppingCart className="size-4" />В корзине, но не оформил</div>
              {c.cart.map((i, n) => <div key={n} className="flex justify-between mt-2 text-orange-900"><span>{i.title} × {i.qty}</span><b className="tnum">{rub(i.price * i.qty)}</b></div>)}
            </div>
          )}
          <div>
            <h4 className="font-bold mb-2">Заметка</h4>
            <Textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Например: любит пионы, день рождения мамы 12 марта" />
            {note !== c.note && <Button size="sm" className="mt-2" onClick={save}>Сохранить</Button>}
          </div>
          <div>
            <h4 className="font-bold mb-2">Заказы</h4>
            {c.orders.length === 0 ? <div className="text-muted">Пока не покупал</div> : c.orders.map((o) => (
              <button key={o.id} onClick={() => nav(`/orders?open=${o.id}`)} className="w-full flex items-center gap-3 py-2.5 border-t border-line first:border-0 text-left hover:bg-canvas/60 rounded-lg px-1">
                <div className="flex-1 min-w-0">
                  <div className="font-semibold">№{o.number} · {rub(o.total)}</div>
                  <div className="text-[12px] text-muted truncate">{dateTime(o.created_at)} · {o.items.map((i) => i.title).join(", ")}</div>
                </div>
                <Pill className={STATUS[o.status].pill}>{statusTitle(o)}</Pill>
              </button>
            ))}
          </div>
        </div>
      )}
    </Drawer>
  );
}
function Row({ k, v }: { k: string; v: React.ReactNode }) {
  return <div className="flex justify-between gap-4"><span className="text-muted">{k}</span><span className="text-right">{v}</span></div>;
}

export default function Clients() {
  const [segment, setSegment] = useState("all");
  const [q, setQ] = useState("");
  const [qd, setQd] = useState("");
  const [sort, setSort] = useState("spent");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<ClientsPage | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  const [tick, setTick] = useState(0);
  const nav = useNavigate();
  const PER = 50;

  useEffect(() => { const t = setTimeout(() => { setQd(q); setPage(1); }, 300); return () => clearTimeout(t); }, [q]);
  useEffect(() => {
    api.get<ClientsPage>(`/api/clients?segment=${segment}&q=${encodeURIComponent(qd)}&sort=${sort}&page=${page}&per_page=${PER}`).then(setData).catch((e) => toast.error(e.message));
  }, [segment, qd, sort, page, tick]);

  const pages = data ? Math.max(1, Math.ceil(data.total / PER)) : 1;

  return (
    <>
      <PageHeader
        title="Клиенты"
        subtitle="Все, кто запускал бота: покупки, источник и сегменты для рассылок"
        actions={segment !== "all" && data ? <Button variant="primary" icon={<Megaphone className="size-4" />} onClick={() => nav(`/broadcasts?new=1&segment=${segment}`)}>Рассылка по сегменту · {num(data.counts[segment])}</Button> : undefined}
      />
      <div className="flex flex-wrap gap-2 mb-4">
        {(data?.segments ?? Object.keys(SEG_SHORT).map((k) => ({ key: k, title: SEG_SHORT[k] }))).map((s) => (
          <button key={s.key} title={s.title} onClick={() => { setSegment(s.key); setPage(1); }}
            className={cx("h-10 rounded-full px-4 text-[13px] font-semibold border transition", segment === s.key ? "bg-ink text-white border-ink" : "bg-white border-line hover:border-[#d9d6e3]")}>
            {SEG_SHORT[s.key] ?? s.title} {data && <span className="opacity-50 tnum">{num(data.counts[s.key])}</span>}
          </button>
        ))}
      </div>
      <div className="flex flex-col sm:flex-row gap-3 mb-5">
        <SearchInput value={q} onChange={setQ} placeholder="Имя, @username или телефон" className="sm:w-[300px]" />
        <Select value={sort} onChange={(e) => setSort(e.target.value)} className="sm:w-[220px] sm:ml-auto">
          <option value="spent">Сначала больше покупок</option>
          <option value="orders">Сначала больше заказов</option>
          <option value="last_order">Недавно покупали</option>
          <option value="recent">Новые подписчики</option>
        </Select>
      </div>

      {!data ? <Spinner /> : data.items.length === 0 ? <div className="bg-white rounded-2xl border border-line"><Empty title="Никого не нашли" /></div> : (
        <div className="bg-white rounded-2xl border border-line shadow-card overflow-hidden">
          {/* телефон: карточки вместо таблицы */}
          <div className="md:hidden divide-y divide-line">
            {data.items.map((c) => (
              <button key={c.id} onClick={() => setOpen(c.id)} className={cx("w-full flex items-center gap-3 px-4 py-3.5 text-left active:bg-canvas", c.blocked && "opacity-50")}>
                <div className={cx("size-10 rounded-full grid place-items-center text-[12px] font-bold shrink-0", AV[c.id % AV.length])}>{initials(c.name)}</div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2"><span className="font-semibold truncate">{c.name}</span>{c.tags.includes("vip") && <Pill className={TAGS.vip.cls}>VIP</Pill>}</div>
                  <div className="text-[12px] text-muted truncate">{c.orders_count ? `${c.orders_count} ${plural(c.orders_count, "заказ", "заказа", "заказов")} · ${c.last_order_at ? timeAgo(c.last_order_at) : ""}` : sourceTitle(c.source)}</div>
                </div>
                <div className="text-right shrink-0"><div className="font-bold tnum text-[14px]">{c.total_spent ? rub(c.total_spent) : "—"}</div></div>
              </button>
            ))}
          </div>
          <div className="hidden md:block overflow-x-auto">
          <table className="w-full text-[14px] min-w-[820px]">
            <thead>
              <tr className="text-left text-[12px] uppercase tracking-wider text-muted border-b border-line">
                <th className="px-5 py-3.5 font-bold">Клиент</th><th className="px-3 font-bold">Метки</th><th className="px-3 font-bold text-right">Заказов</th>
                <th className="px-3 font-bold text-right">Покупки</th><th className="px-3 font-bold">Последний заказ</th><th className="px-5 font-bold">Источник</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((c) => (
                <tr key={c.id} onClick={() => setOpen(c.id)} className={cx("border-b border-line last:border-0 hover:bg-canvas/70 cursor-pointer", c.blocked && "opacity-50")}>
                  <td className="px-5 py-3">
                    <div className="flex items-center gap-3">
                      <div className={cx("size-9 rounded-full grid place-items-center text-[12px] font-bold shrink-0", AV[c.id % AV.length])}>{initials(c.name)}</div>
                      <div className="min-w-0">
                        <div className="font-semibold truncate">{c.name}{c.blocked && <Ban className="inline size-3.5 ml-1.5 text-muted" />}</div>
                        <div className="text-[12px] text-muted truncate">{c.username ? `@${c.username}` : c.phone || `id ${c.tg_id}`}</div>
                      </div>
                    </div>
                  </td>
                  <td className="px-3"><div className="flex flex-wrap gap-1">{c.tags.filter((t) => t !== "no_orders").map((t) => TAGS[t] && <Pill key={t} className={TAGS[t].cls}>{TAGS[t].title}</Pill>)}</div></td>
                  <td className="px-3 text-right tnum">{c.orders_count}</td>
                  <td className="px-3 text-right font-bold tnum">{c.total_spent ? rub(c.total_spent) : "—"}</td>
                  <td className="px-3 text-[13px] text-muted">{c.last_order_at ? timeAgo(c.last_order_at) : "—"}</td>
                  <td className="px-5 text-[13px]">{sourceTitle(c.source)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
          <div className="flex items-center justify-between px-5 py-3 border-t border-line text-[13px] text-muted">
            <span>{num(data.total)} {plural(data.total, "клиент", "клиента", "клиентов")}</span>
            {pages > 1 && (
              <span className="flex items-center gap-2">
                <button disabled={page <= 1} onClick={() => setPage(page - 1)} className="size-8 grid place-items-center rounded-lg hover:bg-canvas disabled:opacity-30"><ChevronLeft className="size-4" /></button>
                <span className="tnum">{page} / {pages}</span>
                <button disabled={page >= pages} onClick={() => setPage(page + 1)} className="size-8 grid place-items-center rounded-lg hover:bg-canvas disabled:opacity-30"><ChevronRight className="size-4" /></button>
              </span>
            )}
          </div>
        </div>
      )}
      <ClientDrawer id={open} onClose={() => setOpen(null)} onSaved={() => setTick((t) => t + 1)} />
    </>
  );
}
