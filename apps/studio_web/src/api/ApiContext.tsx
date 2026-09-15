import { createContext, useContext, useMemo, type ReactNode } from "react";
import { useAuth } from "../auth/AuthContext";
import { StudioApi } from "./client";

const ApiContext = createContext<StudioApi | null>(null);
export function ApiProvider({ children }: { children: ReactNode }) {
  const { identity } = useAuth();
  const api = useMemo(() => new StudioApi(import.meta.env.VITE_STUDIO_API_BASE_URL || "http://localhost:8000", () => identity?.token ?? null), [identity]);
  return <ApiContext.Provider value={api}>{children}</ApiContext.Provider>;
}
export function useApi() { const api = useContext(ApiContext); if (!api) throw new Error("useApi requires ApiProvider"); return api; }
