import { useEffect, useRef, useState } from "react";
import { useIsFetching } from "@tanstack/react-query";
import { ApiError } from "../api/client";
import { ErrorNotice } from "./Status";
export function useAssetAction(refresh: () => void) {
  const [pending, setPending] = useState(false),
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
  async function run<T>(command: () => Promise<T>, done?: (result: T) => void) {
    if (busy.current || uncertain) return;
    busy.current = true;
    setPending(true);
    setError(undefined);
    try {
      const result = await command();
      if (alive.current) {
        done?.(result);
        refresh();
      }
    } catch (e) {
      if (alive.current) {
        setError(e);
        setUncertain(!(e instanceof ApiError) || e.status >= 500);
        refresh();
      }
    } finally {
      busy.current = false;
      if (alive.current) setPending(false);
    }
  }
  return {
    run,
    pending,
    error,
    uncertain,
    review() {
      setUncertain(false);
      setError(undefined);
    },
    disabled: pending || uncertain,
  };
}
export function AssetActionState({
  action,
}: {
  action: ReturnType<typeof useAssetAction>;
}) {
  const refreshing=useIsFetching({queryKey:["assets"]})>0;
  return (
    <>
      {action.pending && <p role="status">Saving...</p>}
      {!!action.error && <ErrorNotice error={action.error} />}
      {action.uncertain && (
        <div role="alert">
          <p>
            Outcome uncertain. These asset commands have no retry receipt. Lists
            are refreshing: inspect the current versions/cases before creating anything
            again.
          </p>
          <button disabled={refreshing} onClick={action.review}>
            I reviewed refreshed data; allow a new action
          </button>
        </div>
      )}
    </>
  );
}
