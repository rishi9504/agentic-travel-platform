import { useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useApi } from "../api/ApiContext";
import type { Manifest } from "../api/types";
import { ErrorNotice } from "../components/Status";

const lines = (value: FormDataEntryValue | null) => String(value || "").split("\n").map((x) => x.trim()).filter(Boolean);
const json = (value: FormDataEntryValue | null) => JSON.parse(String(value || "{}")) as Record<string, unknown>;
export function CreateVersion() {
  const { agentId = "" } = useParams(), api = useApi(), navigate = useNavigate(), [localError, setLocalError] = useState<unknown>();
  const create = useMutation({ mutationFn: (manifest: Manifest) => api.createVersion(agentId, manifest), onSuccess: (version) => navigate(`/versions/${version.id}`) });
  function submit(event: FormEvent<HTMLFormElement>) { event.preventDefault(); setLocalError(undefined); try { const d = new FormData(event.currentTarget); create.mutate({
    description: String(d.get("description")), system_prompt: String(d.get("system_prompt")), model: { provider: String(d.get("provider")), model: String(d.get("model")), parameters: json(d.get("parameters")) },
    capabilities: lines(d.get("capabilities")).map((line) => { const [key, ...rest] = line.split("|"); return { key: key.trim(), description: rest.join("|").trim() }; }),
    routing: { topics: lines(d.get("topics")), positive_utterances: lines(d.get("positive")), negative_utterances: lines(d.get("negative")), required_entities: lines(d.get("required")), optional_entities: lines(d.get("optional")), boundaries: lines(d.get("boundaries")) },
    tool_dependencies: lines(d.get("tools")), data_source_dependencies: lines(d.get("sources")), input_schema_ref: String(d.get("input")), output_schema_ref: String(d.get("output")), permissions: json(d.get("permissions")), risk: json(d.get("risk")),
  }); } catch (error) { setLocalError(error); } }
  return <form className="stack manifest-form" onSubmit={submit}><div className="page-actions"><div><Link to={`/agents/${agentId}`}>← Back to agent</Link><h2>Create Agent Manifest version</h2><p>One value per line. Enter capabilities as <code>key | description</code>.</p></div><button disabled={create.isPending}>Create version</button></div>
    {(localError || create.error) && <ErrorNotice error={localError || create.error}/>}<section className="card form-grid"><h3>Instructions & model</h3><label className="wide">Description<textarea name="description" required rows={2}/></label><label className="wide">System prompt<textarea name="system_prompt" required rows={5}/></label><label>Provider<input name="provider" required defaultValue="provider-neutral"/></label><label>Model<input name="model" required defaultValue="reasoning-medium"/></label><label className="wide">Model parameters JSON<textarea name="parameters" defaultValue="{}" rows={3}/></label></section>
    <section className="card form-grid"><h3>Capabilities & routing</h3><label className="wide">Capabilities<textarea name="capabilities" required placeholder="plan_trip | Creates a constraint-aware trip plan" rows={3}/></label><TextList name="topics" label="Topics"/><TextList name="positive" label="Positive utterances"/><TextList name="negative" label="Negative utterances"/><TextList name="boundaries" label="Boundaries"/><TextList name="required" label="Required entities"/><TextList name="optional" label="Optional entities"/></section>
    <section className="card form-grid"><h3>Dependencies, contracts & policy</h3><TextList name="tools" label="Tool dependency refs"/><TextList name="sources" label="Data-source dependency refs"/><label>Input schema ref<input name="input" required defaultValue="trip_request:v1"/></label><label>Output schema ref<input name="output" required defaultValue="trip_plan:v1"/></label><label>Permissions JSON<textarea name="permissions" defaultValue="{}" rows={4}/></label><label>Risk JSON<textarea name="risk" defaultValue={'{"level":"medium"}'} rows={4}/></label></section>
  </form>;
}
function TextList({ name, label }: { name: string; label: string }) { return <label>{label}<textarea name={name} rows={3}/></label>; }
