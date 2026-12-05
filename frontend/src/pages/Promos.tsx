import { useState } from "react";
import { Copy, Pencil, Plus, Trash2 } from "lucide-react";
import { api, type Promo } from "../lib/api";
import { dayKey, fromKop, num, rub, toKop } from "../lib/format";
import { Button, Card, Empty, Field, Input, Modal, PageHeader, Pill, Segmented, Spinner, toast, Toggle, useAsync, cx } from "../components/ui";

type Draft = { id?: number; code: string; kind: "percent" | "fixed"; value: string; min_total: string; first_order_only: boolean; max_uses: string; valid_until: string; is_active: boolean; description: string };
const blank: Draft = { code: "", kind: "percent", value: "10", min_total: "", first_order_only: false, max_uses: "", valid_until: "", is_active: true, description: "" };
const toDraft = (p: Promo): Draft => ({
  id: p.id, code: p.code, kind: p.kind, value: p.kind === "percent" ? String(p.value) : fromKop(p.value), min_total: p.min_total ? fromKop(p.min_total) : "",
  first_order_only: p.first_order_only, max_uses: p.max_uses ? String(p.max_uses) : "", valid_until: p.valid_until ? dayKey(new Date(p.valid_until)) : "", is_active: p.is_active, description: p.description,
});

function describe(p: Promo) {
  const parts = [p.kind === "percent" ? `−${p.value}%` : `−${rub(p.value)}`];
  if (p.min_total) parts.push(`от ${rub(p.min_total)}`);
  if (p.first_order_only) parts.push("на первый заказ");
  return parts.join(" ");
}

const norm = (s: string) => s.toLowerCase().replace(/[^a-zа-яё0-9]/g, "");

function Editor({ draft, onClose, onSaved }: { draft: Draft; onClose: () => void; onSaved: () => void }) {
  const [d, setD] = useState(draft);
  const [busy, setBusy] = useState(false);
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setD((x) => ({ ...x, [k]: v }));
  async function save() {
    setBusy(true);
    const body = {
      code: d.code.trim().toUpperCase(), kind: d.kind, value: d.kind === "percent" ? parseInt(d.value, 10) || 0 : toKop(d.value),
      min_total: d.min_total ? toKop(d.min_total) : 0, first_order_only: d.first_order_only, max_uses: d.max_uses ? parseInt(d.max_uses, 10) : null,
      valid_until: d.valid_until || null, is_active: d.is_active, description: d.description,
    };
    try {
      if (d.id) await api.put(`/api/promos/${d.id}`, body); else await api.post("/api/promos", body);
      toast.ok("Промокод сохранён");
      onSaved();
    } catch (e) { toast.error((e as Error).message); } finally { setBusy(false); }
  }
  return (
    <Modal open onClose={onClose} title={d.id ? `Промокод ${d.code}` : "Новый промокод"} footer={<><Button onClick={onClose}>Отмена</Button><Button variant="primary" loading={busy} onClick={save}>Сохранить</Button></>}>
      <div className="space-y-4">
        <Field label="Код" hint="Латиница и цифры, покупатель вводит его в корзине или переходит по ссылке"><Input value={d.code} onChange={(e) => set("code", e.target.value.toUpperCase().replace(/\s/g, ""))} placeholder="VESNA10" autoFocus /></Field>
        <div className="flex items-end gap-3">
          <Segmented value={d.kind} onChange={(v) => set("kind", v)} options={[{ value: "percent", label: "Процент" }, { value: "fixed", label: "Сумма" }]} />
          <Input className="w-32" inputMode="decimal" value={d.value} onChange={(e) => set("value", e.target.value)} />
          <span className="pb-3 text-muted">{d.kind === "percent" ? "%" : "₽"}</span>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Сумма заказа от, ₽"><Input inputMode="decimal" value={d.min_total} onChange={(e) => set("min_total", e.target.value)} placeholder="без ограничений" /></Field>
          <Field label="Лимит применений"><Input inputMode="numeric" value={d.max_uses} onChange={(e) => set("max_uses", e.target.value)} placeholder="без лимита" /></Field>
        </div>
        <Field label="Действует до (включительно)"><Input type="date" value={d.valid_until} onChange={(e) => set("valid_until", e.target.value)} /></Field>
        <Field label="Описание" hint="Покупатель увидит его, когда промокод применится"><Input value={d.description} onChange={(e) => set("description", e.target.value)} placeholder="Скидка 10% на весь заказ" /></Field>
        <Toggle checked={d.first_order_only} onChange={(v) => set("first_order_only", v)} label="Только на первый заказ" />
        <Toggle checked={d.is_active} onChange={(v) => set("is_active", v)} label="Включён" />
      </div>
    </Modal>
  );
}

