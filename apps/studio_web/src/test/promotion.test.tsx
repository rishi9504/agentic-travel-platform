import { useState, type ReactNode } from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { PromotionAssessment, PromotionDecisionControls, CertificationPanel } from "../components/PromotionPolicyPanel";
import { IdentityQueries } from "../components/IdentityQueries";
import type { Promotion, Version } from "../api/types";

const api = vi.hoisted(() => ({promotionReadiness: vi.fn(), decide: vi.fn(), assessments: vi.fn(),
  exceptions: vi.fn(), assessmentDetail: vi.fn(), certificates: vi.fn(), promotionPolicies: vi.fn(), certificateDetail: vi.fn()}));
vi.mock("../api/ApiContext", () => ({useApi: () => api}));
const promotion: Promotion = {id: "p", version_id: "v", source: "STAGING", target: "PRODUCTION", status: "PENDING", requested_by: "builder", created_at: "2026-01-01"};
const version: Version = {id: "v", agent_id: "a", number: 1, state: "STAGING", frozen: true, content_format: "LEGACY_CONFIGURATION", created_at: "2026-01-01"};
const clients: QueryClient[] = [];
function show(children: ReactNode) {
  const client = new QueryClient({defaultOptions: {queries: {retry: false}, mutations: {retry: false}}}); clients.push(client);
  return render(<QueryClientProvider client={client}>{children}</QueryClientProvider>);
}
beforeEach(() => { vi.resetAllMocks(); api.assessments.mockResolvedValue([]); api.certificates.mockResolvedValue([]); api.exceptions.mockResolvedValue([]); });
afterEach(() => { cleanup(); clients.splice(0).forEach(c => c.clear()); });

it("blocks approval using authoritative readiness while retaining rejection", async () => {
  api.promotionReadiness.mockResolvedValue({can_approve: false, blocker: "ASSESSMENT_STALE", required_reviews: ["EVALUATION"]});
  show(<PromotionDecisionControls promotion={promotion} permissions={["promotion.approve"]}/>);
  expect(await screen.findByText(/ASSESSMENT_STALE/)).toBeVisible();
  fireEvent.change(screen.getByLabelText("Final decision reason"), {target: {value: "Reviewed"}});
  expect(screen.getByRole("button", {name: "Approve"})).toBeDisabled();
  expect(screen.getByRole("button", {name: "Reject"})).toBeEnabled();
  expect(screen.queryByPlaceholderText(/Override/)).not.toBeInTheDocument();
  expect(api.decide).not.toHaveBeenCalled();
});

it("submits an independent ready approval and refreshes authority", async () => {
  api.promotionReadiness.mockResolvedValue({can_approve: true, blocker: null, required_reviews: ["EVALUATION"]});
  api.decide.mockResolvedValue({...promotion, status: "APPROVED"});
  show(<PromotionDecisionControls promotion={promotion} permissions={["promotion.approve"]}/>);
  await screen.findByText(/Required independent reviews/);
  fireEvent.change(screen.getByLabelText("Final decision reason"), {target: {value: "Reviewed"}});
  fireEvent.click(screen.getByRole("button", {name: "Approve"}));
  await waitFor(() => expect(api.decide).toHaveBeenCalledWith("p", "APPROVED", "Reviewed"));
});

it("does not request approval readiness or show decision controls to builders", () => {
  show(<PromotionDecisionControls promotion={promotion} permissions={["promotion.request"]}/>);
  expect(screen.queryByRole("button", {name: "Approve"})).not.toBeInTheDocument();
  expect(api.promotionReadiness).not.toHaveBeenCalled();
});

it("keeps hidden gate details and exception expansion inaccessible to builders", async () => {
  api.assessments.mockResolvedValue([{id: "hidden", request_id: "p", status: "FAIL", restricted: true}]);
  show(<PromotionAssessment promotion={promotion} permissions={["promotion.read"]}/>);
  expect(await screen.findByText(/Restricted certification evidence/)).toBeVisible();
  expect(screen.queryByRole("button", {name: /View gate/})).not.toBeInTheDocument();
  expect(screen.queryByRole("button", {name: /Assess current/})).not.toBeInTheDocument();
  expect(api.assessmentDetail).not.toHaveBeenCalled(); expect(api.exceptions).not.toHaveBeenCalled();
});

it("shows certificate status without privileged history or launch controls", async () => {
  api.certificates.mockResolvedValue([{id: "cert", version_id: "v", status: "EXPIRED", expires_at: "2026-01-01"}]);
  show(<CertificationPanel version={version} permissions={["certification.read"]}/>);
  expect(await screen.findByText("EXPIRED")).toBeVisible();
  expect(screen.queryByText("Launch hidden certification")).not.toBeInTheDocument();
  expect(screen.queryByRole("button", {name: "View certificate history"})).not.toBeInTheDocument();
  expect(api.certificateDetail).not.toHaveBeenCalled(); expect(api.promotionPolicies).not.toHaveBeenCalled();
});

it("disables exception self-approval according to server-provided authority", async () => {
  api.exceptions.mockResolvedValue([{id: "exc", issued_by: "reviewer", approved_by: null, can_approve: false, expires_at: "2030-01-01", gate_ids: ["soft"]}]);
  show(<PromotionAssessment promotion={promotion} permissions={["promotion.exception.manage"]}/>);
  expect(await screen.findByRole("button", {name: "Approve exception independently"})).toBeDisabled();
});

it("discards privileged cache and local detail state across identity switches", async () => {
  function Detail({identity}: {identity: string}) {
    const [detail, setDetail] = useState("");
    const query = useQuery({queryKey: ["same-resource"], queryFn: async () => identity === "admin" ? "secret threshold" : "RESTRICTED"});
    return <><p>{query.data}</p><button onClick={() => setDetail("secret local detail")}>Inspect</button><p>{detail}</p></>;
  }
  const {rerender} = render(<IdentityQueries identity="admin"><Detail identity="admin"/></IdentityQueries>);
  await screen.findByText("secret threshold"); fireEvent.click(screen.getByText("Inspect"));
  rerender(<IdentityQueries identity="builder"><Detail identity="builder"/></IdentityQueries>);
  expect(screen.queryByText("secret threshold")).not.toBeInTheDocument();
  expect(screen.queryByText("secret local detail")).not.toBeInTheDocument();
  expect(await screen.findByText("RESTRICTED")).toBeVisible();
});
