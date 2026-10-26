import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  EvaluationSummary,
  EvaluationRunDetail,
  EvaluationLaunch,
} from "../pages/EvaluationRuns";
import { EvaluationDatasets } from "../pages/EvaluationAssets";
import { WorkspacePermissions } from "../components/WorkspaceAccess";
import { ApiError } from "../api/client";
import type { EvaluationRun } from "../api/types";
const { api } = vi.hoisted(() => ({
  api: {
    evaluationRun: vi.fn(),
    evaluationCases: vi.fn(),
    evaluationArtifacts: vi.fn(),
    allEvaluationRuns: vi.fn(),
    datasets: vi.fn(),
    agentsPage: vi.fn(),
    datasetVersions: vi.fn(),
    suiteVersions: vi.fn(),
    version: vi.fn(),
    permissions: vi.fn(),
    evaluationRuns: vi.fn(),
    submitEvaluation: vi.fn(),
  },
}));
vi.mock("../api/ApiContext", () => ({ useApi: () => api }));
const base: EvaluationRun = {
  id: "run",
  target_type: "AGENT_VERSION",
  target_version_id: "v1",
  agent_id: "a1",
  state: "RUNNING",
  classification: "VISIBLE",
  submitted_by: "builder",
  created_at: "2026-10-26",
  metrics: [],
  total_cases: 25,
  materialized_cases: 25,
  completed_cases: 1,
  failed_cases: 0,
};
beforeEach(() => {
  Object.values(api).forEach((x) => x.mockReset());
  api.evaluationCases.mockResolvedValue([]);
  api.evaluationArtifacts.mockResolvedValue([]);
});
function mount(
  child: React.ReactNode,
  path = "/evaluate/runs/run",
  permissions = ["evaluation.summary.read", "evaluation.visible.detail.read"],
) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const view = render(
    <QueryClientProvider client={client}>
      <WorkspacePermissions.Provider value={permissions}>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path="/evaluate/runs/:runId" element={child} />
            <Route path="*" element={child} />
          </Routes>
        </MemoryRouter>
      </WorkspacePermissions.Provider>
    </QueryClientProvider>,
  );
  return { ...view, client };
}
it("never renders hidden counts, metric payloads or asset references in restricted summaries", () => {
  mount(
    <EvaluationSummary
      run={{
        ...base,
        classification: "HIDDEN",
        certification_summary: "RESTRICTED",
        dataset_version_id: "secret-dataset",
        metrics: [
          {
            id: "metric",
            metric_key: "secret_metric",
            value: 1,
            sample_count: 25,
            aggregation: "MEAN",
          },
        ],
      }}
    />,
  );
  expect(screen.getByText(/Restricted certification summary/)).toBeVisible();
  expect(screen.queryByText(/Reported cases/)).toBeNull();
  expect(screen.queryByText(/secret/)).toBeNull();
});
it("does not request cases or artifacts for restricted detail", async () => {
  api.evaluationRun.mockResolvedValue({
    ...base,
    classification: "HIDDEN",
    certification_summary: "RESTRICTED",
  });
  mount(<EvaluationRunDetail />);
  await screen.findByText(/Restricted certification summary/);
  expect(api.evaluationCases).not.toHaveBeenCalled();
  expect(api.evaluationArtifacts).not.toHaveBeenCalled();
});
it("refreshes expanded results while active and stops polling terminal runs", async () => {
  api.evaluationRun
    .mockResolvedValueOnce(base)
    .mockResolvedValue({ ...base, state: "COMPLETED", completed_cases: 25 });
  api.evaluationCases.mockResolvedValue([
    {
      id: "case",
      case_key: "example",
      state: "COMPLETED",
      ordinal: 1,
      input: {},
      results: [],
      attempts: [],
    },
  ]);
  mount(<EvaluationRunDetail />);
  await screen.findByText("RUNNING", { exact: true });
  await screen.findByText("COMPLETED", { exact: true }, { timeout: 5000 });
  expect(api.evaluationCases.mock.calls.length).toBeGreaterThan(1);
  const count = api.evaluationRun.mock.calls.length;
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 2300));
  });
  expect(api.evaluationRun).toHaveBeenCalledTimes(count);
});
it("removes cached evidence on permission revocation while polling", async () => {
  api.evaluationRun
    .mockResolvedValueOnce(base)
    .mockRejectedValue(new ApiError(403, "revoked"));
  api.evaluationCases.mockResolvedValue([
    {
      id: "case",
      case_key: "private-case",
      state: "RUNNING",
      ordinal: 1,
      input: {},
      results: [],
      attempts: [],
    },
  ]);
  mount(<EvaluationRunDetail />);
  await screen.findByText(/private-case/);
  await screen.findByRole("alert", {}, { timeout: 5000 });
  expect(screen.queryByText(/private-case/)).toBeNull();
  const count = api.evaluationRun.mock.calls.length;
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 2300));
  });
  expect(api.evaluationRun).toHaveBeenCalledTimes(count);
});
it("paginates assets without claiming first-page rows are all assets", async () => {
  const rows = Array.from({ length: 20 }, (_, i) => ({
    id: String(i),
    name: "Dataset " + i,
    description: "",
    purpose: "REGRESSION",
    visibility: "VISIBLE",
    created_at: "2026-10-26",
  }));
  api.datasets
    .mockResolvedValueOnce(rows)
    .mockResolvedValue([{ ...rows[0], id: "last", name: "Last dataset" }]);
  mount(<EvaluationDatasets />, "/evaluate/datasets");
  await screen.findByText("Dataset 19");
  fireEvent.click(screen.getByRole("button", { name: "Next page" }));
  await screen.findByText("Last dataset");
  expect(api.datasets).toHaveBeenLastCalledWith(20);
  expect(screen.getByText(/Page 2: 1 rows/)).toBeVisible();
});
it("retries an uncertain evaluation launch with the exact body and key", async () => {
  api.agentsPage.mockResolvedValue([]);
  api.version.mockResolvedValue({
    id: "v1",
    agent_id: "a1",
    number: 1,
    frozen: true,
    state: "DEV_READY",
  });
  api.permissions.mockResolvedValue({
    permissions: ["evaluation.visible.run"],
  });
  api.datasetVersions.mockResolvedValue([
    {
      id: "d1",
      dataset_name: "Cases",
      number: 1,
      purpose: "REGRESSION",
      visibility: "VISIBLE",
    },
  ]);
  api.suiteVersions.mockResolvedValue([
    { id: "s1", suite_name: "Suite", number: 1, visibility: "VISIBLE" },
  ]);
  api.evaluationRuns.mockResolvedValue([]);
  api.submitEvaluation
    .mockRejectedValueOnce(new TypeError("lost response"))
    .mockResolvedValue(base);
  mount(<EvaluationLaunch />, "/evaluate/launch?version=v1");
  await screen.findByText("Cases v1 - REGRESSION - VISIBLE");
  fireEvent.change(screen.getByLabelText("Dataset version"), {
    target: { value: "d1" },
  });
  fireEvent.change(screen.getByLabelText("Suite version"), {
    target: { value: "s1" },
  });
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: "Submit frozen evaluation" }),
    ).toBeEnabled(),
  );
  fireEvent.click(
    screen.getByRole("button", { name: "Submit frozen evaluation" }),
  );
  await screen.findByRole("button", { name: "Retry same evaluation intent" });
  fireEvent.click(
    screen.getByRole("button", { name: "Retry same evaluation intent" }),
  );
  await waitFor(() => expect(api.submitEvaluation).toHaveBeenCalledTimes(2));
  expect(api.submitEvaluation.mock.calls[0]).toEqual(
    api.submitEvaluation.mock.calls[1],
  );
});
