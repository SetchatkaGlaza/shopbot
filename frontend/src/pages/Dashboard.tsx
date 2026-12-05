import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router";
import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis } from "recharts";
import { Download, Plus } from "lucide-react";
import { api, fileUrl, type OrdersPage, type Stats } from "../lib/api";
import { DELIVERY, dayKey, deliveryLine, num, plural, rub, rubR, shortDate, statusTitle, STATUS } from "../lib/format";
import { Button, Card, cx, PageHeader, Pill, Segmented, MiniSpinner, Spinner, Stat, Thumb, useAsync } from "../components/ui";

function change(pct: number | null, suffix: string) {
  if (pct === null || pct === undefined) return <span>нет данных за прошлый период</span>;
  const up = pct >= 0;
  return (<><b className={up ? "text-emerald-600" : "text-rose-600"}>{up ? "+" : ""}{pct}%</b> {suffix}</>);
}

function ChartTip({ active, payload }: { active?: boolean; payload?: { payload: { date: string; revenue: number; orders: number } }[] }) {
  if (!active || !payload?.length) return null;
  const d = payload[0].payload;
  return (
    <div className="rounded-xl bg-ink text-white px-3 py-2 text-[12px] shadow-pop">
      <div className="font-semibold">{shortDate(d.date)}</div>
      <div className="tnum">{rub(d.revenue)} · {d.orders} {plural(d.orders, "заказ", "заказа", "заказов")}</div>
    </div>
  );
}

