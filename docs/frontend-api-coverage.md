# Frontend API coverage ledger

Source review: 2026-10-25 at `3d86bdba4f5c47462401587271f07b91f5ddb4f1`.
Sources: [main.py](../services/studio_api/main.py), [runtime_api.py](../services/studio_api/runtime_api.py), [promotion_api.py](../services/studio_api/promotion_api.py), [release_api.py](../services/studio_api/release_api.py), [binding_api.py](../services/studio_api/binding_api.py), [evaluation_api.py](../services/studio_api/evaluation_api.py).
111 application route declarations were inspected (framework documentation routes excluded).
Current references come from [client.ts](../apps/studio_web/src/api/client.ts) and page/component
call sites. A client method or existing panel does not prove a complete user journey.
“Missing” means no corresponding client method was found in this review. Shared generic
retirement and audit helpers were checked separately. The original planning pass executed no browser tests. The 006.1/006.2 closure below records real Chromium verification.

For each row, its owner task must replace **Pending** with the actual permission/visibility
contract and named verification test, and update the screen link when routes move.
An endpoint can be a compatibility alias or operational probe without its own button:
record that disposition and test equivalent workflow semantics rather than duplicate UI.
The health endpoint is an operational probe; it requires no ordinary-user action.
Review aggregate responses as well: a missing dedicated GET can already be represented in
an aggregate screen, but must still be explicitly accounted for.

