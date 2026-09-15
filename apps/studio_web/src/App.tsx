import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { ApiProvider } from "./api/ApiContext";
import { AuthProvider, useAuth } from "./auth/AuthContext";
import { Login } from "./components/Login";
import { Shell } from "./components/Shell";
import { WebMcpTools } from "./components/WebMcpTools";
import { AgentDetail } from "./pages/AgentDetail";
import { Agents } from "./pages/Agents";
import { Audit } from "./pages/Audit";
import { CreateVersion } from "./pages/CreateVersion";
import { Dashboard } from "./pages/Dashboard";
import { Registry } from "./pages/Registry";
import { VersionDetail } from "./pages/VersionDetail";

const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: 15_000, retry: 1 } } });
function AuthenticatedApp() { const { identity } = useAuth(); if (!identity) return <Login/>; return <ApiProvider><WebMcpTools/><Routes><Route element={<Shell/>}><Route index element={<Dashboard/>}/><Route path="agents" element={<Agents/>}/><Route path="agents/:agentId" element={<AgentDetail/>}/><Route path="agents/:agentId/versions/new" element={<CreateVersion/>}/><Route path="versions/:versionId" element={<VersionDetail/>}/><Route path="registry" element={<Registry/>}/><Route path="audit" element={<Audit/>}/><Route path="*" element={<Navigate to="/" replace/>}/></Route></Routes></ApiProvider>; }
export function App() { return <QueryClientProvider client={queryClient}><BrowserRouter><AuthProvider><AuthenticatedApp/></AuthProvider></BrowserRouter></QueryClientProvider>; }
