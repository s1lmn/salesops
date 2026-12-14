import {
  AlertTriangle,
  ArrowRight,
  LoaderCircle,
  RefreshCw,
} from "lucide-react";
import type { ReactNode } from "react";
import { ru } from "../lib/ru";
export function Brand() {
  return (
    <div className="brand">
      <svg aria-hidden="true" viewBox="0 0 28 28" width="26" height="26">
        <rect width="28" height="28" rx="5" fill="currentColor" />
        <path
          d="M6 10h15m-4-4 4 4-4 4M22 18H7m4-4-4 4 4 4"
          stroke="white"
          strokeWidth="1.65"
          fill="none"
        />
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
      {children && <div className="row wrap">{children}</div>}
    </header>
  );
}
export function Wait({
  error,
  reload,
}: {
  error?: string;
  reload?: () => void;
}) {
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
export function Empty({
  title,
  children,
}: {
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="empty">
      <strong>{title}</strong>
      {children}
    </div>
  );
}
export function Badge({
  tone = "",
  children,
}: {
  tone?: string;
  children: ReactNode;
}) {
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
export function LinkButton({
  onClick,
  children,
}: {
  onClick: () => void;
  children: ReactNode;
}) {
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
