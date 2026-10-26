export type Agent = { id: string; name: string; description: string; owner: string; archived: boolean; created_at: string; updated_at: string };
export type Version = { id: string; agent_id: string; number: number; state: string; frozen: boolean; content_format: "LEGACY_CONFIGURATION" | "AGENT_MANIFEST"; manifest_schema_version?: number | null; configuration?: Record<string, unknown> | null; created_at: string };
export type Manifest = {
  description: string; system_prompt: string;
  model: { provider: string; model: string; parameters: Record<string, unknown> };
  capabilities: { key: string; description: string }[];
  routing: { topics: string[]; positive_utterances: string[]; negative_utterances: string[]; required_entities: string[]; optional_entities: string[]; boundaries: string[] };
  tool_dependencies: string[]; data_source_dependencies: string[];
  input_schema_ref: string; output_schema_ref: string;
  permissions: Record<string, unknown>; risk: Record<string, unknown>;
};
export type ManifestRecord = { agent_id: string; agent_name: string; version_id: string; version_number: number; lifecycle_state: string; frozen: boolean; manifest_schema_version: number; manifest: Manifest };
export type PermissionSet = { subject: string; agent_id?: string; roles: string[]; permissions: string[] };
export type RoleAssignment = { id: string; subject: string; role: string; scope_type: string; scope_id: string; agent_id?: string | null; created_at: string };
export type Review = { id: string; request_id: string; stage: string; outcome: string; actor: string; reason: string; created_at: string };
export type Decision = { id: string; request_id: string; outcome: string; actor: string; reason: string; created_at: string };
export type Promotion = { id: string; version_id: string; source: string; target: string; status: string; requested_by: string; created_at: string; decision?: Decision | null; reviews?: Review[] };
export type RegistryEntry = { verification?: string; release_id?: string | null; entry_id?: string; id?: string; environment: string; capability_key: string; provider_type: string; provider_id: string; provider_version: number; version_id: string; input_schema_ref: string; output_schema_ref: string; routing: Record<string, unknown>; status: string; published_at: string };
export type AuditEvent = { id: string; actor: string; action: string; entity_id: string; scope_type: string; scope_id: string; details: Record<string, unknown>; created_at: string };
export type DatasetVersion = { id: string; dataset_id: string; dataset_name: string; number: number; purpose: string; visibility: "VISIBLE" | "HIDDEN"; status: string; content_hash: string; case_count: number };
export type SuiteVersion = { id: string; suite_id: string; suite_name: string; number: number; visibility: "VISIBLE" | "HIDDEN"; content_hash: string; evaluator_version_ids: string[]; aggregation?: Record<string, unknown> };
export type RunMetric = { id: string; metric_key: string; value: number; sample_count: number; aggregation: string; unit?: string | null };
export type MetricComparison = { metric_key: string; candidate: number; baseline: number; delta: number; unit?: string | null };
export type EvaluationRun = { id: string; target_type: string; target_version_id: string; agent_id: string; state: string; classification: "VISIBLE" | "HIDDEN"; submitted_by: string; created_at: string; started_at?: string | null; finished_at?: string | null; dataset_version_id?: string; suite_version_id?: string; baseline_run_id?: string | null; total_cases?: number; materialized_cases?: number; materialization_cursor?: number; completed_cases?: number; failed_cases?: number; metrics: RunMetric[]; comparison?: MetricComparison[] | null; certification_summary?: string; snapshot_hash?:string; context_revision_id?:string; cancellation_requested?:boolean; evidence_eligibility?:string; quality_observations_published?:boolean };
export type EvaluationCaseResult = { id: string; case_key: string; ordinal: number; state: string; input: Record<string, unknown>; reference?: Record<string, unknown> | null; output?: unknown; latency_ms?: number; error_category?: string | null; error_message?: string | null; results: { id: string; metric_key: string; score: number; passed: boolean; details: Record<string, unknown> }[]; attempts: { id: string; number: number; phase: string; state: string; failure_category?: string | null; retryable: boolean }[] };
export interface PolicySummary { id: string; number: number; status: string }
export interface AssessmentSummary { id: string; request_id: string; status: string; restricted: boolean }
export interface AssessmentDetail extends AssessmentSummary { original_outcome: string; events: {id: string; kind: string; created_at: string; replacement_id: string | null}[]; policy_version_id: string | null; fingerprint: string; evidence: Record<string, unknown>; gates: {id: string; status: string; reason: string; hard: boolean; value?: string; threshold?: string}[]; valid_until: string }
export interface CertificateSummary { id: string; version_id: string; status: string; expires_at: string }

export type BindingEnvironment = "DEV" | "UAT" | "STAGING" | "PROD";
export interface BindingSummary { id: string; dependency: string; environment: BindingEnvironment; number: number; status: string; allowed_operations: string[]; assurance: string }
export interface BindingSetSummary { id: string; environment: BindingEnvironment; number: number; status: string; required_capabilities: string[] }
export interface PlatformSummary { id: string; component: "STUDIO" | "RUNTIME"; artifact_digest: string; tag: string; status: string; capabilities: string[] }
export interface EnvironmentSelection { id: string; generation: number; binding_set_id: string; studio_release_id: string; runtime_release_id: string; enabled_capabilities: string[] }
export interface BindingValidation { id: string; revision_id: string; outcome: string; blockers: string[]; expires_at: string }
export interface ContextAssertion { id: string; revision_id: string; status: string; expires_at: string }

export interface EnvironmentRelease {id: string; agent_id: string; version_id: string; environment: BindingEnvironment; revision_id: string; approval_id: string; assertion_id: string | null; desired: string; observed_state: string; observed: {phase?: string; outcome?: string; assurance?: string}; assurance: string; customer_allocation: number; deadline_at: string; eligible: boolean; blocker: string | null}
export interface ReleaseDetail extends EnvironmentRelease {events: {id: string; kind: string; created_at: string; details: Record<string, unknown>}[]}
export interface RolloutRevision {id: string; generation: number; environment: BindingEnvironment; primary_id: string | null; candidate_id: string | null; allocation: number; action: string; authorized_by: string; eligible_primary?: boolean}
