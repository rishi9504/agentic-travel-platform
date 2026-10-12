import { useEffect, useState, type FormEvent } from "react";
import { useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { useApi } from "../api/ApiContext";
import { ApiError } from "../api/client";
import type { BindingEnvironment, Version } from "../api/types";
import { ErrorNotice } from "./Status";

const environments: BindingEnvironment[] = ["DEV", "UAT", "STAGING", "PROD"];
export function ReleasePanel({version, permissions}: {version: Version; permissions: string[]}) {
  const api=useApi(), cache=useQueryClient(), [env,setEnv]=useState<BindingEnvironment>("DEV"), [selected,setSelected]=useState(""), [error,setError]=useState<unknown>(), [busy,setBusy]=useState(false);
  useEffect(()=>setSelected(""),[version.id,env]);
  const permitted=permissions.includes("release.read"), manage=permissions.includes("release.manage");
  const releases=useQuery({queryKey:["releases",version.agent_id],queryFn:()=>api.releases(version.agent_id),enabled:permitted,refetchInterval:q=>q.state.data?.some(r=>["QUEUED","RUNNING"].includes(r.observed_state))?2000:false});
  const matrix=useQueries({queries:environments.map(environment=>({queryKey:["rollout",version.agent_id,environment],queryFn:()=>api.rollout(version.agent_id,environment),enabled:permitted,retry:false}))});
  const history=useQuery({queryKey:["rollout-history",version.agent_id],queryFn:()=>api.rolloutHistory(version.agent_id),enabled:permitted});
  const detail=useQuery({queryKey:["release-detail",selected],queryFn:()=>api.releaseDetail(selected),enabled:permitted&&!!selected});
  const refresh=()=>["releases","rollout","rollout-history","release-detail","registry"].forEach(key=>cache.invalidateQueries({queryKey:[key]}));
  async function act(work:()=>Promise<unknown>) {setBusy(true);setError(undefined);try {await work();refresh();}catch(e){setError(e);}finally{setBusy(false);}}
  function request(event:FormEvent<HTMLFormElement>) {event.preventDefault();const d=new FormData(event.currentTarget);act(()=>api.requestRelease(version.id,{environment:env,revision_id:String(d.get("revision")),approval_id:String(d.get("approval")),...(d.get("assertion")?{assertion_id:String(d.get("assertion"))}:{})}));}
  function command(event:FormEvent<HTMLFormElement>) {event.preventDefault();const d=new FormData(event.currentTarget), current=matrix[environments.indexOf(env)];act(()=>api.changeRollout(version.agent_id,env,String(d.get("action")),current.data?.generation??0,String(d.get("release"))||undefined));}
  if(!permitted)return null;
  const current=matrix[environments.indexOf(env)];
  const missing=current.error instanceof ApiError&&current.error.status===404;
  return <section className="card stack"><h3>Environment releases and rollout</h3><p>Local controller and smoke results are simulated. Readiness keeps a candidate at zero customer allocation until an explicit rollout action.</p>
    {!!(error||releases.error||history.error||detail.error)&&<ErrorNotice error={error||releases.error||history.error||detail.error}/>}
    <table><thead><tr><th>Environment</th><th>Primary release</th><th>Candidate</th><th>Rollout</th><th>Eligibility</th></tr></thead><tbody>{environments.map((environment,index)=>{const row=matrix[index];return <tr key={environment}><td>{environment}</td><td>{row.data?.primary_id||"No primary"}</td><td>{row.data?.candidate_id||"None"}</td><td>{row.data?`${row.data.action} (${row.data.allocation}%)`:"No intent"}</td><td>{row.data?.primary_id?(row.data.eligible_primary?"Eligible":"No eligible route"):"No route"}{row.error&&!(row.error instanceof ApiError&&row.error.status===404)&&<ErrorNotice error={row.error}/>}</td></tr>;})}</tbody></table>
    <label>Release environment<select value={env} onChange={e=>setEnv(e.target.value as BindingEnvironment)}>{environments.map(x=><option key={x}>{x}</option>)}</select></label>
    {manage&&<details><summary>Request immutable release</summary><form className="stack" onSubmit={request}><label>Binding context revision<input name="revision" required/></label><label>Approved promotion request<input name="approval" required/></label><label>Context assertion (required for UAT, STAGING and PROD)<input name="assertion"/></label><button disabled={busy||!version.frozen}>Request release at zero exposure</button></form></details>}
    {releases.data?.filter(r=>r.environment===env).map(r=><article key={r.id}><div className="row spread"><span>{r.version_id} | desired {r.desired} | observed {r.observed_state} | {r.assurance}</span><button className="ghost" onClick={()=>setSelected(r.id)}>Inspect release</button>{permissions.includes("release.cancel")&&["QUEUED","RUNNING"].includes(r.observed_state)&&<button disabled={busy} onClick={()=>act(()=>api.cancelRelease(r.id))}>Cancel release</button>}</div>{r.blocker&&<p role="status">Blocked: {r.blocker}</p>}</article>)}
    {detail.data&&<details open><summary>Release history</summary><p>Binding context: {detail.data.revision_id}</p><p>Approved milestone: {detail.data.approval_id}</p><p>Certificate context assertion: {detail.data.assertion_id||"DEV review authority"}</p><p>Observed phase: {detail.data.observed.phase||"Pending"} | outcome: {detail.data.observed.outcome||"Pending"}</p>{detail.data.events.map(event=><p key={event.id}>{event.kind} | {event.created_at}</p>)}</details>}
    {(manage||permissions.includes("rollback.invoke"))&&<form className="stack" onSubmit={command}><label>Rollout release<select name="release"><option value="">No release (pause)</option>{releases.data?.filter(r=>r.environment===env&&r.observed_state==="READY").map(r=><option value={r.id} key={r.id}>{r.version_id} | {r.id}{r.eligible?"":" (ineligible)"}</option>)}</select></label><label>Explicit rollout action<select name="action">{manage&&["INTERNAL","CANARY","FULL","PAUSE"].map(a=><option key={a}>{a}</option>)}{permissions.includes("rollback.invoke")&&<option>ROLLBACK</option>}</select></label><button disabled={busy||current.isFetching||!!current.error&&!missing}>Apply rollout action</button></form>}
    <details><summary>Activation and pause history</summary>{history.data?.map(r=><p key={r.id}>{r.environment} generation {r.generation} | {r.action} | {r.allocation}% | {r.authorized_by}</p>)}</details>
  </section>;
}
