import type { BindingEnvironment } from "./types";
export type RuntimeInput = {
  query: string;
  environment: BindingEnvironment;
  entities: Record<string, string>;
};
export type RuntimeStatus =
  | "RUNNING"
  | "SUCCEEDED"
  | "PARTIAL"
  | "NEEDS_CLARIFICATION"
  | "BLOCKED"
  | "FAILED"
  | "INTERRUPTED";
export type Provenance = {
  release_id: string;
  version_id: string;
  revision_id: string;
  capability: string;
  invocation_id: string;
};
export type RuntimeOutput = {
  id: string;
  status: RuntimeStatus;
  mode:
    | "DIRECT_RESPONSE"
    | "DIRECT_TOOL"
    | "EXPERT"
    | "WORKFLOW"
    | "HUMAN"
    | null;
  answer: string;
  missing_entities: string[];
  evidence: (Provenance & {
    summary: string;
    satisfied: boolean;
    detour_minutes: number | null;
    assurance: string;
  })[];
  provenance: Provenance[];
  errors: { stage: string; code: string }[];
  calls: number;
  execution_calls: number;
  usage_tokens: number;
  replans: number;
  assurance: "LOCAL_SIMULATED";
};
export type RuntimeSummary = {
  id: string;
  status: RuntimeStatus;
  environment: BindingEnvironment;
  created_at: string;
};
export type RuntimeHistory = {
  items: RuntimeSummary[];
  offset: number;
  limit: number;
  next_offset: number | null;
};
export type RuntimeDetail = RuntimeOutput &
  RuntimeSummary & {
    parent_id: string | null;
    child_ids: string[];
    trace_limit: number;
    child_limit: number;
    trace: {
      id: string;
      created_at: string;
      node: string;
      status: string;
      elapsed_ms: number;
      code: string | null;
    }[];
  };
export const runtimeNodes = [
  ["request_processing", "Validate request"],
  ["query_classification", "Classify query"],
  ["intent_entity_extraction", "Extract intent and entities"],
  ["clarification_check", "Check missing information"],
  ["capability_retrieval", "Find eligible capabilities"],
  ["planner_router", "Choose execution plan"],
  ["execution", "Execute tools or experts"],
  ["evidence_aggregation", "Collect evidence"],
  ["result_evaluation", "Check result"],
  ["post_processing", "Prepare response"],
];
