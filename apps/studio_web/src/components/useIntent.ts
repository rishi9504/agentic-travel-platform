import { useEffect, useRef, useState } from "react";
import { ApiError } from "../api/client";
// In-memory only. The exact body/key survives an uncertain response, never logout.
export function useIntent<B, R>(
  send: (body: B, key: string) => Promise<R>,
  done: (result: R) => void,
) {
  const [intent, setIntent] = useState<{ body: B; key: string } | null>(null),
    [pending, setPending] = useState(false),
    [error, setError] = useState<unknown>(),
    [uncertain, setUncertain] = useState(false);
  const alive = useRef(true),
    busy = useRef(false);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  async function execute(value: { body: B; key: string }) {
    if (busy.current) return;
    busy.current = true;
    setPending(true);
    setError(undefined);
    try {
      const result = await send(value.body, value.key);
      if (alive.current) {
        setUncertain(false);
        done(result);
      }
    } catch (e) {
      if (alive.current) {
        setError(e);
        setUncertain(!(e instanceof ApiError) || e.status >= 500);
      }
    } finally {
      busy.current = false;
      if (alive.current) setPending(false);
    }
  }
  return {
    pending,
    error,
    uncertain,
    intent,
    submit(body: B) {
      if (busy.current || uncertain) return;
      const value = { body: structuredClone(body), key: crypto.randomUUID() };
      setIntent(value);
      void execute(value);
    },
    retry() {
      if (intent) void execute(intent);
    },
    clear() {
      if (!busy.current) {
        setIntent(null);
        setError(undefined);
        setUncertain(false);
      }
    },
  };
}
