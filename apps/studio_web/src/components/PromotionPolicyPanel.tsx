import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useApi } from "../api/ApiContext";
import type { AssessmentDetail, Promotion, Version } from "../api/types";
import { ErrorNotice } from "./Status";

export function PromotionDecisionControls({promotion, permissions}: {promotion: Promotion; permissions: string[]}) {
  const api = useApi(), cache = useQueryClient();
  const [reason, setReason] = useState(""), [busy, setBusy] = useState(false), [error, setError] = useState<unknown>();
  const allowed = permissions.includes("promotion.approve") && promotion.status === "PENDING";
  const readiness = useQuery({queryKey: ["promotion-readiness", promotion.id], queryFn: () => api.promotionReadiness(promotion.id), enabled: allowed, refetchInterval: 15000});
  async function decide(outcome: string) {
    setBusy(true); setError(undefined);
    try { await api.decide(promotion.id, outcome, reason); await cache.invalidateQueries(); }
    catch (e) { setError(e); await readiness.refetch(); } finally { setBusy(false); }
  }
  if (!allowed) return null;
  return <section aria-label="Final promotion decision" className="stack">
    {readiness.data?.required_reviews.length ? <p>Required independent reviews: {readiness.data.required_reviews.join(", ")}</p> : null}
    {!readiness.data?.can_approve && <p role="status">Approval unavailable: {readiness.data?.blocker ?? "Checking current requirements"}</p>}
    {!!(error || readiness.error) && <ErrorNotice error={error || readiness.error}/>}
    <div className="inline-form"><input aria-label="Final decision reason" value={reason} onChange={e => setReason(e.target.value)} placeholder="Final decision reason"/>
      <button disabled={busy || !reason.trim() || !readiness.data?.can_approve || readiness.isError} onClick={() => decide("APPROVED")}>Approve</button>
      <button className="danger" disabled={busy || !reason.trim()} onClick={() => decide("REJECTED")}>Reject</button>
      <button className="ghost" disabled={busy || readiness.isFetching} onClick={() => readiness.refetch()}>Refresh approval requirements</button>
    </div>
  </section>;
}

export function PromotionAssessment({promotion, permissions}: {promotion: Promotion; permissions: string[]}) {
  const api = useApi(), cache = useQueryClient();
  const [detail, setDetail] = useState<AssessmentDetail>(), [error, setError] = useState<unknown>(), [busy, setBusy] = useState(false);
  const assessments = useQuery({queryKey: ["assessments", promotion.id], queryFn: () => api.assessments(promotion.id)});
  const exceptions = useQuery({queryKey: ["exceptions", promotion.id], queryFn: () => api.exceptions(promotion.id), enabled: permissions.includes("promotion.exception.manage")});
  const latest = assessments.data?.[0];
  async function assess() {
    setBusy(true); setError(undefined); setDetail(undefined);
    try { await api.assessPromotion(promotion.id); await cache.invalidateQueries({queryKey: ["assessments", promotion.id]}); await cache.invalidateQueries({queryKey: ["promotion-readiness", promotion.id]}); }
    catch (e) { setError(e); } finally { setBusy(false); }
  }
  async function except(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!detail) return;
    const form = new FormData(event.currentTarget);
    try { await api.createException({assessment_id: detail.id, gate_ids: detail.gates.filter(g => g.status === "FAIL" && !g.hard).map(g => g.id), reason: String(form.get("reason")), expires_at: new Date(String(form.get("expiry"))).toISOString()}); await exceptions.refetch(); await cache.invalidateQueries({queryKey: ["promotion-readiness", promotion.id]}); }
    catch (e) { setError(e); }
  }
  if (["DEV_READY", "DEPRECATED"].includes(promotion.target)) return <p className="muted">{promotion.target === "DEV_READY" ? "Bootstrap requires an explicit review before approval." : "Administrative retirement preserves historical evidence."}</p>;
  return <section aria-label="Promotion evidence" className="stack">
    <p><strong>Policy assessment: {latest?.status ?? "NOT ASSESSED"}</strong>{latest?.restricted && " · Restricted certification evidence"}</p>
    {!!(error || assessments.error) && <ErrorNotice error={error || assessments.error}/>}
    {promotion.status === "PENDING" && permissions.includes("promotion.assess") && <button disabled={busy} onClick={assess}>Assess current evidence</button>}
    {latest && !latest.restricted && <button className="ghost" onClick={() => api.assessmentDetail(latest.id).then(setDetail).catch(setError)}>View gate reasons and provenance</button>}
    {detail && <div><p>Historical outcome: {detail.original_outcome}. Valid until {new Date(detail.valid_until).toLocaleString()}. Required independent reviews remain mandatory.</p><table><thead><tr><th>Gate</th><th>Outcome</th><th>Reason</th></tr></thead><tbody>{detail.gates.map(g => <tr key={g.id}><td>{g.id}</td><td>{g.status}</td><td>{g.reason}{g.hard ? " · Mandatory" : " · Exception eligible"}</td></tr>)}</tbody></table><details><summary>Evidence provenance and history</summary><pre>{JSON.stringify(detail.events, null, 2)}</pre><pre>{JSON.stringify(detail.evidence, null, 2)}</pre></details></div>}
    {detail && promotion.status === "PENDING" && permissions.includes("promotion.exception.manage") && detail.gates.some(g => g.status === "FAIL" && !g.hard) && !detail.gates.some(g => g.status !== "PASS" && g.hard) && <form className="inline-form" onSubmit={except}><input name="reason" required placeholder="Scoped exception reason"/><input aria-label="Exception expiry" name="expiry" type="datetime-local" required/><button>Create scoped exception</button></form>}
    {exceptions.data?.map(e => <p key={e.id}>Exception by {e.issued_by} · {e.approved_by ? `approved by ${e.approved_by}` : "Awaiting independent approval for production"} · expires {new Date(e.expires_at).toLocaleString()} {!e.approved_by && <button disabled={!e.can_approve} className="ghost" onClick={() => api.approveException(e.id).then(async () => { await exceptions.refetch(); await cache.invalidateQueries({queryKey: ["promotion-readiness", promotion.id]}); }).catch(setError)}>Approve exception independently</button>}</p>)}
  </section>;
}

