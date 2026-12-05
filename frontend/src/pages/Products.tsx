import { useMemo, useRef, useState } from "react";
import { ArrowDown, ArrowUp, Download, EyeOff, FileSpreadsheet, FolderTree, ImagePlus, Plus, Trash2, Upload, X } from "lucide-react";
import { api, fileUrl, type Category, type Product, type Variant } from "../lib/api";
import { fromKop, num, rub, toKop } from "../lib/format";
import { Button, Card, cx, Empty, Field, Input, Modal, PageHeader, Pill, Select, Spinner, Textarea, Thumb, toast, Toggle, useAsync, SearchInput } from "../components/ui";

type Draft = {
  id?: number;
  title: string;
  sku: string;
  description: string;
  category_id: number | null;
  photos: { name: string; url: string }[];
  is_hit: boolean;
  is_new: boolean;
  is_active: boolean;
  variants: { id?: number; title: string; price: string; old_price: string; stock: string }[];
};

const emptyDraft = (cat: number | null): Draft => ({
  title: "", sku: "", description: "", category_id: cat, photos: [], is_hit: false, is_new: false, is_active: true,
  variants: [{ title: "Стандарт", price: "", old_price: "", stock: "" }],
});

const toDraft = (p: Product): Draft => ({
  id: p.id, title: p.title, sku: p.sku, description: p.description, category_id: p.category_id, photos: p.photos,
  is_hit: p.is_hit, is_new: p.is_new, is_active: p.is_active,
  variants: p.variants.map((v) => ({ id: v.id, title: v.title, price: fromKop(v.price), old_price: fromKop(v.old_price), stock: v.stock == null ? "" : String(v.stock) })),
});

