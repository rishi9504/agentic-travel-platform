import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useApi } from "../api/ApiContext";
import { ApiError } from "../api/client";
import type { BindingEnvironment, Version } from "../api/types";
import { ErrorNotice } from "./Status";

const list = (value: FormDataEntryValue | null) => String(value || "").split(",").map(x => x.trim()).filter(Boolean);
export function BindingPanel({version, permissions, onContext}: {version: Version; permissions: string[]; onContext: (revision: string) => void}) {
  const api = useApi(), cache = useQueryClient();
  const [env, setEnv] = useState<BindingEnvironment>("UAT"), [error, setError] = useState<unknown>(), [busy, setBusy] = useState(false);
  const allowed = permissions.includes("binding.read");
  const bindings = useQuery({queryKey: ["bindings", version.agent_id, env], queryFn: () => api.bindings(version.agent_id, env), enabled: allowed});
  const sets = useQuery({queryKey: ["binding-sets", version.agent_id, env], queryFn: () => api.bindingSets(version.agent_id, env), enabled: allowed});
  const platforms = useQuery({queryKey: ["platform-releases"], queryFn: api.platformReleases, enabled: allowed});
  const selection = useQuery({queryKey: ["binding-selection", version.agent_id, env], queryFn: () => api.environmentSelection(version.agent_id, env), enabled: allowed, retry: false});
  const validations = useQuery({queryKey: ["binding-validations", version.id], queryFn: () => api.bindingValidations(version.id), enabled: allowed});
  const assertions = useQuery({queryKey: ["context-assertions", version.id], queryFn: () => api.contextAssertions(version.id), enabled: allowed});
  const refresh = () => ["bindings", "binding-sets", "platform-releases", "binding-selection", "binding-validations", "context-assertions", "promotion-readiness"].forEach(key => cache.invalidateQueries({queryKey: [key]}));
  async function act(work: () => Promise<unknown>) { setBusy(true); setError(undefined); try { await work(); refresh(); } catch (e) { setError(e); } finally { setBusy(false); } }
  function select(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const d = new FormData(event.currentTarget);
    act(() => api.selectEnvironment(version.agent_id, env, {expected_generation: selection.data?.generation ?? 0, binding_set_id: String(d.get("set")), studio_release_id: String(d.get("studio")), runtime_release_id: String(d.get("runtime")), enabled_capabilities: list(d.get("capabilities"))}));
  }
  function publish(event: FormEvent<HTMLFormElement>, kind: "binding" | "platform" | "attestation") {
    event.preventDefault(); const d = new FormData(event.currentTarget);
    act(async () => { const document: unknown = JSON.parse(String(d.get("document"))); return kind === "binding" ? api.publishBinding(version.agent_id, env, document) : kind === "platform" ? api.publishPlatform(document) : api.attestBinding(String(d.get("binding")), document); });
  }
  if (!allowed) return null;
  const missing = selection.error instanceof ApiError && selection.error.status === 404;
  return <section className="card stack"><div className="section-head"><h3>Environment bindings and compatibility</h3><label>Binding environment<select value={env} onChange={e => {setEnv(e.target.value as BindingEnvironment); onContext("");}}>{["DEV", "UAT", "STAGING", "PROD"].map(x => <option key={x}>{x}</option>)}</select></label></div>
    {!!(error || bindings.error || sets.error || platforms.error || validations.error || assertions.error || (!missing && selection.error)) && <ErrorNotice error={error || bindings.error || sets.error || platforms.error || validations.error || assertions.error || selection.error}/>}
    <p>Bindings record authorized logical dependencies. Local fixture adapters simulate calls; remote authorization remains the responsibility of the service.</p>
    {bindings.data?.map(b => <div key={b.id} className="row spread"><span>{b.dependency} v{b.number} | {b.assurance} | {b.allowed_operations.join(", ")} | {b.status}</span>{permissions.includes("binding.manage") && b.status === "PUBLISHED" && <button disabled={busy} onClick={() => act(() => api.retireBindingResource("bindings", b.id))}>Retire binding</button>}</div>)}
    {sets.data?.map(s => <div className="row spread" key={s.id}><span>Binding set {s.id} v{s.number} | {s.status}</span>{permissions.includes("binding.manage") && s.status === "PUBLISHED" && <button disabled={busy} onClick={() => act(() => api.retireBindingResource("binding-sets", s.id))}>Retire binding set</button>}</div>)}
    <details><summary>Registered platform releases</summary>{platforms.data?.map(p => <div className="row spread" key={p.id}><span>{p.component}: {p.tag} | {p.artifact_digest} | {p.status}</span>{permissions.includes("platform.manage") && p.status === "PUBLISHED" && <button disabled={busy} onClick={() => act(() => api.retireBindingResource("platform-releases", p.id))}>Retire platform release</button>}</div>)}</details>
    {selection.data ? <><p>Selected revision {selection.data.id} | generation {selection.data.generation}</p><p>Studio: {platforms.data?.find(p => p.id === selection.data?.studio_release_id)?.tag || selection.data.studio_release_id} | Runtime: {platforms.data?.find(p => p.id === selection.data?.runtime_release_id)?.tag || selection.data.runtime_release_id}</p><button onClick={() => onContext(selection.data!.id)}>Use this context for evaluation</button>{permissions.includes("binding.validate") && <button disabled={busy} onClick={() => act(() => api.validateBindings(version.id, selection.data!.id))}>Check compatibility</button>}</> : <p>No environment context selected.</p>}
    {validations.data?.map(v => <div key={v.id}><strong>{v.outcome}</strong> | revision {v.revision_id}<ul>{v.blockers.map(b => <li key={b}>{b}</li>)}</ul></div>)}
    {assertions.data?.map(a => <div key={a.id} className="row"><span>Context assertion {a.status} | revision {a.revision_id} | expires {a.expires_at}</span>{permissions.includes("binding.context.assert") && a.status !== "REVOKED" && <button disabled={busy} onClick={() => act(() => api.revokeContext(a.id))}>Revoke context assertion</button>}</div>)}
    {permissions.includes("binding.manage") && <details><summary>Manage environment selection</summary><form onSubmit={select} className="stack"><label>Binding set<select name="set" required>{sets.data?.filter(s => s.status === "PUBLISHED").map(s => <option key={s.id} value={s.id}>{s.id} v{s.number}</option>)}</select></label>{["STUDIO", "RUNTIME"].map(c => <label key={c}>{c} release<select name={c.toLowerCase()} required>{platforms.data?.filter(p => p.component === c && p.status === "PUBLISHED").map(p => <option key={p.id} value={p.id}>{p.tag} | {p.artifact_digest}</option>)}</select></label>)}<label>Enabled capabilities, comma separated<input name="capabilities" defaultValue={selection.data?.enabled_capabilities.join(", ")}/></label><button disabled={busy || selection.isFetching || (!!selection.error && !missing)}>Select environment context</button></form></details>}
    {permissions.includes("binding.manage") && <details><summary>Publish binding and set</summary><form onSubmit={e => publish(e, "binding")}><label>Binding document<textarea name="document" required rows={8}/></label><button disabled={busy}>Publish immutable binding</button></form><form onSubmit={e => {e.preventDefault(); const d = new FormData(e.currentTarget); act(() => api.publishBindingSet(version.agent_id, env, String(d.get("name")), list(d.get("bindings")), list(d.get("capabilities"))));}}><label>Set name<input name="name" required/></label><label>Binding IDs, comma separated<input name="bindings" required/></label><label>Required capabilities, comma separated<input name="capabilities"/></label><button disabled={busy}>Publish immutable set</button></form></details>}
    {permissions.includes("binding.attest") && <details><summary>Record enforcement or equivalence attestation</summary><form onSubmit={e => publish(e, "attestation")}><label>Binding ID<input name="binding" required/></label><label>Attestation document<textarea name="document" required rows={6}/></label><button disabled={busy}>Record attestation</button></form></details>}
    {permissions.includes("platform.manage") && <details><summary>Register platform release</summary><form onSubmit={e => publish(e, "platform")}><label>Platform release document<textarea name="document" required rows={8}/></label><button disabled={busy}>Register immutable platform release</button></form></details>}
    {permissions.includes("binding.context.assert") && selection.data && <details><summary>Assert certification context</summary><form onSubmit={e => {e.preventDefault(); const d = new FormData(e.currentTarget); act(() => api.assertContext(version.id, String(d.get("certificate")), selection.data!.id, list(d.get("runs"))));}}><label>Certificate ID<input name="certificate" required/></label><label>Completed context run IDs, comma separated<input name="runs" required/></label><button disabled={busy}>Issue context assertion</button></form></details>}
  </section>;
}
