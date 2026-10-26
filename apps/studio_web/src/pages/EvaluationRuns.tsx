import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  Link,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useApi } from "../api/ApiContext";
import type {
  EvaluationSubmission,
  EvaluationArtifact,
} from "../api/evaluation";
import { activeEvaluation } from "../api/evaluation";
import type { EvaluationRun } from "../api/types";
import { useWorkspacePermissions } from "../components/WorkspaceAccess";
import { useIntent } from "../components/useIntent";
import { Badge, ErrorNotice, Loading } from "../components/Status";
import { AssetPage, QueryState } from "./EvaluationAssets";

export function EvaluationRuns() {
  const api = useApi(),
    [offset, setOffset] = useState(0);
  const runs = useQuery({
    queryKey: ["evaluation-workspace", "runs", offset],
    queryFn: () => api.allEvaluationRuns(offset),
    retry: false,
    refetchInterval: (q) =>
      !q.state.error && q.state.data?.some((x) => activeEvaluation.has(x.state))
        ? 2000
        : false,
  });
  return (
    <section className="card">
      <h2>Evaluation runs</h2>
      <QueryState query={runs} />
      {!runs.error && (
        <>
          <ul>
            {runs.data?.map((run) => (
              <li key={run.id}>
                <Link to={"/evaluate/runs/" + run.id}>
                  {run.id.slice(0, 8)}
                </Link>{" "}
                <Badge>{run.state}</Badge> <Badge>{run.classification}</Badge>
                <p>
                  {new Date(run.created_at).toLocaleString()} - target{" "}
                  {run.target_version_id}
                </p>
                {run.certification_summary === "RESTRICTED" && (
                  <p>
                    Restricted certification summary; no counts or hidden
                    evidence.
                  </p>
                )}
              </li>
            ))}
          </ul>
          <AssetPage
            offset={offset}
            count={runs.data?.length || 0}
            onPage={setOffset}
          />
        </>
      )}
      <p>Rows on this page are not a workspace total.</p>
    </section>
  );
}
function PagedSelect<T extends { id: string }>({
  label,
  queryKey,
  load,
  value,
  onChange,
  describe,
}: {
  label: string;
  queryKey: unknown[];
  load: (offset: number) => Promise<T[]>;
  value: string;
  onChange: (v: string) => void;
  describe: (x: T) => string;
}) {
  const [offset, setOffset] = useState(0);
  const page = useQuery({
    queryKey: [...queryKey, offset],
    queryFn: () => load(offset),
    retry: false,
  });
  return (
    <div>
      <label>
        {label}
        <select
          aria-label={label}
          value={value}
          onChange={(e) => onChange(e.target.value)}
        >
          <option value="">Select {label.toLowerCase()}</option>
          {value && !page.data?.some((x) => x.id === value) && (
            <option value={value}>Selected: {value}</option>
          )}
          {!page.error &&
            page.data?.map((x) => (
              <option key={x.id} value={x.id}>
                {describe(x)}
              </option>
            ))}
        </select>
      </label>
      <QueryState query={page} />
      <AssetPage
        offset={offset}
        count={page.error ? 0 : page.data?.length || 0}
        onPage={setOffset}
      />
    </div>
  );
}
export function EvaluationLaunch() {
  const api = useApi(),
    navigate = useNavigate(),
    [params] = useSearchParams(),
    [agent, setAgent] = useState(""),
    [target, setTarget] = useState(params.get("version") || ""),
    [dataset, setDataset] = useState(""),
    [suite, setSuite] = useState(""),
    [baseline, setBaseline] = useState(""),
    [context, setContext] = useState(params.get("context") || "");
  const version = useQuery({
    queryKey: ["launch-version", target],
    queryFn: () => api.version(target),
    enabled: !!target,
    retry: false,
  });
  const permissions = useQuery({
    queryKey: ["launch-permissions", version.data?.agent_id],
    queryFn: () => api.permissions(version.data!.agent_id),
    enabled: !!version.data && !version.error,
    retry: false,
  });
  const intent = useIntent<EvaluationSubmission, EvaluationRun>(
    (body, key) => api.submitEvaluation(body, key),
    (run) => navigate("/evaluate/runs/" + run.id),
  );
  const canRun = permissions.data?.permissions.some((p) =>
    ["evaluation.visible.run", "evaluation.certification.run"].includes(p),
  );
  function submit(e: FormEvent) {
    e.preventDefault();
    intent.submit({
      target_version_id: target,
      dataset_version_id: dataset,
      suite_version_id: suite,
      ...(baseline ? { baseline_run_id: baseline } : {}),
      ...(context ? { context_revision_id: context } : {}),
    });
  }
  return (
    <section className="card">
      <h2>Launch an offline evaluation</h2>
      <p>
        Select exact immutable inputs. Backend validation decides baseline and
        context compatibility.
      </p>
      <form onSubmit={submit}>
        <fieldset disabled={intent.pending || intent.uncertain}>
          <PagedSelect
            label="Agent"
            queryKey={["launch-agents"]}
            load={api.agentsPage}
            value={agent}
            onChange={(v) => {
              setAgent(v);
              setTarget("");
              setBaseline("");
              intent.clear();
            }}
            describe={(x) => x.name}
          />
          {agent && (
            <PagedSelect
              key={agent}
              label="Target version"
              queryKey={["launch-versions", agent]}
              load={(offset) => api.versionsPage(agent, offset)}
              value={target}
              onChange={(v) => {
                setTarget(v);
                setBaseline("");
                intent.clear();
              }}
              describe={(x) =>
                "Version " +
                x.number +
                " - " +
                x.state +
                (x.frozen ? " - frozen" : " - draft (cannot run)")
              }
            />
          )}
          <QueryState query={version} />
          {!version.error && version.data && (
            <p>
              Exact target: {version.data.id} - v{version.data.number} -{" "}
              {version.data.frozen
                ? "FROZEN"
                : "DRAFT: freeze before evaluating"}
            </p>
          )}
          <PagedSelect
            label="Dataset version"
            queryKey={["launch-datasets"]}
            load={(offset) => api.datasetVersions(offset)}
            value={dataset}
            onChange={(v) => {
              setDataset(v);
              intent.clear();
            }}
            describe={(x) =>
              x.dataset_name +
              " v" +
              x.number +
              " - " +
              x.purpose +
              " - " +
              x.visibility
            }
          />
          <PagedSelect
            label="Suite version"
            queryKey={["launch-suites"]}
            load={(offset) => api.suiteVersions(offset)}
            value={suite}
            onChange={(v) => {
              setSuite(v);
              intent.clear();
            }}
            describe={(x) =>
              x.suite_name + " v" + x.number + " - " + x.visibility
            }
          />
          {target && (
            <PagedSelect
              key={target}
              label="Optional baseline"
              queryKey={["launch-baselines", target]}
              load={(offset) => api.evaluationRuns(target, offset)}
              value={baseline}
              onChange={(v) => {
                setBaseline(v);
                intent.clear();
              }}
              describe={(x) => x.id.slice(0, 8) + " - " + x.state}
            />
          )}
          <label>
            Optional context revision
            <input
              value={context}
              onChange={(e) => {
                setContext(e.target.value);
                intent.clear();
              }}
              placeholder="Exact local context revision ID"
            />
          </label>
          <QueryState query={permissions} />
          <button
            disabled={
              !target ||
              !dataset ||
              !suite ||
              !version.data?.frozen ||
              !!version.error ||
              !!permissions.error ||
              !canRun
            }
          >
            Submit frozen evaluation
          </button>
        </fieldset>
      </form>
      {intent.pending && <p role="status">Submitting evaluation receipt...</p>}
      {!!intent.error && <ErrorNotice error={intent.error} />}
      {intent.uncertain && (
        <>
          <p role="status">
            Outcome uncertain. Retry the exact intent/key to recover the same
            run.
          </p>
          <button disabled={intent.pending} onClick={intent.retry}>
            Retry same evaluation intent
          </button>
          <button
            disabled={intent.pending}
            className="ghost"
            onClick={intent.clear}
          >
            Start a new intent (may duplicate work)
          </button>
        </>
      )}
    </section>
  );
}
export function EvaluationRunDetail() {
  const { runId } = useParams();
  return <RunDetail key={runId} />;
}
function RunDetail() {
  const api = useApi(),
    cache = useQueryClient(),
    { runId } = useParams(),
    permissions = useWorkspacePermissions(),
    [offset, setOffset] = useState(0),
    [ao, setAo] = useState(0),
    [error, setError] = useState<unknown>(),
    [cancelling, setCancelling] = useState(false);
  const run = useQuery({
    queryKey: ["evaluation-workspace", "run", runId],
    queryFn: () => api.evaluationRun(runId!),
    retry: false,
    refetchInterval: (q) =>
      !q.state.error && q.state.data && activeEvaluation.has(q.state.data.state)
        ? 2000
        : false,
  });
  const current = run.error ? undefined : run.data,
    restricted = current?.certification_summary === "RESTRICTED";
  const canDetail =
    !!current &&
    !restricted &&
    permissions.includes(
      current.classification === "HIDDEN"
        ? "evaluation.hidden.detail.read"
        : "evaluation.visible.detail.read",
    );
  const cases = useQuery({
    queryKey: ["evaluation-workspace", "cases", runId, offset],
    queryFn: () => api.evaluationCases(runId!, offset),
    enabled: canDetail,
    retry: false,
    refetchInterval: (q) =>
      canDetail &&
      !q.state.error &&
      current &&
      activeEvaluation.has(current.state)
        ? 2000
        : false,
  });
  const artifacts = useQuery({
    queryKey: ["evaluation-workspace", "artifacts", runId, ao],
    queryFn: () => api.evaluationArtifacts(runId!, ao),
    enabled: canDetail,
    retry: false,
    refetchInterval: (q) =>
      canDetail &&
      !q.state.error &&
      current &&
      activeEvaluation.has(current.state)
        ? 2000
        : false,
  });
  useEffect(() => {
    if (current && !activeEvaluation.has(current.state)) {
      void cache.invalidateQueries({
        queryKey: ["evaluation-workspace", "cases", runId],
      });
      void cache.invalidateQueries({
        queryKey: ["evaluation-workspace", "artifacts", runId],
      });
    }
  }, [current?.state, runId, cache]);
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  async function cancel() {
    setCancelling(true);
    setError(undefined);
    try {
      await api.cancelEvaluation(runId!);
      if (alive.current) await run.refetch();
    } catch (e) {
      if (alive.current) setError(e);
    } finally {
      if (alive.current) setCancelling(false);
    }
  }
  if (run.error) return <ErrorNotice error={run.error} />;
  if (!current) return <Loading />;
  return (
    <section className="card">
      <h2>Evaluation {current.id.slice(0, 8)}</h2>
      <EvaluationSummary run={current} />
      <p className="muted">
        Last observed: {new Date(run.dataUpdatedAt).toLocaleString()}. Only
        active runs refresh every two seconds.
      </p>
      {!!error && <ErrorNotice error={error} />}
      {activeEvaluation.has(current.state) &&
        permissions.includes("evaluation.run.cancel") && (
          <button
            disabled={cancelling || current.state === "CANCELLING"}
            onClick={() => void cancel()}
          >
            Request cancellation
          </button>
        )}
      <p>
        Cancellation is a request before terminalization. Completed evidence
        persists. Closing this browser does not cancel work.
      </p>
      {canDetail && (
        <>
          <h3>Case results</h3>
          <QueryState query={cases} />
          {!cases.error && (
            <>
              {cases.data?.map((item) => (
                <details key={item.id}>
                  <summary>
                    {item.case_key} - {item.state} {item.error_category}
                  </summary>
                  <dl>
                    <dt>Input</dt>
                    <dd>
                      <pre>{JSON.stringify(item.input, null, 2)}</pre>
                    </dd>
                    <dt>Reference</dt>
                    <dd>
                      <pre>{JSON.stringify(item.reference, null, 2)}</pre>
                    </dd>
                    <dt>Output</dt>
                    <dd>
                      <pre>{JSON.stringify(item.output, null, 2)}</pre>
                    </dd>
                  </dl>
                  {item.error_category && (
                    <p role="status">
                      Operational failure: {item.error_category} -{" "}
                      {item.error_message}. This is not a quality score.
                    </p>
                  )}
                  <h4>Metrics</h4>
                  <ul>
                    {item.results.map((x) => (
                      <li key={x.id}>
                        {x.metric_key}: {x.score} -{" "}
                        {x.passed ? "passed" : "failed"}{" "}
                        <pre>{JSON.stringify(x.details, null, 2)}</pre>
                      </li>
                    ))}
                  </ul>
                  <h4>Attempts</h4>
                  <ol>
                    {item.attempts.map((x) => (
                      <li key={x.id}>
                        Attempt {x.number} - {x.phase} - {x.state} -{" "}
                        {x.failure_category || "no failure reported"} -{" "}
                        {x.retryable ? "retryable" : "not retryable"}
                      </li>
                    ))}
                  </ol>
                </details>
              ))}
              <AssetPage
                offset={offset}
                count={cases.data?.length || 0}
                onPage={setOffset}
              />
            </>
          )}
          <h3>Artifacts</h3>
          <QueryState query={artifacts} />
          {!artifacts.error && (
            <>
              {artifacts.data?.map((item) => (
                <Artifact key={item.id} item={item} />
              ))}
              <AssetPage
                offset={ao}
                count={artifacts.data?.length || 0}
                onPage={setAo}
              />
            </>
          )}
        </>
      )}
      {!canDetail && (
        <p>Case and artifact inspection is not available to this identity.</p>
      )}
    </section>
  );
}
export function EvaluationSummary({ run }: { run: EvaluationRun }) {
  return (
    <>
      <div className="row">
        <Badge>{run.state}</Badge>
        <Badge>{run.classification}</Badge>
        <Badge>LOCAL_SIMULATED</Badge>
      </div>
      <p>
        Target:{" "}
        <Link to={"/versions/" + run.target_version_id}>
          {run.target_version_id}
        </Link>
      </p>
      {run.certification_summary === "RESTRICTED" ? (
        <p>
          Restricted certification summary. Counts, assets, metrics and hidden
          evidence are not disclosed.
        </p>
      ) : (
        <>
          <p>
            Dataset: {run.dataset_version_id}; suite: {run.suite_version_id};
            context: {run.context_revision_id || "offline / no binding context"}
          </p>
          <p>Snapshot: {run.snapshot_hash || "not reported"}</p>
          <p>
            Reported cases: {run.total_cases ?? "not reported"}; materialized:{" "}
            {run.materialized_cases ?? "not reported"}; completed:{" "}
            {run.completed_cases ?? "not reported"}; failed:{" "}
            {run.failed_cases ?? "not reported"}
          </p>
          <p>
            Cancellation requested: {run.cancellation_requested ? "yes" : "no"}
          </p>
          <p>
            Evidence eligibility: {run.evidence_eligibility || "not reported"}.
            Quality observations published:{" "}
            {run.quality_observations_published === undefined
              ? "not reported"
              : run.quality_observations_published
                ? "yes"
                : "no"}
            . Promotion requires a current policy assessment.
          </p>
          <div className="metrics-row">
            {run.metrics.map((x) => (
              <div key={x.id}>
                <span>{x.metric_key}</span>
                <strong>
                  {x.value} {x.unit || ""}
                </strong>
                <small>
                  n={x.sample_count} - {x.aggregation}
                </small>
              </div>
            ))}
          </div>
          {run.comparison?.map((x) => (
            <p key={x.metric_key}>
              Baseline delta {x.metric_key}: {x.delta} {x.unit || ""} (candidate{" "}
              {x.candidate}, baseline {x.baseline})
            </p>
          ))}
        </>
      )}
    </>
  );
}
function Artifact({ item }: { item: EvaluationArtifact }) {
  const api = useApi(),
    [text, setText] = useState(""),
    [error, setError] = useState<unknown>(),
    [pending, setPending] = useState(false),
    alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  async function load(download: boolean) {
    setPending(true);
    setError(undefined);
    setText("");
    try {
      const blob = await api.downloadEvaluationArtifact(item.id);
      if (!alive.current) return;
      if (download) {
        const url = URL.createObjectURL(
            new Blob([blob], { type: "application/octet-stream" }),
          ),
          a = document.createElement("a");
        a.href = url;
        a.download = "evaluation-artifact-" + item.id;
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      } else {
        const value =
          blob.size <= 1000000
            ? await blob.text()
            : "Artifact exceeds the 1 MB inspection limit; download to inspect.";
        if (alive.current) setText(value);
      }
    } catch (e) {
      if (alive.current) setError(e);
    } finally {
      if (alive.current) setPending(false);
    }
  }
  return (
    <article>
      <p>
        {item.kind} - {item.media_type} - {item.size_bytes} bytes
      </p>
      <small>SHA-256 {item.content_hash}</small>
      <div className="actions">
        <button disabled={pending} onClick={() => void load(false)}>
          Inspect artifact
        </button>
        <button
          disabled={pending}
          className="ghost"
          onClick={() => void load(true)}
        >
          Download artifact
        </button>
      </div>
      {!!error && <ErrorNotice error={error} />}
      {text && <pre>{text}</pre>}
    </article>
  );
}
