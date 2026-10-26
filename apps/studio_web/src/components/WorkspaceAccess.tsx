import { createContext, useContext, type ReactNode } from "react";
import { Navigate } from "react-router-dom";
import { Dashboard } from "../pages/Dashboard";
export const WorkspacePermissions = createContext<string[]>([]);
export const useWorkspacePermissions = () => useContext(WorkspacePermissions);
export function WorkspaceGate({
  permission,
  children,
}: {
  permission: string | string[];
  children: ReactNode;
}) {
  const permissions = useWorkspacePermissions();
  return [permission].flat().some((p) => permissions.includes(p)) ? (
    <>{children}</>
  ) : (
    <p role="alert">This workspace is not available to this identity.</p>
  );
}
export function Landing() {
  const p = useWorkspacePermissions();
  return p.includes("agent.read") ? (
    <Dashboard />
  ) : p.includes("agent.create") ? (
    <Navigate to="/agents" replace />
  ) : p.includes("runtime.consume") ? (
    <Navigate to="/run" replace />
  ) : p.includes("evaluation.summary.read") ? (
    <Navigate to="/evaluate" replace />
  ) : (
    <p>No workspaces are currently authorized.</p>
  );
}
