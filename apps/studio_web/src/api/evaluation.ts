export type EvaluationDataset = {
  id: string;
  name: string;
  description: string;
  purpose: string;
  visibility: "VISIBLE" | "HIDDEN";
  created_at: string;
};
export type NamedAsset = {
  id: string;
  name: string;
  description: string;
  created_at: string;
};
export type DatasetCase = {
  id: string;
  case_key: string;
  ordinal: number;
  input: Record<string, unknown>;
  reference: Record<string, unknown> | null;
  case_metadata: Record<string, unknown>;
};
export type EvaluatorVersion = {
  id: string;
  evaluator_id: string;
  number: number;
  metric_key: string;
  family: string;
  configuration: Record<string, unknown>;
  requires_reference: boolean;
  visibility: "VISIBLE" | "HIDDEN";
  severity: string;
  adapter_key: string;
  content_hash: string;
};
export type EvaluatorPlugin = {
  key: string;
  family: string;
  requires_reference: boolean;
  assurance: string;
  configuration_schema: {
    properties: Record<
      string,
      {
        type?: string;
        default?: unknown;
        items?: { type: string };
        minimum?: number;
        maximum?: number;
        title?: string;
      }
    >;
  };
};
export type EvaluationSubmission = {
  target_version_id: string;
  dataset_version_id: string;
  suite_version_id: string;
  baseline_run_id?: string;
  context_revision_id?: string;
};
export type EvaluationArtifact = {
  id: string;
  kind: string;
  media_type: string;
  size_bytes: number;
  content_hash: string;
  case_execution_id: string | null;
};
export const activeEvaluation = new Set([
  "MATERIALIZING",
  "QUEUED",
  "RUNNING",
  "CANCELLING",
]);
