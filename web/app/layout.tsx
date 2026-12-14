import type { Metadata } from "next";
import "@fontsource-variable/manrope";
import "@fontsource/ibm-plex-mono/latin-500.css";
import "./globals.css";
export const metadata: Metadata = {
  title: "SalesOps · Рабочая область",
  description: "Перенос данных между CRM и контроль входящих заявок в локальной лаборатории",
  robots: { index: false, follow: false },
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ru">
      <body>{children}</body>
    </html>
  );
}
