import { createContext, useContext, useMemo, useState, type ReactNode } from "react";
import { AUTH_STORAGE_KEY, loadDevIdentities, type DevIdentity } from "./devAuth";

type AuthValue = { identity: DevIdentity | null; identities: DevIdentity[]; select: (identity: DevIdentity) => void; signOut: () => void };
const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children, available = loadDevIdentities() }: { children: ReactNode; available?: DevIdentity[] }) {
  const [identity, setIdentity] = useState<DevIdentity | null>(() => {
    const subject = sessionStorage.getItem(AUTH_STORAGE_KEY);
    return available.find((item) => item.subject === subject) ?? null;
  });
  const value = useMemo(() => ({
    identity, identities: available,
    select(next: DevIdentity) { sessionStorage.setItem(AUTH_STORAGE_KEY, next.subject); setIdentity(next); },
    signOut() { sessionStorage.removeItem(AUTH_STORAGE_KEY); setIdentity(null); },
  }), [available, identity]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth requires AuthProvider");
  return value;
}
