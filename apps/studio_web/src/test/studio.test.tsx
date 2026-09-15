import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { StudioApi, ApiError } from "../api/client";
import type { Manifest, Version } from "../api/types";
import { AuthProvider, useAuth } from "../auth/AuthContext";
import { loadDevIdentities } from "../auth/devAuth";
import { Login } from "../components/Login";
import { ManifestView } from "../components/ManifestView";
import { ErrorNotice, PermissionAction } from "../components/Status";
import { CertificationSummary } from "../components/EvaluationPanel";
import type { EvaluationRun } from "../api/types";

const identities = [{ label: "Super Admin", subject: "reviewer", token: "local-admin-token" }, { label: "Runtime User", subject: "consumer", token: "local-user-token" }];

describe("development identity", () => {
  it("exists only with the explicit development flag", () => {
    const encoded = JSON.stringify(identities);
    expect(loadDevIdentities({ DEV: true, VITE_ENABLE_DEV_AUTH: "true", VITE_DEV_AUTH_IDENTITIES: encoded })).toHaveLength(2);
    expect(loadDevIdentities({ DEV: false, VITE_ENABLE_DEV_AUTH: "true", VITE_DEV_AUTH_IDENTITIES: encoded })).toEqual([]);
    expect(loadDevIdentities({ DEV: true, VITE_ENABLE_DEV_AUTH: "false", VITE_DEV_AUTH_IDENTITIES: encoded })).toEqual([]);
  });

  it("selects and persists a friendly identity", async () => {
    function Subject() { const { identity } = useAuth(); return identity ? <span>Signed in: {identity.subject}</span> : <Login/>; }
    render(<AuthProvider available={identities}><Subject/></AuthProvider>);
    await userEvent.click(screen.getByRole("button", { name: /Super Admin/ }));
    expect(screen.getByText("Signed in: reviewer")).toBeInTheDocument();
    expect(sessionStorage.getItem("studio.dev.identity")).toBe("reviewer");
  });
});

it("the centralized client attaches the selected bearer token and normalizes errors", async () => {
  const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(new Response("[]", { status: 200, headers: { "Content-Type": "application/json" } })).mockResolvedValueOnce(new Response('{"detail":"Permission required: audit.read"}', { status: 403, headers: { "Content-Type": "application/json" } }));
  const api = new StudioApi("http://studio.test", () => "local-auditor-token");
  await api.agents();
  expect(fetchMock).toHaveBeenCalledWith("http://studio.test/agents", expect.objectContaining({ headers: expect.objectContaining({ Authorization: "Bearer local-auditor-token" }) }));
  await expect(api.audit()).rejects.toEqual(expect.objectContaining({ status: 403, message: "Permission required: audit.read" }));
  fetchMock.mockRestore();
});

it("renders privileged actions only for API-reported permission sets", () => {
  const { rerender } = render(<PermissionAction permissions={["agent.create"]} requires="agent.create"><button>Create agent</button></PermissionAction>);
  expect(screen.getByRole("button", { name: "Create agent" })).toBeVisible();
  rerender(<PermissionAction permissions={["runtime.consume"]} requires="agent.create"><button>Create agent</button></PermissionAction>);
  expect(screen.queryByRole("button", { name: "Create agent" })).not.toBeInTheDocument();
});

it("renders validated manifest fields and frozen state", () => {
  const version: Version = { id: "v1", agent_id: "a1", number: 3, state: "CERTIFIED", frozen: true, content_format: "AGENT_MANIFEST", manifest_schema_version: 1, created_at: "2026-01-01" };
  const manifest: Manifest = { description: "Plans trips", system_prompt: "Plan carefully", model: { provider: "neutral", model: "reasoner", parameters: { temperature: 0 } }, capabilities: [{ key: "plan_trip", description: "Builds an itinerary" }], routing: { topics: ["travel"], positive_utterances: ["Plan a trip"], negative_utterances: ["Buy a car"], required_entities: ["destination"], optional_entities: ["budget"], boundaries: ["No booking"] }, tool_dependencies: ["maps:v1"], data_source_dependencies: ["travel:v1"], input_schema_ref: "trip:v1", output_schema_ref: "plan:v1", permissions: {}, risk: { level: "medium" } };
  render(<ManifestView version={version} manifest={manifest}/>);
  expect(screen.getByText("Frozen")).toBeVisible(); expect(screen.getByText("plan_trip")).toBeVisible(); expect(screen.getByText("maps:v1")).toBeVisible(); expect(screen.getByText("trip:v1")).toBeVisible();
});

it.each([[401, "Authentication required"], [403, "Permission denied"]])("shows %i access errors clearly", (status, heading) => {
  render(<ErrorNotice error={new ApiError(status, "Backend detail")}/>);
  expect(screen.getByRole("alert")).toHaveTextContent(heading); expect(screen.getByRole("alert")).toHaveTextContent("Backend detail");
});

it("renders only the restricted certification summary when hidden detail is absent", () => {
  const run: EvaluationRun = { id: "hidden-run", target_type: "AGENT_VERSION", target_version_id: "v1", agent_id: "a1", state: "COMPLETED", classification: "HIDDEN", submitted_by: "evaluator", created_at: "2026-01-01", metrics: [], certification_summary: "RESTRICTED" };
  render(<CertificationSummary run={run}/>);
  expect(screen.getByText(/Certification details are restricted/)).toBeVisible();
  expect(screen.queryByText(/dataset_version/)).not.toBeInTheDocument();
  expect(screen.queryByText(/reference/)).not.toBeInTheDocument();
});
