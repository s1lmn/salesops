"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  ArrowRightLeft,
  Check,
  FileText,
  Inbox,
  Kanban,
  LayoutDashboard,
  LoaderCircle,
  LogOut,
  Menu,
  ScanLine,
  Settings2,
  ShieldCheck,
  TriangleAlert,
  Unplug,
  X,
} from "lucide-react";
import { AppContext, request } from "../lib/api";
import type { Session } from "../lib/types";
import { ru, type Page, type Role } from "../lib/ru";
import { Brand, Keys, Wait } from "../components/ui";
import { Overview } from "../components/Overview";
import {
  Connections,
  Diagnostics,
  InboxView,
  Pipeline,
  RulesView,
} from "../components/Operations";
import { Migration } from "../components/Migration";
import { Documents } from "../components/Documents";

const sections: Record<string, Page[]> = {
  Данные: ["migration", "diagnostics", "connections", "rules"],
  Продажи: ["overview", "inbox", "pipeline", "documents"],
};
const icons = {
  overview: LayoutDashboard,
  inbox: Inbox,
  pipeline: Kanban,
  documents: FileText,
  migration: ArrowRightLeft,
  diagnostics: ScanLine,
  connections: Unplug,
  rules: Settings2,
};
const components = {
  overview: Overview,
  inbox: InboxView,
  pipeline: Pipeline,
  documents: Documents,
  migration: Migration,
  diagnostics: Diagnostics,
  connections: Connections,
  rules: RulesView,
};
const can = (role: Role, p: Page) =>
  p === "overview" ||
  role === "admin" ||
  (role !== "viewer" &&
    !["migration", "connections"].includes(p) &&
    (p !== "rules" || role === "manager"));
const fragment = () => location.hash.slice(1) as Page;

function SignIn({ onLogin }: { onLogin: (s: Session) => void }) {
  const [role, setRole] = useState<Role>("admin");
  const [password, setPassword] = useState("admin-demo");
  const [error, fail] = useState("");
  const [pending, wait] = useState(false);
  return (
    <div className="entry">
      <form
        className="sign"
        onSubmit={async (e) => {
          e.preventDefault();
          wait(true);
          fail("");
          try {
            onLogin(
              await request<Session>("/auth/login", "POST", { role, password }),
            );
          } catch (err) {
            fail((err as Error).message);
          } finally {
            wait(false);
          }
        }}
      >
        <Brand />
        <header>
          <h1>Вход в рабочую область</h1>
          <p>Перенос CRM, сверка записей и обработка входящих заявок.</p>
        </header>
        <p className="fieldLabel" id="roles">
          Роль
        </p>
        <div className="profiles" role="group" aria-labelledby="roles">
          {Keys(ru.roles).map((r) => (
            <button
              type="button"
              key={r}
              aria-pressed={role === r}
              onClick={() => {
                setRole(r);
                setPassword(r + "-demo");
              }}
            >
              {ru.roles[r]}
              {role === r && <Check />}
            </button>
          ))}
        </div>
        <label>
          Демо-пароль
          <input
            autoComplete="current-password"
            type="password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        <button className="primary wide" disabled={pending}>
          {pending ? (
            <LoaderCircle className="spin" />
          ) : (
            <>
              Войти <ArrowRight />
            </>
          )}
        </button>
        <small>
          Синтетические данные. Пароль подставляется при выборе роли.
        </small>
      </form>
    </div>
  );
}

type Confirmation = {
  heading: string;
  text: string;
  label: string;
  done: (yes: boolean) => void;
};
function Confirm({ item }: { item: Confirmation }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog aria-labelledby="ask" ref={ref} onCancel={() => item.done(false)}>
      <ShieldCheck className="standout" />
      <h2 id="ask">{item.heading}</h2>
      <p>{item.text}</p>
      <footer className="actions">
        <button onClick={() => item.done(false)}>{ru.cancel}</button>
        <button className="primary" onClick={() => item.done(true)}>
          {item.label}
        </button>
      </footer>
    </dialog>
  );
}

