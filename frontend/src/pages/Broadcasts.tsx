import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { CheckCircle2, ImagePlus, Megaphone, Plus, Send, Eye, Trash2, X } from "lucide-react";
import { api, type Broadcast, type Segment } from "../lib/api";
import { useMeta } from "../lib/meta";
import { dateTime, num, plural } from "../lib/format";
import { Button, Card, cx, Empty, Field, Input, Modal, PageHeader, Pill, Select, Spinner, Textarea, toast } from "../components/ui";
import { TgPreview } from "../components/TgPreview";

type Page = { items: Broadcast[]; segments: Segment[]; counts: Record<string, number>; rate: number };
type Draft = { id?: number; title: string; text: string; photo: string; photo_url: string; button_text: string; button_url: string; segment: string };

const blank = (segment = "all"): Draft => ({ title: "", text: "", photo: "", photo_url: "", button_text: "", button_url: "", segment });

function Editor({ draft, page, onClose, onSaved }: { draft: Draft; page: Page; onClose: () => void; onSaved: () => void }) {
  const [d, setD] = useState(draft);
  const [busy, setBusy] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);
  const { meta } = useMeta();
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setD((x) => ({ ...x, [k]: v }));
  const audience = page.counts[d.segment] ?? 0;
  const seconds = Math.ceil(audience / (page.rate || 25));
  const limit = d.photo ? 1024 : 4096;

  async function persist(): Promise<number | null> {
    if (!d.text.trim()) { toast.error("Напишите текст рассылки"); return null; }
    if (d.button_text && !d.button_url) { toast.error("Укажите ссылку для кнопки"); return null; }
    const body = { title: d.title || d.text.slice(0, 40), text: d.text, photo: d.photo, button_text: d.button_text, button_url: d.button_url, segment: d.segment };
    const r = d.id ? await api.put<Broadcast>(`/api/broadcasts/${d.id}`, body) : await api.post<Broadcast>("/api/broadcasts", body);
    setD((x) => ({ ...x, id: r.id }));
    return r.id;
  }
  async function act(kind: "save" | "test" | "send") {
    if (kind === "send" && !confirm(`Отправить рассылку ${num(audience)} ${plural(audience, "подписчику", "подписчикам", "подписчикам")}? Отменить отправку будет нельзя.`)) return;
    setBusy(kind);
    try {
      const id = await persist();
      if (!id) return;
      if (kind === "test") { await api.post(`/api/broadcasts/${id}/test`); toast.ok("Пробное сообщение отправлено вам в Telegram" + (meta?.emulator ? " (чат владельца в разделе «Бот»)" : "")); return; }
      if (kind === "send") { await api.post(`/api/broadcasts/${id}/send`); toast.ok("Рассылка пошла. Прогресс виден в списке"); }
      else toast.ok("Черновик сохранён");
      onSaved();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy("");
    }
  }
  async function upload(f: File | undefined) {
    if (!f) return;
    const fd = new FormData();
    fd.append("file", f);
    try {
      const r = await api.post<{ name: string; url: string }>("/api/media", fd);
      setD((x) => ({ ...x, photo: r.name, photo_url: r.url }));
    } catch (e) { toast.error((e as Error).message); }
  }

  return (
    <Modal open wide onClose={onClose} title={d.id ? "Рассылка" : "Новая рассылка"}
      footer={
        <>
          <Button onClick={() => act("save")} loading={busy === "save"}>Сохранить черновик</Button>
          <Button icon={<Eye className="size-4" />} onClick={() => act("test")} loading={busy === "test"}>Пробная себе</Button>
          <Button variant="primary" icon={<Send className="size-4" />} onClick={() => act("send")} loading={busy === "send"} disabled={!audience}>Отправить · {num(audience)}</Button>
        </>
      }>
      <div className="grid md:grid-cols-[1fr_340px] gap-6">
        <div className="space-y-4">
          <Field label="Кому">
            <Select value={d.segment} onChange={(e) => set("segment", e.target.value)}>
              {page.segments.map((s) => <option key={s.key} value={s.key}>{s.title} · {num(page.counts[s.key])}</option>)}
            </Select>
          </Field>
          <Field label="Текст" hint={<span className="flex justify-between"><span>Можно &lt;b&gt;жирный&lt;/b&gt; и &lt;i&gt;курсив&lt;/i&gt;, эмодзи</span><span className={cx(d.text.length > limit && "text-rose-600")}>{d.text.length} / {limit}</span></span>}>
            <Textarea rows={6} value={d.text} onChange={(e) => set("text", e.target.value)} placeholder="🌸 Только 3 дня: −15% на все букеты из пионов…" />
          </Field>
          <div>
            <div className="text-[13px] font-semibold mb-1.5">Фото</div>
            {d.photo_url ? (
              <div className="flex items-center gap-3">
                <img src={d.photo_url} className="size-16 rounded-xl object-cover" alt="" />
                <Button size="sm" icon={<X className="size-4" />} onClick={() => setD((x) => ({ ...x, photo: "", photo_url: "" }))}>Убрать</Button>
              </div>
            ) : <Button size="sm" icon={<ImagePlus className="size-4" />} onClick={() => fileRef.current?.click()}>Добавить фото</Button>}
            <input ref={fileRef} type="file" accept="image/*" hidden onChange={(e) => upload(e.target.files?.[0])} />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Кнопка"><Input value={d.button_text} onChange={(e) => set("button_text", e.target.value)} placeholder="Выбрать пионы" /></Field>
            <Field label="Ссылка кнопки"><Input value={d.button_url} onChange={(e) => set("button_url", e.target.value)} placeholder={`https://t.me/${meta?.bot.username ?? "bot"}?start=p_1`} /></Field>
          </div>
          <Field label="Название для себя"><Input value={d.title} onChange={(e) => set("title", e.target.value)} placeholder="Акция на пионы" /></Field>
        </div>
        <div>
          <div className="text-[13px] font-semibold mb-1.5">Предпросмотр</div>
          <TgPreview text={d.text} photo={d.photo_url} button={d.button_text} botName={meta?.shop.name ?? "Бот"} />
          <div className="text-[12px] text-muted mt-3 leading-relaxed">
            Отправка займёт около {seconds < 60 ? `${Math.max(seconds, 1)} сек` : `${Math.ceil(seconds / 60)} мин`}: не больше {page.rate} сообщений в секунду, чтобы Telegram не ограничил бота. Кто заблокировал бота, будет отмечен и исключён из следующих рассылок.
          </div>
        </div>
      </div>
    </Modal>
  );
}

