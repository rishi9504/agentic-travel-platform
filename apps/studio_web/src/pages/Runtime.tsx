import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useApi } from "../api/ApiContext";
import type { RuntimeInput, RuntimeOutput } from "../api/runtime";
import { runtimeNodes } from "../api/runtime";
import { Badge, ErrorNotice, Loading } from "../components/Status";
import { Pager, FieldError } from "../components/Workspace";
import { useIntent } from "../components/useIntent";
export function Runtime() {
  const api = useApi(),
    cache = useQueryClient(),
    navigate = useNavigate(),
    { requestId } = useParams(),
    [offset, setOffset] = useState(0);
  const history = useQuery({
    queryKey: ["runtime", "history", offset],
    queryFn: () => api.runtimeHistory(offset),
    retry: false,
  });
  const detail = useQuery({
    queryKey: ["runtime", "detail", requestId],
    queryFn: () => api.runtimeDetail(requestId!),
    enabled: !!requestId,
    retry: false,
    refetchInterval: (q) =>
      !q.state.error && q.state.data?.status === "RUNNING" ? 2000 : false,
  });
  return (
    <div className="runtime-layout">
      <section className="card">
        <h2>My requests</h2>
        {history.isLoading && <Loading />}
        {history.error && <ErrorNotice error={history.error} />}
        <button onClick={() => navigate("/run")}>New query</button>
        <ul>
          {(history.error ? undefined : history.data)?.items.map((x) => (
            <li key={x.id}>
              <Link to={"/run/" + x.id}>
                {x.id.slice(0, 8)} - {x.status}
              </Link>
              <small>
                {x.environment} - {new Date(x.created_at).toLocaleString()}
              </small>
            </li>
          ))}
        </ul>
        {history.data && (
          <Pager
            offset={offset}
            count={history.data.items.length}
            next={history.data.next_offset}
            onPage={setOffset}
          />
        )}
        <p className="muted">
          Only currently authorized requests owned by you. No query text is
          stored in history.
        </p>
      </section>
      <section className="card">
        {requestId ? (
          <>
            {detail.isLoading && <Loading />}
            {detail.error ? (
              <ErrorNotice error={detail.error} />
            ) : (
              detail.data && (
                <>
                  <RuntimeResult result={detail.data} />
                  <p>
                    {detail.data.environment} -{" "}
                    {new Date(detail.data.created_at).toLocaleString()}
                  </p>
                  {detail.data.parent_id && (
                    <Link to={"/run/" + detail.data.parent_id}>
                      Parent request
                    </Link>
                  )}
                  {detail.data.child_ids.map((id) => (
                    <p key={id}>
                      <Link to={"/run/" + id}>
                        Clarification {id.slice(0, 8)}
                      </Link>
                    </p>
                  ))}
                  {detail.data.status === "NEEDS_CLARIFICATION" && (
                    <RuntimeComposer
                      key={requestId}
                      parent={requestId}
                      initialEnvironment={detail.data.environment}
                      missingEntities={detail.data.missing_entities}
                      onDone={(id) => {
                        void cache.invalidateQueries({ queryKey: ["runtime"] });
                        navigate("/run/" + id);
                      }}
                    />
                  )}
                  <h3>Recorded stage events</h3>
                  <p className="muted">
                    Events are recorded after execution. Repeated stages remain
                    separate events. Absent stages are not observed.
                  </p>
                  <ol>
                    {detail.data.trace.map((e) => (
                      <li key={e.id}>
                        <strong>
                          {runtimeNodes.find((n) => n[0] === e.node)?.[1] ||
                            e.node}
                        </strong>{" "}
                        - {e.status} - {e.elapsed_ms} ms{" "}
                        <time>
                          {new Date(e.created_at).toLocaleTimeString()}
                        </time>
                        {e.code && <code>{e.code}</code>}
                      </li>
                    ))}
                  </ol>
                  <details>
                    <summary>Stage reference</summary>
                    <ol>
                      {runtimeNodes.map(([node, label]) => (
                        <li key={node}>
                          {label}:{" "}
                          {detail.data.trace.some((e) => e.node === node)
                            ? "observed"
                            : "not observed"}
                        </li>
                      ))}
                    </ol>
                  </details>
                </>
              )
            )}
          </>
        ) : (
          <RuntimeComposer
            onDone={(id) => {
              void cache.invalidateQueries({ queryKey: ["runtime"] });
              navigate("/run/" + id);
            }}
          />
        )}
      </section>
    </div>
  );
}
export function RuntimeResult({ result }: { result: RuntimeOutput }) {
  return (
    <>
      <h2>Runtime result</h2>
      <div className="row">
        <Badge>{result.status}</Badge>
        <Badge>{result.mode || "No mode reported"}</Badge>
        <Badge>{result.assurance}</Badge>
      </div>
      <p className="runtime-answer">{result.answer}</p>
      {result.missing_entities.length > 0 && (
        <p>Missing entities: {result.missing_entities.join(", ")}</p>
      )}
      <p>
        Reported calls: {result.calls}; execution calls:{" "}
        {result.execution_calls}; tokens: {result.usage_tokens}; replans:{" "}
        {result.replans}
      </p>
      {result.errors.map((e, i) => (
        <p key={i} role="status">
          {e.stage}: <code>{e.code}</code>
        </p>
      ))}
      <h3>Evidence</h3>
      {!result.evidence.length && <p>No evidence reported.</p>}
      {result.evidence.map((e, i) => (
        <article key={i}>
          <p>{e.summary}</p>
          <Badge>{e.satisfied ? "Satisfied" : "Unsatisfied"}</Badge>
          {e.detour_minutes != null && (
            <span> {e.detour_minutes} minutes detour</span>
          )}
        </article>
      ))}
      <details>
        <summary>Release provenance</summary>
        {result.provenance.map((p, i) => (
          <dl key={i}>
            {Object.entries(p).map(([k, v]) => (
              <div key={k}>
                <dt>{k}</dt>
                <dd>{v}</dd>
              </div>
            ))}
          </dl>
        ))}
      </details>
    </>
  );
}
export function RuntimeComposer({
  parent,
  onDone,
  initialEnvironment = "PROD",
  missingEntities = [],
}: {
  parent?: string;
  onDone: (id: string) => void;
  initialEnvironment?: RuntimeInput["environment"];
  missingEntities?: string[];
}) {
  const api = useApi(),
    [validation, setValidation] = useState(""),
    [query, setQuery] = useState(""),
    [environment, setEnvironment] = useState(initialEnvironment),
    [entities, setEntities] = useState("{}"),
    [advanced, setAdvanced] = useState(false),
    [rows, setRows] = useState(() =>
      (missingEntities.length ? missingEntities : ["route"]).map((name) => ({
        name,
        value: "",
      })),
    );
  const intent = useIntent<
    RuntimeInput,
    { httpStatus: number; result: RuntimeOutput }
  >(
    (body, key) => api.submitRuntime(body, key, parent),
    ({ result }) => onDone(result.id),
  );
  function parseEntities() {
    const value: unknown = JSON.parse(entities);
    if (
      !value ||
      Array.isArray(value) ||
      typeof value !== "object" ||
      Object.values(value).some((v) => typeof v !== "string")
    )
      throw Error("Entities must be an object of text values.");
    if (Object.keys(value).length > 20)
      throw Error("At most 20 entities are supported.");
    return value as Record<string, string>;
  }
  function guidedEntities() {
    const entries: [string, string][] = rows
      .filter((row) => row.value.trim())
      .map((row) => [row.name.trim(), row.value]);
    if (entries.some(([name]) => !name))
      throw Error("Each supplied entity value needs a name.");
    if (new Set(entries.map(([name]) => name)).size !== entries.length)
      throw Error("Entity names must be unique.");
    return Object.fromEntries(entries);
  }
  function toggleAdvanced() {
    try {
      if (advanced)
        setRows(
          Object.entries(parseEntities()).map(([name, value]) => ({
            name,
            value,
          })),
        );
      else setEntities(JSON.stringify(guidedEntities(), null, 2));
      setAdvanced(!advanced);
      setValidation("");
      intent.clear();
    } catch (e) {
      setValidation(e instanceof Error ? e.message : "Invalid entities");
    }
  }
  function submit(e: FormEvent) {
    e.preventDefault();
    try {
      const parsed = advanced ? parseEntities() : guidedEntities();
      setValidation("");
      intent.submit({ query, environment, entities: parsed });
    } catch (e) {
      setValidation(e instanceof Error ? e.message : "Invalid entities");
    }
  }
  return (
    <>
      <h2>{parent ? "Submit complete clarification" : "Run a request"}</h2>
      <p>
        LOCAL_SIMULATED adapters. Browser navigation or logout does not cancel
        runtime execution.
      </p>
      {parent && (
        <p>
          Re-enter the original query and complete entities. This creates a
          linked child request with a new receipt; it does not resume a
          conversation.
        </p>
      )}
      <form onSubmit={submit}>
        <fieldset disabled={intent.pending || intent.uncertain}>
          <label>
            Query
            <textarea
              required
              maxLength={4000}
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                intent.clear();
              }}
            />
          </label>
          <label>
            Environment
            <select
              aria-label="Environment"
              value={environment}
              onChange={(e) => {
                setEnvironment(e.target.value as RuntimeInput["environment"]);
                intent.clear();
              }}
            >
              {["PROD", "DEV", "UAT", "STAGING"].map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </label>
          <h3>Entities</h3>
          <p>Supply the requested values. Empty optional values are omitted.</p>
          {advanced ? (
            <label>
              Entities (JSON text values)
              <textarea
                value={entities}
                onChange={(e) => {
                  setEntities(e.target.value);
                  intent.clear();
                }}
              />
            </label>
          ) : (
            <>
              {rows.map((row, index) => (
                <div className="entity-fields" key={index}>
                  <label>
                    Entity name {index + 1}
                    <input
                      autoFocus={index >= (missingEntities.length || 1)}
                      maxLength={100}
                      value={row.name}
                      onChange={(e) => {
                        setRows(
                          rows.map((x, i) =>
                            i === index ? { ...x, name: e.target.value } : x,
                          ),
                        );
                        intent.clear();
                      }}
                    />
                  </label>
                  <label>
                    Entity {row.name || "value " + (index + 1)}
                    <input
                      maxLength={1000}
                      value={row.value}
                      onChange={(e) => {
                        setRows(
                          rows.map((x, i) =>
                            i === index ? { ...x, value: e.target.value } : x,
                          ),
                        );
                        intent.clear();
                      }}
                    />
                  </label>
                </div>
              ))}
              <button
                type="button"
                className="ghost"
                disabled={rows.length >= 20}
                onClick={() => {
                  setRows([...rows, { name: "", value: "" }]);
                  intent.clear();
                }}
              >
                Add entity
              </button>
            </>
          )}
          <button type="button" className="ghost" onClick={toggleAdvanced}>
            {advanced
              ? "Use guided entity fields"
              : "Use advanced entities JSON"}
          </button>
          <FieldError>{validation}</FieldError>
          <button disabled={!query.trim()}>Submit request</button>
        </fieldset>
      </form>
      {intent.pending && (
        <p role="status">
          Submitting/processing. A request ID is not available yet.
        </p>
      )}
      {intent.error && <ErrorNotice error={intent.error} />}
      {intent.uncertain && (
        <div role="status">
          <p>
            Outcome uncertain. Recover the exact in-memory body and key before
            starting another intent.
          </p>
          <button disabled={intent.pending} onClick={intent.retry}>
            Retry same intent
          </button>
          <button
            disabled={intent.pending}
            className="ghost"
            onClick={intent.clear}
          >
            Start a new intent (may duplicate work)
          </button>
        </div>
      )}
    </>
  );
}
