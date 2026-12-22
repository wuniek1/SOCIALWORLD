import { useCallback, useEffect, useRef, useState } from "react";

/** Wczytuje dane z API i daje funkcję do ponownego wczytania. Liczy się tylko najnowsze wczytanie: odpowiedź
 * spóźnionego odświeżenia (np. z odpytywania co kilka sekund) nie nadpisuje nowszych danych. */
export function useLoad<T>(load: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const latest = useRef(0);

  const reload = useCallback(() => {
    const call = ++latest.current;
    return load().then(
      (value) => { if (call === latest.current) { setData(value); setError(""); } },
      (e: Error) => { if (call === latest.current) setError(e.message); },
    );
  }, deps);

  useEffect(() => {
    setData(null);
    setError("");
    reload();
  }, [reload]);

  return { data, setData, error, reload };
}
