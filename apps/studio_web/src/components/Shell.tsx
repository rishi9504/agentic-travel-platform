import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useAuth } from "../auth/AuthContext";
import { useApi } from "../api/ApiContext";
import { WorkspacePermissions } from "./WorkspaceAccess";
import { WebMcpTools } from "./WebMcpTools";
import { ErrorNotice, Loading } from "./Status";
const nav = [
  ["/", "Overview", "agent.read"],
  ["/run", "Run", "runtime.consume"],
  ["/agents", "Build", "agent.read|agent.create"],
  ["/evaluate", "Evaluate", "evaluation.summary.read"],
  ["/registry", "Registry", "registry.read"],
  ["/audit", "Audit", "audit.read"],
];
export function Shell() {
  const { identity, signOut } = useAuth(),
    api = useApi(),
    location = useLocation();
  const access = useQuery({
    queryKey: ["workspace-permissions"],
    queryFn: api.workspacePermissions,
    retry: false,
  });
  const permissions = access.data?.permissions || [];
  const title =
    nav.find(([path]) =>
      path === "/"
        ? location.pathname === "/"
        : location.pathname.startsWith(path),
    )?.[1] || "Studio";
  return (
    <div className="app-shell">
      <aside>
        <div className="brand">
          <div className="brand-mark">ST</div>
          <div>
            <strong>Studio</strong>
            <span>Local workspaces</span>
          </div>
        </div>
        <nav aria-label="Workspaces">
          {nav
            .filter((x) => x[2].split("|").some((p) => permissions.includes(p)))
            .map(([path, label]) => (
              <NavLink key={path} to={path} end={path === "/"}>
                {label}
              </NavLink>
            ))}
        </nav>
        <div className="environment">LOCAL_SIMULATED</div>
      </aside>
      <div className="work-area">
        <header>
          <div>
            <p className="eyebrow">Agentic Travel Platform</p>
            <h1>{title}</h1>
          </div>
          <div className="identity">
            <div>
              <strong>{identity?.label}</strong>
              <span>{identity?.subject}</span>
            </div>
            <button className="ghost" onClick={signOut}>
              Switch
            </button>
          </div>
        </header>
        <main className="content">
          {access.isLoading ? (
            <Loading />
          ) : access.error ? (
            <ErrorNotice error={access.error} />
          ) : (
            <WorkspacePermissions.Provider value={permissions}>
              {permissions.includes("agent.read") && <WebMcpTools />}
              <Outlet />
            </WorkspacePermissions.Provider>
          )}
        </main>
      </div>
    </div>
  );
}