| Method and route | Existing client | Existing screen/component | Task | Permission/test closure |
|---|---|---|---|---|
| `GET /health` | Missing | No direct call site | 006.4 | Pending |
| `POST /agents` | `createAgent` | [WebMcpTools.tsx](../apps/studio_web/src/components/WebMcpTools.tsx), [Agents.tsx](../apps/studio_web/src/pages/Agents.tsx) | 006.4 | Pending |
| `GET /agents` | `agents` | [WebMcpTools.tsx](../apps/studio_web/src/components/WebMcpTools.tsx), [Agents.tsx](../apps/studio_web/src/pages/Agents.tsx), [Dashboard.tsx](../apps/studio_web/src/pages/Dashboard.tsx) | 006.4 | Pending |
| `GET /agents/{id}` | `agent` | [WebMcpTools.tsx](../apps/studio_web/src/components/WebMcpTools.tsx), [Agents.tsx](../apps/studio_web/src/pages/Agents.tsx), [AgentDetail.tsx](../apps/studio_web/src/pages/AgentDetail.tsx), [Dashboard.tsx](../apps/studio_web/src/pages/Dashboard.tsx) | 006.4 | Pending |
| `PATCH /agents/{id}` | Missing | No direct call site | 006.4 | Pending |
| `DELETE /agents/{id}` | `archiveAgent` | [AgentDetail.tsx](../apps/studio_web/src/pages/AgentDetail.tsx) | 006.4 | Pending |
| `POST /agents/{id}/versions` | `createVersion` | [CreateVersion.tsx](../apps/studio_web/src/pages/CreateVersion.tsx) | 006.4 | Pending |
| `GET /agents/{id}/versions` | `versions` | [AgentDetail.tsx](../apps/studio_web/src/pages/AgentDetail.tsx) | 006.4 | Pending |
| `GET /versions/{id}` | `version` | [VersionDetail.tsx](../apps/studio_web/src/pages/VersionDetail.tsx), [AgentDetail.tsx](../apps/studio_web/src/pages/AgentDetail.tsx) | 006.4 | Pending |
| `PATCH /versions/{id}` | Missing | No direct call site | 006.4 | Pending |
| `GET /versions/{id}/manifest` | `manifest` | [VersionDetail.tsx](../apps/studio_web/src/pages/VersionDetail.tsx) | 006.4 | Pending |
| `PATCH /versions/{id}/manifest` | `updateManifest` | [VersionDetail.tsx](../apps/studio_web/src/pages/VersionDetail.tsx) | 006.4 | Pending |
| `DELETE /versions/{id}` | Missing | No direct call site | 006.4 | Pending |
| `POST /versions/{id}/promotions` | `requestPromotion` | [VersionDetail.tsx](../apps/studio_web/src/pages/VersionDetail.tsx) | 006.3 | Pending |
| `GET /versions/{id}/promotions` | `promotions` | [VersionDetail.tsx](../apps/studio_web/src/pages/VersionDetail.tsx) | 006.3 | Pending |
| `GET /promotions/{id}` | Missing | No direct call site | 006.3 | Pending |
| `POST /promotions/{id}/decision` | `decide` | [PromotionPolicyPanel.tsx](../apps/studio_web/src/components/PromotionPolicyPanel.tsx) | 006.3 | Pending |
| `GET /audit-events` | `audit` | [Dashboard.tsx](../apps/studio_web/src/pages/Dashboard.tsx), [Audit.tsx](../apps/studio_web/src/pages/Audit.tsx) | 006.4 | Pending |
| `GET /agents/{id}/roles` | `roles` | [AgentDetail.tsx](../apps/studio_web/src/pages/AgentDetail.tsx) | 006.4 | Pending |
| `POST /agents/{id}/roles` | `grantRole` | [AgentDetail.tsx](../apps/studio_web/src/pages/AgentDetail.tsx) | 006.4 | Pending |
| `DELETE /agents/{id}/roles/{assignment_id}` | `revokeRole` | [AgentDetail.tsx](../apps/studio_web/src/pages/AgentDetail.tsx) | 006.4 | Pending |
| `GET /agents/{id}/permissions/me` | `permissions` | [VersionDetail.tsx](../apps/studio_web/src/pages/VersionDetail.tsx), [AgentDetail.tsx](../apps/studio_web/src/pages/AgentDetail.tsx) | 006.4 | Pending |
| `GET /permissions/me` | `platformPermissions` | [Registry.tsx](../apps/studio_web/src/pages/Registry.tsx), [Agents.tsx](../apps/studio_web/src/pages/Agents.tsx) | 006.4 | Pending |
| `GET /role-assignments` | Missing | No direct call site | 006.4 | Pending |
| `POST /role-assignments` | Missing | No direct call site | 006.4 | Pending |
| `DELETE /role-assignments/{id}` | Missing | No direct call site | 006.4 | Pending |
| `POST /promotions/{id}/reviews` | `review` | [VersionDetail.tsx](../apps/studio_web/src/pages/VersionDetail.tsx) | 006.3 | Pending |
| `GET /promotions/{id}/reviews` | Missing | No direct call site | 006.3 | Pending |
| `POST /versions/{id}/registry/{environment}` | `publish` | [PromotionPolicyPanel.tsx](../apps/studio_web/src/components/PromotionPolicyPanel.tsx), [VersionDetail.tsx](../apps/studio_web/src/pages/VersionDetail.tsx), [BindingPanel.tsx](../apps/studio_web/src/components/BindingPanel.tsx) | 006.3 | Pending |
| `GET /registry/capabilities` | `registry` | [Registry.tsx](../apps/studio_web/src/pages/Registry.tsx), [Dashboard.tsx](../apps/studio_web/src/pages/Dashboard.tsx) | 006.3 | Pending |
| `GET /registry/capabilities/{environment}/{capability_key}` | Missing | No direct call site | 006.3 | Pending |
| `GET /registry/entries/{id}` | Missing | No direct call site | 006.3 | Pending |
| `POST /registry/entries/{id}/status` | `retire` | [Registry.tsx](../apps/studio_web/src/pages/Registry.tsx), [BindingPanel.tsx](../apps/studio_web/src/components/BindingPanel.tsx) | 006.3 | Pending |
| `POST /runtime/requests` | `submitRuntime` | [Runtime.tsx](../apps/studio_web/src/pages/Runtime.tsx) | 006.1 | Owner + consume/preview; test_runtime_api_replay_requires_header_and_returns_200_or_202; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `POST /runtime/requests/{id}/clarifications` | `submitRuntime(parent)` | [Runtime.tsx](../apps/studio_web/src/pages/Runtime.tsx) | 006.1 | Owner-only full child input; test_runtime_clarification_creates_owned_idempotent_child; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `GET /runtime/requests/{id}` | `runtimeDetail` | [Runtime.tsx](../apps/studio_web/src/pages/Runtime.tsx) | 006.1 | Owner + current scopes; test_owner_history_detail_pagination_and_current_permissions; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `GET /runtime/metrics` | Missing | No direct call site | 006.4 | Pending |
| `GET /promotions/{id}/readiness` | `promotionReadiness` | [PromotionPolicyPanel.tsx](../apps/studio_web/src/components/PromotionPolicyPanel.tsx) | 006.3 | Pending |
| `POST /promotion-policies` | `publishPolicy` | [PromotionPolicyPanel.tsx](../apps/studio_web/src/components/PromotionPolicyPanel.tsx) | 006.3 | Pending |
| `GET /promotion-policies` | `promotionPolicies` | [PromotionPolicyPanel.tsx](../apps/studio_web/src/components/PromotionPolicyPanel.tsx) | 006.3 | Pending |
| `GET /promotion-policies/{id}/detail` | `policyDetail` | No direct call site | 006.3 | Pending |
| `POST /promotion-policies/{id}/activate` | `activatePolicy` | [PromotionPolicyPanel.tsx](../apps/studio_web/src/components/PromotionPolicyPanel.tsx) | 006.3 | Pending |
| `POST /promotion-policies/{id}/revoke` | `revokePolicy` | [PromotionPolicyPanel.tsx](../apps/studio_web/src/components/PromotionPolicyPanel.tsx) | 006.3 | Pending |
| `POST /versions/{id}/governed-risk` | `approveRisk` | [PromotionPolicyPanel.tsx](../apps/studio_web/src/components/PromotionPolicyPanel.tsx) | 006.3 | Pending |
| `POST /promotions/{id}/assess` | `assessPromotion` | [PromotionPolicyPanel.tsx](../apps/studio_web/src/components/PromotionPolicyPanel.tsx) | 006.3 | Pending |
| `GET /promotions/{id}/assessments` | `assessments` | [PromotionPolicyPanel.tsx](../apps/studio_web/src/components/PromotionPolicyPanel.tsx) | 006.3 | Pending |
| `GET /policy-assessments/{id}/detail` | `assessmentDetail` | [PromotionPolicyPanel.tsx](../apps/studio_web/src/components/PromotionPolicyPanel.tsx) | 006.3 | Pending |
| `POST /versions/{id}/certification-runs` | `launchCertification` | [PromotionPolicyPanel.tsx](../apps/studio_web/src/components/PromotionPolicyPanel.tsx) | 006.3 | Pending |
| `PUT /agents/{id}/certification-limit` | Missing | No direct call site | 006.3 | Pending |
| `GET /versions/{id}/certificates` | `certificates` | [PromotionPolicyPanel.tsx](../apps/studio_web/src/components/PromotionPolicyPanel.tsx) | 006.3 | Pending |
| `GET /certificates/{id}/detail` | `certificateDetail` | [PromotionPolicyPanel.tsx](../apps/studio_web/src/components/PromotionPolicyPanel.tsx) | 006.3 | Pending |
| `POST /certificates/{id}/revoke` | `revokeCertificate` | [PromotionPolicyPanel.tsx](../apps/studio_web/src/components/PromotionPolicyPanel.tsx) | 006.3 | Pending |
| `POST /promotion-exceptions` | `createException` | [PromotionPolicyPanel.tsx](../apps/studio_web/src/components/PromotionPolicyPanel.tsx) | 006.3 | Pending |
| `POST /promotion-exceptions/{id}/approve` | `approveException` | [PromotionPolicyPanel.tsx](../apps/studio_web/src/components/PromotionPolicyPanel.tsx) | 006.3 | Pending |
| `GET /promotions/{id}/exceptions` | `exceptions` | [PromotionPolicyPanel.tsx](../apps/studio_web/src/components/PromotionPolicyPanel.tsx) | 006.3 | Pending |
| `POST /promotion-exceptions/{id}/revoke` | Missing | No direct call site | 006.3 | Pending |
| `POST /versions/{id}/releases` | `requestRelease` | [ReleasePanel.tsx](../apps/studio_web/src/components/ReleasePanel.tsx) | 006.3 | Pending |
| `GET /agents/{id}/releases` | `releases` | [ReleasePanel.tsx](../apps/studio_web/src/components/ReleasePanel.tsx) | 006.3 | Pending |
| `GET /releases/{id}` | `releaseDetail` | [ReleasePanel.tsx](../apps/studio_web/src/components/ReleasePanel.tsx) | 006.3 | Pending |
| `POST /releases/{id}/cancel` | `cancelRelease` | [ReleasePanel.tsx](../apps/studio_web/src/components/ReleasePanel.tsx) | 006.3 | Pending |
| `POST /agents/{id}/environments/{environment}/rollout` | `changeRollout` | [ReleasePanel.tsx](../apps/studio_web/src/components/ReleasePanel.tsx) | 006.3 | Pending |
| `GET /agents/{id}/environments/{environment}/rollout` | `rollout` | [ReleasePanel.tsx](../apps/studio_web/src/components/ReleasePanel.tsx) | 006.3 | Pending |
| `GET /agents/{id}/rollout-history` | `rolloutHistory` | [ReleasePanel.tsx](../apps/studio_web/src/components/ReleasePanel.tsx) | 006.3 | Pending |
| `GET /agents/{id}/environments/{environment}/simulated-route` | Missing | No direct call site | 006.3 | Pending |
| `GET /agents/{id}/release-metrics` | Missing | No direct call site | 006.4 | Pending |
| `POST /agents/{id}/bindings` | `publishBinding` | [BindingPanel.tsx](../apps/studio_web/src/components/BindingPanel.tsx) | 006.3 | Pending |
| `GET /agents/{id}/bindings` | `bindings` | [BindingPanel.tsx](../apps/studio_web/src/components/BindingPanel.tsx) | 006.3 | Pending |
| `GET /bindings/{id}/detail` | Missing | No direct call site | 006.3 | Pending |
| `POST /bindings/{id}/attestations` | `attestBinding` | [BindingPanel.tsx](../apps/studio_web/src/components/BindingPanel.tsx) | 006.3 | Pending |
| `POST /binding-attestations/{id}/revoke` | Missing | No direct call site | 006.3 | Pending |
| `POST /agents/{id}/binding-sets` | `publishBindingSet` | [BindingPanel.tsx](../apps/studio_web/src/components/BindingPanel.tsx) | 006.3 | Pending |
| `GET /agents/{id}/binding-sets` | `bindingSets` | [BindingPanel.tsx](../apps/studio_web/src/components/BindingPanel.tsx) | 006.3 | Pending |
| `POST /bindings/{id}/retire` | `retireBindingResource` | [BindingPanel.tsx](../apps/studio_web/src/components/BindingPanel.tsx) | 006.3 | Pending |
| `POST /binding-sets/{id}/retire` | `retireBindingResource` | [BindingPanel.tsx](../apps/studio_web/src/components/BindingPanel.tsx) | 006.3 | Pending |
| `POST /platform-releases` | `publishPlatform` | [BindingPanel.tsx](../apps/studio_web/src/components/BindingPanel.tsx) | 006.3 | Pending |
| `GET /platform-releases` | `platformReleases` | [BindingPanel.tsx](../apps/studio_web/src/components/BindingPanel.tsx) | 006.3 | Pending |
| `POST /platform-releases/{id}/retire` | `retireBindingResource` | [BindingPanel.tsx](../apps/studio_web/src/components/BindingPanel.tsx) | 006.3 | Pending |
| `PUT /agents/{id}/environments/{environment}/selection` | `selectEnvironment` | [BindingPanel.tsx](../apps/studio_web/src/components/BindingPanel.tsx) | 006.3 | Pending |
| `GET /agents/{id}/environments/{environment}/selection` | `environmentSelection` | [BindingPanel.tsx](../apps/studio_web/src/components/BindingPanel.tsx) | 006.3 | Pending |
| `POST /versions/{id}/binding-validations` | `validateBindings` | [BindingPanel.tsx](../apps/studio_web/src/components/BindingPanel.tsx) | 006.3 | Pending |
| `GET /versions/{id}/binding-validations` | `bindingValidations` | [BindingPanel.tsx](../apps/studio_web/src/components/BindingPanel.tsx) | 006.3 | Pending |
| `GET /agents/{id}/binding-metrics` | Missing | No direct call site | 006.4 | Pending |
| `POST /versions/{id}/context-assertions` | `assertContext` | [BindingPanel.tsx](../apps/studio_web/src/components/BindingPanel.tsx) | 006.3 | Pending |
| `GET /versions/{id}/context-assertions` | `contextAssertions` | [BindingPanel.tsx](../apps/studio_web/src/components/BindingPanel.tsx) | 006.3 | Pending |
| `POST /context-assertions/{id}/revoke` | `revokeContext` | [BindingPanel.tsx](../apps/studio_web/src/components/BindingPanel.tsx) | 006.3 | Pending |
| `POST /evaluation-datasets` | `createDataset` | [EvaluationAssets.tsx](../apps/studio_web/src/pages/EvaluationAssets.tsx) | 006.2 | Asset manage; test_asset_pages_drafts_and_empty_definition_recovery; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `GET /evaluation-datasets` | `datasets` | [EvaluationAssets.tsx](../apps/studio_web/src/pages/EvaluationAssets.tsx) | 006.2 | Summary + hidden filtering; test_asset_pages_drafts_and_empty_definition_recovery; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `GET /evaluation-datasets/{id}` | Not called: compatibility aggregate | [EvaluationAssets.tsx](../apps/studio_web/src/pages/EvaluationAssets.tsx) | 006.2 | Unbounded aggregate intentionally replaced by paginated datasetVersions/datasetCases; test_asset_pages_drafts_and_empty_definition_recovery; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `POST /evaluation-datasets/{id}/versions` | `createDatasetVersion` | [EvaluationAssets.tsx](../apps/studio_web/src/pages/EvaluationAssets.tsx) | 006.2 | Asset manage; test_asset_pages_drafts_and_empty_definition_recovery; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `POST /dataset-versions/{id}/cases` | `addDatasetCase` | [EvaluationAssets.tsx](../apps/studio_web/src/pages/EvaluationAssets.tsx) | 006.2 | Draft + asset manage; test_dataset_hash_order_and_version_immutability; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `GET /dataset-versions` | `datasetVersions` | [EvaluationAssets.tsx](../apps/studio_web/src/pages/EvaluationAssets.tsx) | 006.2 | Published default; bounded parent/status filters; test_asset_pages_drafts_and_empty_definition_recovery; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `GET /dataset-versions/{id}/cases` | `datasetCases` | [EvaluationAssets.tsx](../apps/studio_web/src/pages/EvaluationAssets.tsx) | 006.2 | Hidden boundary + bounded cases; test_hidden_assets_and_case_evidence_never_cross_builder_boundary; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `POST /dataset-versions/{id}/publish` | `publishDataset` | [EvaluationAssets.tsx](../apps/studio_web/src/pages/EvaluationAssets.tsx) | 006.2 | Asset manage; immutable publication; test_dataset_hash_order_and_version_immutability; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `POST /evaluators` | `createEvaluator` | [EvaluationAssets.tsx](../apps/studio_web/src/pages/EvaluationAssets.tsx) | 006.2 | Visible asset manage; test_plugin_metadata_and_malformed_config_rejected_before_publish; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `GET /evaluators` | `evaluators` | [EvaluationAssets.tsx](../apps/studio_web/src/pages/EvaluationAssets.tsx) | 006.2 | Visible versions or own empty definitions; test_asset_pages_drafts_and_empty_definition_recovery; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `POST /evaluators/{id}/versions` | `createEvaluatorVersion` | [EvaluationAssets.tsx](../apps/studio_web/src/pages/EvaluationAssets.tsx) | 006.2 | Trusted plugin/config validation; test_plugin_metadata_and_malformed_config_rejected_before_publish; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `GET /evaluator-versions` | `evaluatorVersions` | [EvaluationAssets.tsx](../apps/studio_web/src/pages/EvaluationAssets.tsx) | 006.2 | Summary + hidden filtering; test_plugin_metadata_and_malformed_config_rejected_before_publish; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `GET /evaluator-versions/{id}` | `evaluatorVersion (API consumers)` | [EvaluationAssets.tsx](../apps/studio_web/src/pages/EvaluationAssets.tsx) | 006.2 | Screen detail uses equivalent immutable record from evaluatorVersions; test_hidden_assets_and_case_evidence_never_cross_builder_boundary; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `POST /evaluation-suites` | `createSuite` | [EvaluationAssets.tsx](../apps/studio_web/src/pages/EvaluationAssets.tsx) | 006.2 | Visible asset manage; test_asset_pages_drafts_and_empty_definition_recovery; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `GET /evaluation-suites` | `suites` | [EvaluationAssets.tsx](../apps/studio_web/src/pages/EvaluationAssets.tsx) | 006.2 | Visible versions or own empty definitions; test_asset_pages_drafts_and_empty_definition_recovery; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `POST /evaluation-suites/{id}/versions` | `createSuiteVersion` | [EvaluationAssets.tsx](../apps/studio_web/src/pages/EvaluationAssets.tsx) | 006.2 | Immutable evaluator composition; browser author/launch journey; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `GET /evaluation-suite-versions` | `suiteVersions` | [EvaluationAssets.tsx](../apps/studio_web/src/pages/EvaluationAssets.tsx) | 006.2 | Summary + hidden filtering; browser author/launch journey; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `GET /evaluation-suite-versions/{id}` | Not called: equivalent immutable projection | [EvaluationAssets.tsx](../apps/studio_web/src/pages/EvaluationAssets.tsx) | 006.2 | Screen detail/composition uses suiteVersions record; test_dataset_hash_order_and_version_immutability; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `POST /evaluation-runs` | `submitEvaluation` | [EvaluationRuns.tsx](../apps/studio_web/src/pages/EvaluationRuns.tsx) | 006.2 | Exact frozen input + key; test_real_worker_case_artifact_pages_safe_download_and_exact_retry; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `GET /versions/{id}/evaluation-runs` | `evaluationRuns` | [EvaluationRuns.tsx](../apps/studio_web/src/pages/EvaluationRuns.tsx) | 006.2 | Scoped summary + bounded baseline selector; test_baseline_compatibility_and_metric_deltas; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `GET /evaluation-runs/{id}` | `evaluationRun` | [EvaluationRuns.tsx](../apps/studio_web/src/pages/EvaluationRuns.tsx) | 006.2 | Scoped/restricted projection; test_workspace_run_scope_hidden_summary_and_current_revocation; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `GET /evaluation-runs/{id}/cases` | `evaluationCases` | [EvaluationRuns.tsx](../apps/studio_web/src/pages/EvaluationRuns.tsx) | 006.2 | Current detail permission; test_real_worker_case_artifact_pages_safe_download_and_exact_retry; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `POST /evaluation-runs/{id}/cancel` | `cancelEvaluation` | [EvaluationRuns.tsx](../apps/studio_web/src/pages/EvaluationRuns.tsx) | 006.2 | Cancellation request; completed evidence retained; test_cancellation_and_stale_worker_fencing; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `POST /evaluation-runs/{id}/execution-grant/revoke` | Missing | No direct call site | 006.4 | Pending |
| `GET /evaluation-artifacts/{id}` | `downloadEvaluationArtifact` | [EvaluationRuns.tsx](../apps/studio_web/src/pages/EvaluationRuns.tsx) | 006.2 | Run + item classification and integrity; test_real_worker_case_artifact_pages_safe_download_and_exact_retry; [browser tests](../apps/studio_web/e2e/workspaces.spec.ts) |
| `GET /evaluation-operations/metrics` | Missing | No direct call site | 006.4 | Pending |