export default function Broadcasts() {
  const [page, setPage] = useState<Page | null>(null);
  const [edit, setEdit] = useState<Draft | null>(null);
  const [params, setParams] = useSearchParams();

  const load = () => api.get<Page>("/api/broadcasts").then(setPage).catch((e) => toast.error(e.message));
  useEffect(() => { load(); }, []);
  useEffect(() => {
    if (params.get("new")) { setEdit(blank(params.get("segment") ?? "all")); setParams({}, { replace: true }); }
  }, [params, setParams]);
  // ?open=id: сразу открыть черновик (ссылка из уведомления или закладки)
  useEffect(() => {
    const id = Number(params.get("open"));
    if (!id || !page) return;
    const b = page.items.find((x) => x.id === id && x.status === "draft");
    if (b) setEdit({ ...b });
    setParams({}, { replace: true });
  }, [params, page, setParams]);
  // пока что-то отправляется, обновляем прогресс
  useEffect(() => {
    if (!page?.items.some((b) => b.status === "sending")) return;
    const t = setInterval(load, 1500);
    return () => clearInterval(t);
  }, [page]);

  async function remove(b: Broadcast) {
    if (!confirm("Удалить рассылку?")) return;
    try { await api.del(`/api/broadcasts/${b.id}`); load(); } catch (e) { toast.error((e as Error).message); }
  }
  const segTitle = (k: string) => page?.segments.find((s) => s.key === k)?.title ?? k;

  return (
    <>
      <PageHeader title="Рассылки" subtitle="Сообщения подписчикам бота по сегментам: акции, новинки, напоминания"
        actions={<Button variant="primary" icon={<Plus className="size-4" />} onClick={() => setEdit(blank())}>Рассылка</Button>} />
      {!page ? <Spinner /> : page.items.length === 0 ? (
        <Card><Empty icon={<Megaphone className="size-5" />} title="Рассылок пока нет" text="Расскажите подписчикам об акции или новинке" action={<Button variant="primary" onClick={() => setEdit(blank())}>Создать рассылку</Button>} /></Card>
      ) : (
        <div className="space-y-3 stagger">
          {page.items.map((b) => {
            const pct = b.total ? Math.round(((b.sent + b.failed + b.blocked) / b.total) * 100) : 0;
            return (
              <div key={b.id} className="bg-white rounded-2xl border border-line shadow-card p-5 flex flex-col lg:flex-row gap-5">
                {b.photo_url && <img src={b.photo_url} alt="" className="size-20 rounded-xl object-cover shrink-0" />}
                <div className="flex-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="font-bold text-[16px]">{b.title}</h3>
                    {b.status === "draft" && <Pill className="bg-slate-100 text-slate-600">Черновик</Pill>}
                    {b.status === "sending" && <Pill className="bg-amber-50 text-amber-700">Отправляется · {pct}%</Pill>}
                    {b.status === "done" && <Pill className="bg-emerald-50 text-emerald-700"><CheckCircle2 className="size-3" /> Отправлена</Pill>}
                    {b.status === "failed" && <Pill className="bg-rose-50 text-rose-700">Ошибка</Pill>}
                  </div>
                  <div className="text-[13px] text-muted mt-1">{segTitle(b.segment)} · {b.finished_at ? dateTime(b.finished_at) : `создана ${dateTime(b.created_at)}`}</div>
                  <p className="text-[14px] mt-2 line-clamp-2 whitespace-pre-line">{b.text.replace(/<[^>]+>/g, "")}</p>
                  {b.status === "sending" && <div className="h-2 rounded-full bg-[#f1eff6] mt-3 overflow-hidden"><div className="h-full funnel-grad transition-all" style={{ width: `${pct}%` }} /></div>}
                </div>
                {b.status !== "draft" ? (
                  <div className="grid grid-cols-3 lg:grid-cols-3 gap-2 lg:w-[330px] shrink-0">
                    <Metric k="Доставлено" v={num(b.sent)} sub={b.total ? `из ${num(b.total)}` : ""} />
                    <Metric k="Заблокировали" v={num(b.blocked)} sub={b.failed ? `ошибок ${b.failed}` : ""} />
                    <Metric k="Заказов за 3 дня" v={num(b.orders_after)} accent />
                  </div>
                ) : (
                  <div className="flex gap-2 items-start shrink-0">
                    <Button onClick={() => setEdit({ ...b })}>Открыть</Button>
                    <button onClick={() => remove(b)} className="size-11 grid place-items-center rounded-xl text-muted hover:text-rose-600 hover:bg-canvas" title="Удалить"><Trash2 className="size-4" /></button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
      {edit && page && <Editor draft={edit} page={page} onClose={() => setEdit(null)} onSaved={() => { setEdit(null); load(); }} />}
    </>
  );
}

function Metric({ k, v, sub, accent }: { k: string; v: string; sub?: string; accent?: boolean }) {
  return (
    <div className="rounded-xl bg-canvas px-3 py-2.5">
      <div className="text-[11px] text-muted leading-tight">{k}</div>
      <div className={cx("text-[20px] font-extrabold tnum", accent && "text-brand")}>{v}</div>
      {sub && <div className="text-[11px] text-muted">{sub}</div>}
    </div>
  );
}