export default function Dashboard() {
  const [days, setDays] = useState<"7" | "30" | "90">("30");
  const nav = useNavigate();
  const { data: s, loading } = useAsync(() => api.get<Stats>(`/api/stats?days=${days}`), [days]);
  const [latest, setLatest] = useState<OrdersPage | null>(null);

  useEffect(() => {
    const load = () => api.get<OrdersPage>("/api/orders?scope=all&per_page=6").then(setLatest).catch(() => {});
    load();
    const t = setInterval(load, 8000);
    return () => clearInterval(t);
  }, []);

  const today = dayKey(new Date());
  const peak = s?.by_day.reduce((a, b) => (b.revenue > a.revenue ? b : a), s.by_day[0]);
  const deliveryTotal = s?.delivery.reduce((a, b) => a + b.count, 0) ?? 0;

  return (
    <>
      <PageHeader
        title="Дашборд"
        subtitle={`Продажи через Telegram-бота за последние ${days} ${plural(Number(days), "день", "дня", "дней")}`}
        actions={
          <>
            <Button icon={<Download className="size-4" />} onClick={() => window.open(fileUrl(`/api/orders/export?scope=all`), "_blank")}>Выгрузить в Excel</Button>
            <Button variant="primary" icon={<Plus className="size-4" />} onClick={() => nav("/broadcasts?new=1")}>Рассылка</Button>
          </>
        }
      />
      <div className="mb-5">
        <Segmented value={days} onChange={setDays} options={[{ value: "7", label: "7 дней" }, { value: "30", label: "30 дней" }, { value: "90", label: "90 дней" }]} />
      </div>

      {!s || loading ? <Spinner /> : (
        <>
          <div className="grid grid-cols-2 xl:grid-cols-4 gap-4 stagger">
            <Stat label="Выручка" value={rub(s.revenue)} hint={change(s.revenue_change_pct, "к прошлому периоду")} />
            <Stat label="Заказы" value={num(s.orders_paid)} hint={<>оформлено {num(s.orders_created)}, повторных {s.repeat_pct}%</>} />
            <Stat label="Средний чек" value={rubR(s.avg_check)} hint={<><b className={s.avg_check_change >= 0 ? "text-emerald-600" : "text-rose-600"}>{s.avg_check_change >= 0 ? "+" : "−"}{rubR(Math.abs(s.avg_check_change))}</b> к прошлому периоду</>} />
            <Stat label="Подписчики бота" value={num(s.subscribers)} hint={<><b className="text-emerald-600">+{num(s.new_subscribers)}</b> за период</>} />
          </div>

          <div className="grid xl:grid-cols-[1.45fr_1fr] gap-4 mt-4">
            <Card title="Выручка по дням" subtitle={peak && peak.revenue > 0 ? `Лучший день: ${shortDate(peak.date)}, ${rub(peak.revenue)}` : "Пока нет продаж"}>
              <div className="h-[250px] px-3 pb-3 pt-4">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={s.by_day} margin={{ top: 4, right: 8, left: 8, bottom: 0 }}>
                    <defs>
                      <linearGradient id="bar" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#f0569a" />
                        <stop offset="100%" stopColor="#d81b6a" />
                      </linearGradient>
                    </defs>
                    <XAxis dataKey="date" tickFormatter={shortDate} tick={{ fontSize: 11, fill: "#8d88a0" }} axisLine={false} tickLine={false} interval="preserveStartEnd" minTickGap={28} />
                    <Tooltip content={<ChartTip />} cursor={{ fill: "rgba(226,51,122,.06)" }} />
                    <Bar dataKey="revenue" radius={[4, 4, 0, 0]} maxBarSize={22}>
                      {s.by_day.map((d) => <Cell key={d.date} fill={d.date === today ? "#f8bfd8" : "url(#bar)"} />)}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card title="Воронка покупки" subtitle="От запуска бота до оплаты">
              <div className="px-5 sm:px-6 pb-6 pt-4 space-y-4">
                {s.funnel.map((f) => (
                  <div key={f.key}>
                    <div className="flex justify-between text-[14px] mb-1.5">
                      <span>{f.title}</span>
                      <b className="tnum">{num(f.count)} · {f.pct}%</b>
                    </div>
                    <div className="h-2.5 rounded-full bg-[#f1eff6] overflow-hidden">
                      <div className="h-full rounded-full funnel-grad transition-all" style={{ width: `${Math.max(f.pct, 2)}%` }} />
                    </div>
                  </div>
                ))}
                {s.promo_orders > 0 && (
                  <div className="text-[13px] text-muted pt-1">
                    С промокодом: {num(s.promo_orders)} {plural(s.promo_orders, "заказ", "заказа", "заказов")}, средний чек {rubR(s.promo_avg_check)}
                  </div>
                )}
              </div>
            </Card>
          </div>

          <div className="grid xl:grid-cols-2 gap-4 mt-4">
            <Card title="Хиты продаж" subtitle={`За ${days} ${plural(Number(days), "день", "дня", "дней")}`} action={<Link to="/products" className="text-[13px] font-semibold text-brand">Все товары</Link>}>
              <div className="px-5 sm:px-6 pb-3 pt-3">
                {s.top_products.length === 0 && <div className="py-8 text-center text-muted text-[14px]">Пока нет продаж</div>}
                {s.top_products.map((p) => (
                  <div key={p.product_id} className="flex items-center gap-3.5 py-3 border-t border-line first:border-0">
                    <Thumb src={p.photo ? `/media/${p.photo}` : null} className="size-11 rounded-xl" />
                    <div className="flex-1 min-w-0">
                      <div className="font-semibold text-[14px] truncate">{p.title}</div>
                      <div className="text-[12px] text-muted tnum">{rub(p.revenue)}</div>
                    </div>
                    <div className="font-bold tnum text-[14px]">{num(p.qty)} шт</div>
                  </div>
                ))}
              </div>
            </Card>

            <Card title="Новые заказы" subtitle="Появляются без перезагрузки страницы" action={<Link to="/orders" className="text-[13px] font-semibold text-brand">Все заказы</Link>}>
              <div className="px-5 sm:px-6 pb-3 pt-3">
                {!latest ? <MiniSpinner className="py-8" /> : latest.items.map((o) => (
                  <Link to={`/orders?open=${o.id}`} key={o.id} className="flex items-center gap-3 py-3 border-t border-line first:border-0 hover:bg-canvas/60 -mx-2 px-2 rounded-lg">
                    <div className="flex-1 min-w-0">
                      <div className="font-semibold text-[14px] truncate">№{o.number} · {o.customer.name}</div>
                      <div className="text-[12px] text-muted truncate">{deliveryLine(o)}</div>
                    </div>
                    <div className="font-bold tnum text-[14px]">{rub(o.total)}</div>
                    <Pill className={cx(STATUS[o.status].pill, "w-[104px] justify-center")}>{statusTitle(o)}</Pill>
                  </Link>
                ))}
              </div>
            </Card>
          </div>

          {deliveryTotal > 0 && (
            <Card className="mt-4" title="Как получают заказы">
              <div className="px-5 sm:px-6 pb-6 pt-4">
                <div className="flex h-3 rounded-full overflow-hidden">
                  {s.delivery.map((d, i) => (
                    <div key={d.type} style={{ width: `${(d.count / deliveryTotal) * 100}%` }} className={["bg-brand", "bg-violet", "bg-amber-400"][i % 3]} />
                  ))}
                </div>
                <div className="flex flex-wrap gap-x-6 gap-y-2 mt-3 text-[13px]">
                  {s.delivery.map((d, i) => (
                    <span key={d.type} className="flex items-center gap-2">
                      <span className={cx("size-2.5 rounded-full", ["bg-brand", "bg-violet", "bg-amber-400"][i % 3])} />
                      {DELIVERY[d.type]}: <b className="tnum">{Math.round((d.count / deliveryTotal) * 100)}%</b>
                    </span>
                  ))}
                </div>
              </div>
            </Card>
          )}
        </>
      )}
    </>
  );
}