## New contracts to track during implementation

- 006.1: owner-scoped runtime history, safe trace/detail metadata and parent/child navigation.
- 006.2: bounded evaluation discovery/plugin metadata only where existing APIs cannot serve the UI.
- 006.3: bounded promotion inbox, safe selectors/readiness and attestation/history reads as needed.
- 006.4: scoped overview summaries, explicit version derivation lineage and remaining operations projections.
- 006.5: export snapshot, portable mappings, prepare preview, confirm and import receipt/status.

These are planned contracts, not existing endpoints. Add actual method/path, permission and
test rows as each is implemented. Keep hidden evaluation data out of every new projection.

## 006.1 implementation checkpoint
Runtime owner list/detail/submit/clarification are connected through
[StudioApi](../apps/studio_web/src/api/client.ts) to
[Run](../apps/studio_web/src/pages/Runtime.tsx), covered by
[runtime components](../apps/studio_web/src/test/runtime.test.tsx) and
[owner projection tests](../services/studio_api/tests/test_runtime_workspace.py).
New GET /runtime/requests and GET /workspace-permissions/me are bounded/permission-only
projections. Detail adds typed safe event metadata and bounded parent/child navigation.
Browser journey remains unverified due to browser tool initialization failure.

## 006.2 implementation checkpoint

