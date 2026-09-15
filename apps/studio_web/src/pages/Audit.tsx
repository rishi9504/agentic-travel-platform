import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { useApi } from "../api/ApiContext";
import { Empty, ErrorNotice, Loading } from "../components/Status";

export function Audit() {
  const api = useApi(), [filter, setFilter] = useState({ agent: "", entity: "" }); const params = new URLSearchParams({ limit: "100" }); if (filter.agent) params.set("agent_id", filter.agent); if (filter.entity) params.set("entity_id", filter.entity);
  const events = useQuery({ queryKey: ["audit", filter], queryFn: () => api.audit(params), retry: false });
  function submit(event: FormEvent<HTMLFormElement>) { event.preventDefault(); const d = new FormData(event.currentTarget); setFilter({ agent: String(d.get("agent")), entity: String(d.get("entity")) }); }
  return <div className="stack"><section className="card"><form className="filters compact" onSubmit={submit}><label>Agent ID<input name="agent" placeholder="Scoped agent UUID"/></label><label>Entity ID<input name="entity" placeholder="Exact entity UUID"/></label><button>Apply filters</button></form></section>{events.isLoading ? <Loading/> : events.error ? <ErrorNotice error={events.error}/> : !events.data?.length ? <Empty>No audit events match this scope.</Empty> : <div className="card table audit-table"><div className="tr head"><span>Time</span><span>Actor / action</span><span>Scope</span><span>Details</span></div>{events.data.map((e) => <div className="tr" key={e.id}><time>{new Date(e.created_at).toLocaleString()}</time><span><strong>{e.action}</strong><small>{e.actor}</small></span><code>{e.scope_type}:{e.scope_id}</code><details><summary>Inspect</summary><pre>{JSON.stringify(e.details, null, 2)}</pre></details></div>)}</div>}</div>;
}
