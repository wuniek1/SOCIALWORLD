import { useEffect, useState } from "react";
import { api } from "./api";

/** Zdarzenie okna: stan marki się zmienił (zadanie ruszyło, skończyło się, przyszło powiadomienie). */
export const CHANGE_EVENT = "studio-change";

const FALLBACK_BUSY_MS = 5_000;
const FALLBACK_IDLE_MS = 60_000;

/** Licznik zmian marki. Rośnie, gdy serwer zgłosi zmianę w strumieniu (SSE).
 * Gdy strumień jest zerwany, licznik rośnie co 5 s przy pracy w tle i co minutę, gdy nic nie pracuje. */
export function useLivePulse(brandId: string, busy: boolean) {
  const [pulse, setPulse] = useState(0);
  const [streaming, setStreaming] = useState(false);

  useEffect(() => {
    const bump = () => {
      setPulse((value) => value + 1);
      window.dispatchEvent(new CustomEvent(CHANGE_EVENT, { detail: brandId }));
    };
    const source = new EventSource(api.streamUrl(brandId));
    let first = true;
    source.onopen = () => setStreaming(true);
    source.onerror = () => setStreaming(false);
    source.addEventListener("change", () => {
      if (first) first = false;
      else bump();
    });
    return () => source.close();
  }, [brandId]);

  useEffect(() => {
    if (streaming) return;
    const timer = window.setInterval(() => setPulse((value) => value + 1), busy ? FALLBACK_BUSY_MS : FALLBACK_IDLE_MS);
    return () => window.clearInterval(timer);
  }, [streaming, busy]);

  return pulse;
}

/** Poniedziałek tygodnia w formacie RRRR-MM-DD (czas lokalny). */
export function mondayOf(day: Date): string {
  const monday = new Date(day.getFullYear(), day.getMonth(), day.getDate() - ((day.getDay() + 6) % 7));
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${monday.getFullYear()}-${pad(monday.getMonth() + 1)}-${pad(monday.getDate())}`;
}
