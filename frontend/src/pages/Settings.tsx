import { useEffect, useState } from "react";
import { CheckCircle2, CircleDashed, Plus, RotateCcw, Trash2 } from "lucide-react";
import { api, type SettingsData } from "../lib/api";
import { useMeta } from "../lib/meta";
import { fromKop, toKop } from "../lib/format";
import { Button, Card, cx, Field, Input, PageHeader, Spinner, Textarea, toast, Toggle } from "../components/ui";

type Tab = "shop" | "delivery" | "texts" | "payments";
const TABS: { key: Tab; label: string }[] = [
  { key: "shop", label: "Магазин" }, { key: "delivery", label: "Доставка" }, { key: "texts", label: "Тексты бота" }, { key: "payments", label: "Оплата и подключение" },
];
const PLACEHOLDERS: Record<string, string> = {
  welcome: "{name}", paid: "{number}", status_assembling: "{number}", status_courier: "{number}, {when}", status_pickup_ready: "{number}, {address}",
  status_cancelled: "{number}", reminder: "{number}, {minutes}", expired: "{number}", contacts: "{phone}, {work_hours}, {pickup_address}, {manager_username}",
};

export default function SettingsPage() {
  const [tab, setTab] = useState<Tab>("shop");
  const [data, setData] = useState<SettingsData | null>(null);
  const [saving, setSaving] = useState(false);
  const { meta, refresh } = useMeta();

  useEffect(() => { api.get<SettingsData>("/api/settings").then(setData).catch((e) => toast.error(e.message)); }, []);
  if (!data) return <Spinner />;

  async function save(key: "shop" | "delivery" | "texts", value: unknown) {
    setSaving(true);
    try {
      const r = await api.put<Record<string, unknown>>(`/api/settings/${key}`, value);
      setData((d) => (d ? { ...d, [key]: r } : d));
      toast.ok("Сохранено. Бот уже использует новые настройки");
      refresh();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <PageHeader title="Настройки" subtitle="Всё, что видит покупатель в боте, меняется здесь без программиста" />
      <div className="flex gap-1 border-b border-line mb-6 overflow-x-auto overflow-y-hidden [scrollbar-width:none]">
        {TABS.map((t) => (
          <button key={t.key} onClick={() => setTab(t.key)} className={cx("px-4 h-11 text-[14px] font-semibold border-b-2 -mb-px whitespace-nowrap transition", tab === t.key ? "border-brand text-ink" : "border-transparent text-muted hover:text-ink")}>
            {t.label}
          </button>
        ))}
      </div>
      {tab === "shop" && <ShopTab data={data} saving={saving} onSave={(v) => save("shop", v)} />}
      {tab === "delivery" && <DeliveryTab data={data} saving={saving} onSave={(v) => save("delivery", v)} />}
      {tab === "texts" && <TextsTab data={data} saving={saving} onSave={(v) => save("texts", v)} />}
      {tab === "payments" && meta && (
        <div className="grid lg:grid-cols-2 gap-4">
          <Card title="Telegram" className="pb-5">
            <div className="px-5 sm:px-6 pt-4 space-y-3 text-[14px]">
              <Status ok={meta.bot.running && !meta.bot.error} title={meta.bot.mode === "emulator" ? "Работает эмулятор (BOT_TOKEN не указан)" : `Бот @${meta.bot.username}: ${meta.bot.mode === "webhook" ? "вебхук" : "long polling"}`} />
              {meta.bot.error && <div className="rounded-xl bg-rose-50 text-rose-700 px-3.5 py-2.5">{meta.bot.error}</div>}
              <p className="text-muted">Токен бота, ID владельца и адрес вебхука задаются в файле <code className="bg-canvas px-1 rounded">.env</code>, пошагово это описано в README.</p>
            </div>
          </Card>
          <Card title="Оплата" className="pb-5">
            <div className="px-5 sm:px-6 pt-4 space-y-3 text-[14px]">
              <Status ok={meta.payments.telegram} title={meta.emulator ? "Счёт внутри Telegram (в эмуляторе оплата условная)" : "Счёт внутри Telegram (ЮKassa через @BotFather)"} />
              <Status ok={meta.payments.yookassa} title="Оплата по ссылке ЮKassa: карта, СБП, SberPay" />
              {meta.payments.demo && <div className="rounded-xl bg-amber-50 text-amber-800 px-3.5 py-2.5">Сейчас ссылка ведёт на демо-страницу оплаты: деньги не списываются. Чек 54-ФЗ формируется так же, как в боевом режиме.</div>}
              <p className="text-muted">Ключи: <code className="bg-canvas px-1 rounded">PAYMENTS_PROVIDER_TOKEN</code>, <code className="bg-canvas px-1 rounded">YOOKASSA_SHOP_ID</code>, <code className="bg-canvas px-1 rounded">YOOKASSA_SECRET_KEY</code>. Адрес уведомлений для ЮKassa: <code className="bg-canvas px-1 rounded">https://ваш-домен/payments/yookassa</code>.</p>
            </div>
          </Card>
          <Card title="Безопасность" className="pb-5 lg:col-span-2">
            <div className="px-5 sm:px-6 pt-4 space-y-3 text-[14px]">
              <Status ok={!meta.default_password} title={meta.default_password ? "Стоит демо-пароль admin123: смените ADMIN_PASSWORD в .env перед запуском магазина" : "Пароль админки изменён"} />
            </div>
          </Card>
        </div>
      )}
    </>
  );
}

function Status({ ok, title }: { ok: boolean; title: string }) {
  return (
    <div className="flex items-start gap-2.5">
      {ok ? <CheckCircle2 className="size-5 text-emerald-600 shrink-0" /> : <CircleDashed className="size-5 text-muted shrink-0" />}
      <span className={ok ? "" : "text-muted"}>{title}</span>
    </div>
  );
}

function ShopTab({ data, saving, onSave }: { data: SettingsData; saving: boolean; onSave: (v: SettingsData["shop"]) => void }) {
  const [v, setV] = useState(data.shop);
  const set = (k: keyof SettingsData["shop"], x: string) => setV((s) => ({ ...s, [k]: x }));
  return (
    <Card className="p-5 sm:p-6 max-w-2xl">
      <div className="grid sm:grid-cols-2 gap-4">
        <Field label="Название магазина"><Input value={v.name} onChange={(e) => set("name", e.target.value)} /></Field>
        <Field label="Город"><Input value={v.city} onChange={(e) => set("city", e.target.value)} /></Field>
        <Field label="Телефон"><Input value={v.phone} onChange={(e) => set("phone", e.target.value)} /></Field>
        <Field label="Часы работы"><Input value={v.work_hours} onChange={(e) => set("work_hours", e.target.value)} /></Field>
        <Field label="Менеджер в Telegram" hint="Без @. Кнопка «Связаться» в боте ведёт к нему" className="sm:col-span-2"><Input value={v.manager_username} onChange={(e) => set("manager_username", e.target.value.replace("@", ""))} /></Field>
      </div>
      <Button variant="primary" className="mt-6" loading={saving} onClick={() => onSave(v)}>Сохранить</Button>
    </Card>
  );
}

function DeliveryTab({ data, saving, onSave }: { data: SettingsData; saving: boolean; onSave: (v: unknown) => void }) {
  const d0 = data.delivery;
  const [v, setV] = useState({ ...d0, courier_price: fromKop(d0.courier_price), free_from: fromKop(d0.free_from), express_price: fromKop(d0.express_price), min_order: fromKop(d0.min_order) });
  const set = <K extends keyof typeof v>(k: K, x: (typeof v)[K]) => setV((s) => ({ ...s, [k]: x }));
  const submit = () => onSave({ ...v, courier_price: toKop(v.courier_price), free_from: toKop(v.free_from), express_price: toKop(v.express_price), min_order: toKop(v.min_order), days_ahead: Number(v.days_ahead), express_until_hour: Number(v.express_until_hour) });
  return (
    <div className="grid lg:grid-cols-2 gap-4 items-start">
      <Card className="p-5 sm:p-6 space-y-5">
        <Toggle checked={v.pickup_enabled} onChange={(x) => set("pickup_enabled", x)} label="🏠 Самовывоз" />
        <div className="grid sm:grid-cols-2 gap-3">
          <Field label="Адрес"><Input value={v.pickup_address} onChange={(e) => set("pickup_address", e.target.value)} /></Field>
          <Field label="Часы выдачи"><Input value={v.pickup_hours} onChange={(e) => set("pickup_hours", e.target.value)} /></Field>
        </div>
        <hr className="border-line" />
        <Toggle checked={v.courier_enabled} onChange={(x) => set("courier_enabled", x)} label="🚚 Курьер по городу" />
        <div className="grid sm:grid-cols-2 gap-3">
          <Field label="Стоимость, ₽"><Input inputMode="decimal" value={v.courier_price} onChange={(e) => set("courier_price", e.target.value)} /></Field>
          <Field label="Бесплатно от, ₽" hint="0 = всегда платно"><Input inputMode="decimal" value={v.free_from} onChange={(e) => set("free_from", e.target.value)} /></Field>
        </div>
        <hr className="border-line" />
        <Toggle checked={v.express_enabled} onChange={(x) => set("express_enabled", x)} label="⚡ Срочная доставка за 2 часа" />
        <div className="grid sm:grid-cols-2 gap-3">
          <Field label="Стоимость, ₽"><Input inputMode="decimal" value={v.express_price} onChange={(e) => set("express_price", e.target.value)} /></Field>
          <Field label="Принимаем до (час)"><Input inputMode="numeric" value={v.express_until_hour} onChange={(e) => set("express_until_hour", Number(e.target.value) || 0)} /></Field>
        </div>
      </Card>
      <Card className="p-5 sm:p-6 space-y-5">
        <div>
          <div className="text-[13px] font-semibold mb-1.5">Интервалы доставки</div>
          <div className="space-y-2">
            {v.slots.map((s, i) => (
              <div key={i} className="flex gap-2">
                <Input value={s} onChange={(e) => set("slots", v.slots.map((x, n) => (n === i ? e.target.value : x)))} />
                <button disabled={v.slots.length === 1} onClick={() => set("slots", v.slots.filter((_, n) => n !== i))} className="size-11 grid place-items-center rounded-xl text-muted hover:text-rose-600 disabled:opacity-30"><Trash2 className="size-4" /></button>
              </div>
            ))}
          </div>
          <Button size="sm" className="mt-2" icon={<Plus className="size-4" />} onClick={() => set("slots", [...v.slots, ""])}>Интервал</Button>
          <div className="text-[12px] text-muted mt-2">На сегодня бот показывает только интервалы, которые ещё не начались.</div>
        </div>
        <div className="grid sm:grid-cols-2 gap-3">
          <Field label="Дней вперёд" hint="На сколько дней можно выбрать дату"><Input inputMode="numeric" value={v.days_ahead} onChange={(e) => set("days_ahead", Number(e.target.value) || 1)} /></Field>
          <Field label="Минимальный заказ, ₽"><Input inputMode="decimal" value={v.min_order} onChange={(e) => set("min_order", e.target.value)} /></Field>
        </div>
        <Button variant="primary" loading={saving} onClick={submit}>Сохранить</Button>
      </Card>
    </div>
  );
}

function TextsTab({ data, saving, onSave }: { data: SettingsData; saving: boolean; onSave: (v: Record<string, string>) => void }) {
  const [v, setV] = useState(data.texts);
  const changed = Object.keys(v).filter((k) => v[k] !== data.texts[k]);
  return (
    <>
      <div className="rounded-2xl bg-white border border-line px-5 py-4 mb-4 text-[14px] text-muted">
        Слова в фигурных скобках бот подставит сам: <code className="bg-canvas px-1 rounded">{"{name}"}</code> = имя покупателя, <code className="bg-canvas px-1 rounded">{"{number}"}</code> = номер заказа. Разметка: &lt;b&gt;жирный&lt;/b&gt;, &lt;i&gt;курсив&lt;/i&gt;.
      </div>
      <div className="grid lg:grid-cols-2 gap-4">
        {Object.keys(data.text_titles).map((k) => (
          <Card key={k} className="p-5">
            <div className="flex items-center justify-between mb-2">
              <div className="font-semibold text-[14px]">{data.text_titles[k]}</div>
              {v[k] !== data.defaults.texts[k] && <button onClick={() => setV({ ...v, [k]: data.defaults.texts[k] })} className="text-[12px] text-muted hover:text-ink inline-flex items-center gap-1"><RotateCcw className="size-3" />Как было</button>}
            </div>
            <Textarea rows={4} value={v[k] ?? ""} onChange={(e) => setV({ ...v, [k]: e.target.value })} />
            {PLACEHOLDERS[k] && <div className="text-[12px] text-muted mt-1.5">Подстановки: {PLACEHOLDERS[k]}</div>}
          </Card>
        ))}
      </div>
      <div className="sticky bottom-4 mt-5 flex justify-end">
        <Button variant="primary" loading={saving} disabled={!changed.length} onClick={() => onSave(Object.fromEntries(changed.map((k) => [k, v[k]])))}>
          Сохранить{changed.length ? ` (${changed.length})` : ""}
        </Button>
      </div>
    </>
  );
}
