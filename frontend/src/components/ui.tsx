import { useEffect, useState, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from "react";
import { createPortal } from "react-dom";
import { Loader2, X } from "lucide-react";

export function cx(...a: (string | false | null | undefined)[]) {
  return a.filter(Boolean).join(" ");
}

type BtnVariant = "primary" | "secondary" | "ghost" | "danger" | "dark";
const BTN: Record<BtnVariant, string> = {
  primary: "brand-grad text-white shadow-brand hover:brightness-105",
  secondary: "bg-white text-ink border border-line hover:border-[#d9d6e3] hover:bg-[#fbfaff]",
  ghost: "text-muted hover:text-ink hover:bg-black/[.04]",
  danger: "bg-white text-rose-600 border border-rose-200 hover:bg-rose-50",
  dark: "bg-ink text-white hover:bg-ink-2",
};

export function Button({
  variant = "secondary", size = "md", loading, icon, className, children, ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: BtnVariant; size?: "sm" | "md"; loading?: boolean; icon?: ReactNode }) {
  return (
    <button
      {...rest}
      disabled={rest.disabled || loading}
      className={cx(
        "inline-flex items-center justify-center gap-2 rounded-xl font-semibold transition disabled:opacity-50 disabled:pointer-events-none whitespace-nowrap",
        size === "md" ? "h-11 px-5 text-[14px]" : "h-9 px-3.5 text-[13px]",
        BTN[variant], className,
      )}
    >
      {loading ? <Loader2 className="size-4 animate-spin" /> : icon}
      {children}
    </button>
  );
}

export function Card({ className, children, title, subtitle, action }: { className?: string; children: ReactNode; title?: ReactNode; subtitle?: ReactNode; action?: ReactNode }) {
  return (
    <section className={cx("bg-white rounded-2xl border border-line shadow-card", className)}>
      {(title || action) && (
        <header className="flex items-start justify-between gap-4 px-5 pt-5 sm:px-6">
          <div>
            {title && <h2 className="text-[17px] font-bold">{title}</h2>}
            {subtitle && <p className="text-[13px] text-muted mt-1">{subtitle}</p>}
          </div>
          {action}
        </header>
      )}
      {children}
    </section>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between mb-6">
      <div>
        <h1 className="text-[26px] sm:text-[28px] font-bold tracking-tight">{title}</h1>
        {subtitle && <p className="text-[14px] text-muted mt-1">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2.5 shrink-0">{actions}</div>}
    </div>
  );
}

export function Pill({ className, children }: { className?: string; children: ReactNode }) {
  return <span className={cx("inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[12px] font-semibold whitespace-nowrap", className)}>{children}</span>;
}

export function Spinner({ className }: { className?: string }) {
  // вместо крутилки: «скелет» страницы, чтобы загрузка не дёргала вёрстку
  return (
    <div className={cx("space-y-4", className)} aria-busy="true" aria-label="Загрузка">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">{[0, 1, 2, 3].map((i) => <div key={i} className="skeleton h-24" />)}</div>
      <div className="skeleton h-56" />
      <div className="grid md:grid-cols-2 gap-4"><div className="skeleton h-32" /><div className="skeleton h-32" /></div>
      <Loader2 className="sr-only" />
    </div>
  );
}
export function MiniSpinner({ className }: { className?: string }) {
  return <div className={cx("flex items-center justify-center py-10 text-muted", className)}><Loader2 className="size-6 animate-spin" /></div>;
}

export function Empty({ icon, title, text, action }: { icon?: ReactNode; title: string; text?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-14 px-6">
      {icon && <div className="size-12 rounded-2xl bg-canvas grid place-items-center text-muted mb-3">{icon}</div>}
      <div className="font-semibold">{title}</div>
      {text && <div className="text-[13px] text-muted mt-1 max-w-sm">{text}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function Field({ label, hint, children, className }: { label: string; hint?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <label className={cx("block", className)}>
      <span className="block text-[13px] font-semibold mb-1.5">{label}</span>
      {children}
      {hint && <span className="block text-[12px] text-muted mt-1.5">{hint}</span>}
    </label>
  );
}

const INPUT = "w-full rounded-xl border border-line bg-white px-3.5 text-[14px] outline-none transition placeholder:text-[#a9a5b8] focus:border-brand/60 focus:ring-4 focus:ring-brand/10";

export function Input({ className, ...rest }: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...rest} className={cx(INPUT, "h-11", className)} />;
}
/** Поле поиска с иконкой: иконка стоит в потоке, поэтому не «уезжает» при любой вёрстке. */
export function SearchInput({ value, onChange, placeholder, className }: { value: string; onChange: (v: string) => void; placeholder?: string; className?: string }) {
  return (
    <label className={cx("flex items-center gap-2.5 h-11 rounded-xl border border-line bg-white px-3.5 focus-within:border-brand focus-within:ring-4 focus-within:ring-brand/10 transition", className)}>
      <svg viewBox="0 0 24 24" className="size-4 shrink-0 text-muted" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>
      <input value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} className="flex-1 min-w-0 bg-transparent outline-none text-[14px] placeholder:text-muted/70" />
    </label>
  );
}
export function Textarea({ className, ...rest }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...rest} className={cx(INPUT, "py-2.5 leading-relaxed resize-y", className)} />;
}
export function Select({ className, children, ...rest }: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select {...rest} className={cx(INPUT, "h-11 pr-8 appearance-none bg-[url('data:image/svg+xml;utf8,<svg xmlns=%22http://www.w3.org/2000/svg%22 width=%2212%22 height=%2212%22 viewBox=%220 0 24 24%22 fill=%22none%22 stroke=%22%236f6a80%22 stroke-width=%222.5%22><path d=%22m6 9 6 6 6-6%22/></svg>')] bg-no-repeat bg-[right_12px_center]", className)}>
      {children}
    </select>
  );
}

export function Toggle({ checked, onChange, label, hint }: { checked: boolean; onChange: (v: boolean) => void; label?: ReactNode; hint?: ReactNode }) {
  return (
    <label className="flex items-start gap-3 cursor-pointer select-none">
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        onClick={() => onChange(!checked)}
        className={cx("relative mt-0.5 h-6 w-10 shrink-0 rounded-full transition", checked ? "bg-brand" : "bg-[#dcd9e5]")}
      >
        <span className={cx("absolute top-0.5 size-5 rounded-full bg-white shadow transition-all", checked ? "left-[18px]" : "left-0.5")} />
      </button>
      {(label || hint) && (
        <span>
          {label && <span className="block text-[14px] font-semibold">{label}</span>}
          {hint && <span className="block text-[12px] text-muted mt-0.5">{hint}</span>}
        </span>
      )}
    </label>
  );
}

export function Segmented<T extends string>({ value, onChange, options }: { value: T; onChange: (v: T) => void; options: { value: T; label: ReactNode }[] }) {
  return (
    <div className="flex flex-wrap gap-2">
      {options.map((o) => (
        <button
          key={o.value}
          onClick={() => onChange(o.value)}
          className={cx(
            "h-10 rounded-full px-4 text-[13px] font-semibold transition border",
            value === o.value ? "bg-ink text-white border-ink" : "bg-white border-line hover:border-[#d9d6e3]",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Modal({ open, onClose, title, children, footer, wide }: { open: boolean; onClose: () => void; title: ReactNode; children: ReactNode; footer?: ReactNode; wide?: boolean }) {
  useEffect(() => {
    if (!open) return;
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [open, onClose]);
  if (!open) return null;
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-ink/40 backdrop-blur-[2px] p-0 sm:p-6" onMouseDown={onClose}>
      <div
        onMouseDown={(e) => e.stopPropagation()}
        className={cx("pop-in w-full bg-white sm:rounded-2xl rounded-t-2xl shadow-pop flex flex-col max-h-[92vh]", wide ? "sm:max-w-3xl" : "sm:max-w-lg")}
      >
        <div className="flex items-center justify-between px-6 pt-5 pb-3">
          <h3 className="text-[18px] font-bold">{title}</h3>
          <button onClick={onClose} className="size-9 grid place-items-center rounded-xl text-muted hover:bg-black/[.04]" aria-label="Закрыть"><X className="size-5" /></button>
        </div>
        <div className="px-6 pb-5 overflow-y-auto scroll-thin">{children}</div>
        {footer && <div className="px-6 py-4 border-t border-line flex justify-end gap-2.5 flex-wrap">{footer}</div>}
      </div>
    </div>,
    document.body,
  );
}

export function Drawer({ open, onClose, title, children, footer }: { open: boolean; onClose: () => void; title: ReactNode; children: ReactNode; footer?: ReactNode }) {
  useEffect(() => {
    if (!open) return;
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [open, onClose]);
  if (!open) return null;
  return createPortal(
    <div className="fixed inset-0 z-50 bg-ink/30" onMouseDown={onClose}>
      <aside onMouseDown={(e) => e.stopPropagation()} className="slide-in absolute right-0 top-0 h-full w-full max-w-[520px] bg-white shadow-pop flex flex-col">
        <div className="flex items-center justify-between px-6 py-4 border-b border-line">
          <div className="text-[18px] font-bold">{title}</div>
          <button onClick={onClose} className="size-9 grid place-items-center rounded-xl text-muted hover:bg-black/[.04]" aria-label="Закрыть"><X className="size-5" /></button>
        </div>
        <div className="flex-1 overflow-y-auto scroll-thin px-6 py-5">{children}</div>
        {footer && <div className="px-6 py-4 border-t border-line flex gap-2.5 flex-wrap">{footer}</div>}
      </aside>
    </div>,
    document.body,
  );
}

// ---------- уведомления ----------
type ToastItem = { id: number; text: string; kind: "ok" | "error" };
let push: ((t: ToastItem) => void) | null = null;
let seq = 0;
export const toast = {
  ok: (text: string) => push?.({ id: ++seq, text, kind: "ok" }),
  error: (text: string) => push?.({ id: ++seq, text, kind: "error" }),
};

export function Toaster() {
  const [items, setItems] = useState<ToastItem[]>([]);
  useEffect(() => {
    push = (t) => {
      setItems((x) => [...x, t]);
      setTimeout(() => setItems((x) => x.filter((i) => i.id !== t.id)), 3800);
    };
    return () => {
      push = null;
    };
  }, []);
  return createPortal(
    <div className="fixed z-[60] bottom-5 left-1/2 -translate-x-1/2 flex flex-col gap-2 items-center pointer-events-none">
      {items.map((t) => (
        <div key={t.id} className={cx("pop-in pointer-events-auto rounded-xl px-4 py-3 text-[14px] font-medium shadow-pop max-w-[90vw]", t.kind === "ok" ? "bg-ink text-white" : "bg-rose-600 text-white")}>
          {t.text}
        </div>
      ))}
    </div>,
    document.body,
  );
}

export function Thumb({ src, className, alt = "" }: { src?: string | null; className?: string; alt?: string }) {
  return src ? (
    <img src={src} alt={alt} loading="lazy" className={cx("object-cover bg-canvas", className)} />
  ) : (
    <div className={cx("bg-canvas grid place-items-center text-[#c9c5d6]", className)}>🌸</div>
  );
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: ReactNode }) {
  return (
    <div className="lift bg-white rounded-2xl border border-line shadow-card px-4 py-4 sm:px-5 sm:py-5 min-w-0">
      <div className="text-[11px] sm:text-[12px] font-bold tracking-[.08em] text-muted uppercase truncate">{label}</div>
      <div className="text-[22px] sm:text-[28px] font-extrabold tracking-tight mt-2 tnum truncate">{value}</div>
      {hint && <div className="text-[13px] text-muted mt-1.5">{hint}</div>}
    </div>
  );
}

export function useAsync<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let alive = true;
    setLoading(true);
    fn()
      .then((d) => alive && (setData(d), setError("")))
      .catch((e: Error) => alive && setError(e.message))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);
  return { data, setData, error, loading, reload: () => setTick((t) => t + 1) };
}