function ProductEditor({ draft, cats, onClose, onSaved }: { draft: Draft; cats: Category[]; onClose: () => void; onSaved: () => void }) {
  const [d, setD] = useState<Draft>(draft);
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setD((x) => ({ ...x, [k]: v }));
  const setVar = (i: number, k: keyof Draft["variants"][number], v: string) =>
    setD((x) => ({ ...x, variants: x.variants.map((vv, n) => (n === i ? { ...vv, [k]: v } : vv)) }));

  async function upload(files: FileList | null) {
    if (!files?.length) return;
    setUploading(true);
    try {
      for (const f of Array.from(files)) {
        const fd = new FormData();
        fd.append("file", f);
        const r = await api.post<{ name: string; url: string }>("/api/media", fd);
        setD((x) => ({ ...x, photos: [...x.photos, r] }));
      }
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  async function save() {
    const variants: Variant[] = d.variants.map((v) => ({
      id: v.id, title: v.title.trim(), price: toKop(v.price), old_price: v.old_price ? toKop(v.old_price) : null,
      stock: v.stock === "" ? null : Math.max(0, parseInt(v.stock, 10) || 0),
    }));
    if (!d.title.trim()) return toast.error("Укажите название товара");
    if (variants.some((v) => v.price <= 0)) return toast.error("У каждого варианта должна быть цена");
    setSaving(true);
    const body = { ...d, photos: d.photos.map((p) => p.name), variants };
    try {
      if (d.id) await api.put(`/api/products/${d.id}`, body);
      else await api.post("/api/products", body);
      toast.ok(d.id ? "Товар сохранён. В боте уже новая версия" : "Товар добавлен в каталог бота");
      onSaved();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal open wide onClose={onClose} title={d.id ? "Редактирование товара" : "Новый товар"}
      footer={<><Button onClick={onClose}>Отмена</Button><Button variant="primary" loading={saving} onClick={save}>Сохранить</Button></>}>
      <div className="grid md:grid-cols-[1fr_220px] gap-5">
        <div className="space-y-4">
          <Field label="Название"><Input value={d.title} onChange={(e) => set("title", e.target.value)} placeholder="Пионы «Нежность»" autoFocus /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Раздел">
              <Select value={d.category_id ?? ""} onChange={(e) => set("category_id", e.target.value ? Number(e.target.value) : null)}>
                <option value="">Без раздела</option>
                {cats.map((c) => <option key={c.id} value={c.id}>{c.emoji} {c.title}</option>)}
              </Select>
            </Field>
            <Field label="Артикул"><Input value={d.sku} onChange={(e) => set("sku", e.target.value)} placeholder="PK-100" /></Field>
          </div>
          <Field label="Описание" hint="Покупатель видит его под фото в боте"><Textarea rows={3} value={d.description} onChange={(e) => set("description", e.target.value)} /></Field>
        </div>
        <div>
          <div className="text-[13px] font-semibold mb-1.5">Фото</div>
          <div className="grid grid-cols-2 gap-2">
            {d.photos.map((p, i) => (
              <div key={p.name} className="relative group">
                <Thumb src={p.url} className="aspect-square w-full rounded-xl" />
                {i === 0 && <span className="absolute left-1.5 top-1.5 text-[10px] font-bold bg-white/90 rounded-md px-1.5 py-0.5">Главное</span>}
                <div className="absolute inset-x-1 bottom-1 flex justify-between opacity-0 group-hover:opacity-100 transition">
                  <button className="size-7 grid place-items-center rounded-lg bg-white/95 shadow" title="Сделать главным" onClick={() => set("photos", [p, ...d.photos.filter((x) => x !== p)])}><ArrowUp className="size-3.5" /></button>
                  <button className="size-7 grid place-items-center rounded-lg bg-white/95 shadow text-rose-600" title="Убрать" onClick={() => set("photos", d.photos.filter((x) => x !== p))}><X className="size-3.5" /></button>
                </div>
              </div>
            ))}
            <button onClick={() => fileRef.current?.click()} className="aspect-square rounded-xl border-2 border-dashed border-line grid place-items-center text-muted hover:border-brand/40 hover:text-brand transition">
              {uploading ? <span className="text-[12px]">Загрузка…</span> : <span className="flex flex-col items-center gap-1 text-[12px]"><ImagePlus className="size-5" />Добавить</span>}
            </button>
          </div>
          <input ref={fileRef} type="file" accept="image/*" multiple hidden onChange={(e) => upload(e.target.files)} />
          <div className="text-[11px] text-muted mt-2">JPG, PNG или WEBP до 15 МБ. Уменьшим до 1280 px.</div>
        </div>
      </div>

      <div className="mt-6">
        <div className="flex items-center justify-between mb-2">
          <div className="text-[13px] font-semibold">Варианты и цены</div>
          <button className="text-[13px] font-semibold text-brand" onClick={() => set("variants", [...d.variants, { title: "", price: "", old_price: "", stock: "" }])}>+ Вариант</button>
        </div>
        <div className="rounded-xl border border-line overflow-hidden">
          <div className="hidden sm:grid grid-cols-[1.3fr_1fr_1fr_1fr_36px] gap-2 px-3 py-2 bg-canvas text-[11px] font-bold uppercase tracking-wider text-muted">
            <span>Вариант</span><span>Цена, ₽</span><span>Старая цена</span><span>Остаток</span><span />
          </div>
          {d.variants.map((v, i) => (
            <div key={i} className="grid grid-cols-2 sm:grid-cols-[1.3fr_1fr_1fr_1fr_36px] gap-2 px-3 py-2 border-t border-line first:border-0 sm:first:border-t">
              <Input className="h-10" value={v.title} onChange={(e) => setVar(i, "title", e.target.value)} placeholder="15 шт" />
              <Input className="h-10" inputMode="decimal" value={v.price} onChange={(e) => setVar(i, "price", e.target.value)} placeholder="4490" />
              <Input className="h-10" inputMode="decimal" value={v.old_price} onChange={(e) => setVar(i, "old_price", e.target.value)} placeholder="—" />
              <Input className="h-10" inputMode="numeric" value={v.stock} onChange={(e) => setVar(i, "stock", e.target.value)} placeholder="∞" />
              <button disabled={d.variants.length === 1} onClick={() => set("variants", d.variants.filter((_, n) => n !== i))} className="size-10 grid place-items-center rounded-lg text-muted hover:text-rose-600 disabled:opacity-30" title="Удалить вариант"><Trash2 className="size-4" /></button>
            </div>
          ))}
        </div>
        <div className="text-[12px] text-muted mt-2">Пустой остаток = без ограничений (например, под заказ). Неоплаченные заказы бронируют товар на 30 минут.</div>
      </div>

      <div className="grid sm:grid-cols-3 gap-4 mt-6">
        <Toggle checked={d.is_active} onChange={(v) => set("is_active", v)} label="Показывать в боте" />
        <Toggle checked={d.is_hit} onChange={(v) => set("is_hit", v)} label="🔥 Хит" hint="Попадает в «Хиты недели»" />
        <Toggle checked={d.is_new} onChange={(v) => set("is_new", v)} label="✨ Новинка" />
      </div>
    </Modal>
  );
}

function CategoriesModal({ cats, onClose, onChanged }: { cats: Category[]; onClose: () => void; onChanged: () => void }) {
  const [title, setTitle] = useState("");
  const [emoji, setEmoji] = useState("🌸");
  const run = async (fn: () => Promise<unknown>) => {
    try { await fn(); onChanged(); } catch (e) { toast.error((e as Error).message); }
  };
  const move = (i: number, dir: -1 | 1) => {
    const ids = cats.map((c) => c.id);
    const j = i + dir;
    if (j < 0 || j >= ids.length) return;
    [ids[i], ids[j]] = [ids[j], ids[i]];
    run(() => api.post("/api/categories/reorder", ids));
  };
  return (
    <Modal open onClose={onClose} title="Разделы каталога">
      <div className="space-y-2">
        {cats.map((c, i) => (
          <div key={c.id} className="flex items-center gap-2 rounded-xl border border-line px-3 py-2">
            <input defaultValue={c.emoji} className="w-10 text-center text-[18px] outline-none" maxLength={4}
              onBlur={(e) => e.target.value !== c.emoji && run(() => api.put(`/api/categories/${c.id}`, { ...c, emoji: e.target.value }))} />
            <input defaultValue={c.title} className="flex-1 font-semibold text-[14px] outline-none min-w-0"
              onBlur={(e) => e.target.value.trim() && e.target.value !== c.title && run(() => api.put(`/api/categories/${c.id}`, { ...c, title: e.target.value.trim() }))} />
            <span className="text-[12px] text-muted whitespace-nowrap">{c.products_count} шт</span>
            <button onClick={() => move(i, -1)} className="size-8 grid place-items-center rounded-lg text-muted hover:bg-canvas" title="Выше"><ArrowUp className="size-4" /></button>
            <button onClick={() => move(i, 1)} className="size-8 grid place-items-center rounded-lg text-muted hover:bg-canvas" title="Ниже"><ArrowDown className="size-4" /></button>
            <button onClick={() => confirm(`Удалить раздел «${c.title}»?`) && run(() => api.del(`/api/categories/${c.id}`))} className="size-8 grid place-items-center rounded-lg text-muted hover:text-rose-600" title="Удалить"><Trash2 className="size-4" /></button>
          </div>
        ))}
      </div>
      <div className="flex gap-2 mt-4">
        <Input value={emoji} onChange={(e) => setEmoji(e.target.value)} className="w-16 text-center" maxLength={4} />
        <Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Новый раздел" />
        <Button variant="dark" onClick={() => title.trim() && run(async () => { await api.post("/api/categories", { title: title.trim(), emoji }); setTitle(""); })}>Добавить</Button>
      </div>
      <p className="text-[12px] text-muted mt-3">Порядок разделов здесь = порядок кнопок в боте.</p>
    </Modal>
  );
}

type ImportResult = {
  applied: boolean;
  stat: { create: number; update: number; same: number; error: number };
  changes: { row: number; action: "create" | "update" | "same" | "error"; title: string; variant: string; fields: Record<string, [unknown, unknown]>; error: string }[];
};
const FIELD_TITLES: Record<string, string> = { price: "цена", old_price: "старая цена", stock: "остаток", title: "название", category: "раздел", is_active: "показ", description: "описание", sku: "артикул" };
const fmtVal = (k: string, v: unknown) => (v == null || v === "" ? "—" : k.includes("price") ? rub(Number(v)) : String(v));

function ImportModal({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [res, setRes] = useState<ImportResult | null>(null);
  const [busy, setBusy] = useState(false);
  async function run(apply: boolean, f = file) {
    if (!f) return;
    setBusy(true);
    const fd = new FormData();
    fd.append("file", f);
    try {
      const r = await api.post<ImportResult>(`/api/products-import?apply=${apply}`, fd);
      setRes(r);
      if (apply) { toast.ok(`Готово: добавлено ${r.stat.create}, обновлено ${r.stat.update}`); onDone(); }
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const visible = res?.changes.filter((c) => c.action !== "same") ?? [];
  return (
    <Modal open wide onClose={onClose} title="Загрузка товаров из Excel"
      footer={<><Button onClick={onClose}>Закрыть</Button>{res && !res.applied && (res.stat.create + res.stat.update > 0) && <Button variant="primary" loading={busy} onClick={() => run(true)}>Применить изменения</Button>}</>}>
      <ol className="text-[14px] space-y-1.5 text-muted list-decimal pl-5 mb-4">
        <li>Скачайте текущий каталог кнопкой «Выгрузить в Excel».</li>
        <li>Поменяйте цены, остатки или добавьте строки с новыми товарами.</li>
        <li>Загрузите файл: сначала покажем, что изменится, и только потом применим.</li>
      </ol>
      <label className="flex items-center gap-3 rounded-xl border-2 border-dashed border-line px-4 py-5 cursor-pointer hover:border-brand/40">
        <FileSpreadsheet className="size-7 text-emerald-600" />
        <span className="flex-1 text-[14px]">{file ? <b>{file.name}</b> : "Выберите файл .xlsx"}</span>
        <Button size="sm" loading={busy && !res} onClick={(e) => { e.preventDefault(); (e.currentTarget.parentElement?.querySelector("input") as HTMLInputElement)?.click(); }}>Выбрать</Button>
        <input type="file" accept=".xlsx" hidden onChange={(e) => { const f = e.target.files?.[0] ?? null; setFile(f); setRes(null); if (f) run(false, f); }} />
      </label>
      {res && (
        <div className="mt-5">
          <div className="flex flex-wrap gap-2 mb-3">
            <Pill className="bg-emerald-50 text-emerald-700">Новых: {res.stat.create}</Pill>
            <Pill className="bg-blue-50 text-blue-700">Изменений: {res.stat.update}</Pill>
            <Pill className="bg-slate-100 text-slate-600">Без изменений: {res.stat.same}</Pill>
            {res.stat.error > 0 && <Pill className="bg-rose-50 text-rose-700">Ошибок: {res.stat.error}</Pill>}
            {res.applied && <Pill className="bg-ink text-white">Применено</Pill>}
          </div>
          {visible.length === 0 ? <div className="text-[14px] text-muted">В файле нет изменений по сравнению с каталогом.</div> : (
            <div className="rounded-xl border border-line divide-y divide-line max-h-[320px] overflow-y-auto scroll-thin text-[13px]">
              {visible.map((c) => (
                <div key={c.row} className="px-3.5 py-2.5 flex gap-3">
                  <span className="text-muted w-14 shrink-0">стр. {c.row}</span>
                  <div className="flex-1">
                    <b>{c.title}</b>{c.variant && <span className="text-muted">, {c.variant}</span>}
                    {c.action === "error" && <div className="text-rose-600">{c.error}</div>}
                    {c.action === "create" && <div className="text-emerald-700">новый товар</div>}
                    {c.action === "update" && Object.entries(c.fields).map(([k, [a, b]]) => (
                      <div key={k} className="text-muted">{FIELD_TITLES[k.replace("variant.", "")] ?? k}: <s>{fmtVal(k, a)}</s> → <b className="text-ink">{fmtVal(k, b)}</b></div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </Modal>
  );
}

export default function Products() {
  const { data: products, reload } = useAsync(() => api.get<Product[]>("/api/products"), []);
  const { data: cats, reload: reloadCats } = useAsync(() => api.get<Category[]>("/api/categories"), []);
  const [cat, setCat] = useState<number | "all" | "hidden" | "low">("all");
  const [q, setQ] = useState("");
  const [edit, setEdit] = useState<Draft | null>(null);
  const [catsOpen, setCatsOpen] = useState(false);
  const [importOpen, setImportOpen] = useState(false);

  const filtered = useMemo(() => (products ?? []).filter((p) => {
    if (q && !`${p.title} ${p.sku}`.toLowerCase().includes(q.toLowerCase())) return false;
    if (cat === "hidden") return !p.is_active;
    if (cat === "low") return p.available !== null && p.available <= 3;
    if (cat !== "all") return p.category_id === cat;
    return true;
  }), [products, q, cat]);

  const low = (products ?? []).filter((p) => p.available !== null && p.available <= 3).length;
  const hidden = (products ?? []).filter((p) => !p.is_active).length;

  async function toggle(p: Product, k: "is_active" | "is_hit") {
    try { await api.patch(`/api/products/${p.id}`, { [k]: !p[k] }); reload(); } catch (e) { toast.error((e as Error).message); }
  }
  async function remove(p: Product) {
    if (!confirm(`Удалить «${p.title}»?`)) return;
    const r = await api.del<{ hidden: boolean }>(`/api/products/${p.id}`);
    toast.ok(r.hidden ? "Товар уже покупали, поэтому мы скрыли его из бота, а историю продаж сохранили" : "Товар удалён");
    reload();
  }

  return (
    <>
      <PageHeader
        title="Товары"
        subtitle={products ? `${products.length} товаров в каталоге бота` : " "}
        actions={
          <>
            <Button icon={<Download className="size-4" />} onClick={() => window.open(fileUrl("/api/products-export"), "_blank")}>Выгрузить в Excel</Button>
            <Button icon={<Upload className="size-4" />} onClick={() => setImportOpen(true)}>Загрузить</Button>
            <Button variant="primary" icon={<Plus className="size-4" />} onClick={() => setEdit(emptyDraft(typeof cat === "number" ? cat : cats?.[0]?.id ?? null))}>Товар</Button>
          </>
        }
      />
      <div className="flex flex-col lg:flex-row gap-3 mb-5">
        <div className="flex flex-wrap gap-2">
          <Chip active={cat === "all"} onClick={() => setCat("all")}>Все</Chip>
          {cats?.map((c) => <Chip key={c.id} active={cat === c.id} onClick={() => setCat(c.id)}>{c.emoji} {c.title} <span className="opacity-50">{c.products_count}</span></Chip>)}
          {low > 0 && <Chip active={cat === "low"} onClick={() => setCat("low")}>⚠️ Заканчиваются <span className="opacity-50">{low}</span></Chip>}
          {hidden > 0 && <Chip active={cat === "hidden"} onClick={() => setCat("hidden")}>Скрытые <span className="opacity-50">{hidden}</span></Chip>}
          <button onClick={() => setCatsOpen(true)} className="h-10 px-3 text-[13px] font-semibold text-brand inline-flex items-center gap-1.5"><FolderTree className="size-4" />Разделы</button>
        </div>
        <SearchInput value={q} onChange={setQ} placeholder="Название или артикул" className="lg:ml-auto lg:w-[260px] shrink-0 self-start w-full" />
      </div>

      {!products ? <Spinner /> : filtered.length === 0 ? (
        <Card><Empty title="Ничего не найдено" text="Измените поиск или добавьте товар" /></Card>
      ) : (
        <div className="grid sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4 gap-4 stagger">
          {filtered.map((p) => (
            <div key={p.id} className={cx("lift bg-white rounded-2xl border border-line shadow-card overflow-hidden flex flex-col group", !p.is_active && "opacity-60")}>
              <button onClick={() => setEdit(toDraft(p))} className="relative block text-left">
                <div className="overflow-hidden"><Thumb src={p.photos[0]?.url} className="aspect-[4/3] w-full transition duration-500 group-hover:scale-[1.04]" /></div>
                <div className="absolute left-3 top-3 flex gap-1.5">
                  {p.is_hit && <Pill className="bg-white/95 text-brand-2 shadow-sm">🔥 Хит</Pill>}
                  {p.is_new && <Pill className="bg-white/95 text-violet shadow-sm">✨ Новинка</Pill>}
                  {!p.is_active && <Pill className="bg-ink text-white"><EyeOff className="size-3" /> Скрыт</Pill>}
                </div>
                {p.photos.length > 1 && <span className="absolute right-3 bottom-3 text-[11px] font-bold bg-black/50 text-white rounded-md px-1.5 py-0.5">{p.photos.length} фото</span>}
              </button>
              <div className="p-4 flex-1 flex flex-col">
                <div className="text-[12px] text-muted">{p.category || "Без раздела"}{p.sku && ` · ${p.sku}`}</div>
                <button onClick={() => setEdit(toDraft(p))} className="font-bold text-[15px] mt-0.5 text-left hover:text-brand">{p.title}</button>
                <div className="flex flex-wrap gap-1.5 mt-2.5">
                  {p.variants.map((v) => (
                    <span key={v.id} className="text-[12px] rounded-lg bg-canvas px-2 py-1 tnum">
                      {v.title !== "Стандарт" && <>{v.title} · </>}<b>{rub(v.price)}</b>
                      {v.old_price && <s className="text-muted ml-1">{rub(v.old_price)}</s>}
                    </span>
                  ))}
                </div>
                <div className="mt-auto pt-3 flex items-center justify-between text-[12px]">
                  <span className={cx(p.available !== null && p.available <= 3 ? "text-amber-600 font-semibold" : "text-muted")}>
                    {p.available === null ? "Под заказ, без остатка" : p.available === 0 ? "Нет в наличии" : `В наличии: ${num(p.available)} шт`}
                  </span>
                  <span className="flex gap-1 opacity-100 sm:opacity-0 group-hover:opacity-100 transition">
                    <button onClick={() => toggle(p, "is_hit")} className={cx("size-8 grid place-items-center rounded-lg hover:bg-canvas", p.is_hit && "text-brand")} title="Хит">🔥</button>
                    <button onClick={() => toggle(p, "is_active")} className="size-8 grid place-items-center rounded-lg hover:bg-canvas text-muted" title={p.is_active ? "Скрыть из бота" : "Показать в боте"}><EyeOff className="size-4" /></button>
                    <button onClick={() => remove(p)} className="size-8 grid place-items-center rounded-lg hover:bg-canvas text-muted hover:text-rose-600" title="Удалить"><Trash2 className="size-4" /></button>
                  </span>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {edit && cats && <ProductEditor draft={edit} cats={cats} onClose={() => setEdit(null)} onSaved={() => { setEdit(null); reload(); reloadCats(); }} />}
      {catsOpen && cats && <CategoriesModal cats={cats} onClose={() => setCatsOpen(false)} onChanged={() => { reloadCats(); reload(); }} />}
      {importOpen && <ImportModal onClose={() => setImportOpen(false)} onDone={() => { reload(); reloadCats(); }} />}
    </>
  );
}

function Chip({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button onClick={onClick} className={cx("h-10 rounded-full px-4 text-[13px] font-semibold border transition inline-flex items-center gap-1.5", active ? "bg-ink text-white border-ink" : "bg-white border-line hover:border-[#d9d6e3]")}>
      {children}
    </button>
  );
}
