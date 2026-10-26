import { NavLink } from "react-router-dom";
import type { ReactNode } from "react";
export function Tabs({ items }: { items: { to: string; label: string }[] }) {
  return (
    <nav className="workspace-tabs" aria-label="Workspace sections">
      {items.map((x) => (
        <NavLink key={x.to} to={x.to} end>
          {x.label}
        </NavLink>
      ))}
    </nav>
  );
}
export function Pager({
  offset,
  count,
  next,
  onPage,
}: {
  offset: number;
  count: number;
  next: number | null;
  onPage: (offset: number) => void;
}) {
  return (
    <div className="actions">
      <button
        className="ghost"
        disabled={!offset}
        onClick={() => onPage(Math.max(0, offset - 20))}
      >
        Previous page
      </button>
      <span aria-live="polite">
        Page {Math.floor(offset / 20) + 1}: {count} rows
      </span>
      <button
        className="ghost"
        disabled={next === null}
        onClick={() => next !== null && onPage(next)}
      >
        Next page
      </button>
    </div>
  );
}
export function FieldError({ children }: { children?: ReactNode }) {
  return children ? (
    <p role="alert" className="danger-text">
      {children}
    </p>
  ) : null;
}
