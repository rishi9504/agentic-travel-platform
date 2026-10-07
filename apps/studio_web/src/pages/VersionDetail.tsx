import { useEffect, useState, type FormEvent } from "react";
import { useMutation, useQueries, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { useApi } from "../api/ApiContext";
import type { Manifest } from "../api/types";
import { ManifestView } from "../components/ManifestView";
import { EvaluationPanel } from "../components/EvaluationPanel";
import { CertificationPanel, PromotionAssessment } from "../components/PromotionPolicyPanel";
import { Empty, ErrorNotice, Loading, PermissionAction } from "../components/Status";

const targets = ["DEV_READY", "UAT_READY", "CERTIFIED", "STAGING", "PRODUCTION", "DEPRECATED"];
export function VersionDetail() {
  const { versionId = "" } = useParams(), api = useApi(), cache = useQueryClient(), [editing, setEditing] = useState(false), [manifestJson, setManifestJson] = useState(""), [actionError, setActionError] = useState<unknown>();
  const [version, manifest, promotions] = useQueries({ queries: [
    { queryKey: ["version", versionId], queryFn: () => api.version(versionId) },
    { queryKey: ["manifest", versionId], queryFn: () => api.manifest(versionId), enabled: false, retry: false },
    { queryKey: ["promotions", versionId], queryFn: () => api.promotions(versionId) },
  ] });
  const agentId = version.data?.agent_id || "";
  const permissions = useQueries({ queries: [{ queryKey: ["permissions", agentId], queryFn: () => api.permissions(agentId), enabled: !!agentId }] })[0];
  useEffect(() => { if (version.data?.content_format === "AGENT_MANIFEST" && !manifest.data && !manifest.isFetching) manifest.refetch(); }, [version.data?.content_format]);
  useEffect(() => { if (manifest.data) setManifestJson(JSON.stringify(manifest.data.manifest, null, 2)); }, [manifest.data]);
  const refresh = () => { cache.invalidateQueries({ queryKey: ["version", versionId] }); cache.invalidateQueries({ queryKey: ["manifest", versionId] }); cache.invalidateQueries({ queryKey: ["promotions", versionId] }); };
  const update = useMutation({ mutationFn: () => api.updateManifest(versionId, JSON.parse(manifestJson) as Manifest), onSuccess: () => { refresh(); setEditing(false); }, onError: setActionError });
  const promote = useMutation({ mutationFn: (target: string) => api.requestPromotion(versionId, target), onSuccess: refresh, onError: setActionError });
  const publish = useMutation({ mutationFn: (environment: string) => api.publish(versionId, environment), onSuccess: refresh, onError: setActionError });
  const review = useMutation({ mutationFn: ({ id, stage, outcome, reason }: Record<string,string>) => api.review(id, stage, outcome, reason), onSuccess: refresh, onError: setActionError });
  const decide = useMutation({ mutationFn: ({ id, outcome, reason, override }: Record<string,string>) => api.decide(id, outcome, reason, override || undefined), onSuccess: refresh, onError: setActionError });
  if (version.isLoading) return <Loading/>; if (version.error) return <ErrorNotice error={version.error}/>; const item = version.data!, perms = permissions.data?.permissions ?? [];
  function reviewSubmit(event: FormEvent<HTMLFormElement>, id: string) { event.preventDefault(); const d = new FormData(event.currentTarget); review.mutate({ id, stage: String(d.get("stage")), outcome: String(d.get("outcome")), reason: String(d.get("reason")) }); }
  return <div className="stack"><div className="page-actions"><Link to={`/agents/${item.agent_id}`}>← Back to agent</Link><div className="actions">{item.content_format === "AGENT_MANIFEST" && !item.frozen && perms.includes("version.update") && <button className="ghost" onClick={() => setEditing(!editing)}>Advanced JSON editor</button>}</div></div>
    {!!actionError && <ErrorNotice error={actionError}/>}<ManifestView version={item} manifest={manifest.data?.manifest}/>
    {editing && <section className="card"><h3>Advanced manifest JSON</h3><p className="muted">The backend validates the complete document before saving.</p><textarea className="code-editor" value={manifestJson} onChange={(e) => setManifestJson(e.target.value)} rows={24}/><div className="actions"><button className="ghost" onClick={() => setEditing(false)}>Cancel</button><button onClick={() => update.mutate()}>Validate and save</button></div></section>}
    <EvaluationPanel version={item} permissions={perms}/>
    <CertificationPanel version={item} permissions={perms}/>
    <section className="card"><div className="section-head"><h3>Promotion workflow</h3><PermissionAction permissions={perms} requires="promotion.request"><div className="row"><select id="promotion-target" defaultValue={targets[0]}>{targets.map((x) => <option key={x}>{x}</option>)}</select><button onClick={() => promote.mutate((document.getElementById("promotion-target") as HTMLSelectElement).value)}>Request promotion</button></div></PermissionAction></div>
      {!promotions.data?.length ? <Empty>No promotion requests yet.</Empty> : <div className="promotion-list">{promotions.data.map((p) => <article key={p.id}><div className="row spread"><div><strong>{p.source} → {p.target}</strong><span>{p.status} · requested by {p.requested_by}</span></div></div>{p.reviews?.map((r) => <p key={r.id} className="review"><strong>{r.stage}: {r.outcome}</strong> by {r.actor} — {r.reason}</p>)}{p.decision && <p className="review terminal"><strong>Final: {p.decision.outcome}</strong> by {p.decision.actor} — {p.decision.reason}</p>}
          <PromotionAssessment promotion={p} permissions={perms}/>{p.status === "PENDING" && <><PermissionAction permissions={perms} requires="promotion.review"><form className="inline-form" onSubmit={(e) => reviewSubmit(e, p.id)}><select name="stage"><option>EVALUATION</option><option>SECURITY</option><option>PLATFORM</option><option>COMPLIANCE</option></select><select name="outcome"><option>APPROVED</option><option>REJECTED</option><option>ABSTAINED</option></select><input name="reason" required placeholder="Review reason"/><button>Record review</button></form></PermissionAction><PermissionAction permissions={perms} requires="promotion.approve"><div className="inline-form"><input id={`decision-${p.id}`} placeholder="Final decision reason"/><input id={`override-${p.id}`} placeholder="Override reason (if needed)"/><button onClick={() => decide.mutate({ id: p.id, outcome: "APPROVED", reason: (document.getElementById(`decision-${p.id}`) as HTMLInputElement).value, override: (document.getElementById(`override-${p.id}`) as HTMLInputElement).value })}>Approve</button><button className="danger" onClick={() => decide.mutate({ id: p.id, outcome: "REJECTED", reason: (document.getElementById(`decision-${p.id}`) as HTMLInputElement).value })}>Reject</button></div></PermissionAction></>}</article>)}</div>}
    </section><PermissionAction permissions={perms} requires="registry.publish"><section className="card"><h3>Publish capabilities</h3><p>Publication succeeds only when the lifecycle state exactly matches the environment.</p><div className="actions">{["DEV","UAT","STAGING","PROD"].map((env) => <button className="ghost" key={env} onClick={() => publish.mutate(env)}>Publish {env}</button>)}</div></section></PermissionAction>
  </div>;
}
