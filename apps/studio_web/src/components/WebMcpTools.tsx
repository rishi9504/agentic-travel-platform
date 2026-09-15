import { useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { useApi } from "../api/ApiContext";

declare global {
  interface Document { modelContext?: { registerTool(tool: { name: string; title: string; description: string; inputSchema: object; annotations: { readOnlyHint: boolean; untrustedContentHint: boolean }; execute(input: unknown): unknown | Promise<unknown> }, options?: { signal?: AbortSignal }): void | Promise<void> } }
}

export function WebMcpTools() {
  const api = useApi(), cache = useQueryClient(), navigate = useNavigate();
  useEffect(() => {
    if (!document.modelContext?.registerTool) return;
    const lifecycle = new AbortController();
    const report = (error: unknown) => console.error("WebMCP tool registration failed", error);
    void Promise.resolve(document.modelContext.registerTool({
      name: "list_visible_agents", title: "List visible Studio agents", description: "Read the agents visible to the currently selected Studio identity.",
      inputSchema: { type: "object", properties: {}, additionalProperties: false }, annotations: { readOnlyHint: true, untrustedContentHint: false },
      async execute() { const agents = await api.agents(); return agents.map(({ id, name, owner, archived }) => ({ id, name, owner, archived })); },
    }, { signal: lifecycle.signal })).catch(report);
    void Promise.resolve(document.modelContext.registerTool({
      name: "create_studio_agent", title: "Create Studio agent", description: "Create an agent with the current Studio identity, then open its detail page.",
      inputSchema: { type: "object", properties: { name: { type: "string", minLength: 1, maxLength: 200 }, description: { type: "string", maxLength: 4000 } }, required: ["name"], additionalProperties: false }, annotations: { readOnlyHint: false, untrustedContentHint: false },
      async execute(input) { const value = input as { name?: unknown; description?: unknown }; if (typeof value.name !== "string" || !value.name.trim()) throw new Error("name is required"); const agent = await api.createAgent({ name: value.name, description: typeof value.description === "string" ? value.description : "" }); await cache.invalidateQueries({ queryKey: ["agents"] }); navigate(`/agents/${agent.id}`); return { id: agent.id, name: agent.name }; },
    }, { signal: lifecycle.signal })).catch(report);
    return () => lifecycle.abort();
  }, [api, cache, navigate]);
  return null;
}
