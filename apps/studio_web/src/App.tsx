import { IdentityQueries } from "./components/IdentityQueries";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { ApiProvider } from "./api/ApiContext";
import { AuthProvider, useAuth } from "./auth/AuthContext";
import { Login } from "./components/Login";
import { Shell } from "./components/Shell";
import { Evaluate } from "./pages/Evaluate";
import {
  EvaluationDatasets,
  EvaluationEvaluators,
  EvaluationSuites,
} from "./pages/EvaluationAssets";
import {
  EvaluationRuns,
  EvaluationLaunch,
  EvaluationRunDetail,
} from "./pages/EvaluationRuns";
import { Runtime } from "./pages/Runtime";
import { Landing, WorkspaceGate } from "./components/WorkspaceAccess";
import { AgentDetail } from "./pages/AgentDetail";
import { Agents } from "./pages/Agents";
import { Audit } from "./pages/Audit";
import { CreateVersion } from "./pages/CreateVersion";

import { Registry } from "./pages/Registry";
import { VersionDetail } from "./pages/VersionDetail";

function AuthenticatedApp() {
  const { identity } = useAuth();
  if (!identity) return <Login />;
  return (
    <IdentityQueries identity={identity.subject}>
      <ApiProvider>
        <Routes>
          <Route element={<Shell />}>
            <Route index element={<Landing />} />
            <Route
              path="run"
              element={
                <WorkspaceGate permission="runtime.consume">
                  <Runtime />
                </WorkspaceGate>
              }
            />
            <Route
              path="run/:requestId"
              element={
                <WorkspaceGate permission="runtime.consume">
                  <Runtime />
                </WorkspaceGate>
              }
            />
            <Route
              path="evaluate"
              element={
                <WorkspaceGate permission="evaluation.summary.read">
                  <Evaluate />
                </WorkspaceGate>
              }
            >
              <Route index element={<EvaluationRuns />} />
              <Route path="datasets" element={<EvaluationDatasets />} />
              <Route path="evaluators" element={<EvaluationEvaluators />} />
              <Route path="suites" element={<EvaluationSuites />} />
              <Route path="launch" element={<EvaluationLaunch />} />
              <Route path="runs/:runId" element={<EvaluationRunDetail />} />
            </Route>
            <Route
              path="agents"
              element={
                <WorkspaceGate permission={["agent.read", "agent.create"]}>
                  <Agents />
                </WorkspaceGate>
              }
            />
            <Route
              path="agents/:agentId"
              element={
                <WorkspaceGate permission="agent.read">
                  <AgentDetail />
                </WorkspaceGate>
              }
            />
            <Route
              path="agents/:agentId/versions/new"
              element={
                <WorkspaceGate permission="version.create">
                  <CreateVersion />
                </WorkspaceGate>
              }
            />
            <Route
              path="versions/:versionId"
              element={
                <WorkspaceGate permission="agent.read">
                  <VersionDetail />
                </WorkspaceGate>
              }
            />
            <Route
              path="registry"
              element={
                <WorkspaceGate permission="registry.read">
                  <Registry />
                </WorkspaceGate>
              }
            />
            <Route
              path="audit"
              element={
                <WorkspaceGate permission="audit.read">
                  <Audit />
                </WorkspaceGate>
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </ApiProvider>
    </IdentityQueries>
  );
}
export function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AuthenticatedApp />
      </AuthProvider>
    </BrowserRouter>
  );
}
