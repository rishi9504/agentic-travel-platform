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
export type RegistryEntry = { entry_id?: string; id?: string; environment: string; capability_key: string; provider_type: string; provider_id: string; provider_version: number; version_id: string; input_schema_ref: string; output_schema_ref: string; routing: Record<string, unknown>; status: string; published_at: string };
export type AuditEvent = { id: string; actor: string; action: string; entity_id: string; scope_type: string; scope_id: string; details: Record<string, unknown>; created_at: string };
