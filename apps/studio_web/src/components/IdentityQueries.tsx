import { useEffect, useState, type ReactNode } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

function SessionQueries({children}: {children: ReactNode}) {
  const [client] = useState(() => new QueryClient({defaultOptions: {queries: {staleTime: 15_000, retry: 1}}}));
  useEffect(() => () => { void client.cancelQueries(); client.clear(); }, [client]);
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

// Remount local detail state as well as isolating fetched data when identity changes.
export function IdentityQueries({identity, children}: {identity: string; children: ReactNode}) {
  return <SessionQueries key={identity}>{children}</SessionQueries>;
}
