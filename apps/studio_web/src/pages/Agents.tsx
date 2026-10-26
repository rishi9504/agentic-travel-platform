import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { useApi } from "../api/ApiContext";
import { useWorkspacePermissions } from "../components/WorkspaceAccess";
import { Badge, Empty, ErrorNotice, Loading, PermissionAction } from "../components/Status";

export function Agents() {
  const api = useApi(), cache = useQueryClient(), workspace = useWorkspacePermissions();
  const list = useQuery({ queryKey: ["agents"], queryFn: api.agents, enabled: workspace.includes("agent.read"), retry:false });
  const access = useQuery({ queryKey: ["permissions", "platform"], queryFn: api.platformPermissions });
  const [open, setOpen] = useState(false);
  const create = useMutation({ mutationFn: api.createAgent, onSuccess: () => { cache.invalidateQueries({ queryKey: ["agents"] }); setOpen(false); void cache.invalidateQueries({queryKey:["workspace-permissions"]}); } });
  function submit(event: FormEvent<HTMLFormElement>) { event.preventDefault(); const data = new FormData(event.currentTarget); create.mutate({ name: String(data.get("name")), description: String(data.get("description")) }); }
  return <div className="stack"><div className="page-actions"><p>Agents and their immutable promotion artifacts.</p><PermissionAction permissions={access.data?.permissions ?? []} requires="agent.create"><button onClick={() => setOpen(!open)}>New agent</button></PermissionAction></div>
    {open && <form className="card form-grid" onSubmit={submit}><h2>Create agent</h2><label>Name<input name="name" required maxLength={200}/></label><label className="wide">Description<textarea name="description" rows={3}/></label>{create.error && <ErrorNotice error={create.error}/>}<div className="wide actions"><button type="button" className="ghost" onClick={() => setOpen(false)}>Cancel</button><button disabled={create.isPending}>Create</button></div></form>}
    {list.isLoading ? <Loading/> : list.error ? <ErrorNotice error={list.error}/> : !list.data?.length ? <Empty>No agents are visible. Create the first agent with an Agent Owner identity.</Empty> : <div className="card table agents-table"><div className="tr head"><span>Agent</span><span>Owner</span><span>Status</span><span>Created</span></div>{list.data.map((agent) => <Link className="tr" to={`/agents/${agent.id}`} key={agent.id}><span><strong>{agent.name}</strong><small>{agent.description || "No description"}</small></span><code>{agent.owner}</code><Badge tone={agent.archived ? "warn" : "good"}>{agent.archived ? "Archived" : "Active"}</Badge><span>{new Date(agent.created_at).toLocaleDateString()}</span></Link>)}</div>}
  </div>;
}
