import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { CheckCheck, CreditCard, ExternalLink, Info, Keyboard, RotateCcw, Send, Smartphone } from "lucide-react";
import { api, type EmuButton, type EmuChat, type EmuMessage, type EmuState, type InlineResult } from "../lib/api";
import { useMeta } from "../lib/meta";
import { rub, tgHtml } from "../lib/format";
import { Button, Card, cx, PageHeader, Pill, Spinner, toast } from "../components/ui";
import { LogoMark } from "../components/Logo";

type ChatKey = "buyer" | "owner";

function time(ts: number) {
  const d = new Date(ts * 1000);
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

function Bubble({ m, onButton, onPay }: { m: EmuMessage; onButton: (m: EmuMessage, b: EmuButton) => void; onPay: (m: EmuMessage) => void }) {
  const mine = m.side === "user";
  if (m.invoice) {
    const inv = m.invoice;
    return (
      <div className="max-w-[86%] pop-in">
        <div className="bg-white rounded-2xl rounded-bl-md overflow-hidden shadow-sm">
          <div className="px-3.5 pt-3 pb-2">
            <div className="font-bold text-[14px]">{inv.title}</div>
            <div className="text-[13px] text-[#555] mt-1 whitespace-pre-line">{inv.description}</div>
            {inv.prices && inv.prices.length > 1 && (
              <div className="mt-2 text-[12px] text-[#666] space-y-0.5">
                {inv.prices.map((p, i) => <div key={i} className="flex justify-between gap-4"><span>{p.label}</span><span className="tnum">{rub(p.amount)}</span></div>)}
              </div>
            )}
            <div className="flex justify-between items-end mt-2">
              <span className="font-extrabold text-[16px] tnum">{rub(inv.total)}</span>
              <span className="text-[11px] text-[#8fa98a]">{time(m.date)}</span>
            </div>
          </div>
        </div>
        <button disabled={inv.paid} onClick={() => onPay(m)} className={cx("mt-1 w-full rounded-xl py-2.5 text-[14px] font-semibold flex items-center justify-center gap-2 transition", inv.paid ? "bg-white/60 text-[#5b7d57]" : "bg-white/85 text-[#2f7a2a] hover:bg-white")}>
          {inv.paid ? <><CheckCheck className="size-4" /> Оплачено</> : <><CreditCard className="size-4" /> Оплатить {rub(inv.total)}</>}
        </button>
      </div>
    );
  }
  return (
    <div className={cx("max-w-[86%] pop-in", mine && "self-end")}>
      <div className={cx("rounded-2xl overflow-hidden shadow-sm", mine ? "bg-[#e1fec6] rounded-br-md" : "bg-white rounded-bl-md")}>
        {m.photo && <img src={m.photo} alt="" className="w-full max-h-[300px] object-cover" />}
        {(m.text || !m.photo) && (
          <div className="px-3 py-2 text-[14px] leading-[1.42] break-words">
            {m.via_bot && <div className="text-[12px] text-[#3b8ad0] font-semibold">via @{m.via_bot}</div>}
            <span dangerouslySetInnerHTML={{ __html: tgHtml(m.text ?? "") }} />
            <span className="float-right text-[11px] text-[#8fa98a] mt-1.5 ml-2 select-none">{m.edited && "ред. "}{time(m.date)}{mine && " ✓✓"}</span>
          </div>
        )}
        {m.photo && !m.text && <div className="text-[11px] text-right px-2 pb-1 text-[#8fa98a]">{time(m.date)}</div>}
      </div>
      {m.keyboard && m.keyboard.length > 0 && (
        <div className="mt-1 space-y-1">
          {m.keyboard.map((row, i) => (
            <div key={i} className="flex gap-1">
              {row.map((b, j) => (
                <button key={j} onClick={() => onButton(m, b)} className={cx("flex-1 min-w-0 rounded-xl bg-white/60 hover:bg-white/80 active:bg-white backdrop-blur px-2 py-2 text-[13px] font-medium text-[#2f6e2b] transition truncate", b.data === "noop" && "cursor-default")}>
                  {b.text}{b.url && <ExternalLink className="inline size-3 ml-1 -mt-0.5 opacity-60" />}
                </button>
              ))}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function Phone_({ chat, chatKey, title, subtitle, botName, onAction }: {
  chat: EmuChat; chatKey: ChatKey; title: string; subtitle: string; botName: string; onAction: () => void;
}) {
  const [text, setText] = useState("");
  const [inline, setInline] = useState<InlineResult[] | null>(null);
  const [showKb, setShowKb] = useState(true);
  const [toastText, setToastText] = useState<{ text: string; alert: boolean } | null>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const lastCount = useRef(0);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (chat.messages.length !== lastCount.current) {
      const first = lastCount.current === 0;
      lastCount.current = chat.messages.length;
      const el = scroller.current;
      if (!el) return;
      // при открытии страницы сразу показываем конец переписки, новые сообщения прокручиваем плавно
      if (first) { el.scrollTop = el.scrollHeight; requestAnimationFrame(() => { el.scrollTop = el.scrollHeight; }); }
      else requestAnimationFrame(() => el.scrollTo({ top: el.scrollHeight, behavior: "smooth" }));
    }
  }, [chat.messages.length]);

  const call = useCallback(async <T,>(path: string, body: unknown) => {
    try {
      const r = await api.post<T>(`/api/emu/${chatKey}/${path}`, body);
      onAction();
      return r;
    } catch (e) {
      toast.error((e as Error).message);
      return null;
    }
  }, [chatKey, onAction]);

  // inline-режим: «@bot запрос» в поле ввода
  const inlinePrefix = `@${botName} `;
  useEffect(() => {
    if (!text.startsWith(inlinePrefix)) { setInline(null); return; }
    const q = text.slice(inlinePrefix.length);
    const t = setTimeout(async () => {
      const r = await call<{ results: InlineResult[] }>("inline", { query: q });
      setInline(r?.results ?? []);
    }, 250);
    return () => clearTimeout(t);
  }, [text, inlinePrefix, call]);

  function showToast(t: { text: string; alert: boolean } | null | undefined) {
    if (!t?.text) return;
    setToastText(t);
    setTimeout(() => setToastText(null), t.alert ? 3500 : 2200);
  }

  async function send(e?: FormEvent, value?: string) {
    e?.preventDefault();
    const v = (value ?? text).trim();
    if (!v || v.startsWith(inlinePrefix)) return;
    setText("");
    await call("send", { text: v });
  }

  async function onButton(m: EmuMessage, b: EmuButton) {
    if (b.data) {
      if (b.data === "noop") return;
      const r = await call<{ toast: { text: string; alert: boolean } | null }>("click", { message_id: m.id, data: b.data });
      showToast(r?.toast);
    } else if (b.inline !== null && b.inline !== undefined) {
      setText(inlinePrefix + b.inline);
      inputRef.current?.focus();
    } else if (b.url) {
      if (/^https?:\/\/t\.me\/[\w_]+\?start=/.test(b.url)) {
        await call("open-link", { url: b.url });
      } else {
        // демо-оплата: открываем на текущем адресе админки, даже если PUBLIC_URL указывает на localhost
        const u = new URL(b.url, window.location.origin);
        const target = u.pathname.startsWith("/pay/") ? `${window.location.origin}${u.pathname}${u.search}` : b.url;
        window.open(target, "_blank", "noopener");
      }
    }
  }

  async function onPay(m: EmuMessage) {
    const r = await call<{ ok: boolean; error?: string }>("pay", { message_id: m.id });
    if (r && !r.ok) showToast({ text: r.error ?? "Оплата отклонена", alert: true });
  }

  const replyKb = chat.reply_keyboard;
  const hasKb = Boolean(replyKb?.length);

  return (
    <div className="w-full max-w-[400px] mx-auto">
      <div className="text-center mb-3">
        <div className="font-bold text-[15px]">{title}</div>
        <div className="text-[12px] text-muted">{subtitle}</div>
      </div>
      <div className="rounded-[38px] bg-ink p-2.5 shadow-pop">
        <div className="rounded-[30px] overflow-hidden flex flex-col h-[680px] bg-white relative">
          <div className="flex items-center gap-3 px-4 py-2.5 bg-white border-b border-black/5 shrink-0">
            <LogoMark className="size-9" />
            <div className="min-w-0 flex-1">
              <div className="font-semibold text-[14px] truncate">{chatKey === "owner" ? "Пион и Ко · заказы" : "Пион и Ко"}</div>
              <div className="text-[12px] text-[#3b8ad0]">бот</div>
            </div>
            <Smartphone className="size-4 text-muted" />
          </div>

          <div ref={scroller} className="tg-bg flex-1 overflow-y-auto scroll-thin px-2.5 py-3 flex flex-col gap-2">
            {chat.messages.length === 0 && (
              <div className="m-auto text-center bg-black/20 text-white rounded-2xl px-4 py-3 text-[13px] max-w-[260px]">
                {chatKey === "buyer" ? "Нажмите «Запустить», чтобы открыть бота как покупатель" : "Сюда приходят новые заказы. Оформите заказ в чате покупателя"}
              </div>
            )}
            {chat.messages.map((m) => <Bubble key={m.id} m={m} onButton={onButton} onPay={onPay} />)}
          </div>

          {toastText && (
            <div className={cx("absolute left-1/2 -translate-x-1/2 top-16 z-10 pop-in rounded-xl px-4 py-2.5 text-[13px] shadow-pop max-w-[85%] text-center", toastText.alert ? "bg-white text-ink border border-line" : "bg-black/75 text-white")}>
              {toastText.text}
            </div>
          )}

          {inline && (
            <div className="absolute inset-x-0 bottom-[58px] max-h-[300px] overflow-y-auto scroll-thin bg-white border-t border-line shadow-pop z-10">
              {inline.length === 0 ? <div className="px-4 py-3 text-[13px] text-muted">Ничего не найдено</div> : inline.map((r) => (
                <button key={r.id} onClick={async () => { await call("inline/pick", { result: r }); setText(""); }} className="w-full flex gap-3 px-3 py-2.5 text-left hover:bg-canvas border-b border-line last:border-0">
                  {r.thumb ? <img src={r.thumb} alt="" className="size-11 rounded-lg object-cover shrink-0" /> : <div className="size-11 rounded-lg bg-canvas shrink-0" />}
                  <div className="min-w-0"><div className="font-semibold text-[14px] truncate">{r.title}</div><div className="text-[12px] text-muted line-clamp-2">{r.description}</div></div>
                </button>
              ))}
            </div>
          )}

          <div className="shrink-0 bg-[#f6f6f6] border-t border-black/5">
            {chat.messages.length === 0 && chatKey === "buyer" ? (
              <button onClick={() => send(undefined, "/start")} className="w-full py-4 text-[15px] font-semibold text-[#3b8ad0] hover:bg-black/[.03]">ЗАПУСТИТЬ</button>
            ) : (
              <>
                <form onSubmit={send} className="flex items-center gap-2 px-2.5 py-2">
                  <input ref={inputRef} value={text} onChange={(e) => setText(e.target.value)} placeholder="Сообщение" className="flex-1 h-10 rounded-full bg-white px-4 text-[14px] outline-none border border-black/5" />
                  {hasKb && <button type="button" onClick={() => setShowKb(!showKb)} className={cx("size-10 grid place-items-center rounded-full", showKb ? "text-[#3b8ad0]" : "text-muted")} title="Клавиатура бота"><Keyboard className="size-5" /></button>}
                  <button type="submit" className="size-10 grid place-items-center rounded-full bg-[#3b8ad0] text-white disabled:opacity-40" disabled={!text.trim()}><Send className="size-4" /></button>
                </form>
                {hasKb && showKb && (
                  <div className="px-2 pb-2 space-y-1.5">
                    {replyKb!.map((row, i) => (
                      <div key={i} className="flex gap-1.5">
                        {row.map((b, j) => (
                          <button key={j} onClick={() => (b.contact ? call("contact", {}) : send(undefined, b.text))} className="flex-1 h-10 rounded-xl bg-white text-[13px] font-medium shadow-sm hover:bg-white/70 truncate px-2 inline-flex items-center justify-center gap-1.5">
                            {b.text}
                          </button>
                        ))}
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

export default function BotPage() {
  const [state, setState] = useState<EmuState | null>(null);
  const version = useRef(-1);
  const { meta } = useMeta();

  const poll = useCallback(async () => {
    try {
      const s = await api.get<EmuState>(`/api/emu/state?since=${version.current}`);
      if (!s.enabled) { setState(s); return; }
      if (s.changed) { version.current = s.version; setState(s); }
    } catch { /* сеть */ }
  }, []);

  useEffect(() => {
    poll();
    const t = setInterval(poll, 1000);
    return () => clearInterval(t);
  }, [poll]);

  async function reset() {
    if (!confirm("Очистить оба чата? Заказы и клиенты в базе останутся.")) return;
    await api.post("/api/emu/reset");
    version.current = -1;
    poll();
  }

  if (!state) return <Spinner />;

  if (!state.enabled) {
    const bot = meta?.bot;
    return (
      <>
        <PageHeader title="Бот" subtitle="Бот подключён к настоящему Telegram" />
        <Card className="p-6 max-w-2xl">
          <div className="flex items-center gap-4">
            <LogoMark className="size-14" />
            <div>
              <div className="font-bold text-[18px]">@{bot?.username}</div>
              <div className="flex gap-2 mt-1">
                <Pill className={bot?.running ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-700"}>{bot?.running ? "Работает" : "Остановлен"}</Pill>
                <Pill className="bg-canvas text-muted">{bot?.mode === "webhook" ? "Вебхук" : "Long polling"}</Pill>
              </div>
            </div>
            <a className="ml-auto" href={`https://t.me/${bot?.username}`} target="_blank" rel="noreferrer"><Button variant="primary" icon={<ExternalLink className="size-4" />}>Открыть в Telegram</Button></a>
          </div>
          {bot?.error && <div className="mt-4 rounded-xl bg-rose-50 text-rose-700 px-4 py-3 text-[14px]">{bot.error}</div>}
          <p className="text-[14px] text-muted mt-5">Эмулятор выключен, потому что в .env указан BOT_TOKEN. Чтобы снова включить демо без Telegram, оставьте BOT_TOKEN пустым и перезапустите сервер.</p>
        </Card>
      </>
    );
  }

  const chats = state.chats!;
  const bot = state.bot_username ?? "bot";
  const refresh = () => { poll(); };

  return (
    <>
      <PageHeader
        title="Бот"
        subtitle="Встроенный эмулятор Telegram: это настоящий код бота, только сообщения идут сюда, а не в Telegram"
        actions={<Button icon={<RotateCcw className="size-4" />} onClick={reset}>Очистить чаты</Button>}
      />
      <div className="rounded-2xl bg-white border border-line px-5 py-4 mb-6 flex gap-3 text-[14px]">
        <Info className="size-5 text-brand shrink-0 mt-0.5" />
        <div className="text-muted leading-relaxed">
          <b className="text-ink">Попробуйте:</b> слева купите букет (каталог → вариант → в корзину → оформить → оплатить), справа придёт заказ владельцу.
          Нажимайте кнопки статусов справа или двигайте карточку в разделе «Заказы», и покупатель получит сообщение.
          Поиск: напишите «пионы» или <code className="bg-canvas px-1 rounded">@{bot} розы</code> в поле ввода.
        </div>
      </div>
      <div className="grid xl:grid-cols-2 gap-8">
        <Phone_ chat={chats.buyer} chatKey="buyer" botName={bot} onAction={refresh} title={`${chats.buyer.user.first_name} ${chats.buyer.user.last_name}`} subtitle="Покупатель" />
        <Phone_ chat={chats.owner} chatKey="owner" botName={bot} onAction={refresh} title={`${chats.owner.user.first_name} ${chats.owner.user.last_name ?? ""}`.trim()} subtitle="Владелец магазина: уведомления о заказах" />
      </div>
    </>
  );
}
