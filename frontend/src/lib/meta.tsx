import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { api, type Meta } from "./api";
import { toast } from "../components/ui";

interface MetaCtx {
  meta: Meta | null;
  refresh: () => void;
}
const Ctx = createContext<MetaCtx>({ meta: null, refresh: () => {} });
export const useMeta = () => useContext(Ctx);

/** Метаданные (бот, бейджи) + уведомление о новых оплаченных заказах. Опрос каждые 10 секунд. */
export function MetaProvider({ children }: { children: ReactNode }) {
  const [meta, setMeta] = useState<Meta | null>(null);
  const lastPaid = useRef<number | null>(null);

  const refresh = useCallback(() => {
    api.get<Meta>("/api/meta").then((m) => {
      if (lastPaid.current !== null && m.badges.orders > lastPaid.current) {
        toast.ok("🛍 Новый оплаченный заказ");
      }
      lastPaid.current = m.badges.orders;
      setMeta(m);
    }).catch(() => {});
  }, []);

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 10000);
    return () => clearInterval(t);
  }, [refresh]);

  return <Ctx.Provider value={{ meta, refresh }}>{children}</Ctx.Provider>;
}
