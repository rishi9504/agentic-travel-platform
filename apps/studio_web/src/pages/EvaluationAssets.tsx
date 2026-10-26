import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError } from "../api/client";
import { useApi } from "../api/ApiContext";
import type { DatasetVersion } from "../api/types";
import type { EvaluatorVersion } from "../api/evaluation";
import { useWorkspacePermissions } from "../components/WorkspaceAccess";
import { useAssetAction, AssetActionState } from "../components/AssetActions";
import { Badge, ErrorNotice, Loading } from "../components/Status";
import { Pager } from "../components/Workspace";
const text = (d: FormData, key: string) => String(d.get(key) || "");
function object(value: string) {
  try {
    const parsed: unknown = JSON.parse(value || "{}");
    if (!parsed || Array.isArray(parsed) || typeof parsed !== "object")
      throw new Error();
    return parsed as Record<string, unknown>;
  } catch {
    throw new ApiError(422, "Enter a valid JSON object.");
  }
}
export function AssetPage({
  offset,
  count,
  onPage,
}: {
  offset: number;
  count: number;
  onPage: (n: number) => void;
}) {
  return (
    <Pager
      offset={offset}
      count={count}
      next={count === 20 ? offset + 20 : null}
      onPage={onPage}
    />
  );
}
export function QueryState({
  query,
}: {
  query: { isLoading: boolean; error: unknown };
}) {
  return (
    <>
      {query.isLoading && <Loading />}
      {query.error && <ErrorNotice error={query.error} />}
    </>
  );
}
function NamedForm({
  label,
  disabled,
  onSave,
}: {
  label: string;
  disabled: boolean;
  onSave: (name: string, description: string) => void;
}) {
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        const d = new FormData(e.currentTarget);
        onSave(text(d, "name"), text(d, "description"));
      }}
    >
      <fieldset disabled={disabled}>
        <label>
          {label} name
          <input name="name" required maxLength={200} />
        </label>
        <label>
          Description
          <input name="description" />
        </label>
        <button>Create {label.toLowerCase()}</button>
      </fieldset>
    </form>
  );
}
export function EvaluationDatasets() {
  const api = useApi(),
    cache = useQueryClient(),
    permissions = useWorkspacePermissions(),
    [offset, setOffset] = useState(0),
    [selected, setSelected] = useState(""),
    [version, setVersion] = useState<DatasetVersion | null>(null),
    [vo, setVo] = useState(0),
    [co, setCo] = useState(0);
  const action = useAssetAction(() => {
    void cache.invalidateQueries({ queryKey: ["assets"] });
  });
  const datasets = useQuery({
    queryKey: ["assets", "datasets", offset],
    queryFn: () => api.datasets(offset),
    retry: false,
  });
  const versions = useQuery({
    queryKey: ["assets", "dataset-versions", selected, vo],
    queryFn: () => api.datasetVersions(vo, "ALL", selected),
    enabled: !!selected,
    retry: false,
  });
  const cases = useQuery({
    queryKey: ["assets", "dataset-cases", version?.id, co],
    queryFn: () => api.datasetCases(version!.id, co),
    enabled: !!version,
    retry: false,
  });
  const dataset = (datasets.error ? undefined : datasets.data)?.find(
      (x) => x.id === selected,
    ),
    canManage = permissions.includes(
      dataset?.visibility === "HIDDEN"
        ? "evaluation.assets.hidden.manage"
        : "evaluation.assets.visible.manage",
    );
  function create(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const d = new FormData(e.currentTarget);
    void action.run(
      () =>
        api.createDataset({
          name: text(d, "name"),
          description: text(d, "description"),
          purpose: text(d, "purpose"),
          visibility: text(d, "visibility") as "VISIBLE" | "HIDDEN",
        }),
      (x) => {
        setSelected(x.id);
        setVersion(null);
        setVo(0);
      },
    );
  }
  function add(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const d = new FormData(e.currentTarget);
    void action.run(async () =>
      api.addDatasetCase(version!.id, {
        case_key: text(d, "key"),
        input: object(text(d, "input")),
        reference: text(d, "reference").trim()
          ? object(text(d, "reference"))
          : null,
        metadata: object(text(d, "metadata")),
      }),
    );
  }
  return (
    <section className="card">
      <h2>Datasets and cases</h2>
      <AssetActionState action={action} />
      <QueryState query={datasets} />
      {permissions.includes("evaluation.assets.visible.manage") && (
        <details>
          <summary>Create dataset</summary>
          <form onSubmit={create}>
            <fieldset disabled={action.disabled}>
              <label>
                Dataset name
                <input name="name" required maxLength={200} />
              </label>
              <label>
                Description
                <input name="description" />
              </label>
              <label>
                Purpose
                <select aria-label="Purpose" name="purpose">
                  {[
                    "DEVELOPMENT",
                    "REGRESSION",
                    ...(permissions.includes("evaluation.assets.hidden.manage")
                      ? ["HOLDOUT", "CERTIFICATION"]
                      : []),
                  ].map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              </label>
              <label>
                Visibility
                <select aria-label="Visibility" name="visibility">
                  <option>VISIBLE</option>
                  {permissions.includes("evaluation.assets.hidden.manage") && (
                    <option>HIDDEN</option>
                  )}
                </select>
              </label>
              <p>Holdout/certification require HIDDEN visibility.</p>
              <button>Create dataset</button>
            </fieldset>
          </form>
        </details>
      )}
      <ul>
        {(datasets.error ? undefined : datasets.data)?.map((x) => (
          <li key={x.id}>
            <button
              className="ghost"
              onClick={() => {
                setSelected(x.id);
                setVersion(null);
                setVo(0);
              }}
            >
              {x.name}
            </button>{" "}
            <Badge>{x.purpose}</Badge> <Badge>{x.visibility}</Badge>
            <p>{x.description}</p>
          </li>
        ))}
      </ul>
      <AssetPage
        offset={offset}
        count={(datasets.error ? undefined : datasets.data)?.length || 0}
        onPage={setOffset}
      />
      {selected && (
        <>
          <h3>Dataset versions</h3>
          <p>
            {dataset?.name || selected}. Drafts accept appended cases;
            corrections require a new version after publication.
          </p>
          {canManage && (
            <button
              disabled={action.disabled}
              onClick={() =>
                void action.run(
                  () => api.createDatasetVersion(selected),
                  (x) => {
                    setVersion(x);
                    setCo(0);
                  },
                )
              }
            >
              Create draft version
            </button>
          )}
          <QueryState query={versions} />
          <ul>
            {(versions.error ? undefined : versions.data)?.map((x) => (
              <li key={x.id}>
                <button
                  className="ghost"
                  onClick={() => {
                    setVersion(x);
                    setCo(0);
                  }}
                >
                  Version {x.number}
                </button>{" "}
                <Badge>{x.status}</Badge> {x.case_count} cases
              </li>
            ))}
          </ul>
          <AssetPage
            offset={vo}
            count={(versions.error ? undefined : versions.data)?.length || 0}
            onPage={setVo}
          />
        </>
      )}
      {version && (
        <>
          <h3>Cases - version {version.number}</h3>
          <Badge>{version.status}</Badge>
          <QueryState query={cases} />
          {canManage && version.status === "DRAFT" && (
            <>
              <form onSubmit={add}>
                <fieldset disabled={action.disabled}>
                  <label>
                    Case key
                    <input name="key" required maxLength={200} />
                  </label>
                  <label>
                    Input object (JSON)
                    <textarea
                      name="input"
                      defaultValue={'{"fixture_output":{"answer":"Paris"}}'}
                      required
                    />
                  </label>
                  <label>
                    Reference object (JSON, optional)
                    <textarea
                      name="reference"
                      defaultValue={'{"expected":{"answer":"Paris"}}'}
                    />
                  </label>
                  <label>
                    Metadata object (JSON)
                    <textarea name="metadata" defaultValue="{}" />
                  </label>
                  <button>Add case</button>
                </fieldset>
              </form>
              <button
                disabled={action.disabled}
                onClick={() =>
                  void action.run(
                    () => api.publishDataset(version.id),
                    setVersion,
                  )
                }
              >
                Publish immutable version
              </button>
            </>
          )}
          <ol>
            {(cases.error ? undefined : cases.data)?.map((x) => (
              <li key={x.id}>
                <strong>{x.case_key}</strong>
                <dl>
                  <dt>Input</dt>
                  <dd>
                    <pre>{JSON.stringify(x.input, null, 2)}</pre>
                  </dd>
                  <dt>Reference</dt>
                  <dd>
                    <pre>{JSON.stringify(x.reference, null, 2)}</pre>
                  </dd>
                </dl>
              </li>
            ))}
          </ol>
          <AssetPage
            offset={co}
            count={(cases.error ? undefined : cases.data)?.length || 0}
            onPage={setCo}
          />
        </>
      )}
    </section>
  );
}
export function EvaluationEvaluators() {
  const api = useApi(),
    cache = useQueryClient(),
    permissions = useWorkspacePermissions(),
    [offset, setOffset] = useState(0),
    [selected, setSelected] = useState(""),
    [vo, setVo] = useState(0),
    [detail, setDetail] = useState<EvaluatorVersion | null>(null),
    [plugin, setPlugin] = useState("deterministic.exact_output.v1");
  const action = useAssetAction(() => {
    void cache.invalidateQueries({ queryKey: ["assets"] });
  });
  const definitions = useQuery({
    queryKey: ["assets", "evaluators", offset],
    queryFn: () => api.evaluators(offset),
    retry: false,
  });
  const versions = useQuery({
    queryKey: ["assets", "evaluator-versions", selected, vo],
    queryFn: () => api.evaluatorVersions(vo, selected),
    enabled: !!selected,
    retry: false,
  });
  const plugins = useQuery({
    queryKey: ["assets", "plugins"],
    queryFn: api.evaluatorPlugins,
    retry: false,
  });
  const spec = (plugins.error ? undefined : plugins.data)?.find(
      (x) => x.key === plugin,
    ),
    canManage = permissions.includes("evaluation.assets.visible.manage");
  function createVersion(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const d = new FormData(e.currentTarget);
    if (!spec) return;
    const configuration: Record<string, unknown> = {};
    for (const [key, field] of Object.entries(
      spec.configuration_schema.properties,
    )) {
      if (
        !["string", "array", "integer", "number", "boolean"].includes(
          field.type || "",
        )
      )
        continue;
      const value = text(d, key);
      configuration[key] =
        field.type === "array"
          ? value
              .split(",")
              .map((x) => x.trim())
              .filter(Boolean)
          : field.type === "boolean"
            ? d.get(key) === "on"
            : ["integer", "number"].includes(field.type || "")
              ? Number(value)
              : value;
    }
    void action.run(
      () =>
        api.createEvaluatorVersion(selected, {
          metric_key: text(d, "metric"),
          family: spec.family,
          adapter_key: spec.key,
          configuration,
          requires_reference: spec.requires_reference,
          visibility: text(d, "visibility") as "VISIBLE" | "HIDDEN",
          severity: text(d, "severity"),
        }),
      setDetail,
    );
  }
  return (
    <section className="card">
      <h2>Evaluators</h2>
      <AssetActionState action={action} />
      <QueryState query={definitions} />
      {canManage && (
        <details>
          <summary>Create evaluator</summary>
          <NamedForm
            label="Evaluator"
            disabled={action.disabled}
            onSave={(name, description) =>
              void action.run(
                () => api.createEvaluator({ name, description }),
                (x) => {
                  setSelected(x.id);
                  setDetail(null);
                  setVo(0);
                },
              )
            }
          />
        </details>
      )}
      <ul>
        {(definitions.error ? undefined : definitions.data)?.map((x) => (
          <li key={x.id}>
            <button
              className="ghost"
              onClick={() => {
                setSelected(x.id);
                setVo(0);
                setDetail(null);
              }}
            >
              {x.name}
            </button>
            <p>{x.description}</p>
          </li>
        ))}
      </ul>
      <AssetPage
        offset={offset}
        count={(definitions.error ? undefined : definitions.data)?.length || 0}
        onPage={setOffset}
      />
      {selected && (
        <>
          <h3>
            Evaluator versions -{" "}
            {(definitions.error ? undefined : definitions.data)?.find(
              (x) => x.id === selected,
            )?.name || selected}
          </h3>
          <QueryState query={versions} />
          <ul>
            {(versions.error ? undefined : versions.data)?.map((x) => (
              <li key={x.id}>
                <button className="ghost" onClick={() => setDetail(x)}>
                  Version {x.number} - {x.metric_key}
                </button>{" "}
                <Badge>{x.visibility}</Badge>
              </li>
            ))}
          </ul>
          <AssetPage
            offset={vo}
            count={(versions.error ? undefined : versions.data)?.length || 0}
            onPage={setVo}
          />
          {canManage && (
            <form onSubmit={createVersion}>
              <fieldset disabled={action.disabled}>
                <h3>Publish a new immutable evaluator version</h3>
                <QueryState query={plugins} />
                <label>
                  Trusted plugin
                  <select
                    aria-label="Trusted plugin"
                    value={plugin}
                    onChange={(e) => setPlugin(e.target.value)}
                  >
                    {(plugins.error ? undefined : plugins.data)?.map((x) => (
                      <option key={x.key}>{x.key}</option>
                    ))}
                  </select>
                </label>
                <p>
                  {spec?.family} - {spec?.assurance}. Executable imports are not
                  accepted.
                </p>
                <label>
                  Metric key
                  <input
                    name="metric"
                    required
                    pattern="[a-z][a-z0-9_.-]{0,99}"
                    defaultValue="task_success"
                  />
                </label>
                <div key={plugin}>
                  {spec &&
                    Object.entries(spec.configuration_schema.properties)
                      .filter(([, f]) =>
                        [
                          "string",
                          "array",
                          "integer",
                          "number",
                          "boolean",
                        ].includes(f.type || ""),
                      )
                      .map(([key, field]) => (
                        <label key={key}>
                          {field.title || key}
                          {field.type === "boolean" ? (
                            <input
                              type="checkbox"
                              name={key}
                              defaultChecked={field.default === true}
                            />
                          ) : (
                            <input
                              name={key}
                              type={
                                ["integer", "number"].includes(field.type || "")
                                  ? "number"
                                  : "text"
                              }
                              min={field.minimum}
                              max={field.maximum}
                              defaultValue={
                                Array.isArray(field.default)
                                  ? field.default.join(",")
                                  : String(field.default ?? "")
                              }
                              placeholder={
                                field.type === "array"
                                  ? "Comma-separated values"
                                  : undefined
                              }
                            />
                          )}
                        </label>
                      ))}
                </div>
                <label>
                  Visibility
                  <select aria-label="Visibility" name="visibility">
                    <option>VISIBLE</option>
                    {permissions.includes(
                      "evaluation.assets.hidden.manage",
                    ) && <option>HIDDEN</option>}
                  </select>
                </label>
                <label>
                  Severity
                  <select aria-label="Severity" name="severity">
                    <option>WARNING</option>
                    <option>INFO</option>
                    <option>CRITICAL</option>
                  </select>
                </label>
                <button disabled={!spec}>Publish evaluator version</button>
              </fieldset>
            </form>
          )}
        </>
      )}
      {!versions.error && detail && (
        <details open>
          <summary>Immutable evaluator detail - v{detail.number}</summary>
          <dl>
            {Object.entries(detail).map(([key, value]) => (
              <div key={key}>
                <dt>{key}</dt>
                <dd>
                  {typeof value === "object"
                    ? JSON.stringify(value)
                    : String(value)}
                </dd>
              </div>
            ))}
          </dl>
        </details>
      )}
    </section>
  );
}
export function EvaluationSuites() {
  const api = useApi(),
    cache = useQueryClient(),
    permissions = useWorkspacePermissions(),
    [offset, setOffset] = useState(0),
    [selected, setSelected] = useState(""),
    [vo, setVo] = useState(0),
    [eo, setEo] = useState(0),
    [picked, setPicked] = useState<string[]>([]);
  const action = useAssetAction(() => {
      void cache.invalidateQueries({ queryKey: ["assets"] });
    }),
    canManage = permissions.includes("evaluation.assets.visible.manage");
  const definitions = useQuery({
    queryKey: ["assets", "suites", offset],
    queryFn: () => api.suites(offset),
    retry: false,
  });
  const versions = useQuery({
    queryKey: ["assets", "suite-versions", selected, vo],
    queryFn: () => api.suiteVersions(vo, selected),
    enabled: !!selected,
    retry: false,
  });
  const evaluators = useQuery({
    queryKey: ["assets", "evaluator-options", eo],
    queryFn: () => api.evaluatorVersions(eo),
    enabled: !!selected && canManage,
    retry: false,
  });
  return (
    <section className="card">
      <h2>Evaluation suites</h2>
      <AssetActionState action={action} />
      <QueryState query={definitions} />
      {canManage && (
        <details>
          <summary>Create suite</summary>
          <NamedForm
            label="Suite"
            disabled={action.disabled}
            onSave={(name, description) =>
              void action.run(
                () => api.createSuite({ name, description }),
                (x) => {
                  setSelected(x.id);
                  setPicked([]);
                  setVo(0);
                },
              )
            }
          />
        </details>
      )}
      <ul>
        {(definitions.error ? undefined : definitions.data)?.map((x) => (
          <li key={x.id}>
            <button
              className="ghost"
              onClick={() => {
                setSelected(x.id);
                setVo(0);
                setPicked([]);
              }}
            >
              {x.name}
            </button>
            <p>{x.description}</p>
          </li>
        ))}
      </ul>
      <AssetPage
        offset={offset}
        count={(definitions.error ? undefined : definitions.data)?.length || 0}
        onPage={setOffset}
      />
      {selected && (
        <>
          <h3>Suite versions</h3>
          <QueryState query={versions} />
          {(versions.error ? undefined : versions.data)?.map((x) => (
            <details key={x.id}>
              <summary>
                Version {x.number} - {x.visibility}
              </summary>
              <p>{x.id}</p>
              <p>Immutable hash: {x.content_hash}</p>
              <p>Aggregation: mean; missing values excluded and reported.</p>
              <ul>
                {x.evaluator_version_ids.map((id) => (
                  <li key={id}>{id}</li>
                ))}
              </ul>
            </details>
          ))}
          <AssetPage
            offset={vo}
            count={(versions.error ? undefined : versions.data)?.length || 0}
            onPage={setVo}
          />
          {canManage && (
            <fieldset disabled={action.disabled}>
              <h3>Compose new immutable version</h3>
              <QueryState query={evaluators} />
              {(evaluators.error ? undefined : evaluators.data)?.map((x) => (
                <label key={x.id}>
                  <input
                    type="checkbox"
                    checked={picked.includes(x.id)}
                    onChange={(e) =>
                      setPicked(
                        e.target.checked
                          ? [...picked, x.id]
                          : picked.filter((id) => id !== x.id),
                      )
                    }
                  />
                  {x.metric_key} v{x.number} - {x.visibility} - {x.adapter_key}
                </label>
              ))}
              <AssetPage
                offset={eo}
                count={
                  (evaluators.error ? undefined : evaluators.data)?.length || 0
                }
                onPage={setEo}
              />
              <p>
                {picked.length} selected across pages. Hidden evaluators make
                the suite hidden.
              </p>
              <button
                disabled={!picked.length}
                onClick={() =>
                  void action.run(
                    () => api.createSuiteVersion(selected, picked),
                    () => setPicked([]),
                  )
                }
              >
                Publish suite version
              </button>
            </fieldset>
          )}
        </>
      )}
    </section>
  );
}
