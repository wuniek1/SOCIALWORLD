import type { MemoryEntry } from "./types";

/** Wniosek z wyników jest regułą od 3 publikacji (tak samo liczy backend: SOLID_EVIDENCE). Inne wpisy nie mają tej miary. */
export function isSolid(entry: MemoryEntry): boolean {
  return entry.evidence === null || entry.evidence >= 3;
}
