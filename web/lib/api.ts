import { createContext, useContext, useEffect, useState, useCallback } from "react";
import type { Session } from "./types";
import type { Page } from "./ru";

export async function request<T>(path: string, method = "GET", body?: unknown, csrf = ""): Promise<T> {
  const res = await fetch("/api" + path, {
    method,
    headers: { "Content-Type": "application/json", "X-SalesOps": "local", "X-CSRF-Token": csrf },
    body: body !== undefined ? JSON.stringify(body) : undefined,
    credentials: "same-origin",
    cache: "no-store",
    signal: AbortSignal.timeout(20000),
  });
  if (res.status === 401 && !path.startsWith("/auth/")) window.dispatchEvent(new Event("signed-out"));
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Сервис недоступен. Проверьте локальный API." }));
    throw new Error(err.detail || "Ошибка " + res.status);
  }
  return res.json();
}
type Context = {
  session: Session;
  go: (page: Page) => void;
  confirm: (heading: string, text: string, label: string) => Promise<boolean>;
  mutate: <T>(url: string, body?: unknown, message?: string, method?: string) => Promise<T | undefined>;
  busy: boolean;
  announce: (msg: string, error?: boolean) => void;
};
export const AppContext = createContext<Context | null>(null);
export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("Missing session");
  return ctx;
}
export function useData<T>(path: string | null) {
  const [state, set] = useState<{ path: string; data?: T; error?: string }>({ path: "" });
  const [version, bump] = useState(0);
  const reload = useCallback(() => bump((v) => v + 1), []);
  useEffect(() => {
    if (!path) return;
    let active = true;
    request<T>(path)
      .then((data) => {
        if (active) set({ path, data });
      })
      .catch((e) => {
        if (active) set({ path, error: e.message });
      });
    return () => {
      active = false;
    };
  }, [path, version]);
  return {
    data: state.path === path ? state.data : undefined,
    error: state.path === path ? state.error : undefined,
    reload,
  };
}