export default function App() {
  const [session, sign] = useState<Session | null>();
  const [page, show] = useState<Page>("overview");
  const [mobile, toggle] = useState(false);
  const [busy, lock] = useState(false);
  const [modal, ask] = useState<Confirmation>();
  const [notice, notify] = useState<{ text: string; error: boolean }>();
  const gate = useRef(false);
  const timer = useRef<number>(undefined);
  const announce = useCallback((text: string, error = false) => {
    notify({ text, error });
    clearTimeout(timer.current);
    timer.current = window.setTimeout(() => notify(undefined), 4600);
  }, []);
  useEffect(() => {
    request<Session>("/auth/session")
      .then(sign)
      .catch(() => sign(null));
    const reset = () => sign(null);
    const hash = () => {
      show(fragment());
      window.scrollTo(0, 0);
    };
    window.addEventListener("signed-out", reset);
    window.addEventListener("hashchange", hash);
    hash();
    return () => {
      window.removeEventListener("signed-out", reset);
      window.removeEventListener("hashchange", hash);
      clearTimeout(timer.current);
    };
  }, []);
  const go = (p: Page) => {
    toggle(false);
    location.hash = p;
    show(p);
  };
  const confirm = (heading: string, text: string, label: string) =>
    new Promise<boolean>((resolve) =>
      ask({
        heading,
        text,
        label,
        done: (yes) => {
          ask(undefined);
          resolve(yes);
        },
      }),
    );
  if (session === undefined) return <Wait />;
  if (session === null)
    return (
      <SignIn
        onLogin={(s) => {
          sign(s);
          go(s.role === "admin" ? "migration" : "overview");
        }}
      />
    );
  const start = session.role === "admin" ? "migration" : "overview";
  const here =
    Object.hasOwn(components, page) && can(session.role, page) ? page : start;
  const View = components[here];
  async function mutate<T>(
    url: string,
    body: unknown = {},
    message = "",
    method = "POST",
  ) {
    if (gate.current) return;
    gate.current = true;
    lock(true);
    try {
      const data = await request<T>(url, method, body, session?.csrf);
      if (message) announce(message);
      return data;
    } catch (e) {
      announce((e as Error).message, true);
    } finally {
      gate.current = false;
      lock(false);
    }
  }
  return (
    <AppContext.Provider
      value={{ session, go, confirm, mutate, busy, announce }}
    >
      <a
        className="skip"
        href="#content"
        onClick={(e) => {
          e.preventDefault();
          document.getElementById("content")?.focus();
        }}
      >
        К содержимому
      </a>
      {mobile && (
        <button
          className="veil"
          onClick={() => toggle(false)}
          aria-label="Закрыть навигацию"
        />
      )}
      <aside className={mobile ? "shown" : ""}>
        <div className="row between logo">
          <Brand />
          <button
            className="icon mobileMenu"
            aria-label="Закрыть"
            onClick={() => toggle(false)}
          >
            <X />
          </button>
        </div>
        <div className="org">Студия «Север»</div>
        <nav>
          {Object.entries(sections).map(
            ([caption, pages]) =>
              pages.some((p) => can(session.role, p)) && (
                <section key={caption}>
                  <h2>{caption}</h2>
                  {pages
                    .filter((p) => can(session.role, p))
                    .map((p) => {
                      const Icon = icons[p];
                      return (
                        <a
                          href={"#" + p}
                          key={p}
                          aria-current={here === p ? "page" : undefined}
                          onClick={() => toggle(false)}
                        >
                          <Icon />
                          {ru.pages[p]}
                        </a>
                      );
                    })}
                </section>
              ),
          )}
        </nav>
        <footer>
          <div className="profile">
            <span className="avatar">{ru.roles[session.role].slice(0, 1)}</span>
            <div>
              <b>{ru.roles[session.role]}</b>
              <small>Локальная сессия</small>
            </div>
            <button
              className="icon"
              title="Выйти"
              aria-label="Выйти"
              onClick={async () => {
                if (await mutate("/auth/logout")) {
                  sign(null);
                  toggle(false);
                }
              }}
            >
              <LogOut />
            </button>
          </div>
        </footer>
      </aside>
      <div className="surface">
        <div className="topbar">
          <button
            className="icon mobileMenu"
            aria-label="Меню"
            onClick={() => toggle(!mobile)}
          >
            <Menu />
          </button>
          <div className="breadcrumb">
            <span>Рабочая область</span>
            <i>/</i>
            <b>{ru.pages[here]}</b>
          </div>
          <div className="topStatus">
            {busy && <LoaderCircle className="spin" />}
            <span className="signal" />
            Демо-данные
          </div>
        </div>
        <main id="content" tabIndex={-1} aria-busy={busy}>
          <View key={here} />
        </main>
      </div>
      {notice && (
        <div
          className={"toast" + (notice.error ? " fail" : "")}
          role={notice.error ? "alert" : "status"}
        >
          {notice.error ? <TriangleAlert /> : <Check />}
          {notice.text}
          <button
            className="icon"
            aria-label="Скрыть"
            onClick={() => notify(undefined)}
          >
            <X />
          </button>
        </div>
      )}
      {modal && <Confirm item={modal} />}
    </AppContext.Provider>
  );
}
