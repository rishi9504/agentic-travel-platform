import { useQueries, useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { useApi } from "../api/ApiContext";
import { useWorkspacePermissions } from "../components/WorkspaceAccess";
import { Empty, ErrorNotice, Loading } from "../components/Status";

const environments = ["DEV", "UAT", "STAGING", "PROD"];
export function Dashboard() {
  const api = useApi(), permissions=useWorkspacePermissions();
  const agents = useQuery({ queryKey: ["agents"], queryFn: api.agents });
  const registries = useQueries({ queries: environments.map((environment) => ({ queryKey: ["registry", environment, "dashboard"], enabled:permissions.includes("registry.read"), queryFn: () => api.registry(new URLSearchParams({ environment })) })) });
  const audit = useQuery({ queryKey: ["audit", "recent"], queryFn: () => api.audit(new URLSearchParams({ limit: "8", newest_first: "true" })), retry: false, enabled:permissions.includes("audit.read") });
  if (agents.isLoading) return <Loading label="Loading control-plane status"/>;
  if (agents.error) return <ErrorNotice error={agents.error}/>;
  return <div className="stack"><section className="metric-grid"><div className="metric primary"><span>Visible agents</span><strong>{agents.data?.length ?? 0}</strong><small>{agents.data?.filter((a) => !a.archived).length ?? 0} active</small></div>{registries.map((query, i) => <div className="metric" key={environments[i]}><span>{environments[i]} capabilities</span><strong>{query.data?.length ?? "—"}</strong><small>{query.isError ? "Unavailable for this identity" : "active registry entries"}</small></div>)}</section>
    {permissions.includes("audit.read")&&<section className="card"><div className="section-head"><div><p className="eyebrow">Activity</p><h2>Recent audit events</h2></div><Link to="/audit">View audit →</Link></div>{audit.isLoading ? <Loading/> : audit.error ? <ErrorNotice error={audit.error}/> : !audit.data?.length ? <Empty>No audit activity is visible to this identity.</Empty> : <div className="event-list">{audit.data.map((event) => <div key={event.id}><span className="event-dot"/><div><strong>{event.action}</strong><span>{event.actor} · {new Date(event.created_at).toLocaleString()}</span></div><code>{event.scope_id}</code></div>)}</div>}</section>}
  </div>;
}
