import { useCallback, useEffect, useState } from "react";

/** Wczytuje dane z API i daje funkcję do ponownego wczytania. */
export function useLoad<T>(load: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");

  const reload = useCallback(() => load().then(setData, (e: Error) => setError(e.message)), deps);

  useEffect(() => {
    setData(null);
    setError("");
    reload();
  }, [reload]);

  return { data, setData, error, reload };
}
