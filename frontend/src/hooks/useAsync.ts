import { useCallback, useEffect, useRef, useState } from "react";

export interface AsyncState<T> {
  data: T | undefined;
  error: unknown;
  loading: boolean;
  reload: () => void;
  setData: (update: T | ((current: T | undefined) => T)) => void;
}

interface Result<T> {
  key: string;
  data: T | undefined;
  error: unknown;
}

/**
 * Runs `load` on mount and whenever `deps` change. Each result is tagged with the request it
 * answers, so a slow response can never overwrite a newer one, and `loading` is derived rather
 * than set. While reloading, the previous data stays visible.
 */
export function useAsync<T>(load: () => Promise<T>, deps: unknown[]): AsyncState<T> {
  const [nonce, setNonce] = useState(0);
  const [result, setResult] = useState<Result<T> | null>(null);
  const loadRef = useRef(load);
  useEffect(() => {
    loadRef.current = load;
  });

  const key = JSON.stringify([...deps, nonce]);

  useEffect(() => {
    let active = true;
    loadRef.current().then(
      (data) => active && setResult({ key, data, error: null }),
      (error: unknown) => active && setResult((prev) => ({ key, data: prev?.data, error })),
    );
    return () => {
      active = false;
    };
  }, [key]);

  const reload = useCallback(() => setNonce((n) => n + 1), []);
  const setData = useCallback(
    (update: T | ((current: T | undefined) => T)) =>
      setResult((prev) => {
        const current = prev?.data;
        const data = typeof update === "function" ? (update as (c: T | undefined) => T)(current) : update;
        return { key: prev?.key ?? "", data, error: null };
      }),
    [],
  );

  const fresh = result?.key === key;
  return {
    data: result?.data,
    error: fresh ? result.error : null,
    loading: !fresh,
    reload,
    setData,
  };
}
