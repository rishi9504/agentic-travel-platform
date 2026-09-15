export type DevIdentity = { label: string; subject: string; token: string };

type DevEnv = { DEV?: boolean; VITE_ENABLE_DEV_AUTH?: string; VITE_DEV_AUTH_IDENTITIES?: string };

export function loadDevIdentities(env: DevEnv = import.meta.env): DevIdentity[] {
  if (!env.DEV || env.VITE_ENABLE_DEV_AUTH !== "true" || !env.VITE_DEV_AUTH_IDENTITIES) return [];
  try {
    const identities = JSON.parse(env.VITE_DEV_AUTH_IDENTITIES) as unknown;
    if (!Array.isArray(identities) || identities.some((item) => !item || typeof item.label !== "string" || typeof item.subject !== "string" || typeof item.token !== "string")) return [];
    return identities as DevIdentity[];
  } catch { return []; }
}

export const AUTH_STORAGE_KEY = "studio.dev.identity";