export default function Promos() {
  const { data, reload } = useAsync(() => api.get<Promo[]>("/api/promos"), []);
  const [edit, setEdit] = useState<Draft | null>(null);
  const copy = (t: string) => navigator.clipboard?.writeText(t).then(() => toast.ok("Ссылка скопирована"), () => toast.error("Не удалось скопировать"));
  async function remove(p: Promo) {
    if (!confirm(`Удалить промокод ${p.code}?`)) return;
    const r = await api.del<{ disabled: boolean }>(`/api/promos/${p.id}`);
    toast.ok(r.disabled ? "Промокодом уже пользовались, поэтому мы его выключили и сохранили статистику" : "Промокод удалён");
    reload();
  }
  return (
    <>
      <PageHeader title="Промокоды" subtitle="Скидки для рекламы и рассылок. У каждого кода есть ссылка: бот откроется с уже применённой скидкой"
        actions={<Button variant="primary" icon={<Plus className="size-4" />} onClick={() => setEdit(blank)}>Промокод</Button>} />
      {!data ? <Spinner /> : data.length === 0 ? <Card><Empty title="Промокодов пока нет" action={<Button variant="primary" onClick={() => setEdit(blank)}>Создать</Button>} /></Card> : (
        <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4 stagger">
          {data.map((p) => {
            const expired = p.valid_until && new Date(p.valid_until) < new Date();
            const off = !p.is_active || expired;
            return (
              <div key={p.id} className={cx("lift bg-white rounded-2xl border border-line shadow-card p-5 flex flex-col", off && "opacity-70")}>
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <div className="font-extrabold text-[20px] tracking-[0.06em]">{p.code}</div>
                    <div className="text-[13px] text-muted mt-0.5">{describe(p)}</div>
                  </div>
                  {!p.is_active ? <Pill className="bg-slate-100 text-slate-500">Выключен</Pill> : expired ? <Pill className="bg-amber-50 text-amber-700">Истёк</Pill> : <Pill className="bg-emerald-50 text-emerald-700">Активен</Pill>}
                </div>
                {p.description && norm(p.description) !== norm(describe(p)) && <p className="text-[14px] mt-3">{p.description}</p>}
                <div className="grid grid-cols-2 gap-2 mt-4">
                  <div className="rounded-xl bg-canvas px-3 py-2.5"><div className="text-[11px] text-muted">Применили</div><div className="font-extrabold text-[18px] tnum">{num(p.used_count)}{p.max_uses ? <span className="text-muted text-[13px] font-semibold"> / {p.max_uses}</span> : null}</div></div>
                  <div className="rounded-xl bg-canvas px-3 py-2.5"><div className="text-[11px] text-muted">Выручка с кодом</div><div className="font-extrabold text-[18px] tnum">{rub(p.revenue ?? 0)}</div></div>
                </div>
                {p.valid_until && <div className="text-[12px] text-muted mt-3">Действует до {new Date(p.valid_until).toLocaleDateString("ru-RU")}</div>}
                <div className="mt-auto pt-4 flex gap-2">
                  <Button size="sm" className="flex-1" icon={<Copy className="size-4" />} onClick={() => copy(p.link)}>Ссылка на бота</Button>
                  <button onClick={() => setEdit(toDraft(p))} className="size-9 grid place-items-center rounded-xl border border-line hover:bg-canvas" title="Изменить"><Pencil className="size-4" /></button>
                  <button onClick={() => remove(p)} className="size-9 grid place-items-center rounded-xl border border-line hover:bg-canvas hover:text-rose-600" title="Удалить"><Trash2 className="size-4" /></button>
                </div>
              </div>
            );
          })}
        </div>
      )}
      {edit && <Editor draft={edit} onClose={() => setEdit(null)} onSaved={() => { setEdit(null); reload(); }} />}
    </>
  );
}
