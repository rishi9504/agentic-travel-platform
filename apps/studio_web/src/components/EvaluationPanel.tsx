import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useApi } from "../api/ApiContext";
import type { EvaluationRun, Version } from "../api/types";
import { Badge, Empty, ErrorNotice, Loading } from "./Status";

const active = new Set(["MATERIALIZING", "QUEUED", "RUNNING", "CANCELLING"]);
export function EvaluationPanel({ version, permissions, contextRevision = "", onContext }: { version: Version; permissions: string[]; contextRevision?: string; onContext?: (revision: string) => void }) {
  const api = useApi(), cache = useQueryClient(), [error, setError] = useState<unknown>();
  const datasets = useQuery({ queryKey: ["evaluation", "datasets"], queryFn: api.datasetVersions, retry: false });
  const suites = useQuery({ queryKey: ["evaluation", "suites"], queryFn: api.suiteVersions, retry: false });
  const runs = useQuery({ queryKey: ["evaluation", "runs", version.id], queryFn: () => api.evaluationRuns(version.id), refetchInterval: (query) => query.state.data?.some((run) => active.has(run.state)) ? 2000 : false, retry: false });
  const refresh = () => cache.invalidateQueries({ queryKey: ["evaluation", "runs", version.id] });
  const start = useMutation({ mutationFn: ({ dataset, suite, baseline }: Record<string,string>) => api.submitEvaluation({ target_version_id: version.id, dataset_version_id: dataset, suite_version_id: suite, ...(baseline ? { baseline_run_id: baseline } : {}), ...(contextRevision ? {context_revision_id: contextRevision} : {}) }, crypto.randomUUID()), onSuccess: refresh, onError: setError });
  const cancel = useMutation({ mutationFn: api.cancelEvaluation, onSuccess: refresh, onError: setError });
  const canRunVisible = permissions.includes("evaluation.visible.run"), canRunHidden = permissions.includes("evaluation.certification.run");
  function submit(event: FormEvent<HTMLFormElement>) { event.preventDefault(); const d = new FormData(event.currentTarget); start.mutate({ dataset: String(d.get("dataset")), suite: String(d.get("suite")), baseline: String(d.get("baseline")) }); }
  function requestCancel(id: string) { if (window.confirm("Cancel this durable evaluation run? Completed evidence will be preserved.")) cancel.mutate(id); }
  if (datasets.isLoading || suites.isLoading || runs.isLoading) return <section className="card"><Loading label="Loading evaluation evidence"/></section>;
  return <section className="card evaluation-panel"><div className="section-head"><div><p className="eyebrow">Quality evidence</p><h3>Offline evaluations</h3></div><span>{runs.data?.length ?? 0} runs</span></div>
    {!!(datasets.error || suites.error || runs.error || error) && <ErrorNotice error={datasets.error || suites.error || runs.error || error}/>} 
    {version.frozen && (canRunVisible || canRunHidden) && datasets.data?.length && suites.data?.length ? <form className="evaluation-form" onSubmit={submit}><label>Dataset version<select name="dataset" required>{datasets.data.filter((x) => x.visibility === "VISIBLE" ? canRunVisible : canRunHidden).map((x) => <option value={x.id} key={x.id}>{x.dataset_name} v{x.number} · {x.purpose}</option>)}</select></label><label>Suite version<select name="suite" required>{suites.data.filter((x) => x.visibility === "VISIBLE" ? canRunVisible : canRunHidden).map((x) => <option value={x.id} key={x.id}>{x.suite_name} v{x.number} · {x.visibility}</option>)}</select></label><label>Baseline<select name="baseline"><option value="">No baseline</option>{runs.data?.filter((x) => ["COMPLETED","PARTIAL"].includes(x.state)).map((x) => <option value={x.id} key={x.id}>{x.id.slice(0,8)} · {x.state}</option>)}</select></label><label>Binding context revision<input value={contextRevision} onChange={e => onContext?.(e.target.value)} placeholder="Optional for local offline runs" readOnly={!onContext}/></label><button disabled={start.isPending}>Start run</button></form> : <p className="muted">{version.frozen ? "No compatible evaluation assets are available to this identity." : "Freeze this exact version through a promotion request before evaluating it."}</p>}
    {!runs.data?.length ? <Empty>No evaluation evidence exists for this version.</Empty> : <div className="run-list">{runs.data.map((run) => <RunCard key={run.id} run={run} canCancel={permissions.includes("evaluation.run.cancel")} onCancel={() => requestCancel(run.id)}/>)}</div>}
  </section>;
}

function RunCard({ run, canCancel, onCancel }: { run: EvaluationRun; canCancel: boolean; onCancel: () => void }) {
  const api = useApi(), [expanded, setExpanded] = useState(false);
  const detail = useQuery({ queryKey: ["evaluation", "run", run.id], queryFn: () => api.evaluationRun(run.id), enabled: expanded });
  const cases = useQuery({ queryKey: ["evaluation", "cases", run.id], queryFn: () => api.evaluationCases(run.id), enabled: expanded, retry: false });
  const current = detail.data || run;
  return <article><div className="row spread"><div><div className="row"><strong>{run.id.slice(0,8)}</strong><Badge tone={run.state === "COMPLETED" ? "good" : run.state === "FAILED" ? "bad" : "warn"}>{run.state}</Badge><Badge>{run.classification}</Badge></div><small>{new Date(run.created_at).toLocaleString()} · {run.submitted_by}</small></div><div className="actions">{canCancel && active.has(run.state) && <button className="ghost danger-text" onClick={onCancel}>Cancel</button>}<button className="ghost" onClick={() => setExpanded(!expanded)}>{expanded ? "Hide" : "Inspect"}</button></div></div>
    <CertificationSummary run={run}/>{run.state === "MATERIALIZING" && run.total_cases != null && <p className="muted">Materializing {run.materialized_cases ?? 0} of {run.total_cases} immutable cases.</p>}
    {current.metrics.length > 0 && <div className="metrics-row">{current.metrics.map((metric) => <div key={metric.id}><span>{metric.metric_key}</span><strong>{format(metric.value)}{metric.unit ? ` ${metric.unit}` : ""}</strong><small>n={metric.sample_count} · {metric.aggregation}</small></div>)}</div>}
    {expanded && <>{detail.isLoading ? <Loading/> : detail.error ? <ErrorNotice error={detail.error}/> : current.comparison?.length ? <div className="comparison"><strong>Baseline delta</strong>{current.comparison.map((item) => <span key={item.metric_key}>{item.metric_key}: {item.delta >= 0 ? "+" : ""}{format(item.delta)} {item.unit || ""}</span>)}</div> : null}{cases.error ? <ErrorNotice error={cases.error}/> : cases.data?.length ? <div className="case-results">{cases.data.map((item) => <details key={item.id}><summary><span>{item.case_key}</span><Badge tone={item.state === "COMPLETED" ? "good" : "bad"}>{item.state}</Badge>{item.error_category && <strong>{item.error_category}</strong>}</summary><pre>{JSON.stringify({ output: item.output, error: item.error_message, results: item.results, attempts: item.attempts }, null, 2)}</pre></details>)}</div> : cases.isLoading ? <Loading/> : null}</>}
  </article>;
}
function format(value: number) { return Number.isInteger(value) ? String(value) : value.toFixed(3); }

export function CertificationSummary({ run }: { run: EvaluationRun }) {
  return run.certification_summary === "RESTRICTED" ? <p className="muted">Certification details are restricted. Status is available without hidden cases or counts.</p> : null;
}
