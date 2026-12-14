import { AlertTriangle, ArrowRight, LoaderCircle, RefreshCw } from "lucide-react";
import type { ReactNode } from "react";
import { ru } from "../lib/ru";
export function Brand() {
  return (
    <div className="brand">
      <svg aria-hidden="true" viewBox="0 0 44 44" width="35" height="35">
        <rect width="44" height="44" rx="13" fill="currentColor" />
        <path d="M8 20 19 9H35L24 20Z" fill="white" />
        <path d="M8 35 19 24H35L24 35Z" fill="#99f7de" />
      </svg>
      <span>SalesOps</span>
    </div>
  );
}
export function Header({
  title,
  detail,
  children,
}: {
  title: string;
  detail: string;
  children?: ReactNode;
}) {
  return (
    <header className="pageStart">
      <div>
        <h1>{title}</h1>
        <p>{detail}</p>
      </div>
      <div className="row wrap">{children}</div>
    </header>
  );
}
export function Wait({ error, reload }: { error?: string; reload?: () => void }) {
  return (
    <div role={error ? "alert" : "status"} className="wait">
      {error ? (
        <>
          <AlertTriangle />
          {error}
          {reload && (
            <button onClick={reload}>
              <RefreshCw />
              {ru.retry}
            </button>
          )}
        </>
      ) : (
        <>
          <LoaderCircle className="spin" />
          {ru.loading}
        </>
      )}
    </div>
  );
}
export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <strong>{title}</strong>
      {children}
    </div>
  );
}
export function Badge({ tone = "", children }: { tone?: string; children: ReactNode }) {
  return <span className={"badge " + tone}>{children}</span>;
}
export function Next({
  onClick,
  children,
  disabled = false,
}: {
  onClick: () => void;
  children: ReactNode;
  disabled?: boolean;
}) {
  return (
    <button className="primary" onClick={onClick} disabled={disabled}>
      {children}
      <ArrowRight />
    </button>
  );
}
export function LinkButton({ onClick, children }: { onClick: () => void; children: ReactNode }) {
  return (
    <button className="link" onClick={onClick}>
      {children}
      <ArrowRight />
    </button>
  );
}
export function Keys<T extends object>(obj: T): (keyof T)[] {
  return Object.keys(obj) as (keyof T)[];
}
