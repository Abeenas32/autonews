import type { ReactNode } from "react";

/** A page's title block: optional eyebrow, the title and a short lead. */
export function PageTitle({
  eyebrow,
  title,
  children,
}: {
  eyebrow?: string;
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="animate-rise">
      {eyebrow && <p className="eyebrow mb-2">{eyebrow}</p>}
      <h1 className="text-title font-semibold">{title}</h1>
      {children && <div className="mt-3 max-w-[60ch] text-muted">{children}</div>}
    </div>
  );
}
