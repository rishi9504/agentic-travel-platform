import type { ReactNode } from "react";
import { ApiError } from "../api/client";

export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <div className="state loading">
      <span className="spinner" />
      {label}…
    </div>
  );
}
export function Empty({ children }: { children: ReactNode }) {
  return <div className="state empty">{children}</div>;
}
export function ErrorNotice({ error }: { error: unknown }) {
  const status = error instanceof ApiError ? error.status : undefined;
  const title =
    status === 401
      ? "Authentication required"
      : status === 403
        ? "Permission denied"
        : status === 404
          ? "Resource not found"
          : status === 409
            ? "Conflict - review current state"
            : status === 422
              ? "Check field values"
              : status === 429
                ? "Capacity unavailable"
                : "Request failed";
  return (
    <div className="notice error" role="alert">
      <strong>{title}</strong>
      <span>{error instanceof Error ? error.message : "Unknown error"}</span>
      {error instanceof ApiError && error.fields.length > 0 && (
        <ul>
          {error.fields.map((field, i) => (
            <li key={i}>
              {field.field}: {field.message}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
export function Badge({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: "neutral" | "good" | "warn" | "bad";
}) {
  return <span className={`badge ${tone}`}>{children}</span>;
}
export function PermissionAction({
  permissions,
  requires,
  children,
}: {
  permissions: string[];
  requires: string;
  children: ReactNode;
}) {
  return permissions.includes(requires) ? <>{children}</> : null;
}