Dataset, draft/version/case/publication, evaluator/plugin/version and suite/version
routes are connected via [StudioApi](../apps/studio_web/src/api/client.ts) and
[asset screens](../apps/studio_web/src/pages/EvaluationAssets.tsx).
The version panel links into [run launch and inspection](../apps/studio_web/src/pages/EvaluationRuns.tsx).
Added GET /evaluator-plugins, GET /evaluation-runs, GET /evaluation-runs/{id}/artifacts;
extended asset version lists with bounded parent/status filters. Artifact content is
fetched through authorized GET /evaluation-artifacts/{id}, never a storage URL.
Tests: [backend](../services/studio_api/tests/test_evaluation_workspace.py),
[components](../apps/studio_web/src/test/evaluation-workspace.test.tsx),
[real local browser](../apps/studio_web/e2e/workspaces.spec.ts).

## Added projection contracts (006.1/006.2)

| Route | Client/screen | Authority and verification |
|---|---|---|
| GET /workspace-permissions/me | workspacePermissions / Shell | Existing permission union, grants nothing; test_runtime_consumer_workspace_permissions_are_not_studio_grants |
| GET /runtime/requests | runtimeHistory / Runtime | Bounded owner scan and current scopes; test_owner_history_detail_pagination_and_current_permissions |
| GET /evaluator-plugins | evaluatorPlugins / EvaluationAssets | Summary permission, fixed trusted schemas; test_plugin_metadata_and_malformed_config_rejected_before_publish |
| GET /evaluation-runs | allEvaluationRuns / EvaluationRuns | SQL scope filter + restricted summary; test_workspace_run_scope_hidden_summary_and_current_revocation |
| GET /evaluation-runs/{id}/artifacts | evaluationArtifacts / EvaluationRuns | Bounded, scoped, no store_key; test_real_worker_case_artifact_pages_safe_download_and_exact_retry |

Direct aggregate/detail GETs marked equivalent above are intentional noninteractive
dispositions: the same immutable record is already delivered by a bounded version
list, rather than fetching an unbounded dataset aggregate. Endpoint presence is not
misrepresented as a second screen. Remaining Pending rows belong to 006.3/006.4.

Concrete backend sources: [runtime workspace tests](../services/studio_api/tests/test_runtime_workspace.py),
[runtime lifecycle tests](../services/studio_api/tests/test_runtime_lifecycle.py),
[evaluation workspace tests](../services/studio_api/tests/test_evaluation_workspace.py),
[evaluation regression tests](../services/studio_api/tests/test_evaluation.py).
