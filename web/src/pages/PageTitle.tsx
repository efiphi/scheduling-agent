import type { ReactNode } from "react";

/** The screen's one <h1>, with an optional line above it (a date, a parent screen). */
export function PageTitle({ children, eyebrow }: { children: string; eyebrow?: ReactNode }) {
  return (
    <header className="mb-6">
      {eyebrow && <p className="mb-1 text-caption text-muted">{eyebrow}</p>}
      <h1 className="text-title font-semibold">{children}</h1>
    </header>
  );
}
