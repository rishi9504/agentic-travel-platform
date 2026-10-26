# Frontend API coverage ledger

Source review: 2026-10-25 at `3d86bdba4f5c47462401587271f07b91f5ddb4f1`.
Sources: [main.py](../services/studio_api/main.py), [runtime_api.py](../services/studio_api/runtime_api.py), [promotion_api.py](../services/studio_api/promotion_api.py), [release_api.py](../services/studio_api/release_api.py), [binding_api.py](../services/studio_api/binding_api.py), [evaluation_api.py](../services/studio_api/evaluation_api.py).
111 application route declarations were inspected (framework documentation routes excluded).
Current references come from [client.ts](../apps/studio_web/src/api/client.ts) and page/component
call sites. A client method or existing panel does not prove a complete user journey.
“Missing” means no corresponding client method was found in this review. Shared generic
retirement and audit helpers were checked separately. No browser tests were executed here.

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
| `POST /runtime/requests` | Missing | No direct call site | 006.1 | Pending |
| `POST /runtime/requests/{id}/clarifications` | Missing | No direct call site | 006.1 | Pending |
| `GET /runtime/requests/{id}` | Missing | No direct call site | 006.1 | Pending |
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
| `POST /evaluation-datasets` | Missing | No direct call site | 006.2 | Pending |
| `GET /evaluation-datasets` | Missing | No direct call site | 006.2 | Pending |
| `GET /evaluation-datasets/{id}` | Missing | No direct call site | 006.2 | Pending |
| `POST /evaluation-datasets/{id}/versions` | Missing | No direct call site | 006.2 | Pending |
| `POST /dataset-versions/{id}/cases` | Missing | No direct call site | 006.2 | Pending |
| `GET /dataset-versions` | `datasetVersions` | [EvaluationPanel.tsx](../apps/studio_web/src/components/EvaluationPanel.tsx) | 006.2 | Pending |
| `GET /dataset-versions/{id}/cases` | Missing | No direct call site | 006.2 | Pending |
| `POST /dataset-versions/{id}/publish` | Missing | No direct call site | 006.2 | Pending |
| `POST /evaluators` | Missing | No direct call site | 006.2 | Pending |
| `GET /evaluators` | Missing | No direct call site | 006.2 | Pending |
| `POST /evaluators/{id}/versions` | Missing | No direct call site | 006.2 | Pending |
| `GET /evaluator-versions` | Missing | No direct call site | 006.2 | Pending |
| `GET /evaluator-versions/{id}` | Missing | No direct call site | 006.2 | Pending |
| `POST /evaluation-suites` | Missing | No direct call site | 006.2 | Pending |
| `GET /evaluation-suites` | Missing | No direct call site | 006.2 | Pending |
| `POST /evaluation-suites/{id}/versions` | Missing | No direct call site | 006.2 | Pending |
| `GET /evaluation-suite-versions` | `suiteVersions` | [EvaluationPanel.tsx](../apps/studio_web/src/components/EvaluationPanel.tsx) | 006.2 | Pending |
| `GET /evaluation-suite-versions/{id}` | Missing | No direct call site | 006.2 | Pending |
| `POST /evaluation-runs` | `submitEvaluation` | [EvaluationPanel.tsx](../apps/studio_web/src/components/EvaluationPanel.tsx) | 006.2 | Pending |
| `GET /versions/{id}/evaluation-runs` | `evaluationRuns` | [EvaluationPanel.tsx](../apps/studio_web/src/components/EvaluationPanel.tsx) | 006.2 | Pending |
| `GET /evaluation-runs/{id}` | `evaluationRun` | [EvaluationPanel.tsx](../apps/studio_web/src/components/EvaluationPanel.tsx) | 006.2 | Pending |
| `GET /evaluation-runs/{id}/cases` | `evaluationCases` | [EvaluationPanel.tsx](../apps/studio_web/src/components/EvaluationPanel.tsx) | 006.2 | Pending |
| `POST /evaluation-runs/{id}/cancel` | `cancelEvaluation` | [EvaluationPanel.tsx](../apps/studio_web/src/components/EvaluationPanel.tsx) | 006.2 | Pending |
| `POST /evaluation-runs/{id}/execution-grant/revoke` | Missing | No direct call site | 006.4 | Pending |
| `GET /evaluation-artifacts/{id}` | Missing | No direct call site | 006.2 | Pending |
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
