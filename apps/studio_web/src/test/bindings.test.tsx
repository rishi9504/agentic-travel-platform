import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { BindingPanel } from "../components/BindingPanel";
import type { Version } from "../api/types";
const api = vi.hoisted(() => ({bindings: vi.fn(), bindingSets: vi.fn(), platformReleases: vi.fn(), environmentSelection: vi.fn(), bindingValidations: vi.fn(), contextAssertions: vi.fn(), validateBindings: vi.fn(), selectEnvironment: vi.fn()}));
vi.mock("../api/ApiContext", () => ({useApi: () => api}));
const version: Version = {id: "v", agent_id: "a", number: 1, state: "CERTIFIED", frozen: true, content_format: "AGENT_MANIFEST", created_at: "2026-01-01"};
const clients: QueryClient[] = [];
function show(permissions: string[], onContext = vi.fn()) { const client = new QueryClient({defaultOptions: {queries: {retry: false}}}); clients.push(client); render(<QueryClientProvider client={client}><BindingPanel version={version} permissions={permissions} onContext={onContext}/></QueryClientProvider>); return onContext; }
beforeEach(() => {
  vi.resetAllMocks(); api.bindings.mockResolvedValue([{id: "b", dependency: "ticket.create:v1", environment: "UAT", number: 1, status: "PUBLISHED", assurance: "SANDBOX", allowed_operations: ["create"]}]);
  api.bindingSets.mockResolvedValue([{id: "set", number: 1, status: "PUBLISHED"}]);
  api.platformReleases.mockResolvedValue([{id: "studio", component: "STUDIO", tag: "S1", artifact_digest: "sha256:studio", status: "PUBLISHED"}, {id: "runtime", component: "RUNTIME", tag: "R1", artifact_digest: "sha256:runtime", status: "PUBLISHED"}]);
  api.environmentSelection.mockResolvedValue({id: "revision", generation: 3, binding_set_id: "set", studio_release_id: "studio", runtime_release_id: "runtime", enabled_capabilities: ["binding_demo"]});
  api.bindingValidations.mockResolvedValue([{id: "check", revision_id: "revision", outcome: "INCOMPLETE", blockers: ["DEPENDENCY_CONTRACT_UNSUPPORTED"]}]); api.contextAssertions.mockResolvedValue([]);
});
afterEach(() => {cleanup(); clients.splice(0).forEach(c => c.clear());});
it("shows logical bindings and blockers without privileged controls", async () => {
  const onContext = show(["binding.read"]);
  expect(await screen.findByText(/ticket.create:v1/)).toBeVisible(); expect(await screen.findByText("DEPENDENCY_CONTRACT_UNSUPPORTED")).toBeVisible();
  expect(screen.queryByText("Publish binding and set")).not.toBeInTheDocument(); expect(screen.queryByText("Register platform release")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", {name: "Use this context for evaluation"})); expect(onContext).toHaveBeenCalledWith("revision");
  fireEvent.change(screen.getByLabelText("Binding environment"), {target: {value: "PROD"}}); expect(onContext).toHaveBeenLastCalledWith("");
  await waitFor(() => expect(api.bindings).toHaveBeenCalledWith("a", "PROD"));
});
it("does not request binding information without permission", () => {show([]); expect(api.bindings).not.toHaveBeenCalled(); expect(api.platformReleases).not.toHaveBeenCalled();});
it("submits compatibility validation for the exact selected revision", async () => {
  api.validateBindings.mockResolvedValue({outcome: "PASS"}); show(["binding.read", "binding.validate"]);
  fireEvent.click(await screen.findByRole("button", {name: "Check compatibility"})); await waitFor(() => expect(api.validateBindings).toHaveBeenCalledWith("v", "revision"));
});
it("uses the observed generation when selecting independent releases", async () => {
  api.selectEnvironment.mockResolvedValue({id: "new", generation: 4}); show(["binding.read", "binding.manage"]);
  fireEvent.click(await screen.findByText("Manage environment selection"));
  await waitFor(() => expect(screen.getByRole("button", {name: "Select environment context"})).toBeEnabled());
  fireEvent.click(screen.getByRole("button", {name: "Select environment context"}));
  await waitFor(() => expect(api.selectEnvironment).toHaveBeenCalledWith("a", "UAT", {expected_generation: 3, binding_set_id: "set", studio_release_id: "studio", runtime_release_id: "runtime", enabled_capabilities: ["binding_demo"]}));
});
