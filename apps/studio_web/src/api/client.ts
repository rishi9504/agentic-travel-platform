import type { RuntimeInput, RuntimeOutput, RuntimeHistory, RuntimeDetail } from "./runtime";
import type { EnvironmentRelease, ReleaseDetail, RolloutRevision } from "./types";
import type { BindingEnvironment, BindingSummary, BindingSetSummary, PlatformSummary, EnvironmentSelection, BindingValidation, ContextAssertion } from "./types";
import type { Agent, AuditEvent, DatasetVersion, EvaluationCaseResult, EvaluationRun, Manifest, ManifestRecord, PermissionSet, Promotion, RegistryEntry, Review, RoleAssignment, SuiteVersion, Version } from "./types";
import type { PolicySummary, AssessmentSummary, AssessmentDetail, CertificateSummary } from "./types";

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); this.name = "ApiError"; }
}

export class StudioApi {
  constructor(private baseUrl: string, private token: () => string | null) {}

  private async request<T>(path: string, init: RequestInit = {}, onStatus?: (status:number)=>void): Promise<T> {
    const token = this.token();
    const response = await fetch(`${this.baseUrl}${path}`, {
      ...init,
      headers: { ...(init.body ? { "Content-Type": "application/json" } : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}), ...init.headers },
    });
    onStatus?.(response.status);
    if (!response.ok) {
      const body = await response.json().catch(() => ({})) as { detail?: string };
      throw new ApiError(response.status, typeof body.detail === "string" ? body.detail : `Studio API request failed (${response.status}); check field values.`);
    }
    return response.status === 204 ? undefined as T : response.json() as Promise<T>;
  }

  workspacePermissions = () => this.request<PermissionSet>("/workspace-permissions/me");
  runtimeHistory = (offset=0) => this.request<RuntimeHistory>(`/runtime/requests?offset=${offset}&limit=20`);
  runtimeDetail = (id:string) => this.request<RuntimeDetail>(`/runtime/requests/${id}`);
  submitRuntime = async (body:RuntimeInput,key:string,parent?:string) => {
    let httpStatus=0;
    const result=await this.request<RuntimeOutput>(parent ? `/runtime/requests/${parent}/clarifications` : "/runtime/requests", {method:"POST",headers:{"Idempotency-Key":key},body:JSON.stringify(body)},status=>{httpStatus=status});
    return {httpStatus,result};
  };
  platformPermissions = () => this.request<PermissionSet>("/permissions/me");
  agents = () => this.request<Agent[]>("/agents");
  agent = (id: string) => this.request<Agent>(`/agents/${id}`);
  createAgent = (body: Pick<Agent, "name" | "description">) => this.request<Agent>("/agents", { method: "POST", body: JSON.stringify(body) });
  archiveAgent = (id: string) => this.request<void>(`/agents/${id}`, { method: "DELETE" });
  versions = (agentId: string) => this.request<Version[]>(`/agents/${agentId}/versions`);
  version = (id: string) => this.request<Version>(`/versions/${id}`);
  createVersion = (agentId: string, document: Manifest) => this.request<Version>(`/agents/${agentId}/versions`, { method: "POST", body: JSON.stringify({ manifest_schema_version: 1, manifest: document }) });
  manifest = (id: string) => this.request<ManifestRecord>(`/versions/${id}/manifest`);
  updateManifest = (id: string, document: Manifest) => this.request<Version>(`/versions/${id}/manifest`, { method: "PATCH", body: JSON.stringify({ manifest_schema_version: 1, manifest: document }) });
  permissions = (agentId: string) => this.request<PermissionSet>(`/agents/${agentId}/permissions/me`);
  roles = (agentId: string) => this.request<RoleAssignment[]>(`/agents/${agentId}/roles`);
  grantRole = (agentId: string, subject: string, role: string) => this.request<RoleAssignment>(`/agents/${agentId}/roles`, { method: "POST", body: JSON.stringify({ subject, role }) });
  revokeRole = (agentId: string, assignmentId: string) => this.request<void>(`/agents/${agentId}/roles/${assignmentId}`, { method: "DELETE" });
  promotions = (versionId: string) => this.request<Promotion[]>(`/versions/${versionId}/promotions`);
  requestPromotion = (versionId: string, target: string) => this.request<Promotion>(`/versions/${versionId}/promotions`, { method: "POST", body: JSON.stringify({ target }) });
  review = (id: string, stage: string, outcome: string, reason: string) => this.request<Review>(`/promotions/${id}/reviews`, { method: "POST", body: JSON.stringify({ stage, outcome, reason }) });
  decide = (id: string, outcome: string, reason: string, override_reason?: string) => this.request<Promotion>(`/promotions/${id}/decision`, { method: "POST", body: JSON.stringify({ outcome, reason, ...(override_reason ? { override_reason } : {}) }) });
  publish = (versionId: string, environment: string) => this.request<RegistryEntry[]>(`/versions/${versionId}/registry/${environment}`, { method: "POST" });
  registry = (params: URLSearchParams) => this.request<RegistryEntry[]>(`/registry/capabilities?${params}`);
  retire = (id: string, status: "UNPUBLISHED" | "DEPRECATED") => this.request<RegistryEntry>(`/registry/entries/${id}/status`, { method: "POST", body: JSON.stringify({ status }) });
  audit = (params = new URLSearchParams()) => this.request<AuditEvent[]>(`/audit-events${params.size ? `?${params}` : ""}`);
  datasetVersions = () => this.request<DatasetVersion[]>("/dataset-versions");
  suiteVersions = () => this.request<SuiteVersion[]>("/evaluation-suite-versions");
  evaluationRuns = (versionId: string) => this.request<EvaluationRun[]>(`/versions/${versionId}/evaluation-runs`);
  evaluationRun = (id: string) => this.request<EvaluationRun>(`/evaluation-runs/${id}`);
  evaluationCases = (id: string) => this.request<EvaluationCaseResult[]>(`/evaluation-runs/${id}/cases`);
  submitEvaluation = (body: { target_version_id: string; dataset_version_id: string; suite_version_id: string; baseline_run_id?: string; context_revision_id?: string }, idempotencyKey: string) => this.request<EvaluationRun>("/evaluation-runs", { method: "POST", headers: { "Idempotency-Key": idempotencyKey }, body: JSON.stringify(body) });
  cancelEvaluation = (id: string) => this.request<EvaluationRun>(`/evaluation-runs/${id}/cancel`, { method: "POST" });
  promotionReadiness = (id: string) => this.request<{can_approve: boolean; blocker: string | null; required_reviews: string[]}>(`/promotions/${id}/readiness`);
  certificateDetail = (id: string) => this.request<{status: string; events: {id: string; kind: string; created_at: string; reason: string}[]}>(`/certificates/${id}/detail`);
  promotionPolicies = () => this.request<PolicySummary[]>("/promotion-policies");
  policyDetail = (id: string) => this.request<{document: Record<string, unknown>}>(`/promotion-policies/${id}/detail`);
  publishPolicy = (name: string, document: unknown) => this.request<PolicySummary>("/promotion-policies", { method: "POST", headers: {"Idempotency-Key": crypto.randomUUID()}, body: JSON.stringify({name, document}) });
  activatePolicy = (id: string) => this.request<PolicySummary>(`/promotion-policies/${id}/activate`, { method: "POST", body: JSON.stringify({invalidate_previous: false}) });
  revokePolicy = (id: string) => this.request<PolicySummary>(`/promotion-policies/${id}/revoke`, { method: "POST" });
  approveRisk = (id: string, risk: string) => this.request(`/versions/${id}/governed-risk`, {method: "POST", body: JSON.stringify({risk})});
  assessPromotion = (id: string) => this.request<AssessmentSummary>(`/promotions/${id}/assess`, {method: "POST", headers: {"Idempotency-Key": crypto.randomUUID()}});
  assessments = (id: string) => this.request<AssessmentSummary[]>(`/promotions/${id}/assessments`);
  assessmentDetail = (id: string) => this.request<AssessmentDetail>(`/policy-assessments/${id}/detail`);
  certificates = (id: string) => this.request<CertificateSummary[]>(`/versions/${id}/certificates`);
  revokeCertificate = (id: string, reason: string) => this.request(`/certificates/${id}/revoke`, {method: "POST", body: JSON.stringify({reason})});
  launchCertification = (id: string, dataset_version_id: string, suite_version_id: string, key: string) => this.request<{id: string; status: string}>(`/versions/${id}/certification-runs`, {method: "POST", headers: {"Idempotency-Key": key}, body: JSON.stringify({dataset_version_id, suite_version_id})});
  createException = (body: {assessment_id: string; gate_ids: string[]; reason: string; expires_at: string}) => this.request<{id: string}>("/promotion-exceptions", {method: "POST", headers: {"Idempotency-Key": crypto.randomUUID()}, body: JSON.stringify(body)});
  exceptions = (id: string) => this.request<{id: string; issued_by: string; can_approve: boolean; approved_by: string | null; expires_at: string; gate_ids: string[]}[]>(`/promotions/${id}/exceptions`);
  approveException = (id: string) => this.request(`/promotion-exceptions/${id}/approve`, {method: "POST"});

  bindings = (agent: string, env: BindingEnvironment) => this.request<BindingSummary[]>(`/agents/${agent}/bindings?environment=${env}&limit=100`);
  bindingSets = (agent: string, env: BindingEnvironment) => this.request<BindingSetSummary[]>(`/agents/${agent}/binding-sets?environment=${env}&limit=100`);
  platformReleases = () => this.request<PlatformSummary[]>("/platform-releases?limit=100");
  environmentSelection = (agent: string, env: BindingEnvironment) => this.request<EnvironmentSelection>(`/agents/${agent}/environments/${env}/selection`);
  selectEnvironment = (agent: string, env: BindingEnvironment, body: Omit<EnvironmentSelection, "id" | "generation"> & {expected_generation: number}) => this.request<EnvironmentSelection>(`/agents/${agent}/environments/${env}/selection`, {method: "PUT", body: JSON.stringify(body)});
  bindingValidations = (version: string) => this.request<BindingValidation[]>(`/versions/${version}/binding-validations`);
  validateBindings = (version: string, revision: string) => this.request<BindingValidation>(`/versions/${version}/binding-validations`, {method: "POST", headers: {"Idempotency-Key": crypto.randomUUID()}, body: JSON.stringify({revision_id: revision})});
  contextAssertions = (version: string) => this.request<ContextAssertion[]>(`/versions/${version}/context-assertions`);
  assertContext = (version: string, certificate: string, revision: string, runs: string[]) => this.request<ContextAssertion>(`/versions/${version}/context-assertions`, {method: "POST", headers: {"Idempotency-Key": crypto.randomUUID()}, body: JSON.stringify({certificate_id: certificate, revision_id: revision, run_ids: runs})});
  revokeContext = (id: string) => this.request(`/context-assertions/${id}/revoke`, {method: "POST"});
  publishBinding = (agent: string, env: BindingEnvironment, document: unknown) => this.request(`/agents/${agent}/bindings`, {method: "POST", headers: {"Idempotency-Key": crypto.randomUUID()}, body: JSON.stringify({environment: env, document})});
  publishBindingSet = (agent: string, env: BindingEnvironment, name: string, binding_ids: string[], required_capabilities: string[]) => this.request(`/agents/${agent}/binding-sets`, {method: "POST", headers: {"Idempotency-Key": crypto.randomUUID()}, body: JSON.stringify({environment: env, name, binding_ids, required_capabilities})});
  publishPlatform = (document: unknown) => this.request("/platform-releases", {method: "POST", headers: {"Idempotency-Key": crypto.randomUUID()}, body: JSON.stringify(document)});
  attestBinding = (id: string, document: unknown) => this.request(`/bindings/${id}/attestations`, {method: "POST", headers: {"Idempotency-Key": crypto.randomUUID()}, body: JSON.stringify(document)});
  retireBindingResource = (kind: "bindings" | "binding-sets" | "platform-releases", id: string) => this.request(`/${kind}/${id}/retire`, {method: "POST"});

  releases = (agent: string) => this.request<EnvironmentRelease[]>(`/agents/${agent}/releases?limit=100`);
  releaseDetail = (id: string) => this.request<ReleaseDetail>(`/releases/${id}`);
  requestRelease = (version: string, body: {environment: BindingEnvironment; revision_id: string; approval_id: string; assertion_id?: string}) => this.request<EnvironmentRelease>(`/versions/${version}/releases`, {method: "POST", headers: {"Idempotency-Key": crypto.randomUUID()}, body: JSON.stringify(body)});
  cancelRelease = (id: string) => this.request<EnvironmentRelease>(`/releases/${id}/cancel`, {method: "POST"});
  rollout = (agent: string, env: BindingEnvironment) => this.request<RolloutRevision>(`/agents/${agent}/environments/${env}/rollout`);
  changeRollout = (agent: string, env: BindingEnvironment, action: string, expected_generation: number, release_id?: string) => this.request<RolloutRevision>(`/agents/${agent}/environments/${env}/rollout`, {method: "POST", body: JSON.stringify({action, expected_generation, ...(release_id ? {release_id} : {})})});
  rolloutHistory = (agent: string) => this.request<RolloutRevision[]>(`/agents/${agent}/rollout-history`);
}