export function CertificationPanel({version, permissions}: {version: Version; permissions: string[]}) {
  const api = useApi();
  const [history, setHistory] = useState<{id: string; kind: string; created_at: string; reason: string}[]>();
  const [error, setError] = useState<unknown>(), [busy, setBusy] = useState(false), [launchStatus, setLaunchStatus] = useState("");
  const certificates = useQuery({queryKey: ["certificates", version.id], queryFn: () => api.certificates(version.id)});
  const policies = useQuery({queryKey: ["promotion-policies"], queryFn: () => api.promotionPolicies(), enabled: permissions.includes("promotion.policy.manage")});
  async function policy(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); const form = new FormData(event.currentTarget);
    try { await api.publishPolicy(String(form.get("name")), JSON.parse(String(form.get("document")))); await policies.refetch(); }
    catch (e) { setError(e); } finally { setBusy(false); }
  }
  async function launch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); const form = new FormData(event.currentTarget);
    try { const result = await api.launchCertification(version.id, String(form.get("dataset")), String(form.get("suite")), String(form.get("key"))); setLaunchStatus(result.status); }
    catch (e) { setError(e); } finally { setBusy(false); }
  }
  return <section className="card stack" aria-label="Certification"><h3>Certification and eligibility</h3>
    <p className="muted">Certificates assert offline evidence for this exact version. They do not approve production bindings or deploy a release.</p>
    {!!(error || certificates.error) && <ErrorNotice error={error || certificates.error}/>}
    {!certificates.data?.length && <p>No certificate has been issued.</p>}
    {certificates.data?.map(c => <div key={c.id} className="row"><strong>{c.status}</strong><span>Expires {new Date(c.expires_at).toLocaleString()}</span>{permissions.includes("evaluation.hidden.detail.read") && <button className="ghost" onClick={() => api.certificateDetail(c.id).then(d => setHistory(d.events)).catch(setError)}>View certificate history</button>}{permissions.includes("certification.revoke") && c.status === "VALID" && <button className="danger" onClick={() => { const reason = window.prompt("Revocation reason"); if (reason) api.revokeCertificate(c.id, reason).then(() => certificates.refetch()).catch(setError); }}>Revoke certificate</button>}</div>)}
    {history && <ol aria-label="Certificate history">{history.map(e => <li key={e.id}>{e.kind} at {new Date(e.created_at).toLocaleString()}: {e.reason}</li>)}</ol>}
    {permissions.includes("evaluation.certification.run") && version.frozen && <details><summary>Launch hidden certification</summary><p>Launch limits apply across every version of this agent. Reuse the same request key when retrying a submission.</p><form onSubmit={launch} className="stack"><input name="dataset" required placeholder="Published hidden dataset version ID"/><input name="suite" required placeholder="Suite version ID"/><input name="key" required placeholder="Unique request key"/><button disabled={busy}>Queue certification evaluation</button></form><p role="status">{launchStatus}</p></details>}
    {permissions.includes("promotion.policy.manage") && <details><summary>Governed policy administration</summary><div className="row"><select id="governed-risk" aria-label="Governed risk"><option>HIGH</option><option>MEDIUM</option><option>LOW</option></select><button disabled={!version.frozen} onClick={() => api.approveRisk(version.id, (document.getElementById("governed-risk") as HTMLSelectElement).value).catch(setError)}>Approve risk classification</button></div><p>Approve risk and activate a policy before requesting a governed transition. Published versions are immutable.</p><form onSubmit={policy} className="stack"><input name="name" required placeholder="Policy name"/><textarea name="document" rows={8} required placeholder="Versioned policy JSON"/><button disabled={busy}>Publish policy version</button></form>{policies.data?.map(p => <div key={p.id} className="row"><code>{p.id}</code><span>Version {p.number} · {p.status}</span><button disabled={p.status === "REVOKED"} onClick={() => api.activatePolicy(p.id).then(() => policies.refetch()).catch(setError)}>Activate for new requests</button><button disabled={p.status === "REVOKED"} onClick={() => api.revokePolicy(p.id).then(() => policies.refetch()).catch(setError)}>Revoke policy</button></div>)}</details>}
  </section>;
}
